"""Simulated season: does the fit recover known ratings? python3 ratings/test_model.py"""
import random, sys, pathlib, datetime
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import model

random.seed(1)
classes = {'6A': 6, '5A': 3, '4A': 0, '3A': -3, '2A': -6, '1A': -9}
teams, schools, true = [], {}, {}
for c, mu in classes.items():
    for i in range(120):
        k = f'{c}{i:05d}'
        teams.append(k); true[k] = mu + random.gauss(0, 8)
        schools[k] = {'class': c, 'class_boys': c, 'county': 'X'}
games, d0 = [], datetime.date(2026, 11, 1)
for day in range(28):
    random.shuffle(teams)
    for a, b in zip(teams[0::2][:200], teams[1::2][:200]):
        home = 1 if random.random() < 0.7 else 0
        margin = true[b] - true[a] + 3 * home + random.gauss(0, 11)
        s1 = 60; s2 = int(round(60 + margin))
        if s1 == s2: s2 += 1
        games.append({'key': f'g{len(games)}', 'date': (d0 + datetime.timedelta(days=day)).isoformat(), 't1': a, 's1': s1, 't2': b, 's2': s2})
r, h, sd, gm = model.fit(games, schools, 'boys', '2026-11-29', **{k: v for k, v in model.DEFAULTS.items() if k != 'min_games'})
x = np.array([true[t] for t in r]); y = np.array([r[t] for t in r])
corr = np.corrcoef(x - x.mean(), y)[0, 1]
print(f'games={len(games)} teams={len(r)} corr(true,fit)={corr:.3f} home_edge={h:.2f} (true ~2.1 avg) resid_sd={sd:.1f}')
print('class means:', {k: round(v, 1) for k, v in sorted(gm.items(), key=lambda kv: -kv[1])})
assert corr > 0.85, 'fit does not recover the simulated ratings'
import backtest
res = backtest.evaluate('boys', '2026-11-15', {k: v for k, v in model.DEFAULTS.items() if k != 'min_games'}, games, schools)
print('backtest on simulated season:', res)
assert res['model']['accuracy'] > res['prior']['accuracy'] and res['model']['accuracy'] > 0.7
print('OK')
