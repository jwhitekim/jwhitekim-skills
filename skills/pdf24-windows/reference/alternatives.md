# Open-source alternatives (Linux, macOS, or when PDF24 can't do it)

| Task | Tool | Example |
| --- | --- | --- |
| Merge / split / rotate / encrypt | qpdf | `qpdf --empty --pages a.pdf b.pdf -- out.pdf` |
| Compress | Ghostscript | `gs -sDEVICE=pdfwrite -dPDFSETTINGS=/ebook -o out.pdf in.pdf` |
| OCR (Korean + English) | OCRmyPDF + Tesseract | `ocrmypdf -l kor+eng scan.pdf out.pdf` |
| Images to PDF | img2pdf | `img2pdf *.jpg -o out.pdf` |
| PDF to images | Poppler | `pdftoppm -png -r 150 in.pdf page` |
| Office to PDF | LibreOffice | `soffice --headless --convert-to pdf file.docx` |
| All-in-one web UI | Stirling-PDF | `docker run -d -p 8080:8080 stirlingtools/stirling-pdf:latest` |

Windows installs: `winget install qpdf.qpdf`, `winget install ArtifexSoftware.GhostScript`,
or use Stirling-PDF via Docker Desktop. Check ids with `winget search <name>`.
