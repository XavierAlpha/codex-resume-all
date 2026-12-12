#!/usr/bin/env python3
# Managed by codex-resume-all
"""Install, update and uninstall only this utility's user-local files."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

HOME = Path.home()
BIN = HOME / '.local/bin'
def xdg(name, default):
    p = Path(os.environ.get(name) or default)
    return p if p.is_absolute() else Path(default)

ROOT = xdg('XDG_STATE_HOME', HOME / '.local/state') / 'codex-resume-all'
STATE = ROOT / 'install.json'
NAMES = ('cr', 'cr-update', 'cr-uninstall')
BEGIN = '# >>> codex-resume-all PATH >>>'
END = '# <<< codex-resume-all PATH <<<'

class Error(Exception):
    pass

def digest(data):
    return hashlib.sha256(data).hexdigest()

def snapshot(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise Error(f'Refusing to change a symlink or non-file: {path}')
    if not path.exists():
        return None
    return path.read_bytes(), stat.S_IMODE(path.stat().st_mode)

def write(path, value):
    if value is None:
        if path.exists():
            path.unlink()
        return
    data, mode = value
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def apply(changes):
    before = {p: snapshot(p) for p in changes}
    done = []
    try:
        for p, value in changes.items():
            if before[p] != value:
                write(p, value)
                done.append(p)
    except BaseException:
        for p in reversed(done):
            try:
                write(p, before[p])
            except OSError as e:
                print(f'Rollback failed for {p}: {e}', file=sys.stderr)
        raise

def valid_remote(url):
    try:
        if not isinstance(url, str):
            raise ValueError()
        u = urlsplit(url)
        ok = (u.scheme == 'https' and bool(u.hostname) and bool(u.path.strip('/'))
              and not (u.username or u.password or u.query or u.fragment)
              and not any(c.isspace() or ord(c) < 32 for c in url))
    except (ValueError, TypeError):
        ok = False
    if not ok:
        raise Error('Online updates require a plain HTTPS repository URL (no credentials).')
    return url

def git(*args, **kwargs):
    if not shutil.which('git'):
        raise Error('Git is required for online installation/update.')
    r = subprocess.run(['git', *map(str, args)], **kwargs)
    if r.returncode:
        raise Error('Git failed; check the repository URL, network and Git configuration.')
    return r

def load(required=False):
    if ROOT.is_symlink() or (ROOT.exists() and not ROOT.is_dir()):
        raise Error(f'Invalid installation directory: {ROOT}')
    value = snapshot(STATE)
    if value is None:
        if required:
            raise Error('No recorded installation. Run the installer again.')
        if ROOT.exists() and any(ROOT.iterdir()):
            raise Error(f'Unrecognized files in {ROOT}; move them aside before installing.')
        return None
    try:
        s = json.loads(value[0])
        if (not isinstance(s, dict) or s['schema'] != 1
                or not isinstance(s['hashes'], dict) or set(s['hashes']) != set(NAMES)
                or not isinstance(s['backups'], dict) or not set(s['backups']).issubset(NAMES)
                or not all(isinstance(h, str) and re.fullmatch(r'[0-9a-f]{64}', h)
                           for h in [*s['hashes'].values(), *s['backups'].values()])):
            raise ValueError()
        p = s['profile']
        if p is not None and (not isinstance(p, dict) or not isinstance(p.get('path'), str)
                              or not Path(p['path']).is_absolute()
                              or not isinstance(p.get('block'), str)
                              or BEGIN not in p['block'] or END not in p['block']
                              or not isinstance(p.get('created'), bool)):
            raise ValueError()
        if s['remote'] is not None:
            valid_remote(s['remote'])
        return s
    except (KeyError, TypeError, ValueError):
        raise Error(f'Invalid installation record: {STATE}; no files changed.') from None

def check_owned(s):
    for name in NAMES:
        v = snapshot(BIN / name)
        if v and digest(v[0]) != s['hashes'][name]:
            raise Error(f'{BIN / name} was modified. Move it aside, then retry; it will not be overwritten.')
    for name in s['backups']:
        v = snapshot(ROOT / ('original-' + name))
        if not v or digest(v[0]) != s['backups'][name]:
            raise Error(f'Original backup for {name} is missing or modified; no files changed.')

def path_profile():
    if str(BIN) in os.environ.get('PATH', '').split(os.pathsep):
        return None
    shell = Path(os.environ.get('SHELL') or 'sh').name
    if shell == 'fish':
        rc = xdg('XDG_CONFIG_HOME', HOME / '.config') / 'fish/config.fish'
        lines = [BEGIN, 'if not contains -- "$HOME/.local/bin" $PATH',
                 '    set -gx PATH "$HOME/.local/bin" $PATH', 'end', END]
    else:
        rc = (HOME / '.bashrc' if shell == 'bash' else
              Path(os.environ.get('ZDOTDIR') or HOME) / '.zshrc' if shell == 'zsh' else HOME / '.profile')
        lines = [BEGIN, 'case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac', END]
    if rc.is_symlink():
        print(f'PATH not changed: {rc} is a symlink. Add {BIN} using your shell configuration.', file=sys.stderr)
        return None
    old = snapshot(rc)
    data, mode = old or (b'', 0o644)
    if BEGIN.encode() in data or END.encode() in data:
        print(f'Existing PATH block left untouched in {rc}.', file=sys.stderr)
        return None
    newline = '\r\n' if b'\r\n' in data else '\n'
    block = (newline if data and not data.endswith(b'\n') else '') + newline.join(lines) + newline
    return (rc, data + block.encode(), mode, {'path': str(rc), 'block': block, 'created': old is None})

def remove_profile(s, changes):
    p = s.get('profile')
    if not p:
        return
    rc = Path(p['path'])
    old = snapshot(rc)
    if not old:
        return
    data, mode = old
    block = p['block'].encode()
    if data.count(block) == 1:
        left, right = data.split(block, 1)
        # Keep a separator if a user appended text after a block that followed
        # an originally unterminated line. Never join two user-owned lines.
        separator = (b'\r\n' if block.startswith(b'\r\n') else b'\n') if left and right and not left.endswith(b'\n') else b''
        result = left + separator + right
        changes[rc] = None if p['created'] and not result else (result, mode)
    elif BEGIN.encode() in data or END.encode() in data:
        raise Error(f'The managed PATH block in {rc} was edited. Remove only that block manually, then retry.')

def install(a):
    source = Path(__file__).resolve().parent
    old = load()
    remote = old['remote'] if old else None
    if a.online:
        remote_new = valid_remote(git('-C', source.parent, 'config', '--get', 'remote.origin.url',
                                      capture_output=True, text=True).stdout.strip())
        if remote and remote != remote_new:
            raise Error('Repository URL differs from the installed source. Uninstall before changing sources.')
        remote = remote_new
    files = {'cr': (source / 'cr').read_bytes(), 'cr-update': (source / 'manage.py').read_bytes(),
             'cr-uninstall': (source / 'manage.py').read_bytes()}
    for name, data in files.items():
        try:
            compile(data, name, 'exec')
        except (SyntaxError, ValueError) as e:
            raise Error(f'Invalid installer source {name}: {e}') from None
    changes = {}
    state = old or dict(schema=1, remote=None, hashes={}, backups={}, profile=None)
    if old:
        check_owned(old)
    else:
        for name in NAMES:
            v = snapshot(BIN / name)
            if v:
                if not a.replace:
                    raise Error(f'{BIN / name} already exists. Re-run with --replace to save and replace it.')
                changes[ROOT / ('original-' + name)] = v
                state['backups'][name] = digest(v[0])
    if not state['profile']:
        profile = path_profile()
        if profile:
            rc, data, mode, info = profile
            changes[rc] = (data, mode)
            state['profile'] = info
    for name, data in files.items():
        changes[BIN / name] = (data, 0o755)
    state.update(remote=remote, hashes={n: digest(v) for n, v in files.items()})
    changes[STATE] = ((json.dumps(state, indent=2) + '\n').encode(), 0o600)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        apply(changes)
    except BaseException:
        try:
            ROOT.rmdir()
        except OSError:
            pass
        raise
    print(('Updated' if old else 'Installed') + '. Try: cr --all | cr-update | cr-uninstall')
    if state['backups']:
        print('Previous commands saved; they will be restored on uninstall.')
    if str(BIN) not in os.environ.get('PATH', '').split(os.pathsep):
        print('If needed, open a new terminal to activate PATH.')
    for name in ('codex', 'fzf'):
        if not shutil.which(name):
            print(f'Note: {name} not found. Install it separately.' + (' --list/--last work without fzf.' if name == 'fzf' else ''), file=sys.stderr)
    if not remote:
        print('Offline install: update by running the installer from a newer checkout or ZIP.')

def update():
    s = load(True)
    check_owned(s)
    if not s['remote']:
        raise Error('Offline installation. Download the newer repository and run linux/install.sh.')
    with tempfile.TemporaryDirectory(prefix='codex-resume-all-') as tmp:
        repo = Path(tmp) / 'repo'
        git('clone', '--quiet', '--depth', '1', '--', s['remote'], repo)
        r = subprocess.run(['bash', str(repo / 'linux/install.sh'), '--online'])
        if r.returncode:
            raise Error('Update installer failed. See the message above.')

def uninstall():
    s = load(True)
    check_owned(s)
    changes = {}
    remove_profile(s, changes)
    for name in NAMES:
        backup = ROOT / ('original-' + name)
        changes[BIN / name] = snapshot(backup) if name in s['backups'] else None
        if name in s['backups']:
            changes[backup] = None
    changes[STATE] = None
    apply(changes)
    try:
        ROOT.rmdir()
    except OSError:
        print(f'Unrelated files left in {ROOT}.')
    print('Uninstalled. Codex and your session data were not changed.' + (' Previous commands restored.' if s['backups'] else ''))

def main():
    name = Path(sys.argv[0]).name
    if name in ('cr-update', 'cr-uninstall'):
        p = argparse.ArgumentParser(description='Update this picker.' if name == 'cr-update' else 'Remove this picker and restore replaced commands.')
        p.parse_args()
        (update if name == 'cr-update' else uninstall)()
    else:
        p = argparse.ArgumentParser(description='Install codex-resume-all for the current user.')
        p.add_argument('action', choices=['install'])
        p.add_argument('--online', action='store_true', help='Track the HTTPS origin default branch')
        p.add_argument('--replace', action='store_true', help='Back up existing commands and restore them on uninstall')
        install(p.parse_args())

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (Error, OSError, ValueError) as e:
        sys.exit(f'{Path(sys.argv[0]).name}: {e}')
