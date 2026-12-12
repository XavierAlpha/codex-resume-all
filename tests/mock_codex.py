#!/usr/bin/env python3
"""Fake app-server: only synthetic data; never accesses real Codex files."""
import json
import os
import sys
import time


def log(value):
    with open(os.environ['CR_TEST_LOG'], 'a', encoding='utf-8') as f:
        f.write(json.dumps(value, ensure_ascii=False) + '\n')


def emit(value):
    print(json.dumps(value, ensure_ascii=True), flush=True)


if sys.argv[1:] == ['--version']:
    print('mock codex'); sys.exit(0)
if 'resume' in sys.argv[1:]:
    log({'resume': sys.argv[1:]}); sys.exit(0)
if sys.argv[1:] != ['app-server', '--listen', 'stdio://']:
    sys.exit(2)
mode = os.environ.get('CR_TEST_MODE', '')
cwd = os.environ['CR_TEST_CWD']
for line in sys.stdin:
    msg = json.loads(line); log(msg)
    method = msg.get('method'); i = msg.get('id'); p = msg.get('params', {})
    if method == 'initialized' or method is None:
        continue
    if method == 'initialize':
        assert p['clientInfo']['name'] == 'codex-resume-all' and isinstance(p['clientInfo']['version'], str)
        emit({'id': i, 'result': {}})
        continue
    if method == 'thread/unarchive':
        emit({'id': i, 'result': {}}); continue
    assert method == 'thread/list'
    assert isinstance(p['currentAccountOnly'], bool) and p['modelProviders'] == []
    assert p['sortKey'] == 'updated_at' and p['sortDirection'] == 'desc'
    if mode == 'timeout':
        time.sleep(20); continue
    if mode == 'disconnect':
        sys.exit(7)
    if mode == 'error':
        emit({'id': i, 'error': {'code': -32602, 'message': 'Unsupported source kind'}}); continue
    if mode == 'invalid-json':
        print('not-json', flush=True); continue
    emit({'method': 'thread/list-progress', 'params': {}})
    def row(id_, ts, provider, source, title, directory=cwd):
        return dict(id=id_, updatedAt=ts, modelProvider=provider, source=source, cwd=directory, name=title)
    active = [row('t-new', 1700000030, 'custom', 'cli', '中文 session'),
              row('t-sub', 1700000020, 'openai', {'subAgent': 'review'}, 'Subagent'),
              row('t-old', 1700000010, 'openai', 'vscode', 'Old', os.path.join(cwd, 'other'))]
    archived = [row('t-archived', 1700000040, 'openai', 'exec', 'Archived')]
    rows = archived if p['archived'] else active
    if p.get('sourceKinds') == ['cli', 'vscode']:
        rows = [r for r in rows if r['source'] in ('cli', 'vscode')]
    if 'cwd' in p:
        rows = [r for r in rows if r['cwd'] == p['cwd']]
    if mode == 'empty': rows = []
    if mode == 'bad-id': rows = [row('--invalid', 1700000000, 'openai', 'cli', 'Bad ID')]
    if mode == 'bad-response':
        emit({'id': i, 'result': {'data': rows}}); continue
    if mode == 'repeat-cursor':
        emit({'id': i, 'result': {'data': [], 'nextCursor': 'loop'}}); continue
    cursor = int(p.get('cursor', 0)); page_size = min(p['limit'], 1)
    chunk = rows[cursor:cursor+page_size]
    end = cursor+page_size
    emit({'id': i, 'result': {'data': chunk, 'nextCursor': str(end) if end < len(rows) else None}})
