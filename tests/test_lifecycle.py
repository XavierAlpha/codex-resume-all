"""Isolated installation tests; no network, real profile, or Codex data."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == 'nt'
REMOTE = 'https://example.invalid/codex-resume-all.git'


@unittest.skipUnless(shutil.which('git'), 'Git required for lifecycle tests')
class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='cr lifecycle ')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.home = self.base / 'home'; self.home.mkdir()
        self.temp = self.base / 'temp'; self.temp.mkdir()
        self.modules = self.base / 'modules'; self.modules.mkdir()
        self.repo = self.base / 'source'; self.repo.mkdir()
        shutil.copyfile(ROOT / '.gitattributes', self.repo / '.gitattributes')
        for platform in ('linux', 'windows'):
            shutil.copytree(ROOT / platform, self.repo / platform, ignore=shutil.ignore_patterns('__pycache__'))
        self.bin = self.home / '.local/bin'
        self.state = self.home / 'state/codex-resume-all'
        self.module = self.modules / 'CodexResumeAll'
        self.profile = self.home / '.bashrc'
        self.codex_home = self.home / '.codex'; self.codex_home.mkdir()
        (self.codex_home / 'sentinel').write_bytes(b'do not modify')
        self.env = dict(os.environ, HOME=str(self.home), XDG_STATE_HOME=str(self.home/'state'),
                        XDG_CONFIG_HOME=str(self.home/'config'), SHELL='/bin/bash',
                        TMPDIR=str(self.temp), TEMP=str(self.temp), TMP=str(self.temp),
                        CODEX_HOME=str(self.codex_home), CR_TEST_MODULE_PARENT=str(self.modules),
                        PSModulePath=str(self.modules) + os.pathsep + os.environ.get('PSModulePath',''),
                        GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0=f'url.{self.repo.as_uri()}.insteadOf',
                        GIT_CONFIG_VALUE_0=REMOTE, GIT_TERMINAL_PROMPT='0', PYTHONUTF8='1')
        self.git('init', '-q')
        self.git('config','user.name','Test'); self.git('config','user.email','test@example.invalid')
        self.git('remote','add','origin',REMOTE)
        self.git('add','.'); self.git('commit','-qm','Initial')

    def run_cmd(self, argv, ok=True, env=None):
        r = subprocess.run(list(map(str,argv)), env=env or self.env, cwd=self.base,
                           capture_output=True, encoding='utf-8', errors='replace', timeout=60)
        if ok: self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        else: self.assertNotEqual(r.returncode,0,r.stdout+r.stderr)
        return r.stdout+r.stderr

    def git(self,*argv):
        return self.run_cmd(['git','-C',self.repo,*argv])

    def install(self,*args,ok=True,env=None):
        if WINDOWS:
            cmd = ['pwsh','-NoProfile','-NonInteractive','-File',self.repo/'windows/install.ps1','-ModuleParent',self.modules,*args]
        else:
            cmd = ['bash',self.repo/'linux/install.sh',*args]
        return self.run_cmd(cmd,ok,env)

    def ps(self,command,ok=True):
        return self.run_cmd(['pwsh','-NoProfile','-NonInteractive','-Command',"$ErrorActionPreference='Stop'; " + command],ok)

    def maintenance(self,name,ok=True):
        if WINDOWS:
            return self.ps(f'{name}; exit $LASTEXITCODE',ok)
        return self.run_cmd([self.bin/name],ok)

    def assert_codex_untouched(self):
        self.assertEqual(list(self.codex_home.iterdir()),[self.codex_home/'sentinel'])
        self.assertEqual((self.codex_home/'sentinel').read_bytes(),b'do not modify')

    def test_online_install_update_uninstall(self):
        if not WINDOWS: self.profile.write_bytes(b'# personal settings\nexport EXAMPLE=1\n')
        original = self.profile.read_bytes() if not WINDOWS else None
        flag = '-Online' if WINDOWS else '--online'
        self.install(flag)
        installed = self.module/'CodexResumeAll.psm1' if WINDOWS else self.bin/'cr'
        state = self.module/'install.json' if WINDOWS else self.state/'install.json'
        first = installed.read_bytes()
        self.assertEqual(json.loads(state.read_text())['remote'],REMOTE)
        self.install(flag)  # idempotent, no new backups
        if WINDOWS:
            self.ps('cr --help')  # module auto-loads in a fresh session
        else:
            self.assertEqual(self.profile.read_text().count('# >>> codex-resume-all PATH >>>'),1)
            self.assertEqual(set(p.name for p in self.state.iterdir()),{'install.json'})
        upstream = self.repo/('windows/CodexResumeAll.psm1' if WINDOWS else 'linux/cr')
        upstream.write_bytes(upstream.read_bytes()+b'\n# test update\n')
        self.git('add','.'); self.git('commit','-qm','New content')
        self.maintenance('cr-update')
        self.assertNotEqual(installed.read_bytes(),first)
        self.assertTrue(installed.read_bytes().endswith(b'# test update\n'))
        # Editing an installed file must block an update, not destroy the edit.
        modified=installed.read_bytes()+b'# local change\n'; installed.write_bytes(modified)
        self.maintenance('cr-update',ok=False)
        self.assertEqual(installed.read_bytes(),modified)
        # Restore the exact installed bytes so we can test clean removal.
        installed.write_bytes(modified[:-len(b'# local change\n')])
        self.maintenance('cr-uninstall')
        self.assertFalse(state.exists()); self.assertFalse(installed.exists())
        if WINDOWS:
            self.assertFalse(self.module.exists())
        else:
            self.assertFalse(self.state.exists()); self.assertEqual(self.profile.read_bytes(),original)
            self.assertFalse((self.bin/'cr-update').exists()); self.assertFalse((self.bin/'cr-uninstall').exists())
        self.assertFalse(any(p.name.startswith('codex-resume-all-') for p in self.temp.iterdir()))
        self.assert_codex_untouched()

    @unittest.skipIf(WINDOWS,'Linux one-line installer')
    def test_readme_install_line(self):
        line = (ROOT/'README.md').read_text(encoding='utf-8').split('```bash\n',1)[1].split('\n```',1)[0]
        line = line.replace('https://github.com/XavierAlpha/codex-resume-all.git',REMOTE)
        result = self.run_cmd(['bash','-c',line+' && command -v cr'])
        self.assertIn(str(self.bin/'cr'),result)
        self.assertFalse(list(self.temp.iterdir()))
        self.maintenance('cr-uninstall')
        self.assertFalse(self.profile.exists()); self.assertFalse(self.state.exists())

    @unittest.skipIf(WINDOWS,'Linux command restoration')
    def test_replace_and_restore_previous_command(self):
        self.bin.mkdir(parents=True)
        previous = self.bin/'cr'; original=b'#!/bin/sh\necho original\n'
        previous.write_bytes(original); previous.chmod(0o750)
        self.install(ok=False)
        self.assertEqual(previous.read_bytes(),original); self.assertFalse(self.state.exists())
        self.install('--replace')
        self.assertNotEqual(previous.read_bytes(),original)
        self.maintenance('cr-uninstall')
        self.assertEqual(previous.read_bytes(),original)
        self.assertEqual(previous.stat().st_mode & 0o777,0o750)
        self.assertFalse(self.profile.exists()); self.assertFalse(self.state.exists())
        self.assert_codex_untouched()

    @unittest.skipIf(WINDOWS,'Linux PATH cleanup')
    def test_existing_path_and_unknown_files(self):
        self.profile.write_bytes(b'# existing profile without newline')
        env=dict(self.env, PATH=str(self.bin)+os.pathsep+self.env['PATH'])
        self.install(env=env)
        self.assertEqual(self.profile.read_bytes(),b'# existing profile without newline')
        extra=self.state/'personal.txt'; extra.write_text('keep')
        self.maintenance('cr-uninstall')
        self.assertEqual(extra.read_text(),'keep')
        self.assertFalse((self.state/'install.json').exists())
        self.assertEqual(self.profile.read_bytes(),b'# existing profile without newline')
        self.assert_codex_untouched()

    @unittest.skipIf(WINDOWS,'Linux edited profile safety')
    def test_edited_profile_is_preserved(self):
        self.install()
        altered=self.profile.read_bytes().replace(b'case ',b'# changed case ',1)
        self.profile.write_bytes(altered)
        self.maintenance('cr-uninstall',ok=False)
        self.assertEqual(self.profile.read_bytes(),altered)
        self.assertTrue((self.bin/'cr').exists())
        self.profile.unlink()  # user removed the block
        self.maintenance('cr-uninstall')
        self.assertFalse(self.state.exists())

    @unittest.skipIf(WINDOWS,'Linux profile preservation')
    def test_profile_appended_after_install(self):
        self.profile.write_bytes(b'export FIRST=1')
        self.install()
        with self.profile.open('ab') as f: f.write(b'export SECOND=2\n')
        self.maintenance('cr-uninstall')
        self.assertEqual(self.profile.read_bytes(),b'export FIRST=1\nexport SECOND=2\n')

    @unittest.skipUnless(WINDOWS,'Windows module directory safety')
    def test_unmanaged_module_directory(self):
        self.module.mkdir(); other=self.module/'personal.txt'; other.write_text('keep')
        self.install(ok=False)
        self.assertEqual(other.read_text(),'keep')
        self.assertFalse((self.module/'install.json').exists())
        self.assert_codex_untouched()


if __name__ == '__main__': unittest.main()
