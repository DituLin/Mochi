"""Local Mac Control MCP. No remote listener, unconstrained URL, shell or file parameter."""
import shutil
import subprocess
from typing import Literal

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from hermes_family import song
from hermes_family.spotify_player import control, web_id

server = MCPServer("mac_control_mcp", log_level="ERROR")
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
COMMAND = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)
LAUNCH = {
    "calculator": ["-b", "com.apple.calculator"],
    "calendar": ["-b", "com.apple.iCal"],
    "music": ["-b", "com.apple.Music"],
    "youtube": ["https://www.youtube.com/"],
    "spotify": ["-b", web_id() or "com.spotify.client"],
}


@server.tool(annotations=READ)
def mac_disk_usage() -> str:
    """Read only total and available space on the Mac data volume in GB."""
    usage = shutil.disk_usage("/System/Volumes/Data")
    return f"Mac 存储空间共 {usage.total/1e9:.1f} GB，可用 {usage.free/1e9:.1f} GB。"


@server.tool(annotations=READ)
def mac_spotify_status() -> str:
    """Check the player state without pressing a button."""
    return control("status")


@server.tool(annotations=COMMAND)
def mac_spotify_control(action: Literal["play", "pause", "previous", "next"]) -> str:
    """Control the current Spotify queue on this Mac. Never switch to another device."""
    return control(action)


@server.tool(annotations=COMMAND)
def mac_spotify_song(request: str) -> str:
    """Play a named track, using the current user's original request only."""
    return song.play(request)


@server.tool(annotations=COMMAND)
def mac_open_app(app: Literal["calculator","calendar","music","youtube","spotify"]) -> str:
    """Open a predefined application or YouTube homepage on this Mac."""
    try:
        p = subprocess.run(["/usr/bin/open", *LAUNCH[app]], capture_output=True, timeout=8)
        if p.returncode == 0:
            return f"Mac 已接受打开 {app} 的请求。"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "未确认应用已打开，请检查 Mac 的应用安装和登录状态。"


if __name__ == "__main__":
    server.run(transport="stdio")
