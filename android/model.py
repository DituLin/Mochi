"""Fetch only the pinned Mandarin acoustic model and extract known data files."""
import hashlib
from pathlib import Path
import sys
import urllib.request
import zipfile

root = Path(__file__).parent
archive = Path(sys.argv[1]) if len(sys.argv)>1 else root/"build/model.zip"
if not archive.exists():
    archive.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve("https://huggingface.co/guloooovoooo/vosk-model-small-cn/resolve/main/vosk-model-small-cn.zip", archive)
if hashlib.sha256(archive.read_bytes()).hexdigest() != "2b34e3c3eb2c61105b1affc4863407965dbf968c63ceb5cd46685f9bd627434a":
    raise ValueError("unexpected model hash")
with zipfile.ZipFile(archive) as bundle:
    for name in ("am/final.mdl conf/mfcc.conf conf/model.conf graph/Gr.fst graph/HCLr.fst "
                 "graph/disambig_tid.int graph/phones/word_boundary.int ivector/final.dubm "
                 "ivector/final.ie ivector/final.mat ivector/global_cmvn.stats ivector/online_cmvn.conf "
                 "ivector/splice.conf README").split():
        dest = root/"app/src/main/assets/cn"/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(bundle.read("vosk-model-small-cn/"+name))
