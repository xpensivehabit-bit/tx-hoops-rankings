"""Build the rankings page's data files from the repo's CSVs.

Usage: python3 site/build.py
  -> site/data/{meta,boys,girls,games_boys,games_girls}.json    the rankings page (no TABC data in these)
  -> site/review/data/review.json                                 the internal TABC check page

Run after `ratings/model.py` and `benchmarks/compare.py` (both genders). The page (site/index.html) only reads
these files; it computes nothing itself. Team rows are arrays (see "cols" in each file) to keep the files small.
"""
import csv, collections, datetime, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'site/data'
sys.path.insert(0, str(ROOT / 'ratings'))
import model  # noqa: E402
sys.path.insert(0, str(ROOT / 'directory'))
import metros  # noqa: E402

UIL = ['6A', '5A', '4A', '3A', '2A', '1A']
TEAM_COLS = ['key', 'name', 'city', 'class', 'district', 'region', 'metro', 'county', 'rank_state', 'rank_class',
             'rank_metro', 'rating', 'sos', 'wins', 'losses', 'avg_margin', 'last5', 'prev_state', 'week_state', 'mp',
             'drivers']
# drivers: the team panel's "What's driving the rating", from data/drivers_<gender>.json (ratings/model.py):
# up to 3 [row in games_<gender>.json, expected margin for this team, impact on its rating in points]
HIST_DAYS = 21      # rank history kept per gender (data/rank_history_<gender>.csv)
HIST_COLS = ['date', 'team_key', 'rank_state', 'rank_class', 'rank_metro']
GAME_COLS = ['date', 'k1', 't1', 's1', 'k2', 't2', 's2', 'status']


def num(x, f=float):
    try:
        return f(x)
    except (TypeError, ValueError):
        return None


def tabc_asof():
    """TABC's own 'as of' date per gender, read from the newest saved TABC pages."""
    d = sorted((ROOT / 'snapshots/benchmarks/tabc').glob('20*'))
    out = {'boys': '', 'girls': ''}
    if not d:
        return out, ''
    for g in out:
        p = d[-1] / f'uil-{g}-rankings.html'
        if p.exists():
            t = re.sub(r'<[^>]+>', '\n', p.read_text(encoding='utf-8', errors='replace'))
            m = re.search(r'\b([A-Z][a-z]+ \d{1,2}, 20\d\d)\b', t)
            out[g] = m.group(1) if m else ''
    return out, d[-1].name


def games_for(gender, keys=None):
    rows = []
    p = ROOT / f'data/games_{gender}.csv'
    for r in csv.DictReader(open(p, encoding='utf-8')):
        if r.get('removed') == '1':
            continue
        rows.append([r['game_date'], r['team1_key'], r['team1'], num(r['team1_score'], int), r['team2_key'], r['team2'],
                     num(r['team2_score'], int), r['status'], r['game_key']])
    rows.sort(key=lambda g: (g[0], g[1]))
    if keys is not None:   # game key -> row number in games_<gender>.json
        keys.update({g[8]: i for i, g in enumerate(rows)})
    return [g[:8] for g in rows]


def drivers_for(gender, gidx):
    """{team_key: [[game row, expected margin, impact], ...]} for the page; [] where there is nothing to show."""
    p = ROOT / f'data/drivers_{gender}.json'
    if not p.exists():
        return {}
    teams = json.loads(p.read_text(encoding='utf-8')).get('teams', {})
    return {t: [[gidx[d['key']], round(d['expected']), round(d['impact'], 1)] for d in v if d['key'] in gidx]
            for t, v in teams.items()}


def last5(games):
    """'WLWWL' (oldest to newest) of each team's last five decided games."""
    res = collections.defaultdict(list)
    for d, k1, _, s1, k2, _, s2, st in games:
        if st != 'F' or s1 is None or s2 is None or s1 == s2:
            continue
        res[k1].append('W' if s1 > s2 else 'L')
        res[k2].append('W' if s2 > s1 else 'L')
    return {k: ''.join(v[-5:]) for k, v in res.items()}


def today_ct():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo('America/Chicago')).date()
    except Exception:
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=6)).date()


