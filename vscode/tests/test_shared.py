"""Shared-service contract. Only temporary user directories and synthetic documents."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid

WEB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WEB))
import desk_hub


def peer():
    return str(uuid.uuid4())


class Revisions(unittest.TestCase):
    def setUp(self):
        self.hub = desk_hub.Workspace()
        self.id = self.hub.instance
        self.a, self.b = peer(), peer()
        self.full = {part: json.dumps([part]) for part in desk_hub.PARTS}

    def read(self, who, revision, instance=None):
        return self.hub.exchange({"op":"read","peer":who,"revision":revision,
                                  "instance":self.id if instance is None else instance})

    def write(self, who, revision, changes):
        return self.hub.exchange({"op":"write","peer":who,"revision":revision,
                                  "instance":self.id,"changes":changes})

    def test_event_revisions_and_service_exit(self):
        def listen(n):
            return self.hub.exchange(dict(op='wait', peer=self.b, instance=self.id, revision=n))
        with ThreadPoolExecutor(max_workers=1) as pool:
            change = pool.submit(listen, 0)
            self.write(self.a, 0, self.full)
            self.assertEqual(change.result(timeout=2)["revision"], 1)
            self.assertEqual(listen(0)["revision"], 1)
            self.assertTrue(self.write(self.a, 0, self.full)["conflict"])
            shutting_down = pool.submit(listen, 1)
            self.hub.exchange(dict(op="exit"))
            self.assertTrue(shutting_down.result(timeout=2)["closed"])

    def test_full_snapshot_then_delta(self):
        self.assertEqual(self.read(self.a,-1)["revision"],0)
        self.assertEqual(self.write(self.a,0,self.full)["revision"],1)
        result=self.read(self.b,-1)
        self.assertEqual(result["peers"],2)
        self.assertEqual(result["changes"],self.full)
        self.assertEqual(self.read(self.b,1)["changes"],{})
        self.write(self.b,1,{"view":'{"frame":1}'})
        self.assertEqual(self.read(self.a,1)["changes"],{"view":'{"frame":1}'})
        self.assertEqual(set(self.read(self.a,999,"different")["changes"]),desk_hub.PARTS)

    def test_two_writers_cannot_silently_overwrite(self):
        self.write(self.a,0,self.full)
        barrier=threading.Barrier(2)
        def update(key):
            barrier.wait(timeout=3)
            return self.write(key,1,{"view":key})
        with ThreadPoolExecutor(max_workers=2) as p:
            results=list(p.map(update,[self.a,self.b]))
        self.assertEqual(sum(bool(x.get("conflict")) for x in results),1)
        winner=self.b if results[0].get("conflict") else self.a
        self.assertEqual(self.read(self.a,1)["changes"],{"view":winner})
        self.assertEqual(self.hub.version,2)
        stale=self.hub.exchange(dict(op="write",peer=peer(),revision=2,instance="old",changes={"view":"old"}))
        self.assertTrue(stale["conflict"])
        self.assertEqual(self.hub.parts["view"],winner)

    def test_reject_invalid_members_and_partial_first_write(self):
        for obj in [{"other":"unknown"},{"view":"partial"},{},{"view":[]},{**self.full,"token":"no"}]:
            with self.assertRaises(ValueError):
                self.write(self.a,0,obj)
        for op,who,rev in [("other",self.a,0),("read","not a peer",0),("read",self.b,False),("read",self.b,-2)]:
            with self.assertRaises(ValueError):
                self.hub.exchange(dict(op=op,peer=who,revision=rev))
        self.assertEqual(self.hub.version,0)

    def test_size_limit_is_checked_before_committing(self):
        self.write(self.a,0,self.full)
        with patch.object(desk_hub,"LIMIT",120),self.assertRaises(OverflowError):
            self.write(self.a,1,{"messages":"件"*120})
        self.assertEqual(self.hub.parts,self.full)
        self.assertEqual(self.hub.version,1)

    def test_expire_gone_peers_and_ignore_background_probes(self):
        with patch.object(desk_hub.time,"monotonic",return_value=40):
            self.read(self.a,0)
            self.read(self.b,0)
        with patch.object(desk_hub.time,"monotonic",return_value=100):
            info=self.hub.exchange({"op":"probe"})
            self.assertNotIn("key",info)
            self.assertEqual(self.hub.last,40)
            self.assertEqual(self.read(self.a,0)["peers"],1)


class Loopback(unittest.TestCase):
    def test_authentication_and_handoff(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            env={k:v for k,v in os.environ.items() if not k.startswith(("BIODESK_","PYTHONHOME","PYTHONPATH"))}
            env.update(BIODESK_HOME=folder,BIODESK_PORT="0",PYTHONUTF8="1")
            process=subprocess.Popen([sys.executable,"-B",str(WEB/"desk_hub.py"),"--serve"],
                env=env,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            info={}
            try:
                for _ in range(200):
                    info=desk_hub.read(root/"server.json")
                    if desk_hub.ask(info):
                        break
                    if process.poll() is not None:
                        self.fail("Isolated server ended early")
                    time.sleep(.05)
                self.assertTrue(desk_hub.ask(info))
                self.assertEqual(len(info["key"]),43)
                self.assertIn("/#workspace=",desk_hub.url(info))
                self.assertNotIn(info["key"],desk_hub.url(info).split("#")[0])
                if os.name!="nt":
                    self.assertEqual((root/"server.json").stat().st_mode & 0o077,0)
                with patch.dict(os.environ,{"BIODESK_HOME":folder}):
                    self.assertEqual(desk_hub.ensure(),info)
                port=info["port"]
                origin="http://127.0.0.1:"+str(port)
                def request(headers,body='{"op":"probe"}'):
                    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
                    try:
                        conn.request("POST","/shared",body,headers)
                        res=conn.getresponse()
                        res.read()
                        return res.status
                    finally:
                        conn.close()
                headers={"Content-Type":"application/json","Origin":origin}
                self.assertEqual(request(headers),403)
                self.assertEqual(request({**headers,"X-BioDesk-Key":"wrong"}),403)
                headers["X-BioDesk-Key"]=info["key"]
                self.assertEqual(request({**headers,"Origin":"https://untrusted.invalid"}),403)
                self.assertEqual(request({**headers,"Host":"untrusted.invalid"}),403)
                self.assertEqual(request(headers,"[]"),400)
                self.assertEqual(request(headers),200)
            finally:
                if info:
                    desk_hub.ask(info,"exit")
                try:
                    process.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            self.assertEqual(process.returncode,0)
            self.assertFalse((root/"server.json").exists())


if __name__=="__main__":
    unittest.main()
