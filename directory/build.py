"""Build the school directory: every MaxPreps team key -> school, city, county, metro, UIL class and district.

Inputs (see directory/README.md for where each comes from):
  snapshots/directory/maxpreps_2025-26.txt  verified MaxPreps school list (key, city slug, name)
  sources/uil_2026_28.csv                    UIL 2026-28 realignment (parse_uil.py)
  sources/tea_directory.csv                  TEA AskTED school directory download
  sources/census_place_by_county.txt         Census 2020 place -> county
  data/master_games.sqlite                    teams seen in games (adds teams missing from the MaxPreps list)
  directory/overrides.csv                    manual corrections (always win)
Output: data/schools.csv and data/directory_review.csv (matches that need a human look).

Usage: python3 directory/build.py
"""
import csv, re, sqlite3, collections, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from geo import load_city_county, norm_city, metro_of
import metros as mp_metros
import leagues as mp_leagues

DEBUG = {}
ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'directory' / 'sources'

# UIL abbreviations at the start of a name, expanded to the words MaxPreps uses
ABBR = [(r'^sa ', 'san antonio '), (r'^fw ', 'fort worth '), (r'^ft worth ', 'fort worth '), (r'^cc ', 'corpus christi '),
        (r'^ep ', 'el paso '), (r'^h ', 'houston '), (r'^psja ', 'pharr san juan alamo '), 
        (r'^il ', 'iltexas '), (r'^nisd ', 'northside '), (r'^ft ', 'fort '), (r'^cyp ', 'cypress '),
        (r'^lc ', 'league city '), (r'^frndswd ', 'friendswood '), (r'^rr ', 'round rock '), (r'^lh ', 'liberty hill '),
        (r'^wf ', 'wichita falls '), (r'^woodlands ', 'the woodlands '), (r'^de soto$', 'desoto')]
WORDS = {'acad': 'academy', 'coll': 'collegiate', 'univ': 'university', 'tech': 'technology', 'ec': 'early college',
         'sch': 'school', 'prep': 'preparatory', 'mt': 'mount', 'st': 'saint', 'n': 'north', 's': 'south',
         'e': 'east', 'w': 'west', 'hs': '', 'h s': '', 'pt': 'point', 'cent': 'centennial', 'crk': 'creek',
         'mem': 'memorial', 'consol': 'consolidated', 'cons': 'consolidated', 'hts': 'heights', 'sci': 'science',
         'sr': '', 'ctr': 'center', 'intl': 'international'}


