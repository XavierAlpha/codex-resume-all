$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Import-Module (Join-Path $PSScriptRoot '../windows/CodexResumeAll.psm1') -Force -DisableNameChecking
# Test the deep-link dispatch without launching an installed app.
& (Get-Module CodexResumeAll) {
    function script:Start-Process {
        param([string]$FilePath,$ErrorAction)
        @{app=$FilePath} | ConvertTo-Json -Compress | Add-Content -LiteralPath $env:CR_TEST_LOG
    }
}
$argv = [string[]](ConvertFrom-Json -InputObject $env:CR_TEST_ARGS -NoEnumerate)
if ($env:CR_TEST_APP -eq '1') { cra @argv } else { cr @argv }
exit $global:LASTEXITCODE
