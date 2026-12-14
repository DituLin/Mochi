"""Opt-in read-only integration checks. The last case invokes the configured text model."""
import time
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from assistant import respond

for query in ["鱼缸温度", "今日奶量", "Atrium 状态", "请只回复“小墨在线”"]:
    answer = respond(query, [], ("0"*32,time.time()))
    print(query, "有累计" if query=="今日奶量" and "累计" in answer else answer[:60], flush=True)
