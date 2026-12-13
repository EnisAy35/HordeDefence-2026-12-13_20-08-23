"""docs/GDD.md -> docs/GDD.pdf

Gereken: `pip install markdown` ve Microsoft Edge (Windows'ta hazır).
Calistirma (repo kokunden):  python Tools/Docs/build_gdd_pdf.py
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

import markdown

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "GDD.md"
OUT = ROOT / "docs" / "GDD.pdf"

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10.5pt; color: #1d1f21; line-height: 1.45; }
h1 { font-size: 22pt; color: #7a1b12; border-bottom: 3px solid #7a1b12; padding-bottom: 6px; margin-top: 0; }
h2 { font-size: 14pt; color: #fff; background: #2f3a24; padding: 5px 10px; border-radius: 3px;
     margin-top: 22px; page-break-after: avoid; }
h3 { font-size: 12pt; color: #2f3a24; border-bottom: 1px solid #c9ccbf; page-break-after: avoid; }
blockquote { margin: 0 0 12px 0; padding: 6px 12px; background: #f3f1ea; border-left: 4px solid #b38b2d; color: #444; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9.5pt; page-break-inside: avoid; }
th { background: #e4e6dc; text-align: left; }
th, td { border: 1px solid #b9bcae; padding: 4px 7px; vertical-align: top; }
tr:nth-child(even) td { background: #fafaf6; }
pre { background: #20251c; color: #e8ead8; padding: 10px 12px; border-radius: 4px; font-size: 9pt;
      line-height: 1.25; page-break-inside: avoid; white-space: pre; }
code { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 9pt; }
p code, li code, td code { background: #eceee4; padding: 0 3px; border-radius: 2px; }
strong { color: #111; }
img { max-width: 100%; border-radius: 4px; margin: 6px 0 2px; page-break-inside: avoid; }
p:has(> img) { page-break-inside: avoid; }
em { color: #555; font-size: 9.5pt; }
h2 strong { color: #ffcf5a; }
"""


def find_browser():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if pathlib.Path(p).exists():
            return p
    return shutil.which("msedge") or shutil.which("chrome")


def main():
    body = markdown.markdown(SRC.read_text(encoding="utf-8"), extensions=["tables", "fenced_code", "sane_lists"])
    base = (ROOT / "docs").as_uri() + "/"
    html = f"<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'><base href='{base}'><title>HordeDefence GDD</title>" \
           f"<style>{CSS}</style></head><body>{body}</body></html>"
    browser = find_browser()
    if not browser:
        sys.exit("Edge/Chrome bulunamadi")
    with tempfile.TemporaryDirectory() as tmp:
        page = pathlib.Path(tmp) / "gdd.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--allow-file-access-from-files", f"--user-data-dir={tmp}\\profile", f"--print-to-pdf={OUT}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
    print(f"OK -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
