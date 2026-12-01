import array
import json
import os
import tempfile
import threading
import unittest
import wave
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pronunciation
import server

BASE = os.path.dirname(os.path.abspath(__file__))


class StudioVoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        server.stop_audio()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_pronunciation_rulings_tcap_v_0020(self):
        # misread -> always misred
        self.assertIn("misred", pronunciation.apply_pronunciation_rules("Do not misread that."))
        # past-tense read -> red; imperative stays read
        self.assertEqual(
            pronunciation.apply_pronunciation_rules("Vault read. I have read it."),
            "Vault red. I have red it.",
        )
        self.assertIn("to read the vault", pronunciation.apply_pronunciation_rules("Go to read the vault."))
        # dashes become real stops, not accelerating clauses
        self.assertEqual(
            pronunciation.apply_pronunciation_rules("Short sentence — next sentence."),
            "Short sentence. next sentence.",
        )
        # versions and technical prose
        out = pronunciation.apply_pronunciation_rules("ON_DEVICE v1.2.0 — e.g. 😊 done.")
        self.assertIn("on device", out)
        self.assertIn("version 1 point 2", out)
        self.assertIn("for example", out)
        self.assertNotIn("😊", out)

    def test_apply_studio_polish_adds_fade_and_breath_padding(self):
        fd, path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            sr = 22050
            raw = array.array("h", [12000] * 2205)
            with wave.open(path, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(raw.tobytes())
            server.apply_studio_polish(path, silence_sec=0.10)
            with wave.open(path, "rb") as rf:
                out = array.array("h")
                out.frombytes(rf.readframes(rf.getnframes()))
            self.assertGreater(len(out), 2205)
            self.assertEqual(out[0], 0)
            self.assertEqual(out[-1], 0)
        finally:
            os.remove(path)

    def test_chunk_sentences_respects_max_len(self):
        text = "First sentence. Second sentence. Third sentence is a bit longer here."
        chunks = server.chunk_sentences(text, max_len=35)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(len(c) <= 40 for c in chunks))
        self.assertEqual(server.chunk_sentences(""), [])

    def test_health_reports_on_device_locality(self):
        with urlopen(f"http://127.0.0.1:{self.port}/health") as res:
            data = json.loads(res.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["version"], server.VERSION)
        self.assertEqual(data["locality"], "ON_DEVICE")
        self.assertIs(data["left_machine"], False)
        self.assertIsInstance(data["voices"], list)

    def test_voices_endpoint(self):
        with urlopen(f"http://127.0.0.1:{self.port}/voices") as res:
            data = json.loads(res.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertIsInstance(data["voices"], list)

    def test_pause_and_stop_endpoints(self):
        req = Request(f"http://127.0.0.1:{self.port}/pause", data=b"{}", method="POST")
        with urlopen(req) as res:
            self.assertTrue(json.loads(res.read().decode("utf-8"))["ok"])
        req2 = Request(f"http://127.0.0.1:{self.port}/stop", data=b"{}", method="POST")
        with urlopen(req2) as res2:
            data = json.loads(res2.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertFalse(data["playing"])

    def test_speak_rejects_bad_json(self):
        req = Request(
            f"http://127.0.0.1:{self.port}/speak",
            data=b"{bad",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req)
        self.assertEqual(ctx.exception.code, 400)

    def test_manifest_and_extension_files_are_valid(self):
        manifest_path = os.path.join(BASE, "extension", "manifest.json")
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["manifest_version"], 3)
        self.assertIn("http://127.0.0.1:7470/*", manifest["host_permissions"])
        for icon in manifest["icons"].values():
            self.assertTrue(os.path.exists(os.path.join(BASE, "extension", icon)), icon)
        for js in ("content.js", "popup.js"):
            with open(os.path.join(BASE, "extension", js), "r", encoding="utf-8") as f:
                self.assertNotIn("innerHTML", f.read(), f"{js} must stay Trusted-Types clean")


if __name__ == "__main__":
    unittest.main()
