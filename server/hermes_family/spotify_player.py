"""Fixed Spotify transport commands for the Chrome web app or the native Mac app."""
from pathlib import Path
import plistlib
import re
import subprocess
from urllib.parse import urlsplit

LABELS = {"status":"播放状态", "play":"播放音乐", "pause":"暂停音乐",
          "next":"下一首", "previous":"上一首"}
ROOTS = (Path.home() / "Applications", Path("/Applications"))
HELPER = Path(__file__).resolve().parents[1] / "build/mochi-spotify"


def web_id(roots=ROOTS):
    for root in roots:
        for folder in ("Chrome Apps.localized", "Chrome Apps"):
            path = root / folder / "Spotify.app/Contents/Info.plist"
            try:
                info = plistlib.loads(path.read_bytes())
                origin = urlsplit(info.get("CrAppModeShortcutURL", ""))
                identifier = info.get("CFBundleIdentifier", "")
                if (origin.scheme == "https" and origin.netloc == "open.spotify.com"
                        and re.fullmatch(r"com\.google\.Chrome\.app\.[a-p]{32}", identifier)):
                    return identifier
            except (OSError, ValueError, plistlib.InvalidFileException):
                continue
    return None


def web_result(identifier, action):
    if not HELPER.is_file():
        return "needs_build"
    try:
        result = subprocess.run([HELPER, identifier, action], capture_output=True, timeout=10, text=True)
        return result.stdout.strip() if result.returncode == 0 else "unconfirmed"
    except (OSError, subprocess.TimeoutExpired):
        return "unconfirmed"


def desktop(action, command):
    script = {"play":"play", "pause":"pause", "previous":"previous track",
              "next":"next track", "status":"get player state as string"}[action]
    try:
        result = subprocess.run(["/usr/bin/osascript", "-e",
                                 'tell application id "com.spotify.client" to ' + script],
                                capture_output=True, text=True, timeout=12)
    except (OSError, subprocess.TimeoutExpired):
        return "Spotify 桌面版未确认操作。"
    if result.returncode:
        return "Spotify 桌面版未响应，请检查 Mac 自动化权限。"
    if action == "status":
        return {"playing":"Spotify 正在播放。", "paused":"Spotify 已暂停。",
                "stopped":"Spotify 已停止。"}.get(result.stdout.strip(),"暂时无法确认播放状态。")
    return "已向 Spotify 发送" + command + "指令。"


def control(action):
    command = LABELS[action]
    identifier = web_id()
    state = web_result(identifier, action) if identifier else "absent"
    # Never send a second command to another player after a possible first dispatch.
    if state == "absent" and any((base / "Spotify.app").is_dir() for base in ROOTS):
        return desktop(action, command)
    return {
        "playing": "Spotify 网页版正在播放。",
        "paused": "Spotify 网页版已暂停。",
        "sent": "已向 Spotify 网页版发送" + command + "指令。",
        "closed": "请先打开 Chrome 安装的 Spotify 网页应用。",
        "absent": "未找到 Spotify 网页应用或桌面版。",
        "permission": "识别到 Spotify 网页应用。请在 Mac 的「隐私与安全性 → 辅助功能」中允许 mochi-spotify。",
        "needs_build": "请在 Mac 的小墨项目中运行 server/build-spotify，启用网页播放控制。",
        "missing": "没有找到 Spotify 播放控制栏，请检查网页是否已登录并载入歌曲。",
        "disabled": "Spotify 当前不允许这项操作。",
    }.get(state, "Spotify 网页版未确认操作，请检查播放器。")
