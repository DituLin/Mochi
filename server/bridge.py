"""Single-household HTTPS bridge. Credentials and chat history stay in the state directory."""
import argparse
import asr_worker
import io
import wave
import base64
import subprocess
import tempfile
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


def asr_limit(settings):
    return max(0, int(os.getenv("MOCHI_ASR_DAILY_SECONDS", settings.get("asr_daily_seconds", 0))))


def openai_text(wav):
    from hermes_cli.runtime_provider import resolve_runtime_provider
    from openai import OpenAI
    model = os.getenv("MOCHI_ASR_MODEL", "gpt-transcribe")
    runtime = resolve_runtime_provider(requested="openai-api", target_model=model)
    with OpenAI(api_key=runtime["api_key"], base_url="https://api.openai.com/v1",
                max_retries=0, timeout=20) as api:
        hints = (dict(languages=["zh"], keywords=["小墨","Spotify","Atrium","Hermes"],
                      prompt="普通话家庭对话，偶尔使用英文应用名称。保留原句的否定词、数字和单位。")
                 if model == "gpt-transcribe" else dict(language="zh"))
        return api.audio.transcriptions.create(model=model, file=("speech.wav", wav, "audio/wav"),
                                               **hints).text.strip()


def transcribe(home, encoded):
    from household_config import TIME_ZONE, settings
    cap = asr_limit(settings)
    pcm = base64.b64decode(encoded, validate=True)
    if len(pcm)%2 or not 3200 <= len(pcm) <= 800000:
        raise ValueError
    seconds = (len(pcm)+31999)//32000
    day = datetime.now(TIME_ZONE).date().isoformat()
    with home.guard:
        row = home.db.execute("SELECT seconds FROM usage WHERE day=?", (day,)).fetchone()
        total = (row[0] if row else 0)+seconds
        if total > cap:
            raise PermissionError
        # Reserve before dispatch, including ambiguous network failures.
        home.db.execute("REPLACE INTO usage VALUES(?,?)", (day, total))
    stream = io.BytesIO()
    with wave.open(stream, "wb") as w:
        w.setparams((1,2,16000,0,"NONE",""))
        w.writeframes(pcm)
    return openai_text(stream.getvalue())


def speech(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "reply.wav"
        subprocess.run(["/usr/bin/say", "-v", "Tingting", "-o", str(path),
                        "--data-format=LEI16@22050", "-f", "-"],
                       input=text[:350].replace("[[", "").encode(), check=True, timeout=15)
        return base64.b64encode(path.read_bytes()).decode()


def proof(code, value):
    return hmac.new(code.encode(), value.encode(), hashlib.sha256).hexdigest()


def identity(root):
    pem = root / "identity.pem"
    if not pem.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Mochi")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=3650))
                .sign(key, hashes.SHA256()))
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) +
                        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
        pem.chmod(0o600)
    return x509.load_pem_x509_certificate(pem.read_bytes()).fingerprint(hashes.SHA256()).hex()


