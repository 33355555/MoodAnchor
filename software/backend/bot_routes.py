"""Server-only routing; environment overrides are explicit, including invalid blank values."""
import json, os
from pathlib import Path

def load_routes():
    config = json.loads(Path(os.getenv('COZE_ROUTES_FILE', Path(__file__).with_name('bot_routes.json'))).read_text(encoding='utf-8-sig'))
    bots = {key: os.getenv('COZE_BOT_'+key.upper(), value).strip() for key,value in config['bots'].items()}
    if not bots.get('default') or not bots.get('exusiai'):
        raise ValueError('默认或能天使 Bot ID 缺失；禁止回退')
    if any(not value.isdecimal() for value in bots.values()):
        raise ValueError('Bot ID 必须为数字')
    if bots['default'] == bots['exusiai']:
        raise ValueError('能天使 Bot 必须与默认 Bot 不同')
    routes = {role: bots[target] for role,target in config['roles'].items()}
    if routes.get('ark_exusiai') != bots['exusiai']:
        raise ValueError('能天使角色映射错误')
    return routes

def bot_for(role_id):
    routes=load_routes()
    if not isinstance(role_id,str) or role_id not in routes:
        raise ValueError('未知陪伴形象 role_id')
    return routes[role_id]

DEFAULT_BOT_ID='7706420388145774592'
EXUSIAI_BOT_ID='7713942601443360768'
ROLES=('cat','sprout','moon','ark_amiya','ark_texas','ark_exusiai')
