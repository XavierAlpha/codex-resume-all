# codex-resume-all

English · [简体中文](README.zh-CN.md)

Find and resume your accessible local Codex sessions across accounts, model providers and projects. Use `cr` for the CLI, or `cra` on Windows to open a session directly in the desktop app.

**Install once. Use `cr`. Update with `cr-update`. Remove with `cr-uninstall`.**

## Install

Requires [Codex CLI](https://developers.openai.com/codex/cli/) and Git. Install [fzf](https://github.com/junegunn/fzf#installation) for interactive selection; listing and `--last` work without it. Linux needs Python 3.8+ and Bash; Windows needs PowerShell 7 (`pwsh`). No Python packages or Windows Python installation needed.

### Linux

Copy and run in Bash or Zsh:

```bash
(tmp=$(mktemp -d) && trap 'rm -rf -- "$tmp"' EXIT && git clone --quiet --depth 1 https://github.com/XavierAlpha/codex-resume-all.git "$tmp/repo" && bash "$tmp/repo/linux/install.sh" --online) && { [[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || export PATH="$HOME/.local/bin:$PATH"; }
```

### Windows

Copy and run in **PowerShell 7**:

```powershell
& { $ErrorActionPreference = 'Stop'; $tmp = Join-Path ([IO.Path]::GetTempPath()) ('codex-resume-all-' + [guid]::NewGuid()); try { git clone --quiet --depth 1 https://github.com/XavierAlpha/codex-resume-all.git $tmp; if ($LASTEXITCODE -ne 0) { throw 'Git clone failed.' }; & "$tmp\windows\install.ps1" -Online } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force } } }
```

The commands are ready in your current terminal and future standard shells. Re-running installation is safe if the managed files are unchanged. No admin rights, permanent source clone, background service, or automatic system dependency installation.

<details>
<summary>Missing dependencies, manual installation, or an older cr script?</summary>

- Ubuntu/Debian: `sudo apt install git python3 fzf`. Fedora: `sudo dnf install git python3 fzf`.
- Windows: `winget install --id junegunn.fzf -e` (fzf); if needed, `winget install --id Git.Git -e` and `winget install --id Microsoft.PowerShell -e`. Open a new terminal after installing dependencies.
- From a trusted downloaded ZIP or your own clone: run `bash linux/install.sh` (Linux), or `& .\windows\install.ps1` (Windows) from the repository root. Use `--online` / `-Online` in a Git clone with a plain HTTPS origin to enable automatic updates. Otherwise, update by running the installer from a newer ZIP. On Linux, open a new terminal or run `export PATH="$HOME/.local/bin:$PATH"`.
- Linux: an existing `~/.local/bin/cr`, `cr-update` or `cr-uninstall` is not overwritten unless you explicitly run `bash linux/install.sh --replace`. The previous regular files are saved and restored on uninstall. For a one-line online migration, add `--replace` after `--online` above. Existing links are not overwritten. If a shell alias or function shadows the command, use `type -a cr` to locate it. Fish users can run the installer from Bash, then open a fresh Fish shell; a managed PATH block is added to Fish configuration only if needed.
- Windows: a prior hand-written function or alias can shadow the module. Use `Get-Command cr,cra -All` to locate it and remove only the obsolete definition. An older profile-based installation may also need its old marked import block removed; its files and backups are not touched by this installer. PowerShell's normal module auto-loading must be enabled; if disabled, use `Import-Module CodexResumeAll`. The installer never changes execution policy.

</details>

## Use

```sh
cr                        # Current directory: search and select
cr --all                  # All local projects
cr --last                 # Latest session in the current directory
cr --all --last           # Latest session across projects
cr --all --list           # List with full session IDs; do not open
```

Type to filter in fzf; press **Enter** to open, or **Esc** to cancel. Dates, providers, directories, archive state, sources and titles are searchable (truncated columns in the picker are only display text).

On Windows, `cra` accepts the same options and opens the selected session in the desktop app, without starting a CLI resume:

```powershell
cra
cra --all
cra --all --last
```

### Options

| Option | Meaning |
| --- | --- |
| `--all` | All working directories instead of the current directory. |
| `--last` | Latest by update time, within the selected scope. |
| `--list` / `--json` | Text / JSON inventory only; never unarchive or resume. |
| `--active` / `--archived` | Only non-archived / archived sessions. Both are included by default. |
| `--interactive-only` | Only CLI and VS Code sources. |
| `--include-non-interactive` | All currently known sources (the default). |
| `--current-account` | Opt in to current-account filtering. |
| `--native-cwd` | Let Codex choose the working directory when resuming in CLI. |
| `--scan` | Allow rollout scanning/index repair; see note below. |
| `--timeout SECONDS` | RPC timeout (60s default; 180s with `--scan`, max 3600s). |
| `--no-color` | Disable picker colors (also honors `NO_COLOR`). |
| `--doctor` | Check tool locations and effective `CODEX_HOME`. |
| `--help` / `-h` | Show help. |
| `--app` | Windows only; equivalent to `cra`. |

## Update & uninstall

Same commands on both platforms:

```sh
cr-update
cr-uninstall
```

`cr-update` fetches the latest default branch from the recorded HTTPS origin into a temporary checkout and reinstalls only the picker. No version pin, no persistent Git clone, no update of Codex itself. Windows reloads the module in the current terminal; reopen pwsh if necessary. Modified installed files are not overwritten. Offline installations can be updated with a newer ZIP.

`cr-uninstall` removes only the picker's managed files and its own PATH block, if added. Linux restores files saved using `--replace`. Windows removes the user module, not your PowerShell profile. Unknown files or edited managed files are preserved; if necessary the command tells you what to resolve before retrying. No routine update backups are accumulated. Codex, fzf, Git, credentials, projects and all session history are left alone. An already-open Linux shell may retain its PATH until reopened.

## Scope & troubleshooting

The picker uses Codex's [documented local app-server API](https://developers.openai.com/codex/app-server/). By default it requests all accounts, all model providers, all known source kinds and both archive states in the current `CODEX_HOME` index. It does not bypass authorization or fetch another account's cloud history. The selected session is resumed with the current Codex authentication and provider; a provider mismatch or desktop write lock can still prevent continuation. Selecting an archived session unarchives it first.

| Problem | What to do |
| --- | --- |
| No sessions | Try `cr --all --list` and `cr --doctor`. Current-directory matching is exact; WSL and remote hosts can have separate stores. |
| A session is missing | Index-only lookup is the default. `cr --all --list --scan` may discover unindexed rollouts but can also repair/overwrite index metadata; avoid it if you intentionally corrected old WSL paths. |
| Unsupported protocol / source kind | Update Codex or the picker. Try `--interactive-only` as an explicit narrower query. No silent fallback hides sessions. |
| fzf missing | Install it, or use `--list`, `--json` or `--last`. |
| Desktop app fails to open | Check the `codex://` handler. Try `cr`, then `/app`; exit the CLI before continuing in the desktop app if needed. |
| A session is open in another app | Finish the task and close the other client, then retry. Do not remove lock files. |
| An installed file was modified | Move the file aside, then retry update or uninstall. Existing user files are not silently destroyed. |
| Command not found / wrong command | Linux: check `command -v cr` and PATH; Windows: `Get-Command cr -All` and module autoload. |

There is no fixed supported Codex release. The current app-server protocol may change; not every local source is guaranteed to be indexed or resumable. Only use the tool for local data you are authorized to access. Reports should contain redacted errors, not auth files or session logs.

## Development

Linux and Windows use native implementations. Tests use a mock app server and local Git fixtures, not real accounts. Run `python -m unittest discover -s tests -v` (Python is required for tests on Windows only). CI covers both platforms; real Codex and desktop integration still require validation. Independent community utility; not affiliated with OpenAI. [MIT License](LICENSE).
