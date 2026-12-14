import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hermes_family import spotify_player as player


class SpotifyTests(unittest.TestCase):
    def test_only_spotify_chrome_app(self):
        with tempfile.TemporaryDirectory() as home:
            file = Path(home) / "Chrome Apps.localized/Spotify.app/Contents/Info.plist"
            file.parent.mkdir(parents=True)
            for origin, expected in [
                ("https://open.spotify.com/", True), ("https://open.spotify.com.example.org/", False),
                ("http://open.spotify.com/", False), ("https://example.org/", False),
            ]:
                info = {"CrAppModeShortcutURL": origin, "CFBundleIdentifier": "com.google.Chrome.app."+"a"*32}
                file.write_bytes(plistlib.dumps(info))
                self.assertEqual(bool(player.web_id([Path(home)])), expected)

    @patch("hermes_family.spotify_player.web_id",return_value="com.google.Chrome.app."+"a"*32)
    @patch("hermes_family.spotify_player.web_result")
    def test_permission_error_is_not_missing_desktop(self, web, app):
        web.return_value="permission"
        self.assertIn("辅助功能",player.control("play"))
        self.assertNotIn("未安装",player.control("play"))
        web.assert_called_with(app.return_value,"play")

    @patch("hermes_family.spotify_player.web_id",return_value="com.google.Chrome.app."+"a"*32)
    @patch("hermes_family.spotify_player.web_result")
    def test_never_repeat_an_uncertain_skip(self, web, app):
        web.return_value="unconfirmed"
        self.assertIn("未确认",player.control("next"))
        web.assert_called_once_with(app.return_value,"next")

    @patch("hermes_family.spotify_player.web_id",return_value="com.google.Chrome.app."+"a"*32)
    @patch("hermes_family.spotify_player.web_result")
    def test_web_state_and_pause(self, web, _):
        web.return_value="paused"
        self.assertIn("暂停",player.control("status"))
        self.assertIn("暂停",player.control("pause"))
        self.assertEqual(web.call_args_list[0].args[1],"status")
        self.assertEqual(web.call_args_list[1].args[1],"pause")

    @patch("hermes_family.spotify_player.web_id", return_value="com.google.Chrome.app."+"a"*32)
    @patch("hermes_family.spotify_player.web_result", return_value="closed")
    def test_closed_web_player_does_not_switch_to_desktop(self, web, app):
        with patch.object(player, "desktop") as fallback, patch.object(Path,"is_dir", return_value=True):
            self.assertIn("请先打开", player.control("play"))
            fallback.assert_not_called()

    def test_fixed_actions_only(self):
        with patch.object(subprocess,"run") as run:
            with self.assertRaises(KeyError):
                player.control("下一首; arbitrary")
            run.assert_not_called()
