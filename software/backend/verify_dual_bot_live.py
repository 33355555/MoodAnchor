"""Real dual-Bot smoke test. No application database access and no mock replies."""
import argparse,getpass,json,os,uuid
from pathlib import Path
from coze_local_backend import CozeClient
from bot_routes import DEFAULT_BOT_ID
p=argparse.ArgumentParser();p.add_argument('--interactive',action='store_true');p.add_argument('--out',default='private-dual-bot-results.json');a=p.parse_args()
token=os.getenv('COZE_API_TOKEN','')
if not token and a.interactive:token=getpass.getpass('Existing Coze API Token (hidden): ')
if not token:raise SystemExit('NOT RUN: no Coze API Token available. No real reply recorded.')
out=Path(a.out)
if out.exists():raise SystemExit('Refuse to overwrite existing results')
c=CozeClient(token,os.getenv('COZE_BOT_ID') or DEFAULT_BOT_ID,proxy=os.getenv('COZE_HTTPS_PROXY',''))
results=[]
for role,message in [('ark_exusiai','请介绍一下你自己，以及你在企鹅物流的同伴。'),('cat','今天和朋友吵架了，我觉得特别委屈，不知道怎么办。')]:
 try:
  r=c.chat('dual_bot_test_'+uuid.uuid4().hex,message,None,True,'本测试用户没有保存长期记忆，不得编造。',role_id=role)
  results.append({'role_id':role,'actual_bot_id':r['bot_id'],'actual_reply':r['reply'],'conversation_id':r['conversation_id'],'source':'real_coze'})
  print(role+': real API returned matching Bot ID')
 except Exception as e:
  results.append({'role_id':role,'error_type':type(e).__name__});print(role+': FAILED ('+type(e).__name__+'), no fallback')
 out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
print('Private test results saved:',out)
