"""A small Hermes toolset for authenticated shared-device sessions.

The model chooses the tool and its structured arguments. Turn identity, unmodified
input for writes and the permitted devices are supplied by the host.
"""
from contextlib import contextmanager
from functools import partial
import json
from pathlib import Path
import re
import sys
import threading

from . import records, song, spotify_player

TOOLSET = "family_assistant"
MAC = "mcp__family_mac__"
ATRIUM = "mcp__family_atrium__"
MAC_TOOLS = ["mac_disk_usage", "mac_spotify_status", "mac_spotify_control", "mac_spotify_song", "mac_open_app"]
ATRIUM_TOOLS = ["home_get_iot_status", "home_get_status", "home_get_nas_status"]


def schema(description, **fields):
    return {"description":description, "parameters":{
        "type":"object", "additionalProperties":False, "required":list(fields),
        "properties":{name:{"type":"string","enum":choices} for name,choices in fields.items()}}}


SCHEMAS = {
    "family_mac_disk": schema("查询这台 Mac mini 数据卷的总容量和可用空间。"),
    "family_open_app": schema("仅按用户明确要求在 Mac 上打开指定应用或 YouTube 首页。",
                              app=["calculator","calendar","music","spotify","youtube"]),
    "family_spotify": schema("控制 Mac 上已打开的 Spotify 网页应用或查播放状态。play 仅继续当前队列。指定歌名用 play_song（从本轮原话提取歌名）。",
                             action=["status","play","pause","previous","next","play_song"]),
    "family_atrium_status": schema("检查 Atrium 或 NAS 服务的可达性。", service=["atrium","nas"]),
    "family_sensor": schema("读取 Atrium 的实时 IoT 观测。鱼缸水温用 temperature。",
                            sensor=["鱼缸","温湿度计","加湿器"],
                            field=["temperature","humidity","climate","pump","filter_life",
                                   "operating_state","battery","power","all"]),
    "family_milk_summary": schema("查家庭中已配置成员的当天喂奶次数和累计毫升数。", day=["today","yesterday"]),
    "family_record_feeding": schema("写入当前用户原文明确给出的单笔喂奶记录，含仅有奶量的简写。"
                                    "奶量、成员和私密设置不可由模型补全。查询、猜测和否定语句不得调用。"),
}
_sessions = {}
_guard = threading.Lock()


def connection(command, args, allowed, **kwargs):
    return dict(command=command, args=args, lazy=False, timeout=10,
                tools=dict(include=allowed, resources=False, prompts=False), **kwargs)


def register():
    from tools.registry import registry
    from tools.mcp.manager import register_mcp_servers

    root = str(Path(__file__).resolve().parents[1])
    env = {"PYTHONPATH":root + ":" + str(records.HOME/"hermes-agent"),
           "HERMES_HOME":str(records.HOME), "HERMES_DISABLE_LAZY_INSTALLS":"1",
           "PYTHONDONTWRITEBYTECODE":"1"}
    servers = {"family_mac": connection(sys.executable, ["-m","hermes_family.mac_mcp"], MAC_TOOLS,
                                        cwd=root, env=env)}
    servers["family_mac"]["timeout"] = 32  # Spotify may need a page load.
    path = records.CONFIG/"brain-client.json"
    if path.is_file():
        cfg = json.loads(path.read_text())
        servers["family_atrium"] = connection(cfg["mcp_bin"],["-config",cfg["mcp_config"]],ATRIUM_TOOLS)
    register_mcp_servers(servers)
    for name, spec in SCHEMAS.items():
        registry.register(name=name, toolset=TOOLSET, schema={"name":name, **spec},
                          handler=partial(handle, name))


@contextmanager
def authorize(session_id, turn):
    with _guard:
        if not session_id or session_id in _sessions:
            raise RuntimeError("Invalid household session")
        _sessions[session_id] = turn
    try:
        yield
    finally:
        with _guard:
            _sessions.pop(session_id, None)


def handle(name, args, *, session_id=None, **kwargs):
    with _guard:
        turn = _sessions.get(session_id)
    if turn is None:
        return json.dumps({"error":"No active household turn"})
    result = turn.call(name, args)
    if name == "family_record_feeding" and turn.receipt:
        result = "已收到有效回执，本机会直接显示。"
    elif name == "family_milk_summary" and turn.summary:
        result = "已读取当日统计，本机会直接显示。"
    return json.dumps({"result":result}, ensure_ascii=False)


def dispatch(name, args):
    """Only project the requested fields from the two local MCP servers."""
    from tools.registry import registry
    response = registry.dispatch(name, args)
    if isinstance(response, str):
        response = json.loads(response)
    if not isinstance(response,dict) or "error" in response or "result" not in response:
        raise RuntimeError("MCP response unavailable")
    result = response["result"]
    if name.startswith(ATRIUM) and isinstance(result,str):
        result = json.loads(result)
    return result


