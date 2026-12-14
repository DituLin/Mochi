from unittest import TestCase
from unittest.mock import patch
import assistant as a


class TestActions(TestCase):
    def test_write_id_is_stable_and_private(self):
        with patch.object(a, "FamilyWriter") as cls:
            writer = cls.return_value
            writer._member = "member"
            writer._post.return_value = "synced"
            for i in range(2):
                self.assertIn("已记", a.respond("奶量 100 ml 私密", [], ("a"*32, 1700000000)))
            one, two = writer._post.call_args_list
            self.assertEqual(one, two)
            record = one.args[0]
            self.assertFalse(record["display_on_tv"])
            self.assertTrue(record["request_id"].startswith("mochi-"))
            self.assertEqual(record["measurements"][0]["value"], 100)

    def test_negation_never_executes(self):
        with patch.object(a, "FamilyWriter") as writer, patch.object(a, "hermes_reply", return_value="ok"), patch.object(a, "spotify") as music:
            for t in ["不要记录奶量 100 ml", "别播放音乐", "今天 100ml 记了吗"]:
                self.assertEqual("ok", a.respond(t, [], ("b"*32, 1700000000)))
            writer.assert_not_called()
            music.assert_not_called()

    def test_spoken_amount(self):
        self.assertEqual(a.spoken_amount("记录奶量一百毫升。"), "记录奶量100毫升。")
        self.assertEqual(a.spoken_amount("母乳两百零五毫升"), "母乳205毫升")
        self.assertEqual(a.spoken_amount("奶量九十毫升"), "奶量90毫升")
        for text in ["今天喝了一百毫升吗", "别记录一百毫升", "奶量一百一毫升", "一百"]:
            self.assertEqual(a.spoken_amount(text), text)

    def test_music_commands_are_fixed(self):
        with patch.object(a, "spotify", return_value="ok") as music:
            self.assertEqual(a.respond("请用 Spotify 播放音乐", [], ("a"*32, 1700000000)), "ok")
            music.assert_called_once_with("播放音乐")

    def test_optional_household_alias_is_literal(self):
        self.assertTrue(a.milk_query("今日奶量", ""))
        self.assertTrue(a.milk_query("今天示例的奶量", "示例"))
        self.assertTrue(a.milk_query("示例昨天奶量", "示例"))
        self.assertFalse(a.milk_query("其他今天奶量", ".*"))
        self.assertFalse(a.milk_query("示例今天奶量", ""))
