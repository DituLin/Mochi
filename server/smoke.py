"""Opt-in live Hermes checks. Never authorize writes, playback or app launches."""
import time
import uuid
from hermes_family.agent import respond

CASES = [
    ("查一下这台 Mac mini 的磁盘可用空间和鱼缸水温，告诉我两个读数。",
     {"family_mac_disk", "family_sensor"}),
    ("请只查询 Spotify 当前的播放状态。", {"family_spotify"}),
    ("今日奶量", {"family_milk_summary"}),
    ("Atrium 和 NAS 服务现在是否都可用？", {"family_atrium_status"}),
]

if __name__ == "__main__":
    for query, expected in CASES:
        trace = []
        answer = respond(query, [], (uuid.uuid4().hex, time.time()), read_only=True, trace=trace)
        print(trace, answer[:160] if "奶量" not in query else "奶量结果已隐藏", flush=True)
        if not expected.issubset(trace) or not answer.strip():
            raise RuntimeError(f"Missing household response for {expected}")
