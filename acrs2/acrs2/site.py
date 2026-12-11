"""Prepare the website files for publishing: python -m acrs2.site -> <repo>/.site/

The Stock Lab is the front page; the rotation report and insider ledger are linked pages.
The front page is written without its own <html>/<head> wrapper (the host adds one).
"""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".site"


def main():
    OUT.mkdir(exist_ok=True)
    s = (ROOT / "ACRS2_Stocks.html").read_text(encoding="utf-8")
    s = re.sub(r'^<!doctype html><html lang="en"><head><meta charset="utf-8">\s*<meta name="viewport"[^>]*>\s*', "", s)
    s = s.replace("</style></head><body><main>", "</style><main>", 1).replace("</script></body></html>", "</script>")
    (OUT / "stock-lab.html").write_text(s, encoding="utf-8")
    for f in ("ACRS2_Report.html", "ACRS2_Insiders.html"):
        shutil.copy(ROOT / f, OUT / f)
    print(f"site ready in {OUT}: stock-lab.html (front page), ACRS2_Report.html, ACRS2_Insiders.html")


if __name__ == "__main__":
    main()
