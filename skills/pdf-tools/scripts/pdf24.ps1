<#
.SYNOPSIS
  Thin wrapper around PDF24's pdf24-DocTool.exe.
.DESCRIPTION
  Actions: merge, compress, convert, profile, raw.
  Option names follow common DocTool usage; check `pdf24-DocTool.exe -help`
  on the installed version and use `raw` if they differ.
.EXAMPLE
  .\pdf24.ps1 merge    -Output merged.pdf -Inputs a.pdf, b.pdf
  .\pdf24.ps1 compress -Output small.pdf  -Inputs big.pdf -Dpi 150 -ImageQuality 75
  .\pdf24.ps1 convert  -OutputDir .\out   -Inputs report.docx
  .\pdf24.ps1 profile  -Output out.pdf    -Inputs in.pdf -PdfProfile default/good
  .\pdf24.ps1 raw -- -help
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('merge', 'compress', 'convert', 'profile', 'raw')]
    [string]$Action,
    [string[]]$Inputs,
    [string]$Output,
    [string]$OutputDir,
    [int]$Dpi = 150,
    [int]$ImageQuality = 75,
    [string]$PdfProfile = 'default/good',
    [Parameter(ValueFromRemainingArguments)]
    [string[]]$Rest
)

$ErrorActionPreference = 'Stop'

$dt = @(
    "$env:ProgramFiles\PDF24\pdf24-DocTool.exe",
    "${env:ProgramFiles(x86)}\PDF24\pdf24-DocTool.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $dt) {
    Write-Error 'pdf24-DocTool.exe not found. Run pdf24-install.ps1 first.'
    exit 1
}

function Resolve-Inputs {
    if (-not $Inputs) { throw 'No -Inputs given.' }
    foreach ($i in $Inputs) {
        if (-not (Test-Path $i)) { throw "Input not found: $i" }
        (Resolve-Path $i).Path
    }
}

function Assert-NotInput([string]$out) {
    $full = [IO.Path]::GetFullPath($out)
    foreach ($i in $Inputs) {
        if ([IO.Path]::GetFullPath($i) -eq $full) { throw "Output would overwrite input: $out" }
    }
    $full
}

function Report([string]$path) {
    if (Test-Path $path) {
        $kb = [math]::Round((Get-Item $path).Length / 1KB, 1)
        Write-Output "OK: $path ($kb KB)"
    } else {
        Write-Error "DocTool finished but output was not found: $path"
        exit 1
    }
}

switch ($Action) {
    'merge' {
        $in = @(Resolve-Inputs); $out = Assert-NotInput $Output
        & $dt -join -outputFile $out @in
        Report $out
    }
    'compress' {
        $in = @(Resolve-Inputs); $out = Assert-NotInput $Output
        $before = [math]::Round(((Get-Item $in[0]).Length) / 1KB, 1)
        & $dt -compress -dpi $Dpi -imageQuality $ImageQuality -outputFile $out @in
        Write-Output "Before: $before KB"
        Report $out
    }
    'convert' {
        $in = @(Resolve-Inputs)
        if (-not $OutputDir) { $OutputDir = '.\pdf24-out' }
        New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
        $od = (Resolve-Path $OutputDir).Path
        & $dt -convertToPdf -outputDir $od @in
        Get-ChildItem $od -Filter *.pdf | ForEach-Object { Report $_.FullName }
    }
    'profile' {
        $in = @(Resolve-Inputs); $out = Assert-NotInput $Output
        & $dt -applyProfile -profile $PdfProfile -outputFile $out @in
        Report $out
    }
    'raw' {
        & $dt @Rest
    }
}
exit $LASTEXITCODE
