"""Write readable CSV copies of the master database (data/*.csv) so changes show up as diffs on GitHub.

Usage: python3 export.py <db.sqlite> <out_dir>
"""
import sqlite3, csv, sys, pathlib
db, out = sys.argv[1], pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
con = sqlite3.connect(db)
q = """SELECT g.game_date, g.game_key, g.team1_key, coalesce(t1.name, g.team1_label) team1, g.team1_score,
                g.team2_key, coalesce(t2.name, g.team2_label) team2, g.team2_score, g.status, g.removed, g.last_changed
         FROM games g LEFT JOIN teams t1 ON t1.team_key = g.team1_key LEFT JOIN teams t2 ON t2.team_key = g.team2_key
         WHERE g.gender = ? ORDER BY g.game_date, g.game_key"""
for gender in ('boys', 'girls'):
    cur = con.execute(q, (gender,))
    with open(out / f'games_{gender}.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow([c[0] for c in cur.description]); w.writerows(cur)
cur = con.execute('SELECT team_key, name, genders, first_seen FROM teams ORDER BY name, team_key')
with open(out / 'teams.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow([c[0] for c in cur.description]); w.writerows(cur)
cur = con.execute('SELECT * FROM captures ORDER BY game_date, gender, captured_at')
with open(out / 'captures.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow([c[0] for c in cur.description]); w.writerows(cur)
print({g: con.execute('SELECT count(*) FROM games WHERE gender=? AND removed=0', (g,)).fetchone()[0] for g in ('boys', 'girls')},
      'teams', con.execute('SELECT count(*) FROM teams').fetchone()[0])
