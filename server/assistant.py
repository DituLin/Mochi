"""Mochi owns the conversation. Only explicitly supported actions run on the Mac."""
import asyncio
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone, timedelta
from household_config import MEMBER_ALIAS, TIME_ZONE

import hermes_yaml as yaml

HOME = Path(os.environ.get("HERMES_HOME", Path.home()/".hermes-standalone")).resolve()
os.environ["HERMES_HOME"] = str(HOME)
sys.path.extend([str(HOME/"hermes-agent"), str(HOME/"plugins/weixin")])
from atrium_weixin_family import FamilyWriter, parse_feeding, _format_instant
from atrium_weixin_milk_query import MilkReader
from atrium_weixin_iot_reply import match_query, render_reply

CONFIG = HOME/"integrations/atrium"
MUSIC = {"播放音乐": "play", "继续播放": "play", "暂停音乐": "pause", "下一首": "next track",
         "上一首": "previous track", "暂停播放": "pause"}


def spotify(command):
    if not any((base/"Spotify.app").exists() for base in (Path("/Applications"), Path.home()/"Applications")):
        return "Mac 上还没安装 Spotify。"
    result = subprocess.run(["/usr/bin/osascript", "-e", 'tell application "Spotify" to ' + MUSIC[command]],
                            capture_output=True, timeout=12)
    return "已向 Spotify 发送" + command + "指令。" if not result.returncode else "Spotify 未响应，请检查 Mac 自动化权限。"


def atrium(path):
    path_config = json.loads((CONFIG/"brain-client.json").read_text())["mcp_config"]
    cfg = yaml.safe_load(Path(path_config).read_text())
    context = ssl.create_default_context(cafile=cfg["ca_file"])
    token = Path(cfg["token_file"]).read_text().strip()
    req = urllib.request.Request(cfg["core_url"].rstrip("/") + "/api/v1/integrations/" + path,
                                 headers={"Authorization": "Bearer "+token})
    with urllib.request.urlopen(req, context=context, timeout=6) as response:
        return json.loads(response.read(2**20))


def hermes_reply(text, history):
    from hermes_cli.config import load_config
    from hermes_cli.runtime_provider import resolve_runtime_provider
    from run_agent import AIAgent
    cfg = load_config()["model"]
    model = cfg["default"]
    runtime = resolve_runtime_provider(requested=cfg.get("provider"), target_model=model)
    agent = AIAgent(model=model, **{k:runtime[k] for k in ("provider", "api_key", "base_url", "api_mode") if k in runtime},
                    enabled_toolsets=[], skip_memory=True, skip_context_files=True, skip_background_review=True,
                    quiet_mode=True, max_iterations=2, run_budget_seconds=75, platform="mochi",
                    ephemeral_system_prompt="你是小墨，家庭共享设备上的 Hermes 助手。用简短自然的中文回答。"
                    "当前是纯聊天。不要声称执行了任何操作、查到家庭数据或保存了记录。"
                    "家庭指令由外层直接执行，例如鱼缸温度、今日奶量、播放音乐、记录奶量 100 ml。")
    if agent.valid_tool_names:
        raise RuntimeError("Unexpected tools in shared chat")
    result = agent.run_conversation(user_message=text, conversation_history=history)
    if result.get("failed") or result.get("error"):
        raise RuntimeError("Hermes could not answer")
    return result["final_response"]


def spoken_amount(text):
    """Only normalize unambiguous Mandarin amounts inside explicit feeding commands."""
    match = re.fullmatch(r"((?:记录(?:一下)?)?(?:奶量|喂奶|母乳|奶粉|配方奶))"
                         r"([零一二两三四五六七八九十百]+)(毫升(?:私密|不上电视)?[。！!]?)", text)
    if not match:
        return text
    prefix, number, suffix = match.groups()
    digits = "零一二三四五六七八九"
    small = "一二三四五六七八九"
    number = number.replace("两","二")
    if len(number)==1 and number in small:
        n = digits.index(number)
    else:
        parts = re.fullmatch(r"(?:([一二三四五六七八九])百)?(?:([一二三四五六七八九]?)十([一二三四五六七八九]?)|零([一二三四五六七八九]))?", number)
        if not parts or any(c not in small for c in parts.groups() if c):
            return text
        hundreds, tens, unit, remainder = parts.groups()
        if (remainder and not hundreds) or (hundreds and tens==""):
            return text
        n = 100*digits.index(hundreds or "零")
        if tens is not None:
            n += 10*digits.index(tens or "一")
        n += digits.index(unit or remainder or "零")
    return prefix+str(n)+suffix


def milk_query(text, alias):
    name = f"(?:{re.escape(alias)})?" if alias else ""
    return re.fullmatch(
        rf"(请)?(帮我)?(查询|看看|查一下|查)?{name}(今天|今日|昨天|昨日){name}"
        r"(的)?(喝了多少奶|奶量|喂奶|喝奶)(记录|总量|多少|是多少|统计|累计)?", text
    ) is not None


def respond(text, history, turn):
    uid, created = turn
    when = datetime.fromtimestamp(created, timezone.utc)
    short = re.sub(r"[，。！？?!\s]", "", text).lower()
    music = short.removeprefix("请").removeprefix("帮我").removeprefix("用").removeprefix("spotify")
    if music in MUSIC:
        return spotify(music)
    feeding = parse_feeding(spoken_amount(text))
    if feeding:
        metric, amount, private = feeding
        writer = FamilyWriter(CONFIG/"family-client.json")
        title = "配方奶" if metric == "formula" else "母乳"
        writer._post(dict(request_id="mochi-feed:v1:"+uid, member_id=writer._member, category="meal",
                          occurred_at=_format_instant(when), title=title, display_on_tv=not private,
                          measurements=[dict(metric=metric, value=amount, unit="ml")]))
        return f"已记入 Atrium，{title} {amount} mL。" + ("仅私密可见。" if private else "")
    if milk_query(short, MEMBER_ALIAS):
        day = when.astimezone(TIME_ZONE).date() - timedelta(days=int("昨" in short))
        data = asyncio.run(MilkReader(CONFIG/"family-read-client.json").daily(day))
        return f"{day} 共 {data['count']} 次，累计 {data['total_ml']} mL。"
    query = match_query(short.replace("鱼缸几度", "鱼缸温度"))
    if query:
        data = atrium("iot")
        if "availability" not in data.get("data", {}):
            data["data"]["availability"] = data["availability"]
        return render_reply(data, *query)
    if short in ("atrium状态", "查询atrium状态", "家庭状态"):
        return "Atrium 已连接。" if atrium("home").get("availability") == "available" else "Atrium 暂不可用。"
    return hermes_reply(text, history)
