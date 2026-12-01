import hashlib, http.client, json, tempfile, threading, unittest, uuid
from pathlib import Path
from cloud_backend import AuthHandler
from coze_local_backend import LocalServer
from memory_store import MemoryStore
from test_chat_history import FakeCoze

class CloudTests(unittest.TestCase):
    def test_auth_isolation_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = LocalServer(('127.0.0.1', 0), FakeCoze(), MemoryStore(Path(tmp)/'test.db'))
            server.RequestHandlerClass = AuthHandler
            server.accounts = {u: hashlib.sha256(t.encode()).hexdigest() for u,t in [('alice','a'),('bob','b')]}
            threading.Thread(target=server.serve_forever, daemon=True).start()
            def fetch(method, path, data=None, token='a'):
                c = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                c.request(method, path, json.dumps(data) if data else None, {'Authorization':'Bearer '+token, 'Content-Type':'application/json'})
                r=c.getresponse(); result=(r.status,json.loads(r.read())); c.close(); return result
            try:
                self.assertEqual(fetch('GET','/sessions',token='wrong')[0],401)
                sid=str(uuid.uuid4())
                body={'client_id':'bob','session_id':sid,'request_id':str(uuid.uuid4()),'message':'hello'}
                first=fetch('POST','/chat',body)
                self.assertEqual(first[0],200)
                self.assertEqual(fetch('POST','/chat',body),first)
                self.assertEqual(len(server.coze_client.calls),1)
                self.assertEqual(len(fetch('GET','/sessions?client_id=bob')[1]['sessions']),1)
                self.assertEqual(fetch('GET','/sessions?client_id=alice',token='b')[1]['sessions'],[])
                self.assertEqual(fetch('GET','/sessions/'+sid,token='b')[0],400)
                self.assertEqual(len(fetch('GET','/sessions/'+sid)[1]['messages']),2)
                self.assertEqual(fetch('POST','/memory/settings',{'client_id':'bob','enabled':True})[0],200)
                self.assertEqual(fetch('POST','/memories',{'client_id':'bob','content':'我喜欢散步','category':'偏好'})[0],201)
                self.assertEqual(fetch('GET','/memories',token='b')[1]['memories'],[])
                self.assertEqual(fetch('DELETE','/sessions/'+sid)[0],200)
            finally:
                server.shutdown(); server.server_close()
