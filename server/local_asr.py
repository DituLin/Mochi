"""Isolated, offline ASR worker. Only 16 kHz mono PCM crosses stdin."""
import base64
import json
import sys
from pathlib import Path

HOTWORDS = ["小墨", "Spotify", "BINGO", "Atrium", "Hermes", "鱼缸", "奶量"]


def hotwords():
    config = Path(__file__).with_name("mochi.local.json")
    if config.is_file():
        alias = json.loads(config.read_text(encoding="utf-8")).get("member_alias", "").strip()
        if alias:
            return [HOTWORDS[0], alias, *HOTWORDS[1:]]
    return HOTWORDS


def load(engine, root):
    if engine == "qwen":
        from mlx_audio.stt.utils import load_model
        model = load_model(str(root / "qwen"))
        return lambda x: model.generate(x, language="zh", max_tokens=160, hotwords=hotwords()).text.strip()

    from sherpa_onnx import OfflineRecognizer
    if engine == "sense":
        d = root / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
        model = OfflineRecognizer.from_sense_voice(str(d/"model.int8.onnx"), str(d/"tokens.txt"),
                                                    num_threads=4, language="auto", use_itn=True)
    elif engine == "fun":
        d = root / "sherpa-onnx-funasr-nano-int8-2025-12-30"
        model = OfflineRecognizer.from_funasr_nano(
            str(next(d.glob("encoder*.onnx"))), str(d/"llm.int8.onnx"), str(d/"embedding.int8.onnx"),
            str(d/"Qwen3-0.6B"), num_threads=4, max_new_tokens=160, hotwords=",".join(hotwords()))
    else:
        raise ValueError("Unsupported local ASR engine")

    def recognize(samples):
        stream = model.create_stream()
        stream.accept_waveform(16000, samples)
        model.decode_stream(stream)
        return stream.result.text.strip()
    return recognize


if __name__ == "__main__":
    import numpy as np
    recognize = load(sys.argv[1], Path(sys.argv[2]))
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin.buffer:
        try:
            pcm = base64.b64decode(line.strip(), validate=True)
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            print(json.dumps({"text": recognize(samples)}), flush=True)
        except Exception:
            print("{}", flush=True)
