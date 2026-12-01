"""Private-school districts from MaxPreps (snapshots/directory/private_leagues_2026-27.txt).

A school on a private league's roster for a gender gets that league as its district for that gender
(district_boys / district_girls) and the league's association as its class for that gender: TAPPS 1A-6A, SPC
(Southwest Prep), TAIAO, TCAF, TCAL, TCSAAL or HCAL. The roster is MaxPreps' own listing, so it outranks the
division-scoreboard guess in build.py. A UIL school with a real UIL basketball district keeps it; a UIL match with no
basketball district (an auto name match like The Awty International -> "H International") is dropped in favour of
the league. Roster schools missing from schools.csv are added with their county from the MaxPreps city.

    python3 directory/leagues.py     # applies the rosters to data/schools.csv in place, then re-sets metros
"""
import csv, collections, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAP = ROOT / 'snapshots/directory/private_leagues_2026-27.txt'
UIL = {'6A', '5A', '4A', '3A', '2A', '1A'}
# when a school is on two rosters for one gender, the first matching association wins
ORDER = ['TAPPS', 'Southwest Prep', 'TAIAO', 'TCAF', 'HCAL', 'TCAL 1A', 'TCAL 6A', 'TCAL', 'TCSAAL']


def class_of(league):
    m = re.match(r'TAPPS (\dA) District', league)
    if m:
        return 'TAPPS ' + m.group(1)
    if league.startswith('Southwest Prep'):
        return 'SPC'
    for a in ('TAIAO', 'TCAF', 'TCAL', 'TCSAAL', 'HCAL'):
        if league.startswith(a):
            return a
    return 'Private (unverified)'


def rank(league):
    return next(i for i, a in enumerate(ORDER + ['']) if league.startswith(a))


def rosters():
    mem, info = collections.defaultdict(dict), {}
    for l in open(SNAP, encoding='utf-8'):
        if not l.startswith('L|'):
            continue
        _, g, league, k, path, name = l.rstrip('\n').split('|')
        cur = mem[k].get(g)
        if cur is None or rank(league) < rank(cur):
            mem[k][g] = league
        info[k] = (path, name)
    return mem, info


def apply(rows, cc=None):
    """rows: schools.csv dicts (changed in place; new roster schools appended). cc: city -> county table from geo.py."""
    mem, info = rosters()
    by_key = {r['team_key']: r for r in rows}
    fields = list(rows[0]) if rows else []
    how = collections.Counter()
    for k, info_k in info.items():
        if k not in by_key:
            path, name = info_k
            r = {f: '' for f in fields}
            r.update(team_key=k, name=name, source='maxpreps-district-2026-27', genders=''.join(g[0] for g in ('boys', 'girls') if g in mem[k]))
            rows.append(r); by_key[k] = r; how['added'] += 1
    for r in rows:
        r.setdefault('district_boys', ''); r.setdefault('district_girls', '')
        k = r['team_key']
        if k not in mem:
            continue
        has_uil_district = r.get('class') in UIL and re.match(r'^\d+-\dA$', r.get('district') or '')
        if has_uil_district:
            how['kept UIL district'] += 1
            continue
        if r.get('match') == 'manual' and r.get('uil_name'):
            how['kept manual UIL match'] += 1
            continue
        if r.get('class') in UIL:   # UIL name match without a basketball district: the league roster wins
            r.update(uil_name='', enrollment='', district='', region='')
            how['dropped UIL match without district'] += 1
        path, _ = info[k]
        if not r.get('city') and path:
            r['city'] = path.split('/')[0].replace('-', ' ').title()
        if not r.get('county') and cc is not None:
            sys.path.insert(0, str(ROOT / 'directory'))
            from geo import norm_city
            c = norm_city(r['city'])   # MaxPreps writes some cities as one word ("Sugarland")
            v = cc.get(c) or {x.replace(' ', ''): y for x, y in cc.items()}.get(c.replace(' ', ''))
            r['county'] = v['county'].title() if v else ''
        for g in ('boys', 'girls'):
            if g in mem[k]:
                r['district_' + g] = mem[k][g]
                r['class_' + g] = class_of(mem[k][g])
        r['class'] = r.get('class_boys') if 'boys' in mem[k] else r.get('class_girls')
        if not (r.get('class') in UIL):
            r['district'] = r['district_boys'] or r['district_girls']
        r['match'] = 'private-league'
        how['private league'] += 1
    return how


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT / 'directory'))
    from geo import load_city_county
    import metros
    src = ROOT / 'directory/sources'
    cc = load_city_county(src / 'tea_directory.csv', src / 'census_place_by_county.txt')
    p = ROOT / 'data/schools.csv'
    rows = list(csv.DictReader(open(p, encoding='utf-8')))
    how = apply(rows, cc)
    metros.assign(rows, metros.overrides())
    fields = list(rows[0]) + [f for f in ('district_boys', 'district_girls') if f not in rows[0]]
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    print(dict(how))
