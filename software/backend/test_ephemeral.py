import unittest,tempfile,threading,http.client,json,uuid
from pathlib import Path
from coze_local_backend import LocalServer
from memory_store import MemoryStore
from test_chat_history import FakeCoze
class EphemeralTests(unittest.TestCase):
 def test_no_history_memory_and_context(self):
  with tempfile.TemporaryDirectory() as tmp:
   server=LocalServer(('127.0.0.1',0),FakeCoze(),MemoryStore(Path(tmp)/'test.db'));threading.Thread(target=server.serve_forever,daemon=True).start()
   sid=str(uuid.uuid4())
   def chat(role):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port);c.request('POST','/chat',json.dumps({'client_id':'test','session_id':sid,'message':'我喜欢散步','role_id':role,'ephemeral':True}));r=c.getresponse();self.assertEqual(r.status,200);r.read();c.close()
   try:
    chat('cat');chat('cat');self.assertIsNotNone(server.coze_client.calls[-1][2]);chat('ark_exusiai');self.assertIsNone(server.coze_client.calls[-1][2])
    self.assertEqual(server.history_store.list_sessions('test'),[])
    self.assertEqual(server.memory_store.list_candidates('test'),[])
    self.assertEqual(server.memory_store.list('test'),[])
   finally:server.shutdown();server.server_close()
