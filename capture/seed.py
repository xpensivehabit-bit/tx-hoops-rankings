"""Starting point for __vype.seed(): what the database holds for one date, so the browser only re-sends what differs.

    python3 capture/seed.py data/master_games.sqlite MM/DD/YYYY boys|girls
        prints the database's fingerprint of that date in 256 groups (game key prefix + 4 hex), the b256 for seed()
    python3 capture/seed.py data/master_games.sqlite MM/DD/YYYY boys|girls --keys 0a,1b,...
        prints, as a JSON list, the database's game keys in those groups (the groups seed() reported as different),
        the keys for seedKeys()

Rows are rebuilt in the extractor's G| format from the stored columns. Read only.
"""
import sys, json, sqlite3, argparse
from ingest import fnv


def stored_rows(con, gender, gdate):
    out = {}
    for gk, k1, l1, s1, k2, l2, s2, st in con.execute(
            'SELECT game_key, team1_key, team1_label, team1_score, team2_key, team2_label, team2_score, status '
            'FROM games WHERE gender=? AND game_date=? AND removed=0', (gender, gdate)):
        side = lambda k, l: k if k else (l or '')
        score = lambda s: '' if s is None else str(s)
        out[gk] = '|'.join(['G', gk, side(k1, l1), score(s1), side(k2, l2), score(s2), st or ''])
    return out


def b256(rows):
    groups = {}
    for gk in sorted(rows):
        groups.setdefault(gk[:2], []).append(rows[gk])
    return ''.join(g + fnv('\n'.join(v))[:4] for g, v in sorted(groups.items()))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('db'); ap.add_argument('date'); ap.add_argument('gender', choices=['boys', 'girls'])
    ap.add_argument('--keys')
    a = ap.parse_args()
    mm, dd, yy = a.date.split('/')
    rows = stored_rows(sqlite3.connect(a.db), a.gender, f'{yy}-{mm}-{dd}')
    if a.keys is None:
        print(b256(rows))
    else:
        groups = {g for g in a.keys.split(',') if g}
        print(json.dumps(sorted(k for k in rows if k[:2] in groups), separators=(',', ':')))
