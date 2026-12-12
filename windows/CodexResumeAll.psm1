# Managed by codex-resume-all
#Requires -Version 7.0
$script:CrSources = @('cli','vscode','exec','appServer','subAgent','subAgentReview','subAgentCompact','subAgentThreadSpawn','subAgentOther','unknown')
$script:CrIdPattern = '^[A-Za-z0-9][A-Za-z0-9_-]{0,127}\z'
function Get-CrApplication($name) {
    Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
}
function Warn-Cr([string]$message) { [Console]::Error.WriteLine("cr: $message") }
function Clean-Cr($value) { ([string]$value -replace '[\p{Cc}\p{Cf}]',' ' -replace '\s+',' ').Trim() }
function Normalize-CrPath([string]$value) {
    if ($value.StartsWith('\\?\UNC\',[StringComparison]::OrdinalIgnoreCase)) { return '\\' + $value.Substring(8) }
    if ($value -match '^\\\\\?\\[A-Za-z]:\\') { return $value.Substring(4) }
    $value
}
function Display-CrPath($value) {
    $value = Normalize-CrPath $value
    if ($value -eq $HOME -or $value.StartsWith("$HOME\",[StringComparison]::OrdinalIgnoreCase)) { $value = '~' + $value.Substring($HOME.Length) }
    Clean-Cr $value
}
function Get-CrWidth([string]$value) {
    try { $Host.UI.RawUI.LengthInBufferCells($value) } catch { $value.Length }
}
function Fit-Cr([string]$value,[int]$n) {
    if ((Get-CrWidth $value) -gt $n) {
        while ($value.Length -and (Get-CrWidth $value) -ge $n) { $value = $value.Substring(0,$value.Length-1) }
        if ($value.Length -and [char]::IsHighSurrogate($value[$value.Length-1])) { $value = $value.Substring(0,$value.Length-1) }
        $value += '…'
    }
    $value + (' ' * [Math]::Max(0,$n-(Get-CrWidth $value)))
}
function Paint-Cr($value,$code,$color) {
    if ($color) { "`e[${code}m$value`e[0m" } else { $value }
}
function Start-CrServer([string]$cli,[string]$cwd) {
    $utf8 = [Text.UTF8Encoding]::new($false)
    $psi = [Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $cli
    $psi.Arguments = 'app-server --listen stdio://'
    if ($cli -match '\.(cmd|bat)$') {
        if ($cli -match '[%"\r\n]') { throw 'Unsupported characters in Codex shim path. Use a native codex.exe.' }
        $psi.FileName = $env:ComSpec
        $psi.Arguments = '/d /v:off /s /c ""{0}" app-server --listen stdio://"' -f $cli
    }
    $psi.WorkingDirectory = $cwd
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.StandardInputEncoding = $utf8
    $psi.StandardOutputEncoding = $utf8
    [Diagnostics.Process]::Start($psi)
}
function Stop-CrServer($proc) {
    if (!$proc) { return }
    try {
        try { $proc.StandardInput.Close() } catch {}
        if (!$proc.WaitForExit(2000)) {
            try { $proc.Kill($true) } catch { if (!$proc.HasExited) { throw } }
            $proc.WaitForExit()
        }
    } finally { $proc.Dispose() }
}
function Send-Cr($server,$message) {
    $server.Proc.StandardInput.WriteLine(($message | ConvertTo-Json -Depth 20 -Compress))
    $server.Proc.StandardInput.Flush()
}
function Invoke-CrRpc($server,[string]$method,$parameters) {
    $id = ++$server.Seq
    Send-Cr $server @{jsonrpc='2.0';id=$id;method=$method;params=$parameters}
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($true) {
        $remaining = [int][Math]::Max(0,($server.Timeout*1000)-$clock.ElapsedMilliseconds)
        if ($remaining -le 0) { throw "$method timed out; retry with --timeout SECONDS." }
        $task = $server.Proc.StandardOutput.ReadLineAsync()
        if (!$task.Wait($remaining)) { throw "$method timed out; retry with --timeout SECONDS." }
        $line = $task.GetAwaiter().GetResult()
        if ($null -eq $line) { throw "App server disconnected during $method; check Codex installation/configuration." }
        if (!$line.Trim()) { continue }
        try { $r = ConvertFrom-Json $line -AsHashtable } catch { throw "Invalid JSON from app server during $method." }
        if ($r -isnot [Collections.IDictionary]) { throw 'Unexpected app-server message.' }
        if ($r.Contains('method')) {
            if ($r.Contains('id')) { Send-Cr $server @{jsonrpc='2.0';id=$r['id'];error=@{code=-32601;message='Unsupported client request'}} }
            continue
        }
        if ($r['id'] -ne $id) { continue }
        if ($r.Contains('error')) {
            $message = Clean-Cr $r['error']['message']
            $hint = if ($method -eq 'thread/list') { ' Check your Codex version; try --interactive-only if a source kind is unsupported.' } else { '' }
            throw "${method}: $message (code $($r['error']['code'])).$hint"
        }
        if (!$r.Contains('result')) { throw "Missing result for $method." }
        return ,$r['result']
    }
}
function Get-CrRows($server,$opt,[string]$cwd) {
    $null = Invoke-CrRpc $server 'initialize' @{clientInfo=@{name='codex-resume-all';version='0.0.0'};capabilities=@{experimentalApi=$true}}
    Send-Cr $server @{jsonrpc='2.0';method='initialized'}
    $sources = if ($opt['--interactive-only']) { @('cli','vscode') } else { $script:CrSources }
    $states = if ($opt['--archived']) { @($true) } elseif ($opt['--active']) { @($false) } else { @($false,$true) }
    $rows = @{}
    foreach ($archived in $states) {
        $q = @{currentAccountOnly=[bool]$opt['--current-account'];modelProviders=@();sourceKinds=@($sources);archived=[bool]$archived;useStateDbOnly=(!$opt['--scan']);sortKey='updated_at';sortDirection='desc';limit=$(if ($opt['--last']) { 1 } else { 100 })}
        if (!$opt['--all']) { $q['cwd'] = $cwd }
        $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
        do {
            $r = Invoke-CrRpc $server 'thread/list' $q
            if ($r -isnot [Collections.IDictionary] -or !$r.Contains('nextCursor') -or $r['data'] -isnot [array]) { throw 'Unexpected thread/list response; update Codex or this picker.' }
            foreach ($t in $r['data']) {
                if ($t -isnot [Collections.IDictionary] -or $t['id'] -isnot [string] -or $t['id'] -cnotmatch $script:CrIdPattern) { throw 'Unexpected thread ID; refusing incomplete/unsafe selection.' }
                if ($t['updatedAt'] -isnot [long] -and $t['updatedAt'] -isnot [int]) { throw 'Missing/invalid updatedAt; refusing incomplete ordering.' }
                $source = if ($t['source'] -is [Collections.IDictionary]) { $t['source'].Keys -join ':' } elseif ($t['source']) { [string]$t['source'] } else { 'unknown' }
                $title = if ($t['name']) { $t['name'] } elseif ($t['preview']) { $t['preview'] } else { '(untitled)' }
                $entry = [pscustomobject]@{id=$t['id'];updatedAt=[long]$t['updatedAt'];provider=[string]$t['modelProvider'];cwd=[string]$t['cwd'];archived=[bool]$archived;source=$source;title=(Clean-Cr $title)}
                if (!$rows.ContainsKey($entry.id) -or $entry.updatedAt -gt $rows[$entry.id].updatedAt) { $rows[$entry.id] = $entry }
            }
            $cursor = $r['nextCursor']
            if ($null -eq $cursor -or $cursor -ceq '' -or ($opt['--last'] -and $r['data'].Count)) { break }
            if ($cursor -isnot [string] -or !$seen.Add($cursor)) { throw 'Invalid/repeated pagination cursor; results may be incomplete.' }
            $q['cursor'] = $cursor
        } while ($true)
    }
    $ordered = @($rows.Values | Sort-Object -Property @{Expression='updatedAt';Descending=$true},@{Expression='id';Descending=$true})
    if ($opt['--last']) { $ordered | Select-Object -First 1 } else { $ordered }
}
function Format-CrRow($d,$p,$c,$s,$src,$t,$pw,$cw,$sw,$color) {
    '{0}  {1}  {2}  {3}  {4}  {5}' -f (Fit-Cr $d 16),(Paint-Cr (Fit-Cr $p $pw) '1;38;5;31' $color),(Paint-Cr (Fit-Cr $c $cw) '1;38;5;132' $color),(Paint-Cr (Fit-Cr $s 8) $(if ($s -eq 'Archived') {'33'} else {'90'}) $color),(Fit-Cr $src $sw),$t
}
function Get-CrTable($rows,$opt,$color) {
    $data = @(foreach ($r in $rows) {
        $updated = try { [DateTimeOffset]::FromUnixTimeSeconds($r.updatedAt).LocalDateTime.ToString('yyyy-MM-dd HH:mm') } catch { '-' }
        [pscustomobject]@{id=$r.id;date=$updated;provider=(Clean-Cr $r.provider);dir=(Display-CrPath $r.cwd);state=$(if ($r.archived) {'Archived'} else {'Active'});source=(Clean-Cr $r.source);title=$r.title}
    })
    $pw=8; $cw=9; $sw=6
    foreach ($d in $data) {
        $pw=[Math]::Max($pw,(Get-CrWidth $d.provider)); $cw=[Math]::Max($cw,(Get-CrWidth $d.dir)); $sw=[Math]::Max($sw,(Get-CrWidth $d.source))
    }
    if (!$opt['--list']) { $pw=[Math]::Min($pw,16); $cw=[Math]::Min($cw,36); $sw=[Math]::Min($sw,12) }
    $header = Format-CrRow 'Updated' 'Provider' 'Directory' 'State' 'Source' 'Title' $pw $cw $sw $false
    if ($opt['--list']) { '{0,-36}  {1}' -f 'ID',$header } else { "HEADER`t$header" }
    foreach ($d in $data) {
        $line = Format-CrRow $d.date $d.provider $d.dir $d.state $d.source $d.title $pw $cw $sw $color
        if ($opt['--list']) { '{0,-36}  {1}' -f $d.id,$line } else { $d.id + "`t" + $line }
    }
}
function Show-CrHelp {
@'
cr / cra [options]
  --all                      All working directories
  --last                     Most recently updated
  --list | --json            List without opening (text / JSON)
  --archived | --active      Archived / non-archived only (both by default)
  --interactive-only         CLI and VS Code only
  --include-non-interactive  All known sources (default)
  --current-account          Restrict to the current account
  --scan                     Allow Codex rollout scan/index repair
  --native-cwd               Let Codex choose the resume working directory
  --no-color                 Disable colors
  --timeout SECONDS          RPC timeout (default 60; 180 with --scan)
  --doctor                   Print dependency paths and CODEX_HOME
  --app                      Open in ChatGPT desktop app (cra shortcut)
  -h | --help                Show help

Maintenance: cr-update / cr-uninstall
'@
}
function Invoke-CrPicker([object[]]$arguments,[switch]$openApp) {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $false
    $OutputEncoding = [Text.UTF8Encoding]::new($false)
    $opt = @{}
    $timeout = 0
    $valid = @('--all','--last','--list','--json','--archived','--active','--interactive-only','--include-non-interactive','--current-account','--scan','--native-cwd','--no-color','--doctor','--app')
    for ($i=0; $i -lt $arguments.Count; $i++) {
        $arg = [string]$arguments[$i]
        if ($arg -in '-h','--help') { Show-CrHelp; return }
        if ($arg -eq '--timeout') {
            if (++$i -ge $arguments.Count -or ![int]::TryParse([string]$arguments[$i],[ref]$timeout) -or $timeout -lt 1 -or $timeout -gt 3600) { throw '--timeout must be between 1 and 3600 seconds.' }
            continue
        }
        if ($arg -notin $valid) { throw "Unknown option: $arg (see cr -h)." }
        $opt[$arg] = $true
    }
    foreach ($pair in @('--active --archived','--interactive-only --include-non-interactive','--list --json')) {
        $first,$second = $pair.Split(' ')
        if ($opt[$first] -and $opt[$second]) { throw "$first and $second are mutually exclusive." }
    }
    $openApp = $openApp -or [bool]$opt['--app']
    $cli = Get-CrApplication 'codex'
    if (!$cli) { $cli = Get-CrApplication 'codex.exe' }
    if (!$cli) { $cli = Get-CrApplication 'codex.cmd' }
    $fzf = Get-CrApplication 'fzf'
    if ($opt['--doctor']) {
        "codex: $(if ($cli) {$cli.Source} else {'NOT FOUND'})"
        "fzf: $(if ($fzf) {$fzf.Source} else {'NOT FOUND'})"
        "CODEX_HOME: $(if ($env:CODEX_HOME) {$env:CODEX_HOME} else {Join-Path $HOME '.codex'})"
        if (!$cli) { $global:LASTEXITCODE=1 }
        return
    }
    if (!$cli) { throw 'Codex not found in PATH. Install the Codex CLI and reopen your terminal.' }
    if (!$opt['--list'] -and !$opt['--json'] -and !$opt['--last'] -and !$fzf) { throw 'fzf not found in PATH. Install fzf, or use --list / --json / --last.' }
    if ($PWD.Provider.Name -ne 'FileSystem') { throw 'Run from a filesystem directory.' }
    if ($opt['--scan']) { Warn-Cr '--scan enables Codex index repair; old rollout metadata may override repaired paths.' }
    if (!$timeout) { $timeout = if ($opt['--scan']) {180} else {60} }
    $server = @{Proc=(Start-CrServer $cli.Source $PWD.ProviderPath);Seq=0;Timeout=$timeout}
    try {
        $rows = @(Get-CrRows $server $opt $PWD.ProviderPath)
        if ($opt['--json']) { ConvertTo-Json -InputObject $rows -Depth 5; return }
        if (!$rows.Count) {
            Warn-Cr 'No matching sessions. Try --all, verify CODEX_HOME with --doctor, or explicitly try --scan.'
            if (!$opt['--list']) { $global:LASTEXITCODE=1 }
            return
        }
        if ($opt['--list']) { Get-CrTable $rows $opt $false; return }
        if ($opt['--last']) { $sid = $rows[0].id } else {
            $color = !$opt['--no-color'] -and !(Test-Path Env:NO_COLOR) -and ![Console]::IsOutputRedirected
            $lines = @(Get-CrTable $rows $opt $color)
            $prompt = if ($openApp) {'App > '} else {'Resume > '}
            $flags = @('--reverse','--no-sort','--no-hscroll','--no-multi','--header-lines=1','--delimiter=\t','--with-nth=2..',"--prompt=$prompt")
            if ($color) { $flags += @('--ansi','--color=fg:-1,bg:-1,fg+:-1,bg+:-1') } else { $flags += '--color=bw' }
            $oldOpts=$env:FZF_DEFAULT_OPTS; $oldFile=$env:FZF_DEFAULT_OPTS_FILE
            try {
                $env:FZF_DEFAULT_OPTS=$null; $env:FZF_DEFAULT_OPTS_FILE=$null
                $selected = @($lines | & $fzf.Source @flags)
                $code = $LASTEXITCODE
                if ($code -in 1,130) { $global:LASTEXITCODE=0; return }
                if ($code -ne 0) { throw "fzf exited with code $code; check fzf installation." }
                if ($selected.Count -ne 1) { throw 'Invalid fzf selection; no session was opened.' }
                $sid = ($selected[0] -split "`t",2)[0].Trim()
            } finally { $env:FZF_DEFAULT_OPTS=$oldOpts; $env:FZF_DEFAULT_OPTS_FILE=$oldFile }
        }
        $entry = $rows | Where-Object { $_.id -ceq $sid } | Select-Object -First 1
        if (!$entry) { throw 'Invalid selection; no session was opened.' }
        if ($entry.archived) { Warn-Cr 'Unarchiving selected session before opening.'; $null = Invoke-CrRpc $server 'thread/unarchive' @{threadId=$sid} }
    } finally { Stop-CrServer $server.Proc }
    if ($openApp) {
        try { Start-Process -FilePath "codex://threads/$sid" -ErrorAction Stop }
        catch { throw "Could not open the ChatGPT desktop app. Check the codex:// association, or use cr and /app. $($_.Exception.Message)" }
        return
    }
    $cwd = Normalize-CrPath $entry.cwd
    if (!$opt['--native-cwd'] -and $cwd -and [IO.Path]::IsPathFullyQualified($cwd) -and (Test-Path -LiteralPath $cwd -PathType Container)) { & $cli.Source -C $cwd resume $sid }
    else {
        if (!$opt['--native-cwd']) { Warn-Cr "Stored directory unavailable ($(Clean-Cr $cwd)); using native Codex resume behavior." }
        & $cli.Source resume $sid
    }
    $global:LASTEXITCODE = $LASTEXITCODE
}
function cr {
    $global:LASTEXITCODE=0
    try { Invoke-CrPicker -arguments $args } catch { $global:LASTEXITCODE=1; Write-Error -Message "cr: $($_.Exception.Message)" -ErrorAction Continue }
}
function cra {
    $global:LASTEXITCODE=0
    try { Invoke-CrPicker -arguments $args -openApp } catch { $global:LASTEXITCODE=1; Write-Error -Message "cra: $($_.Exception.Message)" -ErrorAction Continue }
}
function cr-update {
    $global:LASTEXITCODE=0
    try {
        if ($args.Count) { throw 'Usage: cr-update' }
        & (Join-Path $PSScriptRoot 'manage.ps1') -Action Update
        $global:LASTEXITCODE=0
    } catch { $global:LASTEXITCODE=1; Write-Error -Message "cr-update: $($_.Exception.Message)" -ErrorAction Continue }
}
function cr-uninstall {
    $global:LASTEXITCODE=0
    try {
        if ($args.Count) { throw 'Usage: cr-uninstall' }
        & (Join-Path $PSScriptRoot 'manage.ps1') -Action Uninstall
        $module = $ExecutionContext.SessionState.Module
        if ($module) { Remove-Module -ModuleInfo $module -Force -ErrorAction SilentlyContinue }
        if (Get-Module -Name CodexResumeAll) { Write-Warning 'Reopen pwsh to clear any previously loaded commands.' }
        $global:LASTEXITCODE=0
    } catch { $global:LASTEXITCODE=1; Write-Error -Message "cr-uninstall: $($_.Exception.Message)" -ErrorAction Continue }
}
Export-ModuleMember -Function cr,cra,cr-update,cr-uninstall
