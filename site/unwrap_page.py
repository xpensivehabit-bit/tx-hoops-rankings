"""Prepare a page read with the built-in Artifact tool for republishing.

The built-in Artifact tool wraps the page it publishes in an extra document skeleton
(`<!doctype html><html><head><meta charset=utf8>...<body>` ... `</body></html>`). A run that reads
the live page and republishes it would add one more layer every day, so this strips every such
layer and writes the page as it was originally published.

Usage: python3 site/unwrap_page.py <saved page from Artifact read> <output file>
Prints how many layers were removed. Exits non-zero (and writes nothing) if the result
doesn't start with a doctype.
"""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()

HEAD = re.compile(
    r"\A\s*<!doctype html><html><head><meta charset=utf8>"
    r"(?:(?!<!doctype)[\s\S]){0,2000}?</head><body>",
    re.I,
)
TAIL = re.compile(r"\s*</body></html>\s*\Z", re.I)

layers = 0
while True:
    m = HEAD.match(s)
    if not m:
        break
    rest = s[m.end():]
    if not re.match(r"\s*<!doctype", rest, re.I):
        break  # not a wrapper around a whole page: leave it
    s = TAIL.sub("", rest, count=1).lstrip("\r\n")
    layers += 1

if not re.match(r"\s*<!doctype html", s, re.I):
    sys.exit("result does not start with a doctype; not writing " + dst)
open(dst, "w", encoding="utf-8").write(s)
print(f"removed {layers} wrapper layer(s); wrote {dst} ({len(s.encode('utf-8'))} bytes)")
