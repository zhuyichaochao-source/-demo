"""Offline model ordering and real HTTP round-trip using a loopback fixture."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import json
import threading
import unittest
import uuid
from unittest.mock import patch

import recommendations
import server
import shared_project


@contextmanager
def serving(handler):
    with ThreadingHTTPServer(('127.0.0.1',0),handler) as httpd:
        thread=threading.Thread(target=httpd.serve_forever,kwargs={'poll_interval':.03},daemon=True)
        thread.start()
        try:yield httpd.server_port
        finally:
            httpd.shutdown()
            thread.join(2)


class RankingTest(unittest.TestCase):
    def test_chimerax_web_surface_names_are_valid_view_modes(self):
        for mode in ('ChimeraX 表面','静电势着色'):
            state=dict(surface='web',mode=mode,recent=[])
            self.assertEqual(recommendations.clean_state(state),state)

    def test_viewer_candidates_send_fixed_descriptions_without_selection_names_or_turns(self):
        choices=['localSticks','localSpheres','localLines','localReset','saveSelection','undo','history']
        state=dict(selected=2,recent=['saveSelection','private'],saved=['private'],history=['private'])
        def complete(config,messages):
            body=json.loads(messages[-1]['content'])
            self.assertEqual(body['state'],dict(selected=2,recent=['saveSelection']))
            self.assertEqual(set(body['choices']),set(choices))
            self.assertNotIn('private',str(messages))
            return {'choices':[{'message':{'content':'{"rank":["localLines","saveSelection","private","history"]}'}}]}
        result=recommendations.suggest(dict(provider='cloud',choices=choices+['private'],state=state),complete)
        self.assertEqual(result['rank'],['localLines','saveSelection','history'])

    def test_candidates_are_fixed_ids_and_private_fields_are_removed(self):
        state=dict(surface='web',workspace='VMD',mode='secret-title',frame=2,
                   playing=False,selected=True,curve={'name':'private.csv'},
                   recent=['play','secret message',{},'frame'],text='secret text')
        data=dict(provider='cloud',model='test',choices=['pause','secret','scene',None,{}],state=state)
        def complete(config,messages):
            clean=json.loads(messages[-1]['content'])
            self.assertEqual(clean['state'],dict(surface='web',workspace='VMD',frame=2,
                                                 playing=False,recent=['play','frame']))
            self.assertEqual(set(clean['choices']),{'pause','scene'})
            return {'choices':[{'message':{'content':'```json\n{"rank":["secret","scene","scene","jump","pause"]}\n```'}}]}
        self.assertEqual(recommendations.suggest(data,complete),dict(rank=['scene','pause'],model='test'))

    def test_malformed_responses_and_disabled_models_fall_back(self):
        data=dict(provider='local',state={},choices=['play'])
        for reply in ['["bad"]','{}','play','[null,1,[]]','x'*3000,None]:
            def answer(*args):return {'choices':[{'message':{'content':reply}}]}
            self.assertEqual(recommendations.suggest(data,answer)['rank'],[])
        def offline(*args):raise TimeoutError()
        self.assertIn('即时推荐',recommendations.suggest(data,offline)['notice'])
        for invalid in [dict(provider='rules'),dict(choices=['unknown']),dict(state='malformed')]:
            self.assertFalse(recommendations.suggest(dict(data,**invalid),self.fail)['rank'])

    def test_web_and_both_desktops_via_openai_compatible_local_server(self):
        calls=[]
        class Model(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.path,self.headers.get('Authorization'),body))
                out=json.dumps({'model':'local-test','choices':[{'message':{'content':'{"rank":["current","play"]}'}}]}).encode()
                self.send_response(200)
                self.send_header('Content-Length',str(len(out)))
                self.end_headers()
                self.wfile.write(out)
        class App(server.Handler):
            def log_message(self,*args):pass
        with serving(Model) as port, serving(App) as local, patch.object(server,'host','127.0.0.1:'+str(local)):
            project=str(uuid.uuid4())
            settings=dict(provider='local',model='local-test',port=str(port))
            shared_project.configure(project,settings)
            for name in ['web','vmd','pymol']:
                data=dict(settings if name=='web' else {'provider':'follow'},project=project,
                          state={'surface':name,'frames':7,'frame':3},choices=['current','play'])
                conn=http.client.HTTPConnection(server.host,timeout=5)
                conn.request('POST','/recommend',json.dumps(data),{'Content-Type':'application/json','Origin':'http://'+server.host})
                response=conn.getresponse()
                self.assertEqual(response.status,200)
                self.assertEqual(json.loads(response.read()),dict(rank=['current','play'],model='local-test'))
                conn.close()
                path,auth,body=calls[-1]
                self.assertEqual(path,'/v1/chat/completions')
                self.assertEqual(body['model'],'local-test')
                self.assertIsNone(auth)
                self.assertNotIn(project,str(body))
                self.assertEqual(json.loads(body['messages'][1]['content'])['state']['surface'],name)
            self.assertEqual(len(calls),3)
