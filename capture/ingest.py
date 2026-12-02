"""Verify a MaxPreps scoreboard capture file and load it into the master game database.

Usage: python3 ingest.py <db.sqlite> <capture.txt> [<capture.txt> ...]

A capture file is the extractor's header line followed by each chunk exactly as the
browser returned it (rows, then the C|i|n|fnv check line). R|gameKey rows (delta captures) mark a game
this browser sent before for this date that MaxPreps no longer lists. Every chunk is checked
against its fingerprint before anything is written; one bad chunk rejects the file.
"""
import sqlite3, sys, datetime, json, pathlib

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
  team_key TEXT PRIMARY KEY, school_guid TEXT, name TEXT,
  first_seen TEXT, genders TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS games (
  game_key TEXT PRIMARY KEY, gender TEXT NOT NULL, game_date TEXT NOT NULL,
  team1_key TEXT, team1_label TEXT, team1_score INTEGER,
  team2_key TEXT, team2_label TEXT, team2_score INTEGER,
  status TEXT, source TEXT DEFAULT 'maxpreps',
  first_seen TEXT, last_changed TEXT, removed INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS games_by_date ON games(gender, game_date);
CREATE TABLE IF NOT EXISTS game_changes (
  game_key TEXT, changed_at TEXT, old_row TEXT, new_row TEXT, batch_id TEXT);
CREATE TABLE IF NOT EXISTS game_unresolved (
  game_key TEXT PRIMARY KEY, team_keys TEXT, noted_at TEXT);
CREATE TABLE IF NOT EXISTS captures (
  batch_id TEXT PRIMARY KEY, gender TEXT, game_date TEXT, captured_at TEXT, mode TEXT,
  page_games INTEGER, page_summary_count INTEGER, rows_received INTEGER, teams_received INTEGER,
  keys_fnv TEXT, db_keys_fnv TEXT, complete INTEGER, file TEXT);
"""

STATUS_NAMES = {'F': 'final', 'M': 'missing score', 'P': 'placeholder', 'L': 'live'}


def fnv(s: str) -> str:
    h = 0x811c9dc5
    b = s.encode('utf-16-le')  # JS charCodeAt works on UTF-16 code units
    for i in range(0, len(b), 2):
        h ^= b[i] | (b[i + 1] << 8)
        h = (h * 0x01000193) & 0xffffffff
    return f'{h:08x}'


class CaptureError(Exception):
    pass


def parse_capture(text: str):
    lines = [l for l in text.replace('\r', '').split('\n') if l.strip() != '']
    if not lines or not lines[0].startswith('H|'):
        raise CaptureError('first line must be the H| header')
    h = lines[0].split('|')
    if len(h) < 11:
        raise CaptureError(f'header has {len(h)} fields, expected 11')
    header = dict(batch_id=h[1], date=h[2], gender=h[3], page_games=int(h[4]),
                  summary_count=int(h[5]) if h[5] not in ('', 'null') else None,
                  n_rows=int(h[6]), n_teams=int(h[7]), n_chunks=int(h[8]), mode=h[9], keys_fnv=h[10],
                  slices=int(h[11].split('=')[1]) if len(h) > 11 and h[11].startswith('slices=') else 0)
    chunks, cur = {}, []
    for l in lines[1:]:
        if l.startswith('C|'):
            _, idx, n, fp = l.split('|')
            idx, n = int(idx), int(n)
            if len(cur) != n:
                raise CaptureError(f'chunk {idx}: {len(cur)} lines, check line says {n}')
            if fnv('\n'.join(cur)) != fp:
                raise CaptureError(f'chunk {idx}: fingerprint mismatch (copy error), re-pull this chunk')
            chunks[idx] = cur
            cur = []
        else:
            cur.append(l)
    if cur:
        raise CaptureError(f'{len(cur)} lines after the last check line')
    if sorted(chunks) != list(range(header['n_chunks'])):
        raise CaptureError(f'expected chunks 0..{header["n_chunks"]-1}, got {sorted(chunks)}')
    rows = [l for i in sorted(chunks) for l in chunks[i]]
    games = [r.split('|') for r in rows if r.startswith('G|')]
    teams = [r.split('|') for r in rows if r.startswith('T|')]
    unresolved = [r.split('|') for r in rows if r.startswith('U|')]
    gone = [r.split('|')[1] for r in rows if r.startswith('R|')]
    other = [r for r in rows if not r[:2] in ('G|', 'T|', 'U|', 'R|')]
    if other:
        raise CaptureError(f'unknown row: {other[0]}')
    if len(games) != header['n_rows'] or len(teams) != header['n_teams']:
        raise CaptureError(f'row counts differ from header: games {len(games)}/{header["n_rows"]}, teams {len(teams)}/{header["n_teams"]}')
    for t in teams:
        if len(t) != 3:
            raise CaptureError(f'bad team row: {"|".join(t)}')
    for g in games:
        if len(g) != 7:
            raise CaptureError(f'bad game row: {"|".join(g)}')
    return header, games, teams, unresolved, gone


def side(field):
    # "a1b2c3d4" (known school), "x:Name" (no school id) or "u:Name" (id known, side not yet matched)
    if field[:2] in ('x:', 'u:'):
        return None, field
    return field, None


def to_int(s):
    return int(s) if s.isdigit() else None


def ingest(db_path, cap_path):
    text = pathlib.Path(cap_path).read_text(encoding='utf-8')
    header, games, teams, unresolved, gone = parse_capture(text)
    mm, dd, yy = header['date'].split('/')
    gdate = f'{yy}-{mm}-{dd}'
    gender = header['gender']
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    with con:
        for _, tk, name in teams:
            row = con.execute('SELECT name, genders FROM teams WHERE team_key=?', (tk,)).fetchone()
            if row and row[0] != name:
                # same 8-hex key, different name: a rename or (rarely) two schools sharing a key
                con.execute('INSERT INTO game_changes VALUES (?,?,?,?,?)', ('team:' + tk, now, row[0], name, header['batch_id']))
            if row is None:
                con.execute('INSERT INTO teams VALUES (?,?,?,?,?)', (tk, None, name, now, gender))
            elif gender not in (row[1] or ''):
                con.execute('UPDATE teams SET genders=? WHERE team_key=?', (((row[1] or '') + ' ' + gender).strip(), tk))
        changed = added = 0
        for _, gk, t1, s1, t2, s2, st in games:
            k1, l1 = side(t1)
            k2, l2 = side(t2)
            new = (gender, gdate, k1, l1, to_int(s1), k2, l2, to_int(s2), st)
            old = con.execute('SELECT gender, game_date, team1_key, team1_label, team1_score, team2_key, team2_label, team2_score, status FROM games WHERE game_key=?', (gk,)).fetchone()
            if old is None:
                con.execute('INSERT INTO games (game_key, gender, game_date, team1_key, team1_label, team1_score, team2_key, team2_label, team2_score, status, first_seen, last_changed) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (gk, *new, now, now))
                added += 1
            elif tuple(old) != new:
                con.execute('UPDATE games SET gender=?, game_date=?, team1_key=?, team1_label=?, team1_score=?, team2_key=?, team2_label=?, team2_score=?, status=?, last_changed=?, removed=0 WHERE game_key=?', (*new, now, gk))
                con.execute('INSERT INTO game_changes VALUES (?,?,?,?,?)', (gk, now, json.dumps(old), json.dumps(new), header['batch_id']))
                changed += 1
        # A busy day (slices > 0) is read in division/metro/association slices that cannot see every school (e.g. no
        # division and outside every MaxPreps Texas metro), so a game missing from it proves nothing: never remove there.
        sliced = header['slices'] > 0
        held = 0
        if sliced:
            held = len(gone)
            gone = []
        if header['mode'] == 'full' and not sliced:
            # a full pull lists every game on the page: anything else for that date is gone from MaxPreps
            on_page = {g[1] for g in games}
            for (gk,) in con.execute('SELECT game_key FROM games WHERE gender=? AND game_date=? AND removed=0', (gender, gdate)).fetchall():
                if gk not in on_page:
                    con.execute('UPDATE games SET removed=1, last_changed=? WHERE game_key=?', (now, gk))
                    con.execute('INSERT INTO game_changes VALUES (?,?,?,?,?)', (gk, now, 'present', 'removed from scoreboard', header['batch_id']))
        removed = 0
        for gk in gone:
            # only while the game is still filed under this date: a game MaxPreps moved to another date is
            # updated by that date's capture and must not be removed here
            if con.execute('SELECT 1 FROM games WHERE game_key=? AND gender=? AND game_date=? AND removed=0', (gk, gender, gdate)).fetchone():
                con.execute('UPDATE games SET removed=1, last_changed=? WHERE game_key=?', (now, gk))
                con.execute('INSERT INTO game_changes VALUES (?,?,?,?,?)', (gk, now, 'present', 'removed from scoreboard', header['batch_id']))
                removed += 1
        for _, gk, ks in unresolved:
            con.execute('INSERT OR REPLACE INTO game_unresolved VALUES (?,?,?)', (gk, ks, now))
        keys = [r[0] for r in con.execute('SELECT game_key FROM games WHERE gender=? AND game_date=? AND removed=0', (gender, gdate))]
        db_fnv = fnv(','.join(sorted(keys)))
        complete = int(db_fnv == header['keys_fnv'] and len(keys) == header['page_games'])
        if sliced and not complete and len(keys) >= header['page_games']:
            complete = 1   # every game the slices saw is stored; the extra stored games are ones the slices cannot see
        con.execute('INSERT OR REPLACE INTO captures VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (header['batch_id'], gender, gdate, now, header['mode'], header['page_games'], header['summary_count'],
                     len(games), len(teams), header['keys_fnv'], db_fnv, complete, str(cap_path)))
    con.close()
    return dict(batch=header['batch_id'], gender=gender, date=gdate, added=added, changed=changed, removed=removed,
                teams_new=len(teams), page_games=header['page_games'], db_games=len(keys), complete=bool(complete),
                removals_held=held)


if __name__ == '__main__':
    db = sys.argv[1]
    bad = False
    for p in sys.argv[2:]:
        try:
            print(json.dumps(ingest(db, p)))
        except CaptureError as e:
            bad = True
            print(json.dumps({'file': p, 'error': str(e)}))
    sys.exit(1 if bad else 0)
