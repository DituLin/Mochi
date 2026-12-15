"""Download the exact MLX snapshot used by the local speech worker."""
from pathlib import Path
import hashlib
from huggingface_hub import snapshot_download


def verify(path):
    with (path / "model.safetensors").open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != "9848eaf7a5c1589c671b35035ac27b72e248dd0c604eacae547e7e403d29db45":
        raise ValueError("Unexpected Qwen3-ASR weights")


if __name__ == "__main__":
    target = Path.home()/".mochi/asr/qwen"
    if not (target/"model.safetensors").exists():
        snapshot_download("mlx-community/Qwen3-ASR-1.7B-4bit", local_dir=target,
                          revision="78a389c776a5483b2d0d4ea5494e11012e0d6159")
    verify(target)
