#Requires -Version 7.0
# Managed by codex-resume-all
[CmdletBinding()]
param(
    [ValidateSet('Install','Update','Uninstall')][string]$Action='Install',
    [switch]$Online,
    [string]$ModuleParent
)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false
if (!$IsWindows) { throw 'Run this installer in native Windows PowerShell 7 (pwsh).' }
$names = @('CodexResumeAll.psm1','CodexResumeAll.psd1','manage.ps1')
$utf8 = [Text.UTF8Encoding]::new($false)
if ($Action -eq 'Install') {
    if (!$ModuleParent) {
        $docs = [Environment]::GetFolderPath('MyDocuments')
        if (!$docs) { throw 'Cannot locate Documents. Specify a user module directory with -ModuleParent.' }
        $ModuleParent = Join-Path $docs 'PowerShell/Modules'
    }
    $root = Join-Path ([IO.Path]::GetFullPath($ModuleParent)) 'CodexResumeAll'
} else {
    $root = $PSScriptRoot
    if ((Split-Path -Leaf $root) -ne 'CodexResumeAll' -or $PSCommandPath -ne (Join-Path $root 'manage.ps1')) { throw 'Run cr-update or cr-uninstall from the installed module.' }
}
$statePath = Join-Path $root 'install.json'
function Get-SafeFile([string]$path) {
    $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if ($item -and ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint))) { throw "Refusing to change a link or non-file: $path" }
    $item
}
function Get-BytesHash([byte[]]$bytes) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','') } finally { $sha.Dispose() }
}
function Set-AtomicFile([string]$path,[byte[]]$bytes) {
    $tmp = Join-Path (Split-Path -Parent $path) ('.cr-' + [guid]::NewGuid().ToString('N'))
    try {
        [IO.File]::WriteAllBytes($tmp,$bytes)
        [IO.File]::Move($tmp,$path,$true)
    } finally { if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) } }
}
function Get-SafeRemote([string]$url) {
    [Uri]$uri = $null
    if (!$url -or $url -match '\s|[\x00-\x1F]' -or ![Uri]::TryCreate($url,[UriKind]::Absolute,[ref]$uri) -or $uri.Scheme -ne 'https' -or !$uri.Host -or !$uri.AbsolutePath.Trim('/') -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) { throw 'Online updates require a plain HTTPS repository URL (no credentials).' }
    $url
}
function Get-Git {
    $g = Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$g) { throw 'Git is required for online installation/update.' }
    $g.Source
}
function Read-State {
    $item = Get-Item -LiteralPath $root -Force -ErrorAction SilentlyContinue
    if ($item -and (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint))) { throw "Invalid module directory: $root" }
    if (!(Get-SafeFile $statePath)) {
        if ($Action -ne 'Install') { throw 'No recorded installation. Run the installer again.' }
        if ($item -and @(Get-ChildItem -LiteralPath $root -Force).Count) { throw "Unmanaged files in $root; move them aside before installing." }
        return $null
    }
    $s = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json -AsHashtable
    if ($s.schema -ne 1 -or $s.hashes -isnot [Collections.IDictionary] -or $s.hashes.Count -ne $names.Count -or @($names | Where-Object { !$s.hashes.Contains($_) }).Count) { throw 'Invalid installation record; no files changed.' }
    if ($s.remote) { $null = Get-SafeRemote $s.remote }
    foreach ($n in $names) {
        $p = Join-Path $root $n
        if ((Get-SafeFile $p) -and (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash -ne $s.hashes[$n]) { throw "$p was modified. Move it aside, then retry; it will not be overwritten." }
    }
    return ,$s
}
function Remove-EmptyRoot {
    if ((Test-Path -LiteralPath $root -PathType Container) -and !@(Get-ChildItem -LiteralPath $root -Force).Count) { Remove-Item -LiteralPath $root }
}
function Apply-Files($changes) {
    $before = @{}; $done = [Collections.Generic.List[string]]::new()
    foreach ($p in $changes.Keys) {
        $before[$p] = if (Get-SafeFile $p) { ,([IO.File]::ReadAllBytes($p)) } else { $null }
    }
    try {
        foreach ($p in $changes.Keys) {
            $v = $changes[$p]
            if ($null -eq $v) {
                if ([IO.File]::Exists($p)) { [IO.File]::Delete($p) }
            } elseif ($null -eq $before[$p] -or (Get-BytesHash $before[$p]) -ne (Get-BytesHash $v)) { Set-AtomicFile $p $v }
            $done.Add($p)
        }
    } catch {
        $failure = $_
        for ($i=$done.Count-1; $i -ge 0; $i--) {
            $p = $done[$i]
            try {
                if ($null -eq $before[$p]) { if ([IO.File]::Exists($p)) { [IO.File]::Delete($p) } }
                else { Set-AtomicFile $p $before[$p] }
            } catch { Write-Warning "Rollback failed for ${p}: $_" }
        }
        throw $failure
    }
}
$s = Read-State
switch ($Action) {
    'Install' {
        $remote = if ($s) { $s.remote } else { $null }
        if ($Online) {
            $git = Get-Git
            $url = & $git -C (Split-Path -Parent $PSScriptRoot) config --get remote.origin.url
            if ($LASTEXITCODE -ne 0 -or !$url) { throw 'Cannot read origin URL. Clone the public repository or omit -Online for an offline installation.' }
            $url = Get-SafeRemote (([string]$url).Trim())
            if ($remote -and $remote -cne $url) { throw 'Repository URL differs from installed source. Uninstall before changing sources.' }
            $remote = $url
        }
        $changes = [ordered]@{}; $hashes = [ordered]@{}
        foreach ($n in $names) {
            $file = if ($n -eq 'manage.ps1') { $PSCommandPath } else { Join-Path $PSScriptRoot $n }
            if (!(Get-SafeFile $file)) { throw "Missing installer source: $file" }
            $tokens=$null; $parseErrors=$null
            $null = [System.Management.Automation.Language.Parser]::ParseFile($file,[ref]$tokens,[ref]$parseErrors)
            if ($parseErrors) { throw "Invalid installer source ${file}: $($parseErrors[0].Message)" }
            $bytes = [IO.File]::ReadAllBytes($file)
            $changes[(Join-Path $root $n)] = $bytes
            $hashes[$n] = Get-BytesHash $bytes
        }
        $stateText = @{schema=1;remote=$remote;hashes=$hashes} | ConvertTo-Json -Depth 4 -Compress
        $changes[$statePath] = $utf8.GetBytes($stateText + "`n")
        New-Item -ItemType Directory -Path $root -Force | Out-Null
        try { Apply-Files $changes } catch { Remove-EmptyRoot; throw }
        $manifest = Join-Path $root 'CodexResumeAll.psd1'
        # Explicit import makes the commands usable in the current terminal as well.
        try { Import-Module -Name $manifest -Global -Force -DisableNameChecking -ErrorAction Stop }
        catch { Write-Warning "Installed, but module import failed: $($_.Exception.Message). Reopen pwsh or import $manifest." }
        $moduleParentPath = Split-Path -Parent $root
        $modulePaths = @($env:PSModulePath -split [IO.Path]::PathSeparator | Where-Object { $_ } | ForEach-Object { $_.TrimEnd([char[]]@('\','/')) })
        if ($moduleParentPath.TrimEnd([char[]]@('\','/')) -notin $modulePaths) { Write-Warning "Module parent is not on PSModulePath. Import $manifest in future terminals or add its parent to your own configuration." }
        if ($PSModuleAutoLoadingPreference -and $PSModuleAutoLoadingPreference -ne 'All') { Write-Warning 'Module autoload is disabled/restricted; import CodexResumeAll explicitly in new terminals.' }
        $legacy = Join-Path $env:LOCALAPPDATA 'codex-resume-all/CodexResumeAll.psm1'
        if (Test-Path -LiteralPath $legacy) { Write-Warning 'A previous profile-based install exists. Remove its old managed import block if it shadows this module; old files/backups are untouched.' }
        foreach ($n in 'cr','cra','cr-update','cr-uninstall') {
            $cmd = Get-Command $n -ErrorAction SilentlyContinue
            if ($cmd -and ($cmd.ModuleName -ne 'CodexResumeAll' -or ($cmd.Module -and $cmd.Module.ModuleBase -ne $root))) { Write-Warning "$n is shadowed by an existing command. Check Get-Command $n -All." }
        }
        Write-Host "$(if ($s) {'Updated'} else {'Installed'}). Try: cr --all | cra --all | cr-update | cr-uninstall"
        foreach ($n in 'codex','fzf') {
            if (!(Get-Command $n -CommandType Application -ErrorAction SilentlyContinue)) { Write-Warning "$n not found. Install it separately.$(if ($n -eq 'fzf') {' --list/--last work without fzf.'})" }
        }
        if (!$remote) { Write-Host 'Offline install: update by running the installer from a newer checkout or ZIP.' }
    }
    'Update' {
        if (!$s.remote) { throw 'Offline installation. Download the newer repository and run windows/install.ps1.' }
        $git = Get-Git
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ('codex-resume-all-' + [guid]::NewGuid().ToString('N'))
        try {
            & $git clone --quiet --depth 1 -- $s.remote $tmp
            if ($LASTEXITCODE -ne 0) { throw 'Git update failed; check network and repository URL.' }
            & (Join-Path $tmp 'windows/install.ps1') -Online -ModuleParent (Split-Path -Parent $root)
        } finally { if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force } }
    }
    'Uninstall' {
        $changes = [ordered]@{}
        foreach ($n in $names) { $changes[(Join-Path $root $n)] = $null }
        $changes[$statePath] = $null
        Apply-Files $changes
        Remove-EmptyRoot
        if (Test-Path -LiteralPath $root) { Write-Warning "Unrelated files left in $root." }
        Write-Host 'Uninstalled. Codex and your session data were not changed.'
    }
}
