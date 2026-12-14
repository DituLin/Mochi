import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from hermes_family import song, tools


class SongTests(unittest.TestCase):
    def test_bingo_alias(self):
        for q in ("小墨，播放 BINGO。","我想听英文儿歌 Bingo","播放 Bingo 这首歌","播放宾果","请播放 B-I-N-G-O", "播放 BINGO 这首英文儿歌"):
            self.assertEqual(song.parse(q),song.BINGO,q)

    def test_artist_title(self):
        self.assertEqual(song.parse("播放周杰伦的晴天"), ("晴天","周杰伦"))
        self.assertEqual(song.parse("播放 Yesterday"), ("Yesterday",""))

    def test_no_ambient_action(self):
        for q in ("播放音乐","继续播放","不要播放 BINGO","播放 BINGO 吗？","怎么播放 BINGO", "播放状态", "播放 https://example.com","暂停","播放歌曲","播放下一首"):
            self.assertIsNone(song.parse(q),q)
        with patch.object(tools,"dispatch") as run:
            for text,ro in (("不要播放 BINGO",False),("播放 BINGO",True)):
                tools.Turn(text,("a"*32,1),read_only=ro).call("family_spotify",{"action":"play_song"})
            run.assert_not_called()

    def test_song_not_resume_or_repeat(self):
        t=tools.Turn("播放 BINGO",("a"*32,1))
        with patch.object(tools,"dispatch",return_value="歌曲已核实") as run:
            for action in ["play","play_song","play_song"]:
                t.call("family_spotify",{"action":action})
            run.assert_called_once_with(tools.MAC+"mac_spotify_song",{"request":"播放 BINGO"})
            self.assertEqual(t.finish("模型回答"),"歌曲已核实")

    def test_verify_id_and_state(self):
        for result in ({"code":"playing","track":"b"*22,"playing":True},
                       {"code":"playing","track":"c"*22,"playing":False},{"code":"timeout"}):
            with patch.object(song,"exchange",return_value=result):
                self.assertNotIn("正在播放",song.play("播放 BINGO"))

    def test_matching_album_link_and_reject_instrumental(self):
        reply = dict(code="playing",playing=True,selected="a"*22,track="",album="d"*22,selectedAlbum="d"*22,title="Bingo",artist="Super Simple Songs")
        with patch.object(song,"exchange",return_value=reply):
            self.assertIn("正在播放",song.play("播放 BINGO"))
            for changes in (dict(track="b"*22),dict(album="c"*22),dict(artist="Another Artist"),dict(title="Bingo - Instrumental")):
                with patch.object(song,"exchange",return_value={**reply,**changes}):
                    self.assertNotIn("正在播放",song.play("播放 BINGO"))

    def test_no_host_falls_back_to_nothing(self):
        with tempfile.TemporaryDirectory() as root, patch.object(song,"SOCKET",Path(root)/"missing"):
            self.assertIn("扩展",song.play("播放 BINGO"))

    def test_native_message_round_trip(self):
        import json, socket, struct, subprocess, sys, time, uuid
        import spotify_native
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            path = Path(d)/".mochi/spotify.sock"
            proc = subprocess.Popen([sys.executable,"-I",spotify_native.__file__,spotify_native.ORIGIN],
                                    env={"HOME":d},stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            try:
                for _ in range(50):
                    if path.exists() or proc.poll() is not None: break
                    time.sleep(.02)
                self.assertTrue(path.exists())
                self.assertEqual(path.stat().st_mode & 0o077,0)
                message = dict(op="probe",created=time.time(),id=uuid.uuid4().hex)
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(3)
                    client.connect(str(path))
                    client.sendall(json.dumps(message).encode()+b"\n")
                    size, = struct.unpack("=I",proc.stdout.read(4))
                    self.assertEqual(json.loads(proc.stdout.read(size)),message)
                    reply = json.dumps(dict(id=message["id"],code="ready")).encode()
                    proc.stdin.write(struct.pack("=I",len(reply))+reply)
                    proc.stdin.flush()
                    self.assertEqual(json.loads(client.recv(1024)),json.loads(reply))
            finally:
                proc.stdin.close()
                proc.stdout.close()
                proc.wait(timeout=3)
