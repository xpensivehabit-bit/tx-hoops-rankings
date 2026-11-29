"""Parse the UIL 2026-28 alphabetical realignment list (Alpha_26-28.pdf, text via `pdftotext -layout`)
into a CSV of school, conference, enrollment and basketball district.

Usage: python3 parse_uil.py alpha.txt out.csv
"""
import re, sys, csv
rows = []
for l in open(sys.argv[1], encoding='utf-8', errors='replace').read().split('\n'):
    m = re.match(r'^(\S.*?)\s{2,}([1-6]A)\s+([\d.]+)', l)
    if not m:
        continue
    c = m.start(2)
    cols = {'vb': None, 'bb': None, 'fb': None, 'fb_div': None, 'fb_type': None}
    for t in re.finditer(r'\S+', l[m.end(3):]):
        off = m.end(3) + t.start() - c
        name = 'vb' if off < 35 else 'bb' if off < 50 else 'fb' if off < 62 else 'fb_div' if off < 70 else 'fb_type'
        cols[name] = t.group()
    rows.append({'uil_name': m.group(1).strip(), 'conference': m.group(2), 'enrollment': m.group(3),
                 'bb_district': cols['bb'] or '', 'vb_district': cols['vb'] or '', 'fb_type': cols['fb_type'] or ''})
with open(sys.argv[2], 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
print(len(rows), 'schools;', sum(1 for r in rows if r['bb_district']), 'with a basketball district')
