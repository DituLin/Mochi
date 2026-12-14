"""Short-lived native Hermes Computer Use sessions for the Mac MCP process.

The host exposes only purpose-specific actions. It never accepts an arbitrary
target, screenshot, element index, input string or coordinates from the model.
"""
from contextlib import contextmanager
import os
import plistlib
import subprocess
from threading import Lock

_lock = Lock()


def screen_locked():
    """Check this user's console only. An unavailable probe is inconclusive."""
    try:
        raw = subprocess.check_output(
            ["/usr/sbin/ioreg", "-a", "-l", "-d", "1"],
            stderr=subprocess.DEVNULL, timeout=1,
        )
        root = plistlib.loads(raw)
        for user in root.get("IOConsoleUsers", []):
            if user.get("kCGSSessionUserIDKey") == os.getuid() and user.get("kCGSSessionOnConsoleKey"):
                return bool(user.get("CGSSessionScreenIsLocked", False))
    except (OSError, subprocess.SubprocessError, ValueError, plistlib.InvalidFileException,
            AttributeError, TypeError):
        pass
    return None


@contextmanager
def session():
    from bots.desktop import lease
    from plugins.computer_use import get_active_provider
    from tools.computer_use.cua_backend import _cua_configured_permission_mode

    with _lock:
        provider = get_active_provider()
        mode = _cua_configured_permission_mode()
        if provider.name != "cua" or mode not in ("standard", "bounded"):
            raise RuntimeError("Unsupported Computer Use configuration")
        initial = lease.assert_agent_may_act()
        backend = provider.create_backend(permission_mode=mode)
        try:
            backend.start()
            yield Session(backend, lease, initial.epoch)
        finally:
            backend.stop()


class Session:
    """Check for a manual takeover both before and after accessing the UI."""

    def __init__(self, backend, lease, epoch):
        self.backend = backend
        self.lease = lease
        self.epoch = epoch

    def _check(self):
        if self.lease.assert_agent_may_act().epoch != self.epoch:
            raise PermissionError("Desktop control changed during request")

    def list_apps(self):
        self._check()
        return self.backend.list_apps()

    def list_windows(self):
        self._check()
        return self.backend.list_windows()

    def capture(self, *, mode, pid, window_id):
        self._check()
        frame = self.backend.capture(mode=mode, pid=pid, window_id=window_id)
        self._check()
        return frame

    def click(self, *, element, delivery_mode):
        self._check()
        result = self.backend.click(element=element, delivery_mode=delivery_mode)
        self._check()
        return result
