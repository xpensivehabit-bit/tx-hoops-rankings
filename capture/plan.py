"""Decide what a capture run should pull.

Usage: python3 plan.py <db.sqlite> <browser_last_ack> [--today YYYY-MM-DD] [--max-new N]

Prints one job per line:  <MM/DD/YYYY> <boys|girls> <delta|full> <reason>
and a first line  SYNC|ok  or  SYNC|reset  (reset: call __vype.reset() before the jobs,
because the browser remembers sending a batch the database never received).
"""
import sqlite3, sys, datetime, argparse

SEASON_START = datetime.date(2026, 10, 1)   # first date to backfill (empty dates cost one page view)
SEASON_END = datetime.date(2027, 3, 15)     # after the UIL state tournament
RECHECK_DAYS = 14  # yesterday (new date) + the 13 days before it (recheck for late scores, changes, removals)

ap = argparse.ArgumentParser()
ap.add_argument('db'); ap.add_argument('last_ack')
ap.add_argument('--today'); ap.add_argument('--max-new', type=int, default=200)
a = ap.parse_args()
today = datetime.date.fromisoformat(a.today) if a.today else datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-6))).date()
yesterday = today - datetime.timedelta(days=1)
con = sqlite3.connect(a.db)
con.executescript(open(__file__.replace('plan.py', 'ingest.py')).read().split('SCHEMA = """')[1].split('"""')[0])
known = {r[0] for r in con.execute('SELECT batch_id FROM captures')}
sync_ok = a.last_ack in ('none', '') or a.last_ack in known
print('SYNC|ok' if sync_ok else 'SYNC|reset')
best = {}
for g, d, c in con.execute('SELECT gender, game_date, max(complete) FROM captures GROUP BY gender, game_date'):
    best[(g, d)] = c
fmt = lambda d: d.strftime('%m/%d/%Y')
jobs, backfill = [], []
last = min(yesterday, SEASON_END)
for gender in ('boys', 'girls'):
    d = SEASON_START
    while d <= last:
        k = (gender, d.isoformat())
        recent = (yesterday - d).days < RECHECK_DAYS
        if k not in best:
            (jobs if recent else backfill).append((d, gender, 'delta' if sync_ok else 'full', 'new date'))
        elif best[k] == 0:
            jobs.append((d, gender, 'full', 'last capture incomplete'))
        elif recent:
            jobs.append((d, gender, 'delta', 'recheck for late scores'))
        d += datetime.timedelta(days=1)
# Rechecks and incomplete dates always run. New dates (recent first, then the oldest backfill dates)
# follow; --max-new only guards against a runaway backfill, and every listed job is done in the same run.
backfill.sort()
recent_new = sorted([j for j in jobs if j[3] == 'new date'], reverse=True)
always = sorted([j for j in jobs if j[3] != 'new date'], reverse=True)
new = (recent_new + backfill)[:a.max_new]
for d, g, m, r in always + new:
    print(fmt(d), g, m, r)
left = len(recent_new) + len(backfill) - len(new)
print(f'# new dates still waiting after this run: {left}')
