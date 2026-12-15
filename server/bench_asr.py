"""Run from the model directory with each engine's interpreter."""
from pathlib import Path
import re
import subprocess
import sys
import time
import resource
import statistics
import numpy as np
import soundfile as sf
from local_asr import load

CASES = ["播放 BINGO", "暂停一下音乐", "小明刚才喝了一百一十毫升奶", "看一下鱼缸现在的水温",
         "在 Spotify 播放周杰伦的晴天", "不要播放音乐"]


def normalize(t):
    return re.sub(r"[^a-z0-9一-鿿]", "", t.lower().replace("一百一十", "110"))


def audio(i, phrase, mode):
    file = Path(f"sample{i}.wav")
    if not file.exists():
        subprocess.run(["say","-v","Tingting","-o",str(file),"--data-format=LEI16@16000",phrase],check=True)
    x,rate = sf.read(file, dtype="float32")
    assert rate == 16000
    if mode == "echo":
        rng = np.random.default_rng(i)
        x = (x + .42*np.roll(x, 960) + .22*np.roll(x, 1990))*.25
        x += rng.normal(0,.005,len(x))
    if mode == "chords":
        t = np.arange(len(x))/rate
        x += .017*sum(np.sin(2*np.pi*f*t) for f in (220,277,330))*np.cos(8*t)
    return np.pad(x, (3200,6400))


if __name__ == "__main__":
    start = time.perf_counter()
    run = load(sys.argv[1], Path.cwd())
    print("load", round(time.perf_counter()-start,2))
    times = []
    for mode in ("clean","echo","chords"):
        scores = []
        for i,phrase in enumerate(CASES):
            x = audio(i,phrase,mode)
            start = time.perf_counter()
            text = run(x)
            times.append(round(1000*(time.perf_counter()-start)))
            scores.append(normalize(phrase)==normalize(text))
            print(mode,i,text,times[-1],scores[-1],flush=True)
        print(mode,sum(scores))
    print("warm median ms",statistics.median(times[1:]),"peak RSS MiB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//2**20)