def rank_history(gender, current):
    """Save today's ranks and return {date: {team_key: rank_state}} for the kept days.

    One snapshot per Central date (a second build the same day replaces that day's rows). The first time a
    gender has no snapshot in the past week, the past 7 days are filled by re-running the ratings model as of
    each day with only the games played by then, so the movement columns work from the start."""
    p = ROOT / f'data/rank_history_{gender}.csv'
    today = today_ct()
    rows = list(csv.DictReader(open(p, encoding='utf-8'))) if p.exists() else []
    have = {r['date'] for r in rows}
    week = [(today - datetime.timedelta(days=i)).isoformat() for i in range(1, 8)]
    if not any(d in have for d in week):
        for d in week:
            snap, _ = model.table(gender, d)
            rows += [{'date': d, 'team_key': r['team_key'], 'rank_state': r['rank_state'], 'rank_class': r['rank_class'],
                      'rank_metro': r['rank_metro']} for r in snap]
    t = today.isoformat()
    rows = [r for r in rows if r['date'] != t] + [{'date': t, 'team_key': k, 'rank_state': rs, 'rank_class': rc,
                                                    'rank_metro': rm if rm is not None else ''} for k, rs, rc, rm in current]
    cut = (today - datetime.timedelta(days=HIST_DAYS)).isoformat()
    rows = sorted((r for r in rows if r['date'] >= cut), key=lambda r: (r['date'], int(r['rank_state'])))
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=HIST_COLS, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    by = collections.defaultdict(dict)
    for r in rows:
        by[r['date']][r['team_key']] = int(r['rank_state'])
    return by, t


def maxpreps_paths():
    # team key -> 'city-slug/team-slug' from the newest verified MaxPreps school list (snapshots/directory);
    # the page links a team name to https://www.maxpreps.com/tx/<path>/basketball/ (girls: .../basketball/girls/),
    # MaxPreps' current-season team page
    # (school lists are named maxpreps_<season>.txt; other maxpreps_* snapshots, like the metro list, are skipped)
    files = sorted((ROOT / 'snapshots/directory').glob('maxpreps_[0-9][0-9][0-9][0-9]-[0-9][0-9].txt'))
    out = {}
    for l in open(files[-1], encoding='utf-8') if files else []:
        p = l.rstrip('\n').split('|')
        if p[0] == 'D' and len(p) >= 4:
            out[p[1]] = p[2] + '/' + p[3]
    if len(out) < 1000:   # the links are a permanent part of the page: never publish without them
        raise SystemExit(f'MaxPreps school links: only {len(out)} found in {files[-1] if files else "no file"}')
    return out


def build(gender):
    gidx = {}
    games = games_for(gender, gidx)
    drv = drivers_for(gender, gidx)
    mp = maxpreps_paths()
    l5 = last5(games)
    teams = []
    for r in csv.DictReader(open(ROOT / f'data/ratings_{gender}.csv', encoding='utf-8')):
        k = r['team_key']
        teams.append([k, r['name'], r['city'], r['class'], r['district'], r['region'], r['metro'], r['county'],
                      num(r['rank_state'], int), num(r['rank_class'], int), num(r['rank_metro'], int),
                      num(r['rating']), num(r['sos']), num(r['wins'], int), num(r['losses'], int),
                      num(r['avg_margin']), l5.get(k, '')])
    # movement: each team's statewide rank at the last update (the newest earlier snapshot) and 7 days ago.
    # The page turns these into class / metro / private positions by ordering the teams it shows.
    hist, t = rank_history(gender, [(x[0], x[8], x[9], x[10]) for x in teams])
    dates = sorted(d for d in hist if d < t)
    # "last update" = the newest earlier day whose ranks differ from today's (a day with no new games changes nothing)
    prev_d = next((d for d in reversed(dates) if hist[d] != hist[t]), dates[-1] if dates else '')
    wk = (datetime.date.fromisoformat(t) - datetime.timedelta(days=7)).isoformat()
    week_d = max((d for d in dates if d <= wk), default='')
    for x in teams:
        x += [hist[prev_d].get(x[0]) if prev_d else None, hist[week_d].get(x[0]) if week_d else None, mp.get(x[0], ''),
              drv.get(x[0], [])]
    decided = [g for g in games if g[7] == 'F' and g[3] is not None]
    info = {'gender': gender, 'teams_ranked': len(teams), 'games': len(decided),
            'games_no_score': sum(1 for g in games if g[7] != 'F'),
            'first_game': games[0][0] if games else '', 'last_game': max((g[0] for g in decided), default=''),
            'rank_date': t, 'prev_date': prev_d, 'week_date': week_d}
    data = {'cols': TEAM_COLS, 'teams': teams, 'info': info}
    (OUT / f'{gender}.json').write_text(json.dumps(data, separators=(',', ':'), ensure_ascii=False), encoding='utf-8')
    # one game per line, as the page loads it only when a team is opened
    with open(OUT / f'games_{gender}.json', 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps(g, separators=(',', ':'), ensure_ascii=False) for g in games) + '\n]\n')
    return info