class Household:
    def __init__(self, root, respond):
        root.mkdir(exist_ok=True, parents=True, mode=0o700)
        self.pin = identity(root)
        self.respond = respond
        self.guard = threading.Lock()
        self.turn = threading.Lock()
        self.db = sqlite3.connect(root / "family.sqlite", check_same_thread=False, isolation_level=None)
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS devices(digest TEXT PRIMARY KEY);
          CREATE TABLE IF NOT EXISTS chat(uid TEXT PRIMARY KEY, question TEXT, answer TEXT, created REAL);
          CREATE TABLE IF NOT EXISTS usage(day TEXT PRIMARY KEY, seconds INTEGER);
          CREATE TABLE IF NOT EXISTS pairing(id INTEGER PRIMARY KEY, code TEXT, expires REAL);
        """)

    def new_code(self):
        code = secrets.token_hex(8)
        with self.guard:
            self.db.execute("REPLACE INTO pairing VALUES(1,?,?)", (code, time.time()+600))
        return code

    def pair(self, signature):
        with self.guard:
            row = self.db.execute("SELECT code FROM pairing WHERE expires>?", (time.time(),)).fetchone()
            if not row or not hmac.compare_digest(proof(row[0], self.pin), signature):
                raise PermissionError
            if self.db.execute("DELETE FROM pairing WHERE code=?", row).rowcount != 1:
                raise PermissionError
            token = proof(row[0], "device:" + self.pin)
            self.db.execute("INSERT INTO devices VALUES(?)", (hashlib.sha256(token.encode()).hexdigest(),))
            return token

    def valid(self, token):
        with self.guard:
            digest = hashlib.sha256(token.encode()).hexdigest()
            return self.db.execute("SELECT 1 FROM devices WHERE digest=?", (digest,)).fetchone() is not None

    def history(self, limit=60):
        with self.guard:
            rows = self.db.execute("SELECT question,answer FROM chat WHERE answer IS NOT NULL "
                                   "ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        return [dict(role=r, content=t) for pair in reversed(rows)
                for r, t in zip(("user", "assistant"), pair)]

    def chat(self, uid, text):
        if not re.fullmatch("[0-9a-f]{32}", uid) or not (0 < len(text.strip()) <= 4096):
            raise ValueError
        with self.turn:
            with self.guard:
                self.db.execute("INSERT OR IGNORE INTO chat VALUES(?,?,NULL,?)", (uid, text, time.time()))
                question, answer, created = self.db.execute(
                    "SELECT question,answer,created FROM chat WHERE uid=?", (uid,)).fetchone()
            if question != text:
                raise ValueError
            if answer is None:
                answer = self.respond(text, self.history(12), (uid, created))
                if not answer or not answer.strip():
                    raise RuntimeError("empty reply")
                with self.guard:
                    self.db.execute("UPDATE chat SET answer=? WHERE uid=?", (answer, uid))
            return answer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        home = self.server.home
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            authorized = home.valid(self.headers.get("Authorization", "").removeprefix("Bearer "))
            if self.path != "/pair" and not authorized:
                raise PermissionError
            if not 0 <= length <= (1100000 if self.path in ("/transcribe", "/transcribe/local") else 32768):
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if self.path == "/pair":
                result = {"verified": proof(home.pair(body["proof"]), "verified")}
            elif self.path == "/transcribe/local":
                result = {"text": asr_worker.transcribe_local(body["pcm"])}
            elif self.path == "/transcribe":
                try:
                    result = {"text": transcribe(home, body["pcm"])}
                except PermissionError:
                    return self.send_json(403, {})
            elif self.path == "/speech":
                result = {"wav": speech(body["text"])}
            elif self.path == "/history":
                from household_config import settings
                result = {"messages": home.history(), "cloud": asr_limit(settings)>0,
                          "localAsr": asr_worker.available()}
            elif self.path == "/chat":
                result = {"answer": home.chat(body["id"], body["text"])}
            else:
                return self.send_json(404, {})
        except PermissionError:
            return self.send_json(401, {})
        except (ValueError, TypeError, KeyError, AttributeError):
            return self.send_json(400, {})
        except Exception as exc:
            print("Request failed:", type(exc).__name__, flush=True)
            return self.send_json(502, {})
        self.send_json(200, result)


class Server(ThreadingHTTPServer):
    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(12)
        return self.context.wrap_socket(conn, server_side=True, do_handshake_on_connect=False), addr


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=Path.home()/".mochi")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18792)
    parser.add_argument("action", choices=["serve", "pair", "revoke"])
    args = parser.parse_args()
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from hermes_family.agent import respond
    home = Household(args.state, respond)
    if args.action == "pair":
        print(home.new_code())
        return
    if args.action == "revoke":
        home.db.executescript("DELETE FROM devices; DELETE FROM pairing;")
        return
    from hermes_family.agent import prepare
    prepare()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(args.state / "identity.pem")
    server = Server((args.bind, args.port), Handler)
    server.context, server.home = ctx, home
    print("Mochi ready", server.server_address, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
