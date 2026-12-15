"""One persistent local decoder per bridge, no network listener or Hermes credentials."""
import atexit
import base64
import json
import os
from pathlib import Path
import select
import subprocess
import threading

ROOT = Path.home()/".mochi"/"asr"
_lock = threading.Lock()
_process = None


def available():
    return (ROOT/"env/bin/python").is_file() and (ROOT/"qwen/model.safetensors").is_file()


def stop():
    global _process
    proc, _process = _process, None
    if proc:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()


atexit.register(stop)


def _read(proc, timeout):
    if not select.select([proc.stdout], [], [], timeout)[0]:
        raise TimeoutError("Local transcription timed out")
    return json.loads(proc.stdout.readline(65536))


def transcribe_local(encoded):
    global _process
    pcm = base64.b64decode(encoded, validate=True)
    if len(pcm)%2 or not 3200 <= len(pcm) <= 800000:
        raise ValueError("Invalid audio length")
    if not available() or not _lock.acquire(timeout=3):
        raise RuntimeError("Local transcription unavailable")
    try:
        if not _process or _process.poll() is not None:
            stop()
            _process = subprocess.Popen(
                [str(ROOT/"env/bin/python"), "-I", str(Path(__file__).with_name("local_asr.py")),
                 "qwen", str(ROOT)], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env={"HOME":str(Path.home()), "PATH":"/usr/bin:/bin:/opt/homebrew/bin",
                                                "HF_HUB_OFFLINE":"1", "HF_HUB_DISABLE_TELEMETRY":"1"})
            if not _read(_process, 14).get("ready"):
                raise RuntimeError("Decoder failed to start")
        _process.stdin.write(base64.b64encode(pcm)+b"\n")
        _process.stdin.flush()
        return _read(_process, 10)["text"]
    except Exception as exc:
        stop()
        raise RuntimeError("Local transcription failed") from exc
    finally:
        _lock.release()
