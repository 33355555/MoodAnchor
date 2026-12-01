"""Authenticated deployment adapter; local backend remains available for development."""
import hashlib
import hmac
import json
import os
import sqlite3
from contextlib import closing
import uuid
from pathlib import Path
from coze_local_backend import Handler, LocalServer, CozeClient
from memory_store import MemoryStore, MemoryValidationError

class AuthHandler(Handler):
    def parse_request(self):
        if not super().parse_request():
            return False
        if self.path == '/health':
            return True
        token = self.headers.get('Authorization', '').removeprefix('Bearer ')
        digest = hashlib.sha256(token.encode()).hexdigest()
        self.identity = next((user for user, value in self.server.accounts.items()
                              if hmac.compare_digest(digest, value)), None)
        if not self.identity:
            self._reply(401, {'detail': '需要有效的独立测试凭据'})
            return False
        return True

    def _client_from_query(self):
        return self.identity

    def _read_json(self):
        if hasattr(self, '_cached_body'):
            return self._cached_body
        data = super()._read_json()
        data['client_id'] = self.identity
        # Cloud sessions must be owned locally; never accept external Coze IDs.
        data.pop('conversation_id', None)
        if self.path == '/chat' and not data.get('session_id'):
            raise MemoryValidationError('需要 session_id')
        return data

    def do_POST(self):
        if self.path != '/chat':
            return super().do_POST()
        try:
            data = self._read_json()
            request_id = str(uuid.UUID(data.get('request_id', '')))
        except (ValueError, TypeError, AttributeError):
            self._reply(400, {'detail': '需要有效 request_id'})
            return
        if data.get('ephemeral') is True:
            self._cached_body = data
            return super().do_POST()  # Do not persist request/reply payloads for temporary chat.
        fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        with closing(sqlite3.connect(self.server.memory_store.path, timeout=10)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS requests (user TEXT, id TEXT, fingerprint TEXT, status INTEGER, payload TEXT, PRIMARY KEY(user,id))')
            row = db.execute('SELECT fingerprint,status,payload FROM requests WHERE user=? AND id=?', (self.identity, request_id)).fetchone()
            if row:
                if row[0] != fingerprint:
                    self._reply(409, {'detail': 'request_id 已用于其他内容'})
                elif row[1] is None:
                    self._reply(409, {'detail': '请求仍在处理或结果未确定，请先恢复历史；不要重复发送'})
                else:
                    self._reply(row[1], json.loads(row[2]))
                return
            db.execute('INSERT INTO requests(user,id,fingerprint) VALUES(?,?,?)', (self.identity, request_id, fingerprint))
        self._request_record = request_id
        self._cached_body = data
        super().do_POST()

    def _reply(self, status, payload):
        request_id = getattr(self, '_request_record', None)
        if request_id:
            with closing(sqlite3.connect(self.server.memory_store.path, timeout=10)) as db, db:
                db.execute('UPDATE requests SET status=?,payload=? WHERE user=? AND id=?',
                           (status, json.dumps(payload), self.identity, request_id))
            self._request_record = None
        # Never return upstream error content to remote clients.
        if status >= 500:
            payload = {'detail': '服务暂时不可用，请恢复历史确认结果后再操作'}
        super()._reply(status, payload)

    def log_message(self, *args):
        pass

def main():
    accounts = json.loads(Path(os.environ['MOODANCHOR_ACCOUNTS_FILE']).read_text())
    if not accounts or any(len(v) != 64 for v in accounts.values()):
        raise ValueError('账户文件必须包含用户与 SHA-256 凭据摘要')
    server = LocalServer(('0.0.0.0', 6006), CozeClient(os.environ['COZE_API_TOKEN'], os.environ['COZE_BOT_ID']),
                         MemoryStore(Path(os.environ.get('MOODANCHOR_DB', '/data/moodanchor.sqlite3'))))
    server.RequestHandlerClass = AuthHandler
    server.accounts = accounts
    server.serve_forever()

if __name__ == '__main__':
    main()
