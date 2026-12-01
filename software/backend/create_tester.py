"""Generate a high entropy tester credential. Keep stdout private."""
import argparse, hashlib, json, secrets
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument('user')
p.add_argument('--file', default='secrets/accounts.json')
a = p.parse_args()
f = Path(a.file)
f.parent.mkdir(parents=True, exist_ok=True)
users = json.loads(f.read_text()) if f.exists() else {}
token = secrets.token_urlsafe(32)
users[a.user] = hashlib.sha256(token.encode()).hexdigest()
f.write_text(json.dumps(users, indent=2))
print('User:', a.user)
print('Credential (shown once):', token)
print('Restart backend after adding or rotating credentials.')
