"""Versioned Coze custom-variable policy; contains no user data."""
import json
from pathlib import Path

def load_policy():
    policy = json.loads(Path(__file__).with_name('reply_policy.json').read_text(encoding='utf-8-sig'))
    return '\n'.join([policy['role'], *policy['support'], policy['memory'], policy['safety']])
