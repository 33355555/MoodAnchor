import unittest,tempfile,uuid,sqlite3
from pathlib import Path
from chat_history_store import ChatHistoryStore
class HistoryIdentityTests(unittest.TestCase):
 def test_mixed_roles_restart_and_legacy(self):
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'test.db';h=ChatHistoryStore(path);sid=str(uuid.uuid4());h.ensure_session('u',sid)
   h.append('u',sid,'assistant','legacy')
   h.append('u',sid,'assistant','exusiai',role_id='ark_exusiai',bot_id='7713942601443360768')
   h.append('u',sid,'assistant','cat',role_id='cat',bot_id='7706420388145774592')
   h=ChatHistoryStore(path);r=h.get_session('u',sid)
   self.assertEqual([m['role_id'] for m in r['messages']],[None,'ark_exusiai','cat'])
   self.assertEqual(r['role_id'],'cat')
   self.assertEqual(len(list(Path(t).glob('*.bak'))),1)
 def test_long_history_twenty_reads(self):
  with tempfile.TemporaryDirectory() as t:
   h=ChatHistoryStore(Path(t)/'test.db');sid=str(uuid.uuid4());h.ensure_session('u',sid)
   for i in range(100):h.append('u',sid,'assistant','文本'*1000,role_id='cat')
   for i in range(20):self.assertEqual(len(h.get_session('u',sid)['messages']),100)
 def test_get_query_failure_returns_json_then_recovers(self):
  import threading,http.client,json
  from unittest.mock import patch
  from coze_local_backend import LocalServer
  from memory_store import MemoryStore
  from test_chat_history import FakeCoze
  with tempfile.TemporaryDirectory() as t:
   server=LocalServer(('127.0.0.1',0),FakeCoze(),MemoryStore(Path(t)/'test.db'))
   threading.Thread(target=server.serve_forever,daemon=True).start()
   def get():
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5);c.request('GET','/sessions?client_id=u');r=c.getresponse();b=r.read();self.assertEqual(len(b),int(r.getheader('Content-Length')));code=r.status;c.close();return code,json.loads(b)
   try:
    with patch.object(server.history_store,'list_sessions',side_effect=sqlite3.OperationalError('synthetic lock')):
     self.assertEqual(get()[0],503)
    for i in range(20):self.assertEqual(get(),(200,{'sessions':[]}))
   finally:server.shutdown();server.server_close()
