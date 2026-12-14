"""Install the native messaging host for the current Chrome user on macOS."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
from spotify_native import ORIGIN

name = "home.mochi.spotify"
source = Path(__file__).resolve().parent
ext = source.parent/"extension/spotify"
key = base64.b64decode(json.loads((ext/"manifest.json").read_text())["key"])
ext_id = hashlib.sha256(key).hexdigest()[:32].translate(str.maketrans("0123456789abcdef","abcdefghijklmnop"))
if ORIGIN != f"chrome-extension://{ext_id}/":
    raise SystemExit("Extension identity mismatch")
os.umask(0o077)
dest = Path.home()/".mochi"
dest.mkdir(mode=0o700,exist_ok=True)
host = dest/"spotify-native"
manifest = Path.home()/"Library/Application Support/Google/Chrome/NativeMessagingHosts"/(name+".json")
manifest.parent.mkdir(parents=True,exist_ok=True)
if manifest.exists() and json.loads(manifest.read_text()).get("path")!=str(host):
    raise SystemExit("Existing native host belongs to another installation")
host.write_text("#!"+sys.executable+" -I\n"+(source/"spotify_native.py").read_text())
host.chmod(0o700)
manifest.write_text(json.dumps(dict(name=name,description="Mochi Spotify player",path=str(host),
                                   type="stdio",allowed_origins=[ORIGIN]),indent=2))
print("Load unpacked:",ext)
