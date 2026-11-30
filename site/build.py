"""Build the rankings page's data files from the repo's CSVs.

Usage: python3 site/build.py      -> site/data/boys.json, girls.json, games_boys.json, games_girls.json, meta.json

Run after `ratings/model.py` and `benchmarks/compare.py` (both genders). The page (site/index.html) only reads
these files; it computes nothing itself. Team rows are arrays (see "cols" in each file) to keep the files small.
"""
import csv, collections, datetime, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'site/data'
sys.path.insert(0, str(ROOT / 'ratings'))
import model  # noqa: E402

UIL = ['6A', '5A', '4A', '3A', '2A', '1A']
TEAM_COLS = ['key', 'name', 'city', 'class', 'district', 'region', 'metro', 'county', 'rank_state', 'rank_class',
             'rank_metro', 'rating', 'sos', 'wins', 'losses', 'avg_margin', 'last5', 'tabc_rank', 'tabc_class']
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


def games_for(gender):
    rows = []
    p = ROOT / f'data/games_{gender}.csv'
    for r in csv.DictReader(open(p, encoding='utf-8')):
        if r.get('removed') == '1':
            continue
        rows.append([r['game_date'], r['team1_key'], r['team1'], num(r['team1_score'], int), r['team2_key'], r['team2'],
                     num(r['team2_score'], int), r['status']])
    rows.sort(key=lambda g: (g[0], g[1]))
    return rows


def last5(games):
    """'WLWWL' (oldest to newest) of each team's last five decided games."""
    res = collections.defaultdict(list)
    for d, k1, _, s1, k2, _, s2, st in games:
        if st != 'F' or s1 is None or s2 is None or s1 == s2:
            continue
        res[k1].append('W' if s1 > s2 else 'L')
        res[k2].append('W' if s2 > s1 else 'L')
    return {k: ''.join(v[-5:]) for k, v in res.items()}


def build(gender, tabc_dates):
    games = games_for(gender)
    l5 = last5(games)
    tabc = {}
    p = ROOT / f'data/benchmarks/tabc_{gender}.csv'
    if p.exists():
        for r in csv.DictReader(open(p, encoding='utf-8')):
            if r.get('team_key'):
                tabc[r['team_key']] = (int(r['rank']), r['class'])
    teams = []
    for r in csv.DictReader(open(ROOT / f'data/ratings_{gender}.csv', encoding='utf-8')):
        k = r['team_key']
        tr = tabc.get(k, (None, ''))
        teams.append([k, r['name'], r['city'], r['class'], r['district'], r['region'], r['metro'], r['county'],
                      num(r['rank_state'], int), num(r['rank_class'], int), num(r['rank_metro'], int),
                      num(r['rating']), num(r['sos']), num(r['wins'], int), num(r['losses'], int),
                      num(r['avg_margin']), l5.get(k, ''), tr[0], tr[1]])
    review = []
    p = ROOT / f'data/review/discrepancies_{gender}.csv'
    if p.exists():
        for r in csv.DictReader(open(p, encoding='utf-8')):
            review.append({'class': r['class'], 'team': r['team'], 'key': r['team_key'],
                           'tabc_rank': num(r['tabc_rank'], int), 'our_rank': num(r['our_rank'], int),
                           'tabc_record': r['tabc_record'], 'our_record': r['our_record'],
                           'our_rating': num(r['our_rating']), 'flags': r['flags'].split()})
    decided = [g for g in games if g[7] == 'F' and g[3] is not None]
    info = {'gender': gender, 'teams_ranked': len(teams), 'games': len(decided),
            'games_no_score': sum(1 for g in games if g[7] != 'F'),
            'first_game': games[0][0] if games else '', 'last_game': max((g[0] for g in decided), default=''),
            'tabc_asof': tabc_dates.get(gender, ''), 'tabc_ranked': len(tabc), 'review_count': len(review)}
    data = {'cols': TEAM_COLS, 'teams': teams, 'review': review, 'info': info}
    (OUT / f'{gender}.json').write_text(json.dumps(data, separators=(',', ':'), ensure_ascii=False), encoding='utf-8')
    # one game per line, as the page loads it only when a team is opened
    with open(OUT / f'games_{gender}.json', 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps(g, separators=(',', ':'), ensure_ascii=False) for g in games) + '\n]\n')
    return info


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dates, tabc_dir = tabc_asof()
    infos = {g: build(g, dates) for g in ('boys', 'girls')}
    meta = {'generated': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes'),
            'model': {k: v for k, v in model.DEFAULTS.items()}, 'uil_classes': UIL, 'metros': ['Houston', 'DFW'],
            'tabc_saved': tabc_dir, **{g: infos[g] for g in infos}}
    bt = ROOT / 'ratings/backtest_latest.json'
    if bt.exists():
        meta['backtest'] = json.loads(bt.read_text(encoding='utf-8'))
    (OUT / 'meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    for g, i in infos.items():
        print(g, i)


if __name__ == '__main__':
    main()
