"""VYPE computer ratings for Texas high school basketball (boys and girls fitted separately).

Model: for each game, margin(team2 - team1) = r2 - r1 + h*home + noise, where team2 is the team MaxPreps lists
second (the home team for non-neutral games; MaxPreps does not mark neutral sites, so h comes out smaller than
a true home edge). Ratings are in points against an average team.

- Margins are capped (default 30) so running up the score adds nothing.
- Recent games weigh more (half-life in days).
- Each team is pulled toward the average of its class (6A ... 1A, TAPPS 6A, SPC ...) with a strength of
  `prior_games` games; class averages are fitted from the games, so the pull fades as a team plays.
- Only games between two Texas schools in the directory (`data/schools.csv` with a county) count toward the
  ratings, SOS and margin. Games against out-of-state teams, non-varsity or tournament placeholders, TBA, and
  schools not yet in the directory are left out (VYPE decision, 2026-11-29). Win-loss records still count
  every game.

Usage:
  python3 ratings/model.py boys [--asof 2026-11-29]     -> data/ratings_boys.csv
"""
import argparse, csv, datetime, math, pathlib, sqlite3, collections
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Backtest 2026-11-29 (predict each date from earlier games, 11/15-11/28): cap 30 / prior 1.5 / half-life 60
# lowered girls' Brier score 0.1794 -> 0.1737 (accuracy 72.7% -> 74.4%) and left boys level (0.2023 -> 0.2023).
# Half-life set to 31 days by VYPE (2026-11-29).
DEFAULTS = dict(cap=30.0, half_life=31.0, prior_games=1.5, class_prior_games=15.0, min_games=1)


def is_texas(key, schools):
    """A Texas school in the directory: has a county and a class. Everything else is left out of the ratings."""
    s = schools.get(key)
    return bool(s and s.get('county') and (s.get('class') or s.get('class_boys') or s.get('class_girls')))


def texas_only(games, schools):
    return [g for g in games if is_texas(g['t1'], schools) and is_texas(g['t2'], schools)]


def load_schools():
    s = {}
    p = ROOT / 'data/schools.csv'
    if p.exists():
        for r in csv.DictReader(open(p, encoding='utf-8')):
            s[r['team_key']] = r
    return s


def load_games(gender, db=None, before=None):
    con = sqlite3.connect(db or ROOT / 'data/master_games.sqlite')
    q = """SELECT game_key, game_date, team1_key, team1_score, team2_key, team2_score FROM games
           WHERE gender=? AND status='F' AND removed=0 AND team1_key IS NOT NULL AND team2_key IS NOT NULL
             AND team1_key != '00000000' AND team2_key != '00000000'
             AND team1_score IS NOT NULL AND team2_score IS NOT NULL"""
    args = [gender]
    if before:
        q += ' AND game_date < ?'
        args.append(before)
    return [dict(zip(['key', 'date', 't1', 's1', 't2', 's2'], r)) for r in con.execute(q, args)]


def group_of(key, schools, gender):
    r = schools.get(key)
    if not r:
        return 'Unknown'
    c = r.get('class_' + gender) or r.get('class') or ''
    if not c:
        return 'Unknown'
    return c


def fit(games, schools, gender, asof, cap=25.0, half_life=60.0, prior_games=3.0, class_prior_games=15.0, **_):
    """Weighted least squares with a class-mean prior. Returns (ratings dict, home edge, residual sd, class means)."""
    teams = sorted({g['t1'] for g in games} | {g['t2'] for g in games})
    idx = {t: i for i, t in enumerate(teams)}
    groups = sorted({group_of(t, schools, gender) for t in teams})
    gidx = {g: j for j, g in enumerate(groups)}
    n, m = len(teams), len(groups)
    # unknowns: team ratings (n), group means (m), home edge (1)
    P = n + m + 1
    A = np.zeros((P, P)); b = np.zeros(P)
    asof_d = datetime.date.fromisoformat(asof)
    for g in games:
        days = (asof_d - datetime.date.fromisoformat(g['date'])).days
        w = 0.5 ** (max(days, 0) / half_life)
        y = max(-cap, min(cap, g['s2'] - g['s1']))
        x = {idx[g['t2']]: 1.0, idx[g['t1']]: -1.0, P - 1: 1.0}
        for i, xi in x.items():
            b[i] += w * xi * y
            for j, xj in x.items():
                A[i, j] += w * xi * xj
    # prior: prior_games * (r_t - mean_group)^2  (a "game" weight of 1 per unit)
    for t, i in idx.items():
        j = n + gidx[group_of(t, schools, gender)]
        A[i, i] += prior_games; A[j, j] += prior_games
        A[i, j] -= prior_games; A[j, i] -= prior_games
    # class means are shrunk toward the overall average (0) with the weight of `class_prior_games` games,
    # so a class seen in only a handful of games can't run away; the shrink fades as games accumulate
    for j in range(n, n + m):
        A[j, j] += class_prior_games
    sol = np.linalg.solve(A, b)
    r = sol[:n]; gm = sol[n:n + m]; h = sol[-1]
    tx = [i for t, i in idx.items() if group_of(t, schools, gender) not in ('Unknown',)]
    shift = float(np.mean(r[tx])) if tx else 0.0
    ratings = {t: float(r[i] - shift) for t, i in idx.items()}
    gmeans = {g: float(gm[j] - shift) for g, j in gidx.items()}
    res = [max(-cap, min(cap, g['s2'] - g['s1'])) - (ratings[g['t2']] - ratings[g['t1']] + h) for g in games]
    sd = float(np.sqrt(np.mean(np.square(res)))) if res else 12.0
    return ratings, float(h), sd, gmeans