def review(gender, tabc_date):
    """Every TABC-ranked team next to our numbers, plus the flags from benchmarks/compare.py (internal page only)."""
    ours = {r['team_key']: r for r in csv.DictReader(open(ROOT / f'data/ratings_{gender}.csv', encoding='utf-8'))}
    flags = collections.defaultdict(list)
    extra = []
    p = ROOT / f'data/review/discrepancies_{gender}.csv'
    tabc_keys = set()
    tp = ROOT / f'data/benchmarks/tabc_{gender}.csv'
    trows = list(csv.DictReader(open(tp, encoding='utf-8'))) if tp.exists() else []
    tabc_keys = {(r['class'], r['team_key']) for r in trows}
    if p.exists():
        for r in csv.DictReader(open(p, encoding='utf-8')):
            flags[(r['class'], r['team_key'])] += r['flags'].split()
            if (r['class'], r['team_key']) not in tabc_keys:
                extra.append({'class': r['class'], 'key': r['team_key'], 'team': r['team'], 'tabc_rank': None, 'tabc_record': ''})
    rows = [{'class': r['class'], 'key': r['team_key'], 'team': r['our_name'] or r['tabc_name'], 'tabc_name': r['tabc_name'],
             'tabc_rank': int(r['rank']), 'tabc_record': f"{r['wins']}-{r['losses']}", 'match': r['match']} for r in trows] + extra
    for x in rows:
        o = ours.get(x['key'])
        x.update(our_class=o['class'] if o else '', our_rank=num(o['rank_class'], int) if o else None,
                 our_state=num(o['rank_state'], int) if o else None,
                 our_record=f"{o['wins']}-{o['losses']}" if o else '', rating=num(o['rating']) if o else None,
                 flags=sorted(set(flags.get((x['class'], x['key']), []))))
    return {'tabc_asof': tabc_date, 'rows': rows}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    infos = {g: build(g) for g in ('boys', 'girls')}
    meta = {'generated': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes'),
            'model': {k: v for k, v in model.DEFAULTS.items()}, 'uil_classes': UIL, 'metros': ['Houston', 'DFW', 'Austin', 'San Antonio'] + sorted(set(metros.LABELS.values()) - {'Houston', 'DFW', 'Austin', 'San Antonio'}),
            **{g: infos[g] for g in infos}}
    bt = ROOT / 'ratings/backtest_latest.json'
    if bt.exists():
        meta['backtest'] = json.loads(bt.read_text(encoding='utf-8'))
    (OUT / 'meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    dates, tabc_dir = tabc_asof()
    rv = {'generated': meta['generated'], 'tabc_saved': tabc_dir, **{g: review(g, dates.get(g, '')) for g in ('boys', 'girls')}}
    (ROOT / 'site/review/data').mkdir(parents=True, exist_ok=True)
    (ROOT / 'site/review/data/review.json').write_text(json.dumps(rv, separators=(',', ':'), ensure_ascii=False), encoding='utf-8')
    for g, i in infos.items():
        print(g, i, '| review rows', len(rv[g]['rows']))


if __name__ == '__main__':
    main()
