import tempfile,uuid,unittest,os
from pathlib import Path
from unittest.mock import patch
from bot_routes import bot_for
from chat_history_store import ChatHistoryStore
from memory_store import MemoryValidationError
from coze_local_backend import CozeClient,CozeApiError
class BotRoutingTests(unittest.TestCase):
 def test_dual_routes_and_unknown(self):
  for role in ['cat','sprout','moon','ark_amiya','ark_texas']:
   self.assertEqual(bot_for(role),'7706420388145774592')
  self.assertEqual(bot_for('ark_exusiai'),'7713942601443360768')
  for value in ['unknown',None,'',{'bot_id':'evil'}]:
   with self.assertRaises(ValueError):bot_for(value)
 def test_failed_exusiai_has_no_fallback(self):
  calls=[];c=CozeClient('fake','extractor')
  def fail(method,path,**kw):
   calls.append(kw['body']['bot_id']);raise CozeApiError('synthetic upstream failure')
  c._request=fail
  with self.assertRaises(CozeApiError):c.chat('a','hello',None,True,role_id='ark_exusiai')
  self.assertEqual(calls,['7713942601443360768'])
 def test_role_and_bot_revision_isolation(self):
  with tempfile.TemporaryDirectory() as t:
   h=ChatHistoryStore(Path(t)/'test.db');sid=str(uuid.uuid4());h.ensure_session('a',sid)
   h.append('a',sid,'user','hello')
   h.set_role_conversation('a',sid,'cat','100','200')
   self.assertEqual(h.role_conversation('a',sid,'cat','100'),'200')
   self.assertIsNone(h.role_conversation('a',sid,'moon','101'))
   self.assertIsNone(h.role_conversation('a',sid,'cat','102'))
   with self.assertRaises(MemoryValidationError):h.role_conversation('b',sid,'cat','100')
   self.assertEqual(len(h.get_session('a',sid)['messages']),1)
   self.assertTrue(h.delete_session('a',sid))
 def test_upstream_bot_mismatch_rejected(self):
  c=CozeClient('fake','extractor');c._request=lambda *a,**kw:{'data':{'id':'1','conversation_id':'2','bot_id':'wrong','status':'completed'}}
  with self.assertRaises(CozeApiError):c.chat('test','hello',None,True,role_id='cat')

 def test_blank_exusiai_configuration_rejected(self):
  with patch.dict(os.environ,{'COZE_BOT_EXUSIAI':''}):
   with self.assertRaises(ValueError):bot_for('ark_exusiai')
 def test_role_switch_and_new_session(self):
  with tempfile.TemporaryDirectory() as t:
   h=ChatHistoryStore(Path(t)/'test.db');sid=str(uuid.uuid4());h.ensure_session('a',sid)
   ex=bot_for('ark_exusiai');cat=bot_for('cat')
   h.set_role_conversation('a',sid,'ark_exusiai',ex,'111')
   self.assertIsNone(h.role_conversation('a',sid,'cat',cat))
   h.set_role_conversation('a',sid,'cat',cat,'222')
   self.assertEqual(h.role_conversation('a',sid,'ark_exusiai',ex),'111')
   new=str(uuid.uuid4());h.ensure_session('a',new)
   self.assertIsNone(h.role_conversation('a',new,'ark_exusiai',ex))