def read_status(service):
    method = "home_get_status" if service=="atrium" else "home_get_nas_status"
    data = dispatch(ATRIUM+method, {})
    if isinstance(data,list) and len(data)==1:
        data = data[0]
    available = isinstance(data,dict) and data.get("availability")=="available"
    label = "Atrium" if service=="atrium" else "NAS"
    return label + (" 已连接。" if available else " 暂无法确认可用。")


def read_sensor(sensor, field):
    # Hermes reserves "device" for routing. Atrium uses it for the sensor name.
    raw = dispatch(ATRIUM+"home_get_iot_status", {"device":sensor})
    return records.render_reply(raw, sensor, None if field=="all" else field)


class Turn:
    def __init__(self, text, turn, *, read_only=False):
        self.uid, self.created = turn
        self.text = text
        self.read_only = read_only
        self.calls = []
        self.results = {}
        self.lock = threading.Lock()
        self.event = records.parse_feeding(records.spoken_amount(text))
        self.day = records.summary_day(text)
        self.model_text = ("请记录本次喂奶，单笔奶量和隐私设置已在本机提供。"
                           if self.event else records.redact_alias(text))
        self.summary = None
        self.receipt = None
        self.failure = None
        self.actions = []
        self.player_receipt = None

    def call(self, name, args):
        if name not in SCHEMAS or not isinstance(args,dict):
            return "不支持该工具。"
        props = SCHEMAS[name]["parameters"]["properties"]
        if args.keys()!=props.keys() or any(v not in props[k]["enum"] for k,v in args.items()):
            return "工具参数不在授权范围内。"
        effect = name in ("family_open_app","family_record_feeding") or (
            name=="family_spotify" and args["action"]!="status")
        if effect and (self.read_only or self.day or (self.event and name != "family_record_feeding")):
            return "该请求不授权此操作。"
        if name == "family_spotify" and effect:
            selection = song.parse(self.text)
            expected = "play_song" if selection else spotify_player.requested_action(self.text)
            if expected != args["action"]:
                if selection:
                    return "用户指定了歌曲，未执行队列控制。请使用 play_song。"
                if not self.player_receipt:
                    self.player_receipt = "没有听清播放指令，未执行操作。请说「暂停音乐」或「继续播放」。"
                return self.player_receipt
        if effect and name != "family_spotify" and not self.event and re.search(r"不要|别|取消|不用|禁止|无需|不想|不要再|不需要|有没有|吗[？?。]?$",self.text):
            return "未执行操作，请先确认用户意愿。"
        key = (name, tuple(sorted(args.items())))
        with self.lock:
            if key in self.results:
                return self.results[key]
            self.calls.append(name)
            try:
                result = self._execute(name, args)
            except Exception as exc:
                if name=="family_record_feeding":
                    # Unknown write outcome: keep the original message ID retryable.
                    self.failure = exc
                result = "工具未返回有效回执，请勿声称操作成功或编造数据。"
            if effect and name != "family_record_feeding":
                self.actions.append(result)
                if name == "family_spotify":
                    self.player_receipt = result
                    self.results.pop((name, (("action", "status"),)), None)
            self.results[key] = result
            return result

    def _execute(self, name, args):
        if name=="family_mac_disk":
            return dispatch(MAC+"mac_disk_usage", {})
        if name=="family_open_app":
            return dispatch(MAC+"mac_open_app", args)
        if name=="family_spotify":
            if args["action"]=="play_song":
                return dispatch(MAC+"mac_spotify_song", {"request":self.text})
            if args["action"]=="status":
                return dispatch(MAC+"mac_spotify_status", {})
            return dispatch(MAC+"mac_spotify_control", args)
        if name=="family_atrium_status":
            return read_status(args["service"])
        if name=="family_sensor":
            return read_sensor(**args)
        if name=="family_milk_summary":
            if self.day and args["day"] != self.day:
                return "查询日期与用户请求不符。"
            data = records.daily(args["day"], self.created)
            if self.day:
                self.summary = data
            return data
        if name=="family_record_feeding":
            if not self.event:
                return "未写入。请明确提供单笔记录，例如「奶量 100 ml 私密」。"
            self.receipt = records.record(self.event, self.uid, self.created)
            return self.receipt
        raise ValueError("Unknown tool")

    def completed_result(self):
        """Keep confirmed effects when the model loses its connection after a tool call."""
        return self.receipt or self.summary or " ".join(self.actions)

    def finish(self, answer):
        if self.failure:
            raise RuntimeError("Unconfirmed family write") from self.failure
        if self.receipt:
            return self.receipt
        if self.player_receipt:
            return self.player_receipt
        if self.day:
            return self.summary or "未查到当天的有效奶量统计，请稍后再试。"
        if self.event:
            return "本条奶量没有写入回执，未确认记录成功。"
        if "family_record_feeding" in self.calls:
            return "没有写入记录，请提供一笔明确的奶量。"
        return answer
