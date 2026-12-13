---
name: pdf24-windows
description: "Use when installing PDF24 Creator on a Windows PC or processing PDFs there with its CLI pdf24-DocTool.exe (merge, compress, convert to PDF, PDF/A profile) — \"PDF24 설치해줘\", \"PDF 합쳐줘\", \"PDF 용량 줄여줘\". Windows only; on Linux or macOS use qpdf, Ghostscript, OCRmyPDF instead."
---

# PDF24 Creator on Windows

PDF24 Creator is a free Windows-only PDF suite. Installing it also installs a CLI:
`C:\Program Files\PDF24\pdf24-DocTool.exe`.

All commands below are PowerShell. Scripts live in this skill's `scripts/` folder.

## 1. Check the platform

If not on Windows (`$IsWindows` is `$false`, or `$env:OS` is not `Windows_NT`), stop and tell the user PDF24 is Windows-only. Offer the Linux/macOS alternatives in `reference/alternatives.md`.

## 2. Check whether PDF24 is installed

```powershell
powershell -ExecutionPolicy Bypass -File "${CLAUDE_SKILL_DIR}\scripts\install.ps1" -CheckOnly
```

Exit code 0 means installed, and the script prints the DocTool path. Exit code 1 means not installed.

## 3. Install (only with the user's OK)

Installing software changes the user's machine and needs administrator rights. Ask the user before running:

```powershell
powershell -ExecutionPolicy Bypass -File "${CLAUDE_SKILL_DIR}\scripts\install.ps1"
```

The script tries, in order:
1. `winget` (package found with `winget search PDF24`; the expected id is `geeksoftwareGmbH.PDF24Creator`, but the script uses whatever winget returns).
2. A local MSI the user downloaded from https://tools.pdf24.org/en/creator, passed with `-MsiPath <file>`, installed silently with `msiexec /qn`.

If neither works (no winget, no MSI, blocked by company policy), tell the user to download the installer from https://tools.pdf24.org/en/creator and run it by hand, then re-run step 2.

## 4. Learn the installed CLI before using it

DocTool options can differ between versions. Before the first real job in a session, run:

```powershell
& "C:\Program Files\PDF24\pdf24-DocTool.exe" -help
```

Compare its output with `reference/doctool-cli.md` and trust the `-help` output where they differ.

## 5. Run jobs

Use the wrapper, which finds DocTool and checks the output file exists:

```powershell
$s = "${CLAUDE_SKILL_DIR}\scripts\pdf24.ps1"
& $s merge    -Output merged.pdf  -Inputs a.pdf, b.pdf
& $s compress -Output small.pdf   -Inputs big.pdf -Dpi 150 -ImageQuality 75
& $s convert  -OutputDir .\out    -Inputs report.docx, sheet.xlsx
& $s profile  -Output out.pdf     -Inputs in.pdf -PdfProfile default/good
& $s raw      -- -help            # pass any DocTool arguments straight through
```

Rules:
- Never overwrite the user's input files; write to a new file or folder.
- Quote paths that contain spaces.
- After each job, report the output path and its size (and for compress, the size before and after).
- If an option is rejected, re-read `-help`, fix the arguments and retry once; then report the error text to the user.

## 6. When PDF24 can't do it

Some features (e.g. OCR) may be GUI-only. Then either open the PDF24 Creator app for the user (`Start-Process "C:\Program Files\PDF24\pdf24.exe"` if present) or use an open-source tool from `reference/alternatives.md`.
