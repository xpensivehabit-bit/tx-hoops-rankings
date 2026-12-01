# VYPE Texas high school basketball rankings

An internal VYPE tool for Texas boys and girls basketball rankings, filterable statewide, by metro
(the 18 Texas metros MaxPreps uses: Houston, DFW with Dallas and Fort Worth combined, Austin, San Antonio and 14 more)
and by class (6A–1A, private schools).

## What's here now: the game database
- `data/master_games.sqlite`: every Texas varsity boys and girls game from the MaxPreps scoreboard,
  captured daily. Readable copies: `data/games_boys.csv`, `data/games_girls.csv`, `data/teams.csv`.
- `snapshots/`: the raw capture of each scoreboard page, kept as the audit trail.
- `capture/`: the browser extractor and the scripts that verify and load each capture.
- `RUNBOOK.md`: the steps the scheduled daily run follows.

Each scoreboard page is read in the built-in browser on the VYPE computer, passed out in fingerprinted
chunks, verified, and loaded. The database must match the page's own game count and game list exactly,
or the date is captured again in full.

## Coming next
1. School master list: MaxPreps school ID → UIL class, district, county and metro (UIL 2026–28 alignment,
   TEA directory, NCES for private schools).
2. Computer ratings from game results (margin-capped, home court, prior-season start).
3. Weekly benchmark check against TABC, MaxPreps ratings and the On3 composite, with a review list of big
   disagreements. Our ratings stay the default.
4. Master sheet with manual moves that override the system, and boys/girls tabs.

Data source note: MaxPreps' terms of use prohibit automated collection. VYPE chose to run this capture
knowing that; the run reads one page per date and gender and stops if MaxPreps blocks it.
