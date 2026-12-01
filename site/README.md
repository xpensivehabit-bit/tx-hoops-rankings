# Rankings page

`site/index.html` is the VYPE Texas hoops rankings page. Dropdowns pick boys/girls and the list (statewide,
each UIL class, private schools, Houston, DFW, Austin, San Antonio), with a district/class/league filter, search and a "How it works"
note. Click a team for its game log. It holds no TABC data.

`site/review/index.html` is the internal TABC check (https://claude.ai/artifact/QwTXRMKwntqyZHo5CF2yfN):
every TABC-ranked team next to our numbers, with the flags from `benchmarks/compare.py`. Not linked from the
rankings page; share it only inside VYPE.

- Data: `python3 site/build.py` writes `site/data/*.json` from `data/ratings_*.csv`, `data/games_*.csv`,
  `ratings/backtest_latest.json`; the review page's `site/review/data/review.json` from
  `data/benchmarks/tabc_*.csv` and `data/review/discrepancies_*.csv`. The pages only read those files.
- Hosting: the private Claude artifact "Texas Hoops Rankings",
  https://claude.ai/artifact/HrouysAFWqZsiLoCvasfum (slug 88869321-c644-40ec-8eac-f4ebab54310c).
  The daily run (RUNBOOK step 6) republishes both pages' data files after each capture, and the same
  rankings files to the Rankings tab of the VYPE Homepage (https://claude.ai/artifact/W8DynE44nf9SniH1TcsZ8K).
  That tab carries its own copy of `index.html` (paths under `hoops/`), so a change to `site/index.html`
  reaches the Homepage only when that copy is synced by hand.
- Views are linkable: `#boys-6a`, `#girls-state-houston`, `#boys-5a-dfw`, `#boys-state-austin`, `#girls-6a-sanantonio`, `#girls-about` (older `#boys-houston` links still work).
- To try it locally: `cd site && python3 -m http.server`, then open http://localhost:8000.

## Rank movement
`site/build.py` saves each day's ranks to `data/rank_history_<gender>.csv` (one snapshot per Central date, last 21
days kept) and gives every team `prev_state` (its statewide rank at the last update that changed the rankings) and
`week_state` (its statewide rank 7 days ago). The page turns those into the arrow next to each rank and the
"Last 7 days" column for whichever view is shown (state, class, metro, private). The history was seeded on Dec 1,
2026 from the published rankings of Nov 29 and Nov 30 and, for Nov 24-28, from the model re-run as of each day.

