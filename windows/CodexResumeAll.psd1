@{
    RootModule = 'CodexResumeAll.psm1'
    ModuleVersion = '0.0.0' # Required manifest metadata, not a Codex version pin.
    GUID = 'b9348d53-9cd4-49be-bc2b-33cd1ff983b4'
    Author = 'codex-resume-all contributors'
    Description = 'Local Codex session picker for Windows.'
    PowerShellVersion = '7.0'
    FunctionsToExport = @('cr','cra','cr-update','cr-uninstall')
    CmdletsToExport = @()
    VariablesToExport = @()
    AliasesToExport = @()
}
