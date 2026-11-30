import sqlite3, sys
from pathlib import Path
source, target = map(Path, sys.argv[1:3])
if target.exists():
    raise SystemExit('Backup destination already exists')
with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
    src.backup(dst)
print('Backup completed')
