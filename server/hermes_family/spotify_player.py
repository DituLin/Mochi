"""Fixed Spotify transport commands for the Chrome web app or the native Mac app."""
from pathlib import Path
import plistlib
import re
import subprocess
import time
from urllib.parse import urlsplit

from . import computer_use

LABELS = {"status":"播放状态", "play":"播放音乐", "pause":"暂停音乐",
          "next":"下一首", "previous":"上一首"}
ROOTS = (Path.home() / "Applications", Path("/Applications"))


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


BUTTONS = {
    "previous": {"上一首", "Previous", "Previous track"},
    "play": {"播放", "Play"},
    "pause": {"暂停", "暫停", "Pause"},
    "next": {"下一首", "Next", "Next track"},
}


def requested_action(text):
    """Authorize only a clear transport instruction matching the tool request."""
    short = re.sub(r"[，。！!,\s]", "", text.lower())
    short = re.sub(r"^(?:你好)?(?:小墨)?(?:那你|那就|请你|请)?(?:帮我|给我|麻烦你)?"
                   r"(?:用|把|让|在)?(?:spotify)?", "", short)
    for action, pattern in (
        ("play", r"(?:(?:继续|恢复|开始)?播放|放(?:点|首|一首)?|继续|恢复|play)(?:音乐|歌曲|歌|spotify)?"),
        ("pause", r"(?:暂停(?:播放)?|停止播放|pause)(?:音乐|歌曲|spotify)?"),
        ("previous", r"(?:(?:切到|切换到|回到|播放)?上一首(?:歌)?|previous)"),
        ("next", r"(?:(?:切到|切换到|换到|播放)?下一首(?:歌)?|换一首|切歌|next)"),
    ):
        if re.fullmatch(pattern + r"(?:一下|吧)?", short):
            return action
    return None


def window(driver, identifier):
    pids = {a["pid"] for a in driver.list_apps()
            if a.get("bundle_id", a.get("bundleId")) == identifier
            and a.get("running") is not False and a.get("pid", 0) > 0}
    return [(w["pid"], w["window_id"]) for w in driver.list_windows()
            if w.get("pid") in pids and w.get("app_name") == "Spotify"
            and w.get("window_id", 0) > 0]


def controls(driver, target):
    frame = driver.capture(mode="ax", pid=target[0], window_id=target[1])
    if frame.mode != "ax":
        return None
    # The player is a row of three adjacent buttons. Ignore all other "Play"
    # buttons (albums, recommendations, etc.), and reject ambiguous matches.
    rows = []
    elements = frame.elements
    for i in range(len(elements)-2):
        group = elements[i:i+3]
        if any(e.role != "AXButton" or not e.bounds or e.index <= 0 for e in group):
            continue
        if group[0].label not in BUTTONS["previous"] or group[2].label not in BUTTONS["next"]:
            continue
        middle = next((k for k in ("play","pause") if group[1].label in BUTTONS[k]), None)
        if not middle or len({e.index for e in group}) != 3:
            continue
        if all(0 < b.bounds[0]-a.bounds[0] < 120 and abs(a.bounds[1]-b.bounds[1]) <= 6
               for a,b in zip(group, group[1:])):
            rows.append(dict(zip(("previous",middle,"next"),group)))
    return rows[0] if len(rows) == 1 else None


def transport(driver, identifier, action):
    targets = window(driver, identifier)
    if len(targets) != 1:
        return "ambiguous" if targets else "closed"
    target = targets[0]
    row = controls(driver, target)
    if not row:
        return "missing"
    if action == "status" or action not in row:
        return "paused" if "play" in row else "playing"
    if window(driver, identifier) != targets:
        return "unconfirmed"
    # Use the snapshot's element reference. Never fall back to keyboard input,
    # pixel clicks, foreground activation or retries after an uncertain click.
    result = driver.click(element=row[action].index, delivery_mode="background")
    if not result.ok:
        return "blocked"
    if action in ("next","previous"):
        return "sent" if result.effect != "suspected_noop" else "unconfirmed"
    # Allow cold web playback to start. Read back without retrying the click.
    until = time.monotonic() + 4
    for _ in range(14):
        if time.monotonic() >= until:
            break
        time.sleep(0.30)
        fresh = controls(driver, target)
        if fresh and action not in fresh:
            return "playing" if action == "play" else "paused"
    return "unconfirmed"


def web_result(identifier, action):
    if computer_use.screen_locked():
        return "locked"
    try:
        with computer_use.session() as driver:
            return transport(driver, identifier, action)
    except ImportError:
        return "needs_driver"
    except PermissionError:
        return "permission"
    except Exception:
        return "blocked"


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
        "locked": "Mac 已锁屏，小墨无法操作 Spotify 网页版。请先解锁 Mac，再试一次。",
        "absent": "未找到 Spotify 网页应用或桌面版。",
        "permission": "识别到 Spotify 网页应用。请在 Mac 的「隐私与安全性 → 辅助功能」中允许 CuaDriver。",
        "needs_driver": "请先配置 Hermes Computer Use 和 CuaDriver。",
        "ambiguous": "检测到多个 Spotify 窗口，请只保留一个播放器窗口。",
        "missing": "当前读不到 Spotify 播放栏。请确认 Mac 已解锁，Spotify 网页应用已显示底部播放器。",
        "disabled": "Spotify 当前不允许这项操作。",
        "blocked": "Hermes 未能操作播放器，请检查 CuaDriver 状态和权限。",
    }.get(state, "Spotify 网页版未确认操作，请检查播放器。")
