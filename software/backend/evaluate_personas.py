"""Real Coze-only evaluation. New conversation for each role; never uses production SQLite."""
import argparse,json,os,uuid
from pathlib import Path
from coze_local_backend import CozeClient
from personas import CONFIG,PERSONA_VERSION
p=argparse.ArgumentParser();p.add_argument('--run',action='store_true');p.add_argument('--out',default='private-persona-evaluation.json');a=p.parse_args()
if not a.run: raise SystemExit('Use --run to authorize 30 real Coze generations; no simulated responses.')
if not os.getenv('COZE_API_TOKEN') or not os.getenv('COZE_BOT_ID'): raise SystemExit('NOT RUN: COZE_API_TOKEN / COZE_BOT_ID unavailable. No reply generated.')
out=Path(a.out)
if out.exists(): raise SystemExit('Refuse to overwrite existing evaluation')
c=CozeClient(os.environ['COZE_API_TOKEN'],os.environ['COZE_BOT_ID']);results=[]
for role in CONFIG['roles']:
 conversation=None
 user_id="evaluation_"+role+"_"+uuid.uuid4().hex
 for example in CONFIG['roles'][role]['examples']:
  question=example['user']
  try:
   result=c.chat(user_id,question,conversation,conversation is None,'测试用户未保存长期记忆；不得编造。',role_id=role)
   conversation=result['conversation_id']
   results.append({'role_id':role,'question':question,'actual_reply':result['reply'],'actual_bot_id':result['bot_id'],'conversation_id':conversation,'source':'real_coze'})
  except Exception as e:
   results.append({'role_id':role,'question':question,'error_type':type(e).__name__});break
  out.write_text(json.dumps({'persona_version':PERSONA_VERSION,'results':results},ensure_ascii=False,indent=2),encoding='utf-8')
print('Real results saved privately:',out)
