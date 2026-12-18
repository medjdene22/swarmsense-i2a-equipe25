#!/usr/bin/env python3
"""
SwarmSense – markdown -> PDF toolchain for the deliverables (docs/, 01_Rapport).

Usage:
  python3 make_pdf.py out.pdf in1.md [in2.md ...] [--svg figure1.svg ...]

Each .md is converted with python-markdown (tables enabled), the SVGs are
embedded full-width, everything is rendered by WeasyPrint.
"""
import argparse
import os
import re

import markdown
from weasyprint import HTML

CSS = """
@page { size: A4; margin: 2cm 1.8cm; @bottom-center { content: counter(page); } }
body { font-family: 'DejaVu Sans', sans-serif; font-size: 10.5px; line-height: 1.5; color: #212121; }
h1 { font-size: 20px; color: #12212e; border-bottom: 2px solid #1f5fa8; padding-bottom: 4px; }
h2 { font-size: 15px; color: #1f5fa8; margin-top: 18px; }
h3 { font-size: 12.5px; color: #37474f; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9.5px; }
th, td { border: 1px solid #b0bec5; padding: 4px 6px; text-align: left; }
th { background: #e8f1fb; }
code { background: #f5f5f5; padding: 1px 3px; font-size: 9px; }
pre { background: #f5f5f5; padding: 6px; font-size: 8.5px; white-space: pre-wrap; }
blockquote { color: #607d8b; border-left: 3px solid #90caf9; margin-left: 0; padding-left: 10px; }
img, svg { max-width: 100%; }
figure img { border: 1px solid #e0e0e0; }
"""

ITEM = re.compile(r"\s*([-*+]|\d+\.[)])\s")
FENCE = re.compile(r"\s*(```|~~~)")


def separate_run_in_lists(text):
    """python-markdown only starts a list after a blank line. A list written
    directly under a paragraph would be rendered as plain text ("run-in"
    bullets), so a blank line is inserted above it. Code fences are left
    untouched."""
    out, prev, in_fence = [], None, False
    for line in text.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence and ITEM.match(line) and prev is not None:
            follows_text = prev.strip() and not ITEM.match(prev) and not prev.lstrip().startswith((">", "|", "#"))
            if follows_text and not (line.startswith(("    ", "\t"))):
                out.append("")
        out.append(line)
        prev = line
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--svg", nargs="*", default=[])
    args = ap.parse_args()

    body = []
    for md_path in args.inputs:
        with open(md_path, encoding="utf-8") as f:
            text = f.read()
        body.append(markdown.markdown(separate_run_in_lists(text),
                                      extensions=["tables", "fenced_code"]))
    for svg_path in args.svg:
        with open(svg_path, encoding="utf-8") as f:
            svg = f.read()
        body.append(f'<figure>{svg}<figcaption>{os.path.basename(svg_path)}'
                    f'</figcaption></figure>')

    html = (f"<html><head><meta charset='utf-8'><style>{CSS}</style></head>"
            f"<body>{''.join(body)}</body></html>")
    HTML(string=html, base_url=os.getcwd()).write_pdf(args.out)
    print(f"wrote {args.out} ({os.path.getsize(args.out)} bytes)")


if __name__ == "__main__":
    main()
