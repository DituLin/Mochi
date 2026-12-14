"""Bounded requests to the Spotify page through Chrome Native Messaging."""
import json
from pathlib import Path
import re
import socket
import time
import unicodedata
import uuid

from .spotify_player import requested_action

SOCKET = Path.home()/".mochi"/"spotify.sock"
BINGO = ("Bingo", "Super Simple Songs")


def parse(text):
    if not isinstance(text,str) or len(text)>180 or requested_action(text):
        return None
    clean = unicodedata.normalize("NFKC",text).strip().rstrip("。!., ")
    clean = re.sub(r"^(?:你好)?(?:小[墨莫默沫末磨])?[, ]*(?:请你?|麻烦你)?(?:帮我|给我)?"
                   r"(?:(?:在|用)?spotify(?:上)?)?\s*", "",clean,flags=re.I)
    m = re.fullmatch(r"(?:搜索并播放|播放|我想听|点播|放一首|放首|来一首|play\s+)\s*(.+)",clean,re.I)
    if not m:
        return None
    phrase = re.sub(r"(?:这首(?:英文)?(?:儿歌|歌曲|歌)|吧)$","",m[1]).strip(" 《》“”\"")
    if not phrase or re.search(r"(?:吗|么|嘛|如何|能否|不要|别放|还是|然后|停止|暂停|模式|状态|列表|一下|的时候|怎么|下一首|上一首)",phrase):
        return None
    if re.fullmatch(r"(?:一首|一首歌|一首歌曲|点歌|首歌|音乐|儿歌|英文儿歌|歌|歌曲|spotify|当前歌曲|当前音乐|点音乐|一些音乐|点儿歌)",phrase,re.I):
        return None
    if not re.fullmatch(r"[\w \-'’.,&()!《》·]{1,100}",phrase):
        return None
    if re.fullmatch(r"(?:英文)?(?:儿歌)?(?:bingo|宾果|宾戈)(?:英文儿歌|儿歌)?",re.sub(r"[\s\-]","",phrase),re.I):
        return BINGO
    artist = ""
    if phrase.count("的")==1 and not phrase.startswith(("我","你","他","她","爱","最")):
        artist,phrase = (piece.strip(" 《》") for piece in phrase.split("的"))
    if not any(c.isalnum() for c in phrase) or len(artist)>80:
        return None
    return phrase,artist


def exchange(op, title="", artist=""):
    uid = uuid.uuid4().hex
    msg = dict(id=uid, op=op, title=title, artist=artist, created=time.time())
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(28 if op=="play" else 4)
            conn.connect(str(SOCKET))
            conn.sendall(json.dumps(msg,ensure_ascii=False).encode()+b"\n")
            with conn.makefile("rb") as stream:
                reply = json.loads(stream.readline(8192))
            if isinstance(reply,dict) and reply.get("id")==uid:
                return reply
    except (FileNotFoundError,ConnectionRefusedError):
        return {"code":"offline"}
    except (OSError,ValueError):
        pass
    return {"code":"timeout"}


def play(request):
    selection = parse(request)
    if not selection:
        return "未执行点歌。请说播放加歌名。"
    title,artist = selection
    result = exchange("play", *selection)
    code = result.get("code")
    selected = result.get("selected","")
    if selected and result.get("track"):
        actual, expected = result["track"], selected
    else:
        actual, expected = result.get("album",""), result.get("selectedAlbum","")
    def key(value):
        return "".join(c for c in unicodedata.normalize("NFKC",value).lower() if c.isalnum())
    if (code=="playing" and result.get("playing") is True and isinstance(actual,str)
            and re.fullmatch(r"[A-Za-z0-9]{22}",actual) and actual==expected
            and key(result.get("title",""))==key(title) and result.get("artist")
            and (not artist or key(result["artist"])==key(artist))):
        return f"Spotify 正在播放《{title}》" + (f"，演唱者 {artist}。" if artist else "。")
    return {
        "offline":"Spotify 点歌扩展未连接。请加载扩展，打开 Spotify 网页应用并刷新。",
        "ambiguous":"检测到多个 Spotify 窗口，请只保留一个播放器。",
        "busy":"上一次点歌还在处理，未重复点歌。",
        "not_found":"没有找到可播放的匹配歌曲，请确认歌名和歌手。",
        "changed":"播放器已变化，未点击歌曲。",
    }.get(code, "暂时无法确认指定歌曲已开始播放，没有重复点击。")
