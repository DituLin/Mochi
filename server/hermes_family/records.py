"""Member-scoped Atrium tools. The model cannot supply identity, amount or receipt fields."""
import asyncio
from datetime import datetime, timezone, timedelta
import os
from pathlib import Path
import re
import sys

from household_config import TIME_ZONE, MEMBER_ALIAS

HOME = Path(os.environ.get("HERMES_HOME", Path.home()/".hermes-standalone")).resolve()
CONFIG = HOME/"integrations/atrium"
sys.path.append(str(HOME/"plugins/weixin"))
try:
    from atrium_weixin_family import FamilyWriter, parse_feeding, _format_instant
    from atrium_weixin_milk_query import MilkReader
    from atrium_weixin_iot_reply import render_reply
except ModuleNotFoundError:
    FamilyWriter = MilkReader = render_reply = None
    def parse_feeding(text):
        return None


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


def summary_day(text):
    short = re.sub(r"[，。！？?!\s]", "", text).lower()
    if milk_query(short, MEMBER_ALIAS):
        return "yesterday" if "昨" in short else "today"
    return None


def redact_alias(text):
    if MEMBER_ALIAS:
        return re.sub(re.escape(MEMBER_ALIAS), "家里的宝宝", text, flags=re.IGNORECASE)
    return text


def model_history(history):
    # Keep simple feeding exchanges out of future model prompts, including receipts.
    result = []
    sensitive = False
    for message in history:
        text = message["content"]
        if message["role"] == "user":
            sensitive = bool(parse_feeding(spoken_amount(text)) or summary_day(text))
        clean = "（家庭记录已在本机处理）" if sensitive else redact_alias(text)
        result.append({**message, "content":clean})
    return result


def record(event, uid, created):
    when = datetime.fromtimestamp(created, timezone.utc)
    metric, amount, private = event
    writer = FamilyWriter(CONFIG/"family-client.json")
    title = "配方奶" if metric == "formula" else "母乳"
    writer._post(dict(request_id="mochi-feed:v1:"+uid, member_id=writer._member, category="meal",
                      occurred_at=_format_instant(when), title=title, display_on_tv=not private,
                      measurements=[dict(metric=metric, value=amount, unit="ml")]))
    return f"已记入 Atrium，{title} {amount} mL。" + ("仅私密可见。" if private else "")


def daily(which, created):
    when = datetime.fromtimestamp(created, timezone.utc)
    day = when.astimezone(TIME_ZONE).date() - timedelta(days=int(which=="yesterday"))
    data = asyncio.run(MilkReader(CONFIG/"family-read-client.json").daily(day))
    return f"{day} 共 {data['count']} 次，累计 {data['total_ml']} mL。"
