<#
.SYNOPSIS
  Check for and install PDF24 Creator on Windows.
.PARAMETER CheckOnly
  Only check. Exit 0 if installed (prints DocTool path), 1 if not.
.PARAMETER MsiPath
  Path to a PDF24 Creator MSI downloaded from https://tools.pdf24.org/en/creator.
  Used when winget is missing or fails.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File pdf24-install.ps1 -CheckOnly
  powershell -ExecutionPolicy Bypass -File pdf24-install.ps1
  powershell -ExecutionPolicy Bypass -File pdf24-install.ps1 -MsiPath C:\Downloads\pdf24-creator.msi
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [string]$MsiPath
)

$ErrorActionPreference = 'Stop'

function Find-DocTool {
    $candidates = @(
        "$env:ProgramFiles\PDF24\pdf24-DocTool.exe",
        "${env:ProgramFiles(x86)}\PDF24\pdf24-DocTool.exe"
    )
    foreach ($c in $candidates) { if ($c -and (Test-Path $c)) { return $c } }
    $cmd = Get-Command pdf24-DocTool.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal $id).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

if ($env:OS -ne 'Windows_NT') {
    Write-Error 'PDF24 Creator is Windows-only.'
    exit 2
}

$tool = Find-DocTool
if ($tool) {
    Write-Output "INSTALLED: $tool"
    exit 0
}
if ($CheckOnly) {
    Write-Output 'NOT INSTALLED'
    exit 1
}

if (-not (Test-Admin)) {
    Write-Warning 'Not running as administrator. The installer may ask for elevation (UAC) or fail.'
}

$installed = $false

# 1) winget
if (-not $MsiPath -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    $common = @('-e', '--silent', '--accept-package-agreements', '--accept-source-agreements')
    Write-Output 'Trying winget (id geeksoftwareGmbH.PDF24Creator)...'
    winget install --id geeksoftwareGmbH.PDF24Creator @common
    if ($LASTEXITCODE -ne 0) {
        Write-Output 'Id not found or failed; trying winget by name "PDF24 Creator"...'
        winget install --name 'PDF24 Creator' @common
    }
    $installed = [bool](Find-DocTool)
}

# 2) MSI
if (-not $installed -and $MsiPath) {
    if (-not (Test-Path $MsiPath)) { Write-Error "MSI not found: $MsiPath"; exit 1 }
    Write-Output "Installing MSI silently: $MsiPath"
    $p = Start-Process msiexec.exe -ArgumentList @('/i', "`"$MsiPath`"", '/qn', '/norestart') -Wait -PassThru -Verb RunAs
    Write-Output "msiexec exit code: $($p.ExitCode)"
    $installed = [bool](Find-DocTool)
}

$tool = Find-DocTool
if ($tool) {
    Write-Output "INSTALLED: $tool"
    exit 0
}

Write-Output @'
NOT INSTALLED. Next steps:
  - Download the installer (exe or MSI) from https://tools.pdf24.org/en/creator
  - Run it by hand, or re-run this script with -MsiPath <path-to-msi>
  - On a company PC, installation may be blocked by policy; ask IT.
'@
exit 1
