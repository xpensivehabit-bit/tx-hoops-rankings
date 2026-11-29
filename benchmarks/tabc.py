"""Read the weekly TABC rankings (tabchoops.org) and match each ranked team to our school directory.

Usage: python3 benchmarks/tabc.py            -> snapshots/benchmarks/tabc/<date>/*.html, data/benchmarks/tabc_<gender>.csv
TABC ranks the top 25 in each UIL class and the top 10 in each private class, boys and girls, every Monday.
Matching is done within the same class: TABC abbreviates ("Mans Lake Ridge", "Bmt West Brook", "Cy Falls"),
so each name is compared against our school name and UIL name; unsure matches are marked for review.
"""
import csv, datetime, difflib, html, pathlib, re, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'directory'))
from build import norm

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = {('boys', 'uil'): 'uil-boys-rankings', ('girls', 'uil'): 'uil-girls-rankings',
         ('boys', 'private'): 'private-school-boys-rankings', ('girls', 'private'): 'private-school-girls-rankings'}
ABBR = {'mans': 'mansfield', 'bmt': 'beaumont', 'pfl': 'pflugerville', 'burl': 'burleson', 'fw': 'fort worth',
        'fb': 'fort bend', 'hou': 'houston', 'cy': 'cypress', 'sa': 'san antonio', 'cc': 'corpus christi',
        'ep': 'el paso', 'lub': 'lubbock', 'dal': 'dallas', 'arl': 'arlington', 'centennal': 'centennial',
        'rr': 'round rock', 'gp': 'grand prairie', 'nrh': 'north richland hills', 'psja': 'pharr san juan alamo'}


def fetch(date_dir):
    date_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for key, slug in PAGES.items():
        p = date_dir / f'{slug}.html'
        subprocess.run(['curl', '-s', '--max-time', '30', '-o', str(p), f'https://tabchoops.org/{slug}/'], check=True)
        out[key] = p.read_text(encoding='utf-8', errors='replace')
    return out


def parse(page):
    t = html.unescape(re.sub(r'<[^>]+>', '\n', re.sub(r'<script.*?</script>|<style.*?</style>', '', page, flags=re.S)))
    lines = [l.strip() for l in t.split('\n') if l.strip()]
    asof = next((l for l in lines if re.match(r'^[A-Z][a-z]+ \d{1,2}, 20\d\d$', l)), '')
    rows, cls = [], None
    for l in lines:
        m = re.match(r'^(Class \d A|Class \dA|TAPPS.*|SPC.*|[1-6]A(?:\s*/.*)?|TCAL.*|TCSAAL.*)$', l)
        if m and len(l) < 40:
            cls = l.replace('Class ', '').replace(' A', 'A').strip()
            continue
        m = re.match(r'^(\d{1,2})\.\s+(.+?)\s*\((\d+)-(\d+)\)', l)
        if m and cls:
            rows.append({'class': cls, 'rank': int(m.group(1)), 'tabc_name': m.group(2).strip(),
                         'wins': int(m.group(3)), 'losses': int(m.group(4))})
    return asof, rows


def tnorm(s):
    w = [ABBR.get(x, x) for x in norm(s).split()]
    return ' '.join(w)


def match(rows, schools, gender):
    fixed = {}
    p = ROOT / 'benchmarks/tabc_matches.csv'   # permanent manual matches: tabc_name,team_key
    if p.exists():
        fixed = {r['tabc_name']: r['team_key'] for r in csv.DictReader(open(p, encoding='utf-8'))}
    byk = {s['team_key']: s for s in schools}
    out = []
    for r in rows:
        if r['tabc_name'] in fixed and fixed[r['tabc_name']] in byk:
            s = byk[fixed[r['tabc_name']]]
            out.append({**r, 'team_key': s['team_key'], 'our_name': s['name'], 'match_score': 1.0, 'match': 'manual', 'alternatives': ''})
            continue
        raw = r['tabc_name'].replace('–', ' - ').replace('—', ' - ')
        hint = tnorm(raw.split(' - ')[-1]) if ' - ' in raw or re.search(r'-\s', raw) else ''
        tn = tnorm(re.split(r'\s+-\s*|-\s+', raw)[0]) if hint else tnorm(raw)
        full = tnorm(raw.replace('-', ' '))
        uil_class = re.match(r'^[1-6]A$', r['class'])
        pool = [s for s in schools if (s['class_' + gender] == r['class']) if uil_class] if uil_class else \
               [s for s in schools if not re.match(r'^[1-6]A$', s['class'] or '')]
        best = []
        for s in pool:
            cands = {norm(s['name']), tnorm(s['uil_name'] or ''), tnorm((s['city'] or '') + ' ' + s['name'])}
            sc = max(difflib.SequenceMatcher(None, tn, c).ratio() for c in cands if c)
            if tn in cands:
                sc = 1.15   # exact name beats a partial name with a town hint ("North Crowley" vs "Crowley")
            elif any(c and (c.endswith(' ' + tn) or tn.endswith(' ' + c)) for c in cands):
                sc = max(sc, 0.95)
            city = norm(s['city'] or '')
            if city and (city == hint or (' ' + city + ' ') in (' ' + full + ' ')):
                sc += 0.1   # TABC names the town ("Frisco Memorial", "Trinity Christian - Lubbock")
            best.append((sc, s))
        best.sort(key=lambda x: -x[0])
        top = best[0] if best else (0, None)
        sure = top[1] is not None and top[0] >= 0.8 and (len(best) < 2 or top[0] - best[1][0] >= 0.08)
        out.append({**r, 'team_key': top[1]['team_key'] if top[1] else '', 'our_name': top[1]['name'] if top[1] else '',
                    'match_score': round(top[0], 2), 'match': 'auto' if sure else 'review',
                    'alternatives': '; '.join(f"{s['name']} ({s['city']})" for sc, s in best[1:3])})
    return out


def main():
    today = datetime.date.today().isoformat()
    pages = fetch(ROOT / 'snapshots/benchmarks/tabc' / today)
    schools = list(csv.DictReader(open(ROOT / 'data/schools.csv', encoding='utf-8')))
    (ROOT / 'data/benchmarks').mkdir(parents=True, exist_ok=True)
    for gender in ('boys', 'girls'):
        allrows, asof = [], ''
        for kind in ('uil', 'private'):
            a, rows = parse(pages[(gender, kind)])
            asof = asof or a
            allrows += match(rows, schools, gender)
        with open(ROOT / f'data/benchmarks/tabc_{gender}.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['class', 'rank', 'tabc_name', 'wins', 'losses', 'team_key', 'our_name', 'match_score', 'match', 'alternatives'])
            w.writeheader(); w.writerows(allrows)
        n_rev = sum(1 for r in allrows if r['match'] == 'review')
        print(gender, 'TABC as of', asof, '|', len(allrows), 'ranked teams |', n_rev, 'need a match review',
              '| classes:', sorted({r['class'] for r in allrows}))


if __name__ == '__main__':
    main()
