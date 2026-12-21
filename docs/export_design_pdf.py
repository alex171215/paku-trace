"""Exports docs/DESIGN_DOCUMENT.md to docs/DESIGN_DOCUMENT.pdf via Playwright Chromium."""

from __future__ import annotations

import html
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MD_PATH = ROOT / "docs" / "DESIGN_DOCUMENT.md"
PDF_PATH = ROOT / "docs" / "DESIGN_DOCUMENT.pdf"


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    out = []
    in_ul = False
    for line in lines:
        esc = html.escape(line)
        esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
        esc = re.sub(r"`(.+?)`", r"<code>\1</code>", esc)
        if esc.startswith("### "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<h3>{esc[4:]}</h3>")
        elif esc.startswith("## "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<h2>{esc[3:]}</h2>")
        elif esc.startswith("# "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<h1>{esc[2:]}</h1>")
        elif esc.startswith("&gt; "):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<blockquote>{esc[5:]}</blockquote>")
        elif esc.startswith("- ") or re.match(r"^\d+\.\s+", esc):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            content = re.sub(r"^(-\s+|\d+\.\s+)", "", esc)
            out.append(f"<li>{content}</li>")
        elif esc.strip() == "---":
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append("<hr>")
        elif esc.strip():
            if in_ul:
                out.append("</ul>")
                in_ul = False
            out.append(f"<p>{esc}</p>")
    if in_ul:
        out.append("</ul>")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>
  body{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;max-width:820px;margin:28px auto;color:#18211b;line-height:1.5;font-size:11pt}}
  h1{{color:#14532d;border-bottom:2px solid #14532d;padding-bottom:6px;font-size:18pt}}
  h2{{color:#14532d;margin-top:18px;font-size:13.5pt}}
  code{{background:#f0f4f1;padding:1px 4px;border-radius:4px;font-size:9.5pt}}
  blockquote{{background:#fef3c7;border-left:4px solid #d97706;padding:8px 12px;margin:10px 0}}
  li{{margin-bottom:4px}}
</style></head><body>{''.join(out)}</body></html>"""


def main() -> None:
    html_str = md_to_html(MD_PATH.read_text(encoding="utf-8"))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html_str)
        page.pdf(path=str(PDF_PATH), format="A4", margin={"top": "16mm", "bottom": "16mm", "left": "16mm", "right": "16mm"})
        browser.close()
    print(f"Exported PDF -> {PDF_PATH} ({PDF_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
