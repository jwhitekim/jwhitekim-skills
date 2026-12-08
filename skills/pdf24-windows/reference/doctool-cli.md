# pdf24-DocTool.exe quick reference

Path: `C:\Program Files\PDF24\pdf24-DocTool.exe`

These options are from memory of common DocTool usage and were NOT verified
against the current release. Always run `pdf24-DocTool.exe -help` first and
trust its output where it differs.

| Task | Command |
| --- | --- |
| Help | `pdf24-DocTool.exe -help` |
| Merge | `pdf24-DocTool.exe -join -outputFile out.pdf a.pdf b.pdf` |
| Compress | `pdf24-DocTool.exe -compress -dpi 150 -imageQuality 75 -outputFile out.pdf in.pdf` |
| Convert to PDF | `pdf24-DocTool.exe -convertToPdf -outputDir C:\out file.docx` |
| Apply profile | `pdf24-DocTool.exe -applyProfile -profile default/good -outputFile out.pdf in.pdf` |

Notes
- Quote the exe path in PowerShell and call it with `&`.
- Convert-to-PDF for Office files uses the PDF24 printer/converters installed with Creator.
- Features not exposed on the CLI (e.g. OCR in some versions) must be done in the Creator GUI or with an alternative tool.
