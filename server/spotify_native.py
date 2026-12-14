"""Local Chrome native messaging host for the Mochi Spotify extension."""
import fcntl
import json
import os
from pathlib import Path
import select
import selectors
import socket
import struct
import sys
import time

ORIGIN = "chrome-extension://oeoibldlnhekgolmieglildecpfojadd/"
ROOT = Path.home()/".mochi"
SOCKET = ROOT/"spotify.sock"


def read_message():
    header = sys.stdin.buffer.read(4)
    if not header:
        return None
    size, = struct.unpack("=I", header)
    if not 0 < size <= 8192:
        raise ValueError("Bad message")
    return json.loads(sys.stdin.buffer.read(size))


def main():
    if sys.argv[1:] != [ORIGIN]:
        return 2
    os.umask(0o077)
    ROOT.mkdir(mode=0o700,exist_ok=True)
    if ROOT.stat().st_uid != os.getuid() or ROOT.stat().st_mode & 0o077:
        return 3
    lock = (ROOT/"spotify.lock").open("ab")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    SOCKET.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as listener, selectors.DefaultSelector() as sel:
        listener.bind(str(SOCKET))
        listener.listen(3)
        sel.register(listener,selectors.EVENT_READ)
        sel.register(sys.stdin.buffer,selectors.EVENT_READ)
        try:
            while True:
                for key,_ in sel.select():
                    if key.fileobj is not listener:
                        if read_message() is None:
                            return 0
                        continue
                    client,_ = listener.accept()
                    with client:
                        try:
                            client.settimeout(1)
                            line = client.makefile("rb").readline(2049)
                            if len(line)>2048 or not line.endswith(b"\n"):
                                continue
                            job = json.loads(line)
                            if job.get("op") not in ("play","probe","inspect") or abs(time.time()-job["created"]) > 2:
                                continue
                            data = json.dumps(job,ensure_ascii=False).encode()
                            sys.stdout.buffer.write(struct.pack("=I",len(data))+data)
                            sys.stdout.buffer.flush()
                            end = time.monotonic()+26
                            while time.monotonic()<end:
                                if not select.select([sys.stdin.buffer], [], [], max(0,end-time.monotonic()))[0]:
                                    break
                                result = read_message()
                                if result is None:
                                    return 0
                                if result.get("id")==job["id"]:
                                    client.sendall(json.dumps(result,ensure_ascii=False).encode()+b"\n")
                                    break
                        except (OSError,ValueError,TypeError,KeyError,AttributeError):
                            continue
        finally:
            SOCKET.unlink(missing_ok=True)


if __name__=="__main__":
    raise SystemExit(main())