def norm(s):
    s = s.lower().replace('&', ' and ').replace('’', '').replace("'", '').replace('.', ' ').replace('/', ' ')
    s = re.sub(r'[-,()]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    for a, b in ABBR:
        s = re.sub(a, b, s)
    s = ' '.join(WORDS.get(w, w) for w in s.split())
    s = re.sub(r'\b(high school|high|school)$', '', s).strip()
    return re.sub(r'\s+', ' ', s).strip()


def load_maxpreps():
    rows = {}
    for l in open(ROOT / 'snapshots/directory/maxpreps_2025-26.txt', encoding='utf-8'):
        p = l.rstrip('\n').split('|')
        if p[0] == 'D':
            rows[p[1]] = {'key': p[1], 'city_slug': p[2], 'team_slug': p[3], 'name': p[4], 'genders': p[5], 'source': 'maxpreps-rankings-2025-26'}
    return rows


def main():
    cc = load_city_county(SRC / 'tea_directory.csv', SRC / 'census_place_by_county.txt')
    uil = list(csv.DictReader(open(SRC / 'uil_2026_28.csv', encoding='utf-8')))
    mp = load_maxpreps()
    # teams seen in games but not on last season's MaxPreps lists (new programs, out of state, non-varsity)
    con = sqlite3.connect(ROOT / 'data/master_games.sqlite')
    for k, name, genders in con.execute('SELECT team_key, name, genders FROM teams'):
        if k not in mp and k != '00000000':
            mp[k] = {'key': k, 'city_slug': '', 'team_slug': '', 'name': name, 'genders': ''.join(g[0] for g in (genders or '').split()), 'source': 'scoreboard-only'}

    # prefix -> counties (districts and cities from TEA), used to check a UIL prefix against the school's county
    prefix_counties = collections.defaultdict(set)
    for r in csv.DictReader(open(SRC / 'tea_directory.csv', encoding='utf-8-sig', errors='replace')):
        if '12' not in (r.get('Grade Range') or '') or r.get('District Type') != 'INDEPENDENT':
            continue
        county = r['County Name'].replace(' COUNTY', '').strip()
        d = norm(re.sub(r'\b(C?ISD|MSD|CONSOLIDATED ISD)\b', '', r['District Name']))
        prefix_counties[d].add(county)
        prefix_counties[norm(r['School City'])].add(county)
    for city, v in cc.items():
        prefix_counties[norm(city)].update(v['all_counties'])
    prefix_counties['cypress'].add('HARRIS')
    prefix_counties['northside'].update({'BEXAR'})

    def county_of(slug):
        v = cc.get(norm_city(slug.replace('-', ' '))) if slug else None
        return v['county'] if v else ''

    for s in mp.values():
        s['county'] = county_of(s['city_slug'])
        s['metro'] = metro_of(s['county'])
        s['n'] = norm(s['name'])
        s['c'] = norm(s['city_slug'].replace('-', ' '))

    # candidate pairs with scores
    by_name = collections.defaultdict(list)
    for s in mp.values():
        by_name[s['n']].append(s)
    by_last = collections.defaultdict(list)
    for s in mp.values():
        t = s['n'].split()
        for j in range(1, len(t)):
            by_last[' '.join(t[j:])].append(s)   # "sam rayburn" is findable as "rayburn"
    def prefix_score(prefix, s):
        pc = prefix_counties.get(prefix, set())
        if prefix == s['c']:
            return 3.5   # the prefix is the school's own city
        if s['county'] and s['county'] in pc:
            return 3
        if s['metro'] and s['metro'] in {metro_of(c) for c in pc}:
            return 2   # same metro, mailing city in a neighboring county (Grand Oaks: Spring mailing, Conroe ISD)
        return 1
    pairs = []
    for i, u in enumerate(uil):
        un = norm(u['uil_name'])
        u['n'] = un
        toks = un.split()
        for cut in range(0, len(toks)):
            prefix, core = ' '.join(toks[:cut]), ' '.join(toks[cut:])
            for s in by_name.get(core, []):
                if not prefix:
                    if s['c'] == core:
                        score = 3.5   # bare UIL name = the school's own town ("Wylie" in Wylie)
                    else:
                        # the name's own leading words are a city/district in the school's county ("Plano East")
                        t = core.split()
                        own = max([prefix_score(' '.join(t[:j]), s) for j in range(1, len(t))] or [0])
                        town = s['county'] and s['county'] in prefix_counties.get(core, set())
                        score = 3 if (own >= 3 or town) else (2 if len(by_name[core]) == 1 else 1)
                else:
                    score = prefix_score(prefix, s)
                pairs.append((score, -cut, i, s['key']))
            if prefix and len(core) > 3:
                for s in by_last.get(core, []):
                    # a suffix match ranks below any exact-name match ("Pasadena Rayburn" -> "Sam Rayburn")
                    pairs.append((min(2, prefix_score(prefix, s)) - 0.5, -cut - 50, i, s['key']))
    DEBUG.update(pairs=pairs, uil=uil, mp=mp)
    # one-to-one, best first; a tie at the top for either side goes to review
    pairs.sort(reverse=True)
    best_u = collections.defaultdict(list)
    best_s = collections.defaultdict(list)
    for sc, negcut, i, k in pairs:
        best_u[i].append((sc, k))
        best_s[k].append((sc, i))
    used_u, used_s, match, review = set(), set(), {}, []
    for sc, negcut, i, k in pairs:
        if i in used_u or k in used_s or sc < 1.5:
            continue
        top_u = {x[1] for x in best_u[i] if x[0] == sc and x[1] not in used_s}
        top_s = {x[1] for x in best_s[k] if x[0] == sc and x[1] not in used_u}
        if len(top_u) > 1 or len(top_s) > 1:
            continue  # ambiguous at this score: leave for review
        match[k] = (i, sc)
        used_u.add(i); used_s.add(k)

    # manual overrides
    ov = {}
    p = ROOT / 'directory/overrides.csv'
    if p.exists():
        for r in csv.DictReader(open(p, encoding='utf-8')):
            ov[r['team_key']] = r

    # private-league divisions (TAPPS 1A-6A, SPC, TCAL, ...) read from MaxPreps' division scoreboards.
    # Accepted per gender only when one division holds all of the team's games and there were 3+ of them;
    # with fewer games a team can look like a member of its opponents' division.
    priv = collections.defaultdict(dict)
    pfile = ROOT / 'snapshots/directory/private_divisions_2026-27.txt'
    if pfile.exists():
        for l in open(pfile, encoding='utf-8'):
            p = l.rstrip('\n').split('|')
            if p[0] == 'P' and '+' not in p[3] and int(p[4]) >= 3:
                d = p[3].replace('Southwest Prep', 'SPC')
                priv[p[1]][p[2]] = re.sub(r'^TAIAO \d$', 'TAIAO', d)
    out, clash = [], []
    for k, s in sorted(mp.items(), key=lambda x: x[1]['name']):
        row = {'team_key': k, 'name': s['name'], 'city': s['city_slug'].replace('-', ' ').title(), 'county': s['county'].title(),
               'metro': s['metro'], 'genders': s['genders'], 'uil_name': '', 'class': '', 'class_boys': '', 'class_girls': '',
               'district': '', 'region': '',
               'enrollment': '', 'match': '', 'source': s['source']}
        if k in match:
            u = uil[match[k][0]]
            d = int(u['bb_district']) if u['bb_district'] else None
            row.update(uil_name=u['uil_name'], enrollment=u['enrollment'], match='auto' if match[k][1] >= 3 else ('auto-name' if match[k][1] >= 2 else 'auto-suffix'))
            if d:
                row.update({'class': u['conference'], 'district': f"{d}-{u['conference']}", 'region': ['I', 'II', 'III', 'IV'][(d - 1) // 8]})
            else:
                row.update({'class': u['conference'], 'district': 'none (no varsity basketball listed)'})
        else:
            cands = sorted({uil[i]['uil_name'] for sc, i in best_s.get(k, []) if sc >= 1})
            row['match'] = 'none'
            if cands:
                review.append({'team_key': k, 'name': s['name'], 'city': row['city'], 'county': row['county'], 'candidates': '; '.join(cands[:6])})
        if k in ov:
            o = ov[k]
            if o.get('uil_name'):
                hit = [u for u in uil if u['uil_name'] == o['uil_name']]
                if not hit:
                    raise SystemExit(f"overrides.csv: no UIL school named {o['uil_name']!r}")
                u = hit[0]
                d = int(u['bb_district']) if u['bb_district'] else None
                row.update(uil_name=u['uil_name'], enrollment=u['enrollment'], **{'class': u['conference']},
                           district=f"{d}-{u['conference']}" if d else 'none (no varsity basketball listed)',
                           region=['I', 'II', 'III', 'IV'][(d - 1) // 8] if d else '')
                taken = [kk for kk, (ii, sc) in match.items() if uil[ii]['uil_name'] == o['uil_name'] and kk != k]
                for kk in taken:   # the override wins; the auto match it displaces goes to review
                    clash.append(kk)
            for f in ('class', 'district', 'county', 'metro'):
                if o.get(f):
                    row[f] = o[f].title() if f == 'county' else o[f]
            if o.get('county') and not o.get('metro'):
                row['metro'] = metro_of(o['county'])
            row['match'] = 'manual'
        if row['class']:
            row['class_boys'] = row['class_girls'] = row['class']
        else:
            pb, pg = priv.get(k, {}).get('boys', ''), priv.get(k, {}).get('girls', '')
            unknown = 'Private (unverified)' if (row['source'] != 'scoreboard-only' or row['county']) else ''
            row['class_boys'], row['class_girls'] = pb or unknown, pg or unknown
            row['class'] = pb or pg or unknown
            if pb or pg:
                row['match'] = 'private-division'
        out.append(row)

    # private-school districts and classes from MaxPreps' league rosters (directory/leagues.py)
    mp_leagues.apply(out, cc)
    # metros as MaxPreps draws them (the county-based metro above is only used to score name matches)
    mp_metros.assign(out, mp_metros.overrides())
    with open(ROOT / 'data/schools.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    review = [r for r in review if r['team_key'] not in ov]
    with open(ROOT / 'data/directory_review.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['team_key', 'name', 'city', 'county', 'candidates'])
        w.writeheader(); w.writerows(review)
    # UIL schools with a basketball district that no MaxPreps team matched
    missing = [u for i, u in enumerate(uil) if i not in used_u and u['bb_district']]
    with open(ROOT / 'data/uil_unmatched.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['uil_name', 'class', 'district'])
        for u in missing:
            w.writerow([u['uil_name'], u['conference'], u['bb_district']])
    if clash:
        print('WARNING: overrides displaced auto matches for', clash)
    manual_uil = {r['uil_name'] for r in out if r['match'] == 'manual'}
    missing = [u for u in missing if u['uil_name'] not in manual_uil]
    with open(ROOT / 'data/uil_unmatched.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['uil_name', 'class', 'district'])
        for u in missing:
            w.writerow([u['uil_name'], u['conference'], u['bb_district']])
    c = collections.Counter(r['match'] for r in out)
    print('schools', len(out), dict(c), '| review', len(review), '| UIL with district unmatched', len(missing))
    print('metros', dict(collections.Counter(r['metro'] or '-' for r in out)))
    print('classes', dict(collections.Counter(r['class'] or '-' for r in out)))


if __name__ == '__main__':
    main()
