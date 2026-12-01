"""Metros as MaxPreps draws them (its 18 Texas "Metros", i.e. TV markets).

A school's metro is the MaxPreps metro whose 2025-26 basketball rankings list it
(snapshots/directory/maxpreps_metros_2025-26.txt). A school listed under two metros, or under none (new or
unranked last season), gets the metro most of its county's single-listed schools are in; no such schools
in the county = no metro. A metro set in directory/overrides.csv always wins.

    python3 directory/metros.py      # re-sets the metro column of data/schools.csv in place (nothing else changes)
"""
import csv, collections, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SNAP = ROOT / 'snapshots/directory/maxpreps_metros_2025-26.txt'
# MaxPreps slug -> the label we show. Dallas is DFW (Dallas and Fort Worth are one metro); Lawton is in Oklahoma.
LABELS = {'abilene': 'Abilene', 'amarillo': 'Amarillo', 'austin': 'Austin', 'beaumont': 'Beaumont',
          'corpus-christi': 'Corpus Christi', 'dallas': 'DFW', 'el-paso': 'El Paso', 'harlingen': 'Harlingen',
          'houston': 'Houston', 'laredo': 'Laredo', 'lubbock': 'Lubbock', 'odessa': 'Odessa',
          'san-angelo': 'San Angelo', 'san-antonio': 'San Antonio', 'tyler': 'Tyler', 'victoria': 'Victoria',
          'waco': 'Waco', 'wichita-falls-and-lawton': 'Wichita Falls'}


def listed():
    out = collections.defaultdict(set)
    for l in open(SNAP, encoding='utf-8'):
        if l.startswith('M|'):
            _, k, slug = l.strip().split('|')
            out[k].add(LABELS[slug])
    return out


def assign(rows, overrides=None):
    """rows: dicts with team_key, county, metro. Sets row['metro']; returns how each was decided."""
    mp, overrides = listed(), overrides or {}
    by_county = collections.defaultdict(collections.Counter)
    for r in rows:
        ms = mp.get(r['team_key'], set())
        if len(ms) == 1 and r.get('county'):
            by_county[r['county'].upper()][next(iter(ms))] += 1
    how = collections.Counter()
    for r in rows:
        k, ms, cnt = r['team_key'], mp.get(r['team_key'], set()), by_county.get((r.get('county') or '').upper())
        if overrides.get(k):
            r['metro'], h = overrides[k], 'override'
        elif len(ms) == 1:
            r['metro'], h = next(iter(ms)), 'maxpreps'
        elif ms:
            pick = [m for m, _ in cnt.most_common() if m in ms] if cnt else []
            r['metro'], h = (pick[0] if pick else sorted(ms)[0]), 'maxpreps-two-county'
        else:
            r['metro'], h = (cnt.most_common(1)[0][0] if cnt else ''), ('county' if cnt else 'none')
        how[h] += 1
    return how


def overrides():
    p = ROOT / 'directory/overrides.csv'
    return {r['team_key']: r['metro'] for r in csv.DictReader(open(p, encoding='utf-8')) if r.get('metro')} if p.exists() else {}


if __name__ == '__main__':
    p = ROOT / 'data/schools.csv'
    rows = list(csv.DictReader(open(p, encoding='utf-8')))
    before = {r['team_key']: r['metro'] for r in rows}
    how = assign(rows, overrides())
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print('decided by', dict(how))
    print('metros', dict(sorted(collections.Counter(r['metro'] or '-' for r in rows).items())))
    moved = collections.Counter((before[r['team_key']] or '-', r['metro'] or '-') for r in rows if before[r['team_key']] != r['metro'])
    print('changed', sum(moved.values()), dict(moved.most_common(12)))
