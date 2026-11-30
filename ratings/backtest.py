"""Backtest the ratings: for each test date, fit on games BEFORE that date and predict that date's games.

Usage: python3 ratings/backtest.py boys [--from 2026-11-20] [--grid]
Reports winner accuracy, mean absolute error of the (capped) margin and Brier score, next to two baselines:
"listed-second team wins" (home) and "class prior only" (no game results). --grid tries a few settings.
"""
import argparse, collections, datetime, itertools, json, math, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import model


def evaluate(gender, start, params, games=None, schools=None):
    schools = schools or model.load_schools()
    games = games or model.load_games(gender)
    games = model.texas_only(games, schools)
    by_date = collections.defaultdict(list)
    for g in games:
        by_date[g['date']].append(g)
    dates = sorted(d for d in by_date if d >= start and len(by_date[d]) >= 20)
    tot = collections.Counter()
    for d in dates:
        train = [g for g in games if g['date'] < d]
        if len(train) < 200:
            continue
        asof = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
        r, h, sd, gm = model.fit(train, schools, gender, asof, **params)
        prior = {t: gm.get(model.group_of(t, schools, gender), 0.0) for t in {g['t1'] for g in by_date[d]} | {g['t2'] for g in by_date[d]}}
        for g in by_date[d]:
            if g['s1'] == g['s2']:
                continue
            actual = max(-params['cap'], min(params['cap'], g['s2'] - g['s1']))
            won2 = g['s2'] > g['s1']
            # a team with no earlier games is predicted at its class average
            for name, rr in (('model', {**prior, **r}), ('prior', prior)):
                p = model.predict(rr, h, g['t1'], g['t2'])
                prob = 0.5 * (1 + math.erf(p / (sd * math.sqrt(2))))
                tot[name, 'n'] += 1
                tot[name, 'right'] += (p > 0) == won2
                tot[name, 'abs'] += abs(p - actual)
                tot[name, 'brier'] += (prob - won2) ** 2
            tot['home', 'n'] += 1; tot['home', 'right'] += won2
    out = {}
    for name in ('model', 'prior', 'home'):
        n = tot[name, 'n']
        if n:
            out[name] = {'games': n, 'accuracy': round(tot[name, 'right'] / n, 3)}
            if name != 'home':
                out[name].update(mae=round(tot[name, 'abs'] / n, 2), brier=round(tot[name, 'brier'] / n, 4))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('gender', choices=['boys', 'girls'])
    ap.add_argument('--from', dest='start', default='2026-11-15')
    ap.add_argument('--grid', action='store_true')
    a = ap.parse_args()
    schools, games = model.load_schools(), model.load_games(a.gender)
    base = {k: v for k, v in model.DEFAULTS.items() if k != 'min_games'}
    res = evaluate(a.gender, a.start, base, games, schools)
    print('default', base, res)
    # keep the latest result for the rankings page (site/build.py reads it)
    p = pathlib.Path(__file__).parent / 'backtest_latest.json'
    try:
        saved = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        saved = {}
    saved[a.gender] = {'from': a.start, 'run': datetime.date.today().isoformat(), 'settings': base, **res}
    p.write_text(json.dumps(saved, indent=1), encoding='utf-8')
    if a.grid:
        best = None
        for cap, pg, hl in itertools.product([20, 25, 30], [1.5, 3, 5], [30, 60, 999]):
            p = {**base, 'cap': cap, 'prior_games': pg, 'half_life': hl}
            res = evaluate(a.gender, a.start, p, games, schools)
            if 'model' not in res:
                continue
            print(cap, pg, hl, res['model'])
            if best is None or res['model']['brier'] < best[1]['brier']:
                best = (p, res['model'])
        print('best by Brier score:', best)


if __name__ == '__main__':
    main()
