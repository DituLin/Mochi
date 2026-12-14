"""Fixed Spotify transport commands for the Chrome web app or the native Mac app."""
import json
import os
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


def _pause_request(phrase):
    """Allow polite requests and repetitions, while keeping state questions inert."""
    polite = re.match(r"^(?:你)?(?:现在)?(?:能不能|可不可以|可以|能|方便)", phrase)
    if polite:
        phrase = phrase[polite.end():]
        phrase = re.sub(r"(?:了)?(?:吗|么|嘛)?[？?]?$", "", phrase)
    phrase = re.sub(r"^(?:帮我|给我|麻烦你)?(?:把|让)?", "", phrase)
    if phrase in ("别放了","不要再放了","停止过播放"):
        return True
    phrase = re.sub(r"(?:一下)?(?:吧|好吗[？?]?)?$", "", phrase)
    phrase = re.sub(r"^(?:spotify|音乐|歌曲|这首歌)", "", phrase)
    phrase = re.sub(r"(?:播放)?(?:音乐|歌曲|spotify|这首歌)$", "", phrase)
    return bool(re.fullmatch(r"(?:(?:停止|暂停|停)(?:播放|一下|下来|下|掉|一停)?){1,4}|stop|pause", phrase))


def requested_action(text):
    """Authorize only a clear transport instruction matching the tool request."""
    short = re.sub(r"[，。！!,\s]", "", text.lower())
    short = re.sub(r"^(?:你好)?(?:小[墨莫默沫末磨])?(?:那你|那就|请你|请)?(?:帮我|给我|麻烦你)?"
                   r"(?:用|把|让|在)?(?:spotify)?", "", short)
    if _pause_request(short):
        return "pause"
    for action, pattern in (
        ("play", r"(?:(?:继续|恢复|开始)?播放|放(?:点|首|一首)?|继续|恢复|play)(?:音乐|歌曲|歌|spotify)?"),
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


MEDIA_CLI = next((f"{base}/bin/media-control" for base in ("/opt/homebrew","/usr/local")
                  if Path(base, "bin/media-control").is_file()), None)


def _media(*args):
    # A fixed executable and no inherited API credentials or browser profile.
    env = {"LC_ALL":"C", "HOME":os.fspath(Path.home()), "PATH":"/usr/bin:/bin:/opt/homebrew/bin"}
    return subprocess.run([MEDIA_CLI, *args], capture_output=True, env=env,
                          timeout=1.5, check=True).stdout


def media_info():
    if not MEDIA_CLI:
        return None
    try:
        data = json.loads(_media("get", "--no-artwork", "--allow-missing-title"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(data, dict) or type(data.get("playing")) is not bool:
        return None
    return {key:data.get(key) for key in ("bundleIdentifier", "processIdentifier", "playing", "supportedCommands")}


def media_command(action):
    if action not in ("play", "pause"):
        raise ValueError("Not a media transport command")
    _media(action)


def media_result(identifier, action):
    """Use the active Now Playing session only when it belongs to this Spotify PWA.

    None allows a desktop fallback before sending anything. After dispatch the
    result is always terminal, including timeouts and uncertain state changes.
    """
    if not identifier or action not in ("play", "pause", "status"):
        return None
    info = media_info()
    if not info or info["bundleIdentifier"] != identifier:
        return None
    pid = info["processIdentifier"]
    if not isinstance(pid, int) or pid <= 0:
        return None
    def same_session(current):
        return current and current["bundleIdentifier"] == identifier and current["processIdentifier"] == pid

    if action == "status":
        return "playing" if info["playing"] else "paused"
    wanted = action == "play"
    success = "playing" if wanted else "paused"
    if info["playing"] == wanted:
        return success
    # The CLI sends to the active session. Recheck identity immediately before
    # delivery. Never use a toggle or a generic media key.
    current = media_info()
    if not same_session(current):
        return "changed"
    if current["playing"] == wanted:
        return success
    command_id = 0 if wanted else 1
    if not any(c.get("id")==command_id and c.get("enabled") is True
               for c in current.get("supportedCommands") or []):
        return None
    try:
        media_command(action)
    except (OSError, subprocess.SubprocessError):
        return "unconfirmed"
    deadline = time.monotonic() + 3.5
    for _ in range(12):
        time.sleep(.22)
        current = media_info()
        if not same_session(current):
            return "unconfirmed"
        if current["playing"] == wanted:
            return success
        if time.monotonic() >= deadline:
            break
    return "unconfirmed"


def web_result(identifier, action):
    state = media_result(identifier, action)
    if state is not None:
        return state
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
        "locked": "Mac 已锁屏，当前没有可用于此操作的 Spotify 媒体会话。请解锁后再试。",
        "changed": "当前媒体应用已切换，未执行操作。",
        "absent": "未找到 Spotify 网页应用或桌面版。",
        "permission": "识别到 Spotify 网页应用。请在 Mac 的「隐私与安全性 → 辅助功能」中允许 CuaDriver。",
        "needs_driver": "请先配置 Hermes Computer Use 和 CuaDriver。",
        "ambiguous": "检测到多个 Spotify 窗口，请只保留一个播放器窗口。",
        "missing": "当前读不到 Spotify 播放栏。请确认 Mac 已解锁，Spotify 网页应用已显示底部播放器。",
        "disabled": "Spotify 当前不允许这项操作。",
        "blocked": "Hermes 未能操作播放器，请检查 CuaDriver 状态和权限。",
    }.get(state, "Spotify 网页版未确认操作，请检查播放器。")
