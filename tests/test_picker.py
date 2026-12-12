"""End-to-end CLI tests with a fake Codex app server and fake fzf."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == 'nt'


class PickerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='cr test ')
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name).resolve()
        self.bin = self.cwd / 'bin'; self.bin.mkdir()
        self.log = self.cwd / 'requests.jsonl'
        self.env = dict(os.environ, CR_TEST_CWD=str(self.cwd), CR_TEST_LOG=str(self.log),
                        PATH=str(self.bin) + os.pathsep + os.environ['PATH'], PYTHONUTF8='1')
        for name in ('codex', 'fzf'):
            mock = ROOT / 'tests' / f'mock_{name}.py'
            if WINDOWS:
                cmd = self.bin / (name + '.cmd')
                cmd.write_text(f'@echo off\r\n"{sys.executable}" "{mock}" %*\r\n', encoding='utf-8')
            else:
                shutil.copyfile(mock, self.bin / name); (self.bin / name).chmod(0o755)

    def run_cr(self, *args, mode='', fzf='', app=False):
        if self.log.exists(): self.log.unlink()
        env = dict(self.env, CR_TEST_MODE=mode, CR_TEST_FZF=fzf, CR_TEST_ARGS=json.dumps(args), CR_TEST_APP='1' if app else '0')
        command = ['pwsh', '-NoProfile', '-NonInteractive', '-File', str(ROOT/'tests/run.ps1')] if WINDOWS else [sys.executable, str(ROOT/'linux/cr'), *args]
        result = subprocess.run(command, cwd=self.cwd, env=env, capture_output=True, encoding='utf-8', timeout=25)
        if self.log.exists():
            self.requests = [json.loads(line) for line in self.log.read_text(encoding='utf-8-sig').splitlines() if line]
        else: self.requests = []
        return result

    def calls(self, method):
        return [r['params'] for r in self.requests if r.get('method') == method]

    def assert_ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_all_sources_providers_archive_pagination(self):
        r = self.run_cr('--all', '--json'); self.assert_ok(r)
        rows = json.loads(r.stdout)
        self.assertEqual([t['id'] for t in rows], ['t-archived','t-new','t-sub','t-old'])
        self.assertEqual(rows[1]['title'], '中文 session')
        calls = self.calls('thread/list')
        self.assertGreaterEqual(len(calls), 4)
        self.assertEqual({q['archived'] for q in calls}, {True, False})
        for q in calls:
            self.assertEqual(q['modelProviders'], [])
            self.assertEqual(len(q['sourceKinds']), 10)
            self.assertFalse(q['currentAccountOnly']); self.assertTrue(q['useStateDbOnly'])
            self.assertNotIn('cwd', q)
        self.assertFalse(self.calls('thread/unarchive'))
        self.assertFalse(any('resume' in req for req in self.requests))

    def test_current_directory(self):
        r = self.run_cr('--json'); self.assert_ok(r)
        self.assertEqual([x['id'] for x in json.loads(r.stdout)], ['t-archived','t-new','t-sub'])
        self.assertTrue(all(q['cwd'] == str(self.cwd) for q in self.calls('thread/list')))

    def test_filters_and_scan(self):
        r = self.run_cr('--all','--json','--active','--interactive-only','--current-account','--scan'); self.assert_ok(r)
        self.assertEqual([x['id'] for x in json.loads(r.stdout)], ['t-new','t-old'])
        for q in self.calls('thread/list'):
            self.assertFalse(q['archived']); self.assertTrue(q['currentAccountOnly']); self.assertFalse(q['useStateDbOnly'])
            self.assertEqual(q['sourceKinds'], ['cli','vscode'])

    def test_last_resume_and_unarchive(self):
        r = self.run_cr('--all','--last'); self.assert_ok(r)
        self.assertEqual(self.calls('thread/unarchive'), [{'threadId':'t-archived'}])
        self.assertEqual(self.requests[-1]['resume'], ['-C', str(self.cwd), 'resume', 't-archived'])

    def test_native_cwd_active(self):
        r = self.run_cr('--active','--last','--native-cwd'); self.assert_ok(r)
        self.assertFalse(self.calls('thread/unarchive'))
        self.assertEqual(self.requests[-1]['resume'], ['resume','t-new'])

    def test_list_is_read_only(self):
        r = self.run_cr('--all','--list','--last'); self.assert_ok(r)
        self.assertIn('t-archived', r.stdout); self.assertNotIn('t-new', r.stdout)
        self.assertFalse(self.calls('thread/unarchive'))

    def test_empty(self):
        r = self.run_cr('--all','--json',mode='empty'); self.assert_ok(r); self.assertEqual(json.loads(r.stdout), [])
        r = self.run_cr('--last',mode='empty'); self.assertNotEqual(r.returncode,0)
        self.assertIn('No matching sessions',r.stdout+r.stderr)

    def test_picker_and_cancel(self):
        r = self.run_cr('--all',fzf='cancel'); self.assert_ok(r)
        self.assertFalse(self.calls('thread/unarchive'))
        r = self.run_cr('--all'); self.assert_ok(r)
        self.assertEqual(self.requests[-1]['resume'][-1],'t-archived')

    def test_bad_selection(self):
        r = self.run_cr('--all',fzf='bad'); self.assertNotEqual(r.returncode,0)
        self.assertIn('Invalid selection',r.stdout+r.stderr)
        self.assertFalse(self.calls('thread/unarchive'))

    def test_errors(self):
        for mode, expected in [('error','Unsupported source kind'),('repeat-cursor','pagination cursor'),
                               ('bad-id','Unexpected thread ID'),('bad-response','Unexpected thread/list'),
                               ('invalid-json','Invalid JSON'),('disconnect','disconnected')]:
            with self.subTest(mode=mode):
                r = self.run_cr('--all','--json',mode=mode)
                self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
                self.assertIn(expected,r.stdout+r.stderr)
                self.assertFalse(self.calls('thread/unarchive'))

    def test_timeout(self):
        r = self.run_cr('--all','--json','--timeout','1',mode='timeout')
        self.assertNotEqual(r.returncode,0); self.assertIn('timed out',r.stdout+r.stderr)

    def test_conflicting_flags(self):
        r = self.run_cr('--archived','--active'); self.assertNotEqual(r.returncode,0)
        self.assertFalse(self.requests)

    @unittest.skipUnless(WINDOWS, 'Windows only')
    def test_app_direct(self):
        r = self.run_cr('--all','--last',app=True); self.assert_ok(r)
        self.assertEqual(self.requests[-1], {'app':'codex://threads/t-archived'})
        self.assertFalse(any('resume' in req for req in self.requests))


if __name__ == '__main__': unittest.main()
