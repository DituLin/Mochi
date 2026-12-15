import tempfile
import unittest
from pathlib import Path
from bridge import Household, proof


class TestHousehold(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.calls = []
        self.home = Household(self.root, self.respond)
        self.addCleanup(self.home.db.close)

    def respond(self, text, history, uid):
        self.calls.append((text, history))
        return "收到"

    def test_pairing_bound_to_server_and_consumed(self):
        code = self.home.new_code()
        with self.assertRaises(PermissionError):
            self.home.pair(proof(code, "wrong"))
        auth = proof(code, self.home.pin)
        token = self.home.pair(auth)
        self.assertTrue(self.home.valid(token))
        self.assertFalse(self.home.valid(""))
        with self.assertRaises(PermissionError):
            self.home.pair(auth)

    def test_retry_after_restart(self):
        self.home.chat("a"*32, "你好")
        again = Household(self.root, self.respond)
        self.addCleanup(again.db.close)
        self.assertEqual(again.chat("a"*32, "你好"), "收到")
        self.assertEqual(len(self.calls), 1)
        with self.assertRaises(ValueError):
            again.chat("a"*32, "再来")
        again.chat("b"*32, "继续")
        self.assertEqual(self.calls[-1][1][0], {"role":"user", "content":"你好"})
        self.assertEqual(len(again.history()), 4)

    def test_empty_or_unbounded(self):
        for msg in (" ", "x"*4097):
            with self.assertRaises(ValueError):
                self.home.chat("a"*32, msg)

class TestSpeech(unittest.TestCase):
    def test_mac_tts(self):
        from bridge import speech
        import base64
        audio = base64.b64decode(speech("你好，小墨。"))
        self.assertEqual(audio[:4], b"RIFF")
        self.assertGreater(len(audio), 8000)

class TestCloud(unittest.TestCase):
    def test_off_by_default_and_daily_cap(self):
        from bridge import transcribe
        from unittest.mock import patch
        import base64
        import os
        import wave
        import io
        with tempfile.TemporaryDirectory() as temp:
            home = Household(Path(temp), None)
            self.addCleanup(home.db.close)
            audio = base64.b64encode(bytes(32000)).decode()
            with patch.dict(os.environ, {}, clear=True), patch("household_config.settings",{}), \
                    patch("bridge.openai_text",return_value="测试") as api:
                with self.assertRaises(PermissionError):
                    transcribe(home, audio)
                api.assert_not_called()
                os.environ["MOCHI_ASR_DAILY_SECONDS"]="1"
                self.assertEqual(transcribe(home, audio), "测试")
                with wave.open(io.BytesIO(api.call_args.args[0])) as w:
                    self.assertEqual(w.getframerate(),16000)
                    self.assertEqual(w.getnframes(),16000)
                with self.assertRaises(PermissionError):
                    transcribe(home, audio)
                self.assertEqual(api.call_count, 1)

    def test_local_daily_cap_setting_can_be_disabled(self):
        import bridge, os
        from unittest.mock import patch
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(bridge.asr_limit({}),0)
            self.assertEqual(bridge.asr_limit({"asr_daily_seconds":1800}),1800)
            os.environ["MOCHI_ASR_DAILY_SECONDS"]="0"
            self.assertEqual(bridge.asr_limit({"asr_daily_seconds":1800}),0)

class TestLocalASR(unittest.TestCase):
    def test_invalid_and_unavailable_never_use_cloud(self):
        import base64
        import asr_worker
        from unittest.mock import patch
        with patch("bridge.openai_text") as cloud, patch.object(asr_worker,"available",return_value=False):
            for n in (0,3198,3201,800002):
                with self.assertRaises(ValueError):
                    asr_worker.transcribe_local(base64.b64encode(bytes(n)))
            with self.assertRaises(RuntimeError):
                asr_worker.transcribe_local(base64.b64encode(bytes(3200)))
            cloud.assert_not_called()
