import json
from unittest import TestCase
from unittest.mock import patch

from hermes_family import agent, records, tools


class TestActions(TestCase):
    def turn(self, text, **kw):
        return tools.Turn(text, ("a"*32, 1700000000), **kw)

    def test_all_messages_reach_hermes_first(self):
        with patch.object(agent, "create_agent") as factory:
            ai = factory.return_value
            ai.valid_tool_names = set(tools.SCHEMAS)
            ai.run_conversation.return_value = {"final_response": "ok"}
            for text in ["你好", "请播放音乐", "鱼缸水温", "昨天喝了多少奶"]:
                before = ai.run_conversation.call_count
                agent.respond(text, [], ("b"*32,1700000000))
                self.assertEqual(ai.run_conversation.call_count, before+1)
                self.assertEqual(ai.run_conversation.call_args.kwargs["user_message"], text)

    def test_private_record_stays_local(self):
        turn = self.turn("奶量 107 ml 私密")
        with patch.object(records,"FamilyWriter"), tools.authorize("session",turn):
            self.assertNotIn("107", turn.model_text)
            tool_response = tools.handle("family_record_feeding", {}, session_id="session")
            self.assertNotIn("107", tool_response)
            self.assertIn("107", turn.finish("模型编的结果"))

    def test_daily_total_cannot_be_invented(self):
        turn = self.turn("昨天奶量")
        with patch.object(records, "daily", return_value="共 1 次，累计 102 mL。"), tools.authorize("session",turn):
            tool_response = tools.handle("family_milk_summary", {"day":"yesterday"}, session_id="session")
            self.assertNotIn("102", tool_response)
            self.assertIn("102", turn.finish("错误结果"))
        self.assertNotIn("102",records.model_history([
            {"role":"user","content":"昨天奶量"}, {"role":"assistant","content":turn.finish("")}
        ])[1]["content"])

    def test_failed_write_can_be_retried(self):
        turn = self.turn("奶量 100 ml")
        with patch.object(records, "record", side_effect=TimeoutError):
            turn.call("family_record_feeding", {})
            with self.assertRaises(RuntimeError):
                turn.finish("已成功")

    def test_no_ambient_tools(self):
        with patch.object(agent, "create_agent") as factory:
            ai = factory.return_value
            ai.valid_tool_names = set(tools.SCHEMAS) | {"terminal"}
            with self.assertRaises(RuntimeError):
                agent.respond("你好", [], ("b"*32,1700000000))
            ai.run_conversation.assert_not_called()

    def test_write_id_is_stable_and_private(self):
        with patch.object(records, "FamilyWriter") as cls:
            writer = cls.return_value
            writer._member = "member"
            writer._post.return_value = "synced"
            for i in range(2):
                turn = self.turn("奶量 100 ml 私密")
                for _ in range(2):
                    self.assertIn("已记", turn.call("family_record_feeding", {}))
            one, two = writer._post.call_args_list
            self.assertEqual(one, two)
            record = one.args[0]
            self.assertFalse(record["display_on_tv"])
            self.assertTrue(record["request_id"].startswith("mochi-"))
            self.assertEqual(record["measurements"][0]["value"], 100)

    def test_do_not_trust_invented_receipts(self):
        turn = self.turn("奶量 100 ml")
        self.assertNotIn("已记入",turn.finish("已记入。"))

    def test_negation_and_invented_values_never_execute(self):
        with patch.object(records, "FamilyWriter") as writer, patch.object(tools, "dispatch") as run:
            for text in ["不要记录奶量 100 ml", "别播放音乐", "今天 100ml 记了吗"]:
                turn = self.turn(text)
                turn.call("family_record_feeding", {})
                turn.call("family_spotify", {"action":"play"})
            self.turn("奶量 100 ml").call("family_record_feeding", {"amount":300})
            writer.assert_not_called()
            run.assert_not_called()

    def test_read_only_and_repeated_music(self):
        with patch.object(tools, "dispatch", return_value="sent") as run:
            self.turn("播放音乐",read_only=True).call("family_spotify", {"action":"play"})
            self.turn("打开恶意程序").call("family_open_app", {"app":"Terminal"})
            run.assert_not_called()
            turn = self.turn("请用 Spotify 切到下一首")
            for _ in range(2):
                turn.call("family_spotify", {"action":"next"})
            self.assertEqual(run.call_count,1)

    def test_model_failure_after_skip_keeps_player_receipt(self):
        with patch.object(agent, "create_agent") as factory, patch.object(tools, "dispatch", return_value="已发送下一首。") as run:
            ai = factory.return_value
            ai.session_id = "test-skip"
            ai.valid_tool_names = set(tools.SCHEMAS)
            def invoke(**kwargs):
                tools.handle("family_spotify", {"action":"next"}, session_id=ai.session_id)
                raise TimeoutError
            ai.run_conversation.side_effect = invoke
            result = agent.respond("下一首", [], ("b"*32,1700000000))
            self.assertEqual(result, "已发送下一首。")
            run.assert_called_once()

    def test_unbound_tool_has_no_authority(self):
        with patch.object(tools,"dispatch") as run:
            result=tools.handle("family_spotify",{"action":"play"},session_id="unknown")
            self.assertIn("error",json.loads(result))
            run.assert_not_called()

    def test_hermes_reserves_device_for_routing(self):
        with patch.object(tools, "dispatch", return_value={}) as run, \
             patch.object(records, "render_reply", return_value="22°C"):
            result = self.turn("鱼缸温度").call("family_sensor", {"sensor":"鱼缸", "field":"temperature"})
            self.assertEqual(result, "22°C")
            run.assert_called_once_with(tools.ATRIUM+"home_get_iot_status", {"device":"鱼缸"})

    def test_spoken_amount(self):
        self.assertEqual(records.spoken_amount("记录奶量一百毫升。"), "记录奶量100毫升。")
        self.assertEqual(records.spoken_amount("母乳两百零五毫升"), "母乳205毫升")
        self.assertEqual(records.spoken_amount("奶量九十毫升"), "奶量90毫升")
        for text in ["今天喝了一百毫升吗", "别记录一百毫升", "奶量一百一毫升", "一百"]:
            self.assertEqual(records.spoken_amount(text), text)

    def test_optional_household_alias_is_literal(self):
        self.assertTrue(records.milk_query("今日奶量", ""))
        self.assertTrue(records.milk_query("今天示例的奶量", "示例"))
        self.assertTrue(records.milk_query("示例昨天奶量", "示例"))
        self.assertFalse(records.milk_query("其他今天奶量", ".*"))
        self.assertFalse(records.milk_query("示例今天奶量", ""))

    def test_player_requires_matching_user_intent(self):
        with patch.object(tools, "dispatch") as run:
            for text, action in [("Spotify 播放状态", "play"), ("暂停播放", "play"),
                                 ("今天的天气", "next"), ("播放某某歌曲", "play"),
                                 ("不要暂停", "pause"), ("播放音乐", "previous")]:
                self.turn(text).call("family_spotify", {"action":action})
            run.assert_not_called()
            for text, action in [("播放音乐", "play"), ("请暂停 Spotify", "pause"),
                                 ("上一首", "previous"), ("帮我把 Spotify 切到下一首", "next")]:
                self.turn(text).call("family_spotify", {"action":action})
            self.assertEqual(run.call_count,4)

    def test_spotify_uses_verified_result(self):
        with patch.object(tools, "dispatch", return_value="Spotify 网页版未确认操作，请检查播放器。"):
            turn = self.turn("播放音乐")
            receipt = turn.call("family_spotify", {"action":"play"})
            self.assertEqual(turn.finish("已播放！"),receipt)

    def test_status_after_effect_refreshes_player_state(self):
        turn = self.turn("暂停音乐")
        with patch.object(tools, "dispatch", side_effect=["播放中", "已暂停", "暂停中"]) as run:
            self.assertEqual(turn.call("family_spotify", {"action":"status"}), "播放中")
            self.assertEqual(turn.call("family_spotify", {"action":"pause"}), "已暂停")
            self.assertEqual(turn.call("family_spotify", {"action":"status"}), "暂停中")
            self.assertEqual(run.call_count,3)

    def test_spoken_request_to_play_a_song(self):
        with patch.object(tools, "dispatch",return_value="播放中") as run:
            for text in ("那你放首歌", "那你放一首歌吧", "小墨，播放音乐", "请帮我放点音乐"):
                self.assertEqual(self.turn(text).call("family_spotify", {"action":"play"}), "播放中")
            for text in ("那你别放歌", "小墨，播放音乐吗？", "那你放首歌叫 Bingo", "播放 Bingo 这首歌"):
                self.turn(text).call("family_spotify", {"action":"play"})
            self.assertEqual(run.call_count,4)

    def test_pause_variants_and_honest_rejection(self):
        with patch.object(tools, "dispatch",return_value="已暂停") as run:
            for text in ("停止过播放","你现在能停止了","暂停", "停一下", "停止", "别放了",
                         "小莫，请暂停播放音乐。", "把音乐停下来", "停止播放歌曲"):
                self.assertEqual(self.turn(text).call("family_spotify", {"action":"pause"}),"已暂停",text)
            run.reset_mock()
            for text in ("不要暂停", "你暂停了吗？", "暂停了", "别停止播放", "而意思你非暂停了", "暂停下载", "停止录音"):
                t=self.turn(text)
                t.call("family_spotify", {"action":"pause"})
                self.assertIn("未执行",t.finish("播放器没响应。"))
            run.assert_not_called()

    def test_pause_polite_and_repeated_requests(self):
        with patch.object(tools, "dispatch",return_value="已暂停") as run:
            for text in ("你可以停止吗？", "停下停下", "停，停，停！", "停一下停一下", "可以把音乐暂停一下吗？",
                         "你能暂停播放吗", "暂停一下音乐", "暂停一下 Spotify", "请暂停播放音乐。",
                         "麻烦你停一下吧", "能不能帮我把音乐停掉？", "你现在可以暂停了吗"):
                self.assertEqual(self.turn(text).call("family_spotify", {"action":"pause"}),"已暂停",text)
            run.reset_mock()
            for text in ("不要暂停", "你暂停了吗？", "你停止了吗", "音乐暂停了吗", "停止了吗", "能听到吗",
                         "可以不要暂停吗？", "你可以停止下载吗", "停止录音", "暂停播放吗？", "正在播放吗", "你停过吗"):
                self.turn(text).call("family_spotify", {"action":"pause"})
            run.assert_not_called()