def predict(ratings, h, t1, t2, default=0.0):
    return ratings.get(t2, default) - ratings.get(t1, default) + h


def table(gender, asof=None, db=None, **params):
    p = {**DEFAULTS, **params}
    asof = asof or datetime.date.today().isoformat()
    schools = load_schools()
    games = load_games(gender, db=db, before=(datetime.date.fromisoformat(asof) + datetime.timedelta(days=1)).isoformat())
    if not games:
        return [], {}
    tx_games = texas_only(games, schools)
    if not tx_games:
        return [], {}
    ratings, h, sd, gmeans = fit(tx_games, schools, gender, asof, **p)
    rec = collections.defaultdict(lambda: {'w': 0, 'l': 0, 'pf': 0, 'pa': 0, 'n': 0, 'opp': []})
    tx_keys = {g['key'] for g in tx_games}
    for g in games:   # records count every game; margin and SOS only the Texas games the ratings use
        for me, them, sm, so in ((g['t1'], g['t2'], g['s1'], g['s2']), (g['t2'], g['t1'], g['s2'], g['s1'])):
            x = rec[me]
            x['w' if sm > so else 'l'] += 1 if sm != so else 0
            if g['key'] in tx_keys:
                x['pf'] += sm; x['pa'] += so; x['n'] += 1; x['opp'].append(them)
    rows = []
    for t, rt in ratings.items():
        s = schools.get(t, {})
        cls = group_of(t, schools, gender)
        if cls == 'Unknown' or not s.get('county'):
            continue   # out of state or unidentified: in the fit, not in the rankings
        x = rec[t]; gp = x['w'] + x['l']
        if x['n'] < p['min_games']:
            continue
        rows.append({'team_key': t, 'name': s.get('name', t), 'city': s.get('city', ''), 'county': s.get('county', ''),
                     'metro': s.get('metro', ''), 'class': cls, 'district': s.get('district_' + gender) or s.get('district', ''), 'region': s.get('region', ''),
                     'rating': round(rt, 2), 'sos': round(float(np.mean([ratings[o] for o in x['opp']])), 2),
                     'wins': x['w'], 'losses': x['l'], 'games': gp,
                     'avg_margin': round((x['pf'] - x['pa']) / x['n'], 1) if x['n'] else 0.0})
    rows.sort(key=lambda r: -r['rating'])
    by_class, by_metro = collections.Counter(), collections.Counter()
    for i, r in enumerate(rows, 1):
        r['rank_state'] = i
        by_class[r['class']] += 1; r['rank_class'] = by_class[r['class']]
        if r['metro']:
            by_metro[r['metro']] += 1; r['rank_metro'] = by_metro[r['metro']]
        else:
            r['rank_metro'] = ''
    meta = {'gender': gender, 'asof': asof, 'games': len(tx_games), 'games_left_out': len(games) - len(tx_games), 'teams_rated': len(rows), 'home_edge': round(h, 2),
            'residual_sd': round(sd, 2), 'class_means': {k: round(v, 1) for k, v in sorted(gmeans.items(), key=lambda kv: -kv[1])}, **p}
    return rows, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('gender', choices=['boys', 'girls'])
    ap.add_argument('--asof')
    ap.add_argument('--cap', type=float); ap.add_argument('--half-life', type=float); ap.add_argument('--prior-games', type=float)
    ap.add_argument('--class-prior-games', type=float)
    a = ap.parse_args()
    params = {k: v for k, v in dict(cap=a.cap, half_life=a.half_life, prior_games=a.prior_games,
                                    class_prior_games=a.class_prior_games).items() if v is not None}
    rows, meta = table(a.gender, a.asof, **params)
    out = ROOT / f'data/ratings_{a.gender}.csv'
    cols = ['rank_state', 'rank_class', 'rank_metro', 'name', 'city', 'class', 'district', 'region', 'metro', 'county',
            'rating', 'sos', 'wins', 'losses', 'games', 'avg_margin', 'team_key']
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    print({k: v for k, v in meta.items() if k != 'class_means'})
    print('class means:', meta.get('class_means'))
    for r in rows[:15]:
        print(r['rank_state'], r['name'], r['class'], r['metro'], r['rating'], f"{r['wins']}-{r['losses']}")


if __name__ == '__main__':
    main()
