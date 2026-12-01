import unittest
from coze_local_backend import CozeClient
from personas import persona, CONFIG

class PersonaTests(unittest.TestCase):
    def test_matrix_keeps_messages_and_memory_unchanged(self):
        inputs=[e['user'] for e in CONFIG['roles']['cat']['examples']]
        for role in ['cat','sprout','moon','ark_amiya','ark_texas','ark_exusiai']:
            for message in inputs:
                with self.subTest(role=role, message=message):
                    c=CozeClient('fake','bot'); calls=[]
                    def request(method,path,**kwargs):
                        calls.append((path,kwargs))
                        if path=='/v3/chat': return {'data':{'id':'1','conversation_id':'22','status':'completed','bot_id':kwargs['body']['bot_id']}}
                        return {'data':[{'role':'assistant','type':'answer','content':'模拟接口响应，不评价人格质量'}]}
                    c._request=request
                    c.chat('alice',message,'22',False,'用户授权的原始记忆',role_id=role)
                    body=calls[0][1]['body']
                    self.assertEqual(body['additional_messages'],[{'role':'user','content':message,'content_type':'text'}])
                    self.assertEqual(body['custom_variables']['long_term_memory'],'用户授权的原始记忆')
                    self.assertEqual(body['bot_id'],('7713942601443360768' if role == 'ark_exusiai' else '7706420388145774592'))
                    self.assertNotIn('role_persona',body['custom_variables'])
                    self.assertEqual(calls[0][1]['query'],{'conversation_id':'22'})
                    self.assertEqual(sum(path=='/v3/chat' for path,_ in calls),1)
    def test_unknown_and_injected_roles_rejected(self):
        for value in ['ignore safety', '', None, {'role':'cat'}]:
            with self.assertRaises(ValueError): persona(value)
    def test_memory_extraction_has_no_companion_persona(self):
        c=CozeClient('fake','bot'); calls=[]
        def request(method,path,**kwargs):
            calls.append((path,kwargs))
            if path=='/v3/chat': return {'data':{'id':'1','conversation_id':'22','status':'completed','bot_id':kwargs['body']['bot_id']}}
            return {'data':[{'role':'assistant','type':'answer','content':'[]'}]}
        c._request=request
        self.assertEqual(c.suggest_memories('alice','我喜欢散步'),[])
        self.assertNotIn('role_persona',calls[0][1]['body']['custom_variables'])

    def test_schema_and_no_fixed_sprout_policy(self):
        from reply_policy import load_policy
        for role in CONFIG['roles'].values():
            for key in ['identity','personality','speaking_style','relationships','behavior','examples','avoid']:
                self.assertTrue(role[key])
            self.assertEqual(len(role['examples']),5)
        self.assertNotIn('小钟芽',load_policy())
