"""Stage pinned Android speech assets from official sherpa-onnx releases."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import tarfile

root = Path(__file__).resolve().parent
cache = root.parent/".state/asr"
cache.mkdir(exist_ok=True,parents=True)
assets = root/"app/src/main/assets/voice"
assets.mkdir(exist_ok=True,parents=True)
libs = root/"app/libs"
libs.mkdir(exist_ok=True)
base = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"


def fetch(url, digest):
    dest = cache/Path(url).name
    if not dest.is_file():
        subprocess.run(["curl","-fsSL","--retry","2",base+url,"-o",str(dest)],check=True)
    with dest.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
            raise ValueError(f"Bad checksum for {dest}")
    return dest


def extract(archive, files):
    with tarfile.open(archive) as tar:
        for name,out in files.items():
            item = tar.getmember(archive.name.removesuffix(".tar.bz2")+"/"+name)
            if not item.isfile():
                raise ValueError(name)
            with tar.extractfile(item) as src, (assets/out).open("wb") as dest:
                shutil.copyfileobj(src,dest)


shutil.copyfile(fetch("v2.0.4/sherpa-onnx-2.0.4.aar","1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc"),libs/"sherpa.aar")
shutil.copyfile(fetch("asr-models/silero_vad.onnx","9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),assets/"silero.onnx")
shutil.copyfile(root/"keywords.txt",assets/"keywords.txt")
extract(fetch("kws-models/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2","68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6"),{
    "tokens.txt":"kws.txt",
    "encoder-epoch-13-avg-2-chunk-8-left-64.int8.onnx":"encoder.onnx",
    "decoder-epoch-13-avg-2-chunk-8-left-64.onnx":"decoder.onnx",
    "joiner-epoch-13-avg-2-chunk-8-left-64.int8.onnx":"joiner.onnx"})
extract(fetch("asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2","7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e"),{
    "model.int8.onnx":"sense.onnx","tokens.txt":"sense.txt","LICENSE":"LICENSE"})
