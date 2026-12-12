# codex-resume-all

[English](README.md) · 简体中文

统一发现和恢复你有权访问的本地 Codex 历史会话，涵盖多个账号、模型 Provider 和项目。`cr` 用于 CLI，Windows 还可通过 `cra` 直接打开桌面端会话。

**安装一次，日常用 `cr`，更新用 `cr-update`，卸载用 `cr-uninstall`。**

## 安装

需要 [Codex CLI](https://developers.openai.com/codex/cli/) 和 Git。交互选择需要 [fzf](https://github.com/junegunn/fzf#installation)；列表和 `--last` 不依赖 fzf。Linux 需要 Python 3.8+、Bash；Windows 需要 PowerShell 7（`pwsh`），不用安装 Python 或其他 Python 包。

### Linux

在 Bash 或 Zsh 中复制执行：

```bash
(tmp=$(mktemp -d) && trap 'rm -rf -- "$tmp"' EXIT && git clone --quiet --depth 1 https://github.com/XavierAlpha/codex-resume-all.git "$tmp/repo" && bash "$tmp/repo/linux/install.sh" --online) && { [[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || export PATH="$HOME/.local/bin:$PATH"; }
```

### Windows

在 **PowerShell 7** 中复制执行：

```powershell
& { $ErrorActionPreference = 'Stop'; $tmp = Join-Path ([IO.Path]::GetTempPath()) ('codex-resume-all-' + [guid]::NewGuid()); try { git clone --quiet --depth 1 https://github.com/XavierAlpha/codex-resume-all.git $tmp; if ($LASTEXITCODE -ne 0) { throw 'Git clone failed.' }; & "$tmp\windows\install.ps1" -Online } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force } } }
```

安装后即可在当前终端使用，后续标准终端也会自动识别。在已安装文件未被手动修改时，可重复执行安装命令。不需要管理员权限，不保留 Git 源码仓库，不创建后台服务，不自动安装系统级依赖。

<details>
<summary>缺少依赖、手动安装，或已经有旧版 cr？</summary>

- Ubuntu/Debian：`sudo apt install git python3 fzf`；Fedora：`sudo dnf install git python3 fzf`。
- Windows：`winget install --id junegunn.fzf -e`；如需要 Git 或 pwsh，分别执行 `winget install --id Git.Git -e`、`winget install --id Microsoft.PowerShell -e`。安装依赖后重新打开终端。
- 使用可信 ZIP 或手动克隆的仓库：在仓库根目录运行 `bash linux/install.sh`（Linux）或 `& .\windows\install.ps1`（Windows）。若来源是配置了 HTTPS origin 的 Git 仓库，可添加 `--online` / `-Online` 启用自动更新；否则下载新版 ZIP 后重新安装。Linux 若当前 PATH 尚未生效，重新打开终端或执行 `export PATH="$HOME/.local/bin:$PATH"`。
- Linux：旧版 `~/.local/bin/cr`、`cr-update`、`cr-uninstall` 不会被静默覆盖。确认需要替换时使用 `bash linux/install.sh --replace`；在线一键安装命令中则在 `--online` 后添加 `--replace`。原有普通文件会在卸载时恢复，符号链接不会被覆盖。若旧别名或函数覆盖了命令，用 `type -a cr` 定位。Fish 用户可在 Bash 中安装，再打开新的 Fish 终端；仅在需要时添加受管理的 PATH 配置。
- Windows：旧版 Profile 内的函数或别名可能优先于模块，使用 `Get-Command cr,cra -All` 查找并仅移除已不使用的旧定义。旧版基于 Profile 的安装可能还需移除其旧导入区块，原文件及备份不会被本安装器清理。模块自动加载若被禁用，可执行 `Import-Module CodexResumeAll`。安装器不会修改执行策略。

</details>

## 使用

```sh
cr                        # 当前目录：交互选择会话
cr --all                  # 全部本地项目
cr --last                 # 当前目录最近会话
cr --all --last           # 全局最近会话
cr --all --list           # 列出会话及完整 ID，不打开
```

在 fzf 中输入关键词搜索，按 **Enter** 打开，按 **Esc** 取消。日期、Provider、目录、归档状态、来源和标题均可搜索（选择器中截断的列仅影响显示）。

Windows 的 `cra` 接受相同参数，选择后直接打开桌面端，不启动 CLI Resume：

```powershell
cra
cra --all
cra --all --last
```

### 参数

| 参数 | 用途 |
| --- | --- |
| `--all` | 查询所有工作目录，而非仅当前目录。 |
| `--last` | 在当前筛选范围内选择最近更新的会话。 |
| `--list` / `--json` | 文本 / JSON 清单，不恢复会话或解除归档。 |
| `--active` / `--archived` | 仅未归档 / 已归档；默认包含两者。 |
| `--interactive-only` | 仅 CLI 和 VS Code 来源。 |
| `--include-non-interactive` | 全部当前已知来源（默认）。 |
| `--current-account` | 主动限制为当前账号。 |
| `--native-cwd` | CLI 恢复时由 Codex 自行选择工作目录。 |
| `--scan` | 允许扫描原始历史并修复索引，见下方说明。 |
| `--timeout SECONDS` | RPC 超时，默认 60 秒，扫描模式 180 秒，最多 3600 秒。 |
| `--no-color` | 关闭选择器颜色，也支持 `NO_COLOR`。 |
| `--doctor` | 检查依赖位置和有效的 `CODEX_HOME`。 |
| `--help` / `-h` | 显示帮助。 |
| `--app` | 仅 Windows，等同于 `cra`。 |

## 更新与卸载

Linux 和 Windows 命令一致：

```sh
cr-update
cr-uninstall
```

`cr-update` 从安装时记录的 HTTPS 仓库临时获取默认分支最新内容，只更新本工具。不固定版本、不长期保留 Git 仓库、不更新 Codex 本身。Windows 更新后重新加载模块，必要时重开 pwsh。手动修改过的已安装文件不会被覆盖。离线安装可下载新版 ZIP 后运行安装器更新。

`cr-uninstall` 仅清理工具管理的文件，以及 Linux 安装时实际添加的 PATH 区块；通过 `--replace` 保存的原命令会自动恢复。Windows 仅移除用户模块，不修改 PowerShell Profile。额外文件和被修改的文件会保留，必要时提示如何处理后重试。正常更新不累积备份。Codex、fzf、Git、账号认证、项目和全部会话历史均不受影响。Linux 当前终端已生效的 PATH 会在重开终端后恢复为其正常配置。

## 使用范围与常见问题

本工具通过 Codex [官方公开的本地 App Server 接口](https://developers.openai.com/codex/app-server/) 查询当前 `CODEX_HOME` 的索引。默认请求全部账号、Provider、当前已知来源以及两种归档状态。不绕过权限控制，不获取其他账号的云端记录。恢复时仍由 Codex 使用当前认证和 Provider；Provider 不匹配或桌面端写入锁可能阻止继续。选中已归档会话时会先解除归档。

| 问题 | 处理方式 |
| --- | --- |
| 查不到会话 | 尝试 `cr --all --list`、`cr --doctor`。当前目录需精确匹配，WSL 和远程主机可能使用独立存储。 |
| 有会话未显示 | 默认仅查询索引。`cr --all --list --scan` 可能发现未索引记录，但也可能更新或覆盖索引元数据；手动修复过 WSL 路径时应谨慎。 |
| 协议或来源不兼容 | 更新 Codex 或本工具；可以明确使用 `--interactive-only` 缩小范围。不会静默隐藏会话。 |
| 缺少 fzf | 安装 fzf，或使用 `--list`、`--json`、`--last`。 |
| 无法打开 App | 检查 `codex://` 协议注册，或先 `cr`，再使用 `/app`；必要时退出 CLI 后再在 App 中继续。 |
| 提示会话在其他客户端打开 | 等待相关任务结束并正常退出其他客户端，再重试。不要删除锁文件。 |
| 已安装文件被手动修改 | 将修改后的文件移到其他位置后重试更新或卸载，避免覆盖个人修改。 |
| 命令未找到或执行了旧命令 | Linux 检查 `command -v cr` 与 PATH；Windows 检查 `Get-Command cr -All` 与模块自动加载。 |

本工具不绑定固定 Codex 版本；App Server 协议可能变化，也无法保证每个会话都已索引或可恢复。仅用于你有权访问的本地数据。提交问题时请脱敏，不要上传认证文件或完整会话历史。

## 开发

Linux 与 Windows 使用各自的原生实现。测试使用模拟 App Server 和本地 Git 仓库，不使用真实账号。在仓库根目录运行 `python -m unittest discover -s tests -v`（Windows 仅运行测试时需要 Python）。CI 覆盖双平台；真实 Codex 和桌面端兼容性仍需验证。本项目为独立社区工具，非 OpenAI 官方产品。[MIT 许可证](LICENSE)。
