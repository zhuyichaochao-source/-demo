"""Cloud settings and OpenAI-compatible catalog tests. No provider account or network needed."""
import json
from pathlib import Path
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cloud_settings as cloud


class CloudSettingsTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"BIODESK_BASE_URL":"","BIODESK_API_KEY":""})
        env.start()
        self.addCleanup(env.stop)
        self.config = cloud.CloudSettings()
        self.base = "https://example.invalid/v1"
        self.key = "non-production-test-value"

    def request(self,op,**params):
        revision = self.config.request({"op":"status"})["revision"]
        return self.config.request(dict(op=op,revision=revision,**params))

    def test_normalize(self):
        for suffix in ("", "/", "/models","/chat/completions", "/chat/completions/"):
            self.assertEqual(cloud.normalize("  "+self.base+suffix),self.base)
        for bad in ("","http://example.invalid","https://name:pass@example.invalid","https://example.invalid/v1?token=x",
                    "https://example.invalid#x","https://example.invalid/../tools","file:///data",
                    "https://example.invalid:bad","https://example.invalid/a\nb","https://[::1"):
            with self.subTest(url=bad), self.assertRaises(ValueError):
                cloud.normalize(bad)

    def test_credentials_only_in_memory_and_bound_to_endpoint(self):
        saved=self.request("save",key=self.key,base=self.base,model="alpha")
        self.assertNotIn(self.key,json.dumps(saved))
        self.assertNotIn(self.key,repr(self.config.current()))
        self.assertEqual(os.environ["BIODESK_API_KEY"],"")
        self.assertNotIn(self.key,json.dumps(self.request("status")))
        for b in ("https://else.invalid/v1",self.base+"/other","https://example.invalid:8443/v1"):
            for op in ("test","save"):
                with self.subTest(base=b,op=op),self.assertRaisesRegex(ValueError,"重新填写"):
                    self.request(op,base=b,model="test")
        self.assertEqual(self.request("save",base=self.base+"/",model="next")["model"],"next")
        self.assertEqual(self.config.current().key,self.key)
        self.assertFalse(self.request("clear")["configured"])
        self.assertEqual(self.config.current().key,"")

    def test_stale_editor_cannot_overwrite_newer_configuration(self):
        status=self.request("status")
        self.request("save",key=self.key,base=self.base,model="orion-2")
        with self.assertRaisesRegex(ValueError,"其他窗口"):
            self.config.request(dict(op="clear",revision=status["revision"]))
        self.assertEqual(self.config.current().key,self.key)

    def test_startup_environment_restored(self):
        with patch.dict(os.environ,{"BIODESK_BASE_URL":self.base,"BIODESK_API_KEY":"old-value"}):
            self.assertFalse(self.request("status")["session"])
            self.request("save",key=self.key,base=self.base,model="orion-2")
            self.assertTrue(self.request("clear")["configured"])
            self.assertEqual(self.config.current().key,"old-value")

    def test_reject_key_and_model_mistakes(self):
        for key,model in (("abc\r\nBad: header","a"),("Bearer service","a"),(self.key,""),(self.key,self.key),
                          (self.key,"v\n2"),(self.key,":auto"),(self.key,"x"*181)):
            with self.subTest(model=len(model)),self.assertRaises(ValueError):
                self.request("save",key=key,base=self.base,model=model)
        self.assertFalse(self.request("status")["configured"])

    def test_catalog_formats(self):
        rows=[{"id":"alpha"},{"id":"alpha"},{"name":"中文"},"beta",{},None,True,{"id":12},"",self.key,":auto"]
        for data in [rows, {"data":rows},{"models":rows}]:
            self.assertEqual(cloud.model_ids(data,self.key),["alpha","中文","beta"])

    def test_test_is_get_only_and_never_saves(self):
        seen=[]
        testkey=self.key
        class Provider(BaseHTTPRequestHandler):
            def log_message(self,*_):pass
            def do_GET(self):
                seen.append((self.path,self.headers.get("Authorization")=="Bearer "+testkey))
                code=401 if not seen[-1][1] else 302 if self.path.startswith("/redirect") else 200
                self.send_response(code)
                if code==302:self.send_header("Location","/other")
                self.end_headers()
                self.wfile.write(json.dumps({"data":[{"id":"orion-mini"},{"id":testkey}],"error":testkey}).encode())
        with ThreadingHTTPServer(("127.0.0.1",0),Provider) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            base="http://127.0.0.1:"+str(server.server_port)
            try:
                result=self.request("test",key=self.key,base=base+"/v1")
                self.assertEqual(result["models"],["orion-mini"])
                self.assertNotIn(self.key,json.dumps(result))
                self.assertIn("401",self.request("test",key="wrong",base=base+"/v1")["error"])
                self.assertIn("重定向",self.request("test",key=self.key,base=base+"/redirect")["error"])
                self.assertEqual(seen,[("/v1/models",True),("/v1/models",False),("/redirect/models",True)])
                self.assertFalse(self.request("status")["configured"])
            finally:server.shutdown()


if __name__=="__main__":
    unittest.main()
