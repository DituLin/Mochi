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


class HermesPlayerTests(unittest.TestCase):
    bundle = "com.google.Chrome.app." + "a"*32

    @staticmethod
    def buttons(middle="播放"):
        from types import SimpleNamespace
        return [SimpleNamespace(index=i, label=name, role="AXButton",
                                bounds=(48*i, 911, 32, 33), element_token=f"ref-{i}")
                for i, name in enumerate(("上一首", middle, "下一首"), 1)]

    def setUp(self):
        from unittest.mock import Mock
        from types import SimpleNamespace
        self.driver = Mock()
        self.driver.list_apps.return_value = [{"pid": 17, "bundle_id": self.bundle}]
        self.window = dict(pid=17, window_id=32, app_name="Spotify")
        self.driver.list_windows.return_value = [self.window]
        self.frame = SimpleNamespace(elements=self.buttons(), mode="ax")
        self.driver.capture.return_value = self.frame
        self.driver.click.return_value = SimpleNamespace(ok=True, effect=None)

    def request(self, action):
        return player.transport(self.driver, self.bundle, action)

    def test_background_click_is_verified_from_fresh_state(self):
        from types import SimpleNamespace
        self.driver.capture.side_effect = [self.frame, SimpleNamespace(elements=self.buttons("暂停"), mode="ax")]
        self.assertEqual(self.request("play"), "playing")
        self.driver.click.assert_called_once_with(element=2, delivery_mode="background")
        self.driver.capture.assert_called_with(mode="ax", pid=17, window_id=32)

    def test_no_action_for_status_and_already_paused(self):
        for action in ["status", "pause"]:
            self.assertEqual(self.request(action), "paused")
        self.driver.click.assert_not_called()

    def test_never_match_titles_or_multiple_windows(self):
        for windows in [[dict(self.window,pid=42)], [self.window, dict(self.window,window_id=31)], []]:
            self.driver.list_windows.return_value = windows
            self.assertIn(self.request("play"), {"closed","ambiguous"})
        self.driver.capture.assert_not_called()
        self.driver.click.assert_not_called()

    def test_unrelated_buttons_cannot_be_clicked(self):
        for group in [self.buttons()[:-1], self.buttons()*2, self.buttons("收藏"), []]:
            self.frame.elements = group
            self.assertEqual(self.request("next"), "missing")
        self.driver.click.assert_not_called()

    def test_uncertain_skip_is_not_repeated(self):
        self.driver.click.return_value.effect = "suspected_noop"
        self.assertEqual(self.request("next"), "unconfirmed")
        self.driver.click.assert_called_once_with(element=3, delivery_mode="background")

    @patch("hermes_family.spotify_player.time.sleep")
    def test_unchanged_play_state_does_not_claim_success(self, _):
        self.assertEqual(self.request("play"), "unconfirmed")
        self.driver.click.assert_called_once()

    @patch("hermes_family.spotify_player.time.sleep")
    def test_slow_web_playback_waits_without_clicking_twice(self, _):
        from types import SimpleNamespace
        self.driver.capture.side_effect = [self.frame]*7 + [SimpleNamespace(elements=self.buttons("暂停"), mode="ax")]
        self.assertEqual(self.request("play"), "playing")
        self.driver.click.assert_called_once()

    def test_manual_takeover_blocks_click(self):
        from unittest.mock import Mock
        lease = Mock(spec=["assert_agent_may_act"])
        lease.assert_agent_may_act.return_value.epoch = 2
        session = player.computer_use.Session(self.driver, lease, 1)
        with self.assertRaises(PermissionError):
            session.click(element=2, delivery_mode="background")
        self.driver.click.assert_not_called()

    def test_window_change_before_click_fails_closed(self):
        self.driver.list_windows.side_effect = [[self.window], [dict(self.window, window_id=33)]]
        self.assertEqual(self.request("play"), "unconfirmed")
        self.driver.click.assert_not_called()


class DesktopStateTests(unittest.TestCase):
    def test_lock_state_matches_active_user_only(self):
        import os
        profile = {"kCGSSessionUserIDKey":os.getuid(), "kCGSSessionOnConsoleKey":True}
        other = dict(profile, kCGSSessionUserIDKey=os.getuid()+1, CGSSessionScreenIsLocked=True)
        for user, expected in ((profile,False), (dict(profile, CGSSessionScreenIsLocked=True),True)):
            data = plistlib.dumps({"IOConsoleUsers":[other,user]})
            with patch.object(subprocess, "check_output", return_value=data):
                self.assertIs(player.computer_use.screen_locked(), expected)
        with patch.object(subprocess,"check_output",side_effect=OSError):
            self.assertIsNone(player.computer_use.screen_locked())

    @patch("hermes_family.spotify_player.web_id",return_value="com.google.Chrome.app."+"a"*32)
    @patch("hermes_family.spotify_player.media_info",return_value=None)
    def test_locked_desktop_does_not_read_or_click_player(self,info,app):
        with patch.object(player.computer_use,"screen_locked",return_value=True), \
             patch.object(player.computer_use,"session") as session:
            for action in ("play", "status"):
                self.assertIn("解锁",player.control(action))
            session.assert_not_called()


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.id = "com.google.Chrome.app." + "b"*32
        self.paused = {"bundleIdentifier":self.id, "processIdentifier":22, "playing":False,
                       "supportedCommands":[{"id":0,"enabled":True},{"id":1,"enabled":True}]}
        self.playing = dict(self.paused, playing=True)

    def test_locked_session_plays_only_spotify_and_reads_back(self):
        with patch.object(player.computer_use,"screen_locked",return_value=True), \
                patch.object(player,"media_info",side_effect=[self.paused,self.paused,self.playing]), \
                patch.object(player,"media_command") as send:
            self.assertEqual(player.web_result(self.id,"play"),"playing")
            send.assert_called_once_with("play")

    def test_wrong_player_or_changed_target_never_receives_action(self):
        other = dict(self.paused,bundleIdentifier="com.google.Chrome")
        for reads in ([other], [None], [self.paused,other], [self.paused,dict(self.paused,processIdentifier=23)]):
            with patch.object(player,"media_info",side_effect=reads), patch.object(player,"media_command") as send:
                self.assertNotEqual(player.media_result(self.id,"play"),"playing")
                send.assert_not_called()

    def test_already_paused_does_not_toggle(self):
        with patch.object(player,"media_info",return_value=self.paused),patch.object(player,"media_command") as send:
            self.assertEqual(player.media_result(self.id,"pause"),"paused")
            send.assert_not_called()

    @patch("hermes_family.spotify_player.time.sleep")
    def test_no_repeat_on_uncertain_result(self, _):
        with patch.object(player,"media_info",return_value=self.playing),patch.object(player,"media_command") as send:
            self.assertEqual(player.media_result(self.id,"pause"),"unconfirmed")
            send.assert_called_once_with("pause")
