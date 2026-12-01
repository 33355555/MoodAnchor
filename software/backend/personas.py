"""Trusted, allowlisted per-turn persona configuration. Never stored as user memory."""
import json
from pathlib import Path
CONFIG = json.loads(Path(__file__).with_name('personas.json').read_text(encoding='utf-8-sig'))

def persona(role_id):
    if not isinstance(role_id, str) or role_id not in CONFIG['roles']:
        raise ValueError('未知陪伴形象 role_id')
    role = CONFIG['roles'][role_id]
    return {'role_id': role_id, 'role_name': role['name'],
            'role_persona': CONFIG['shared'] + '\n当前角色：' + role['name'] + '。' + json.dumps(role, ensure_ascii=False)}

PERSONA_VERSION = CONFIG["version"]
