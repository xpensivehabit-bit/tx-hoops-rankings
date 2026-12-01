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
  Every capture run (RUNBOOK step 6: the 5:40 AM run and any run started from the Homepage's Refresh tab)
  republishes both pages' data files, publishes `site/index.html` as the rankings page, and rebuilds the
  Rankings tab of the VYPE Homepage (https://claude.ai/artifact/W8DynE44nf9SniH1TcsZ8K) from it.
- `site/index.html` is the only copy to edit. The Homepage tab is generated from it by `site/homepage_tab.py`:
  data paths under `hoops/`, views switched in the tab instead of the URL hash, CSS scoped to the tab, and the
  Homepage's masthead style. If an edit breaks one of those fixed substitutions the script stops with an error
  and the run leaves the Homepage tab's layout as it was (and says so); fix the substitution list in the script.
- Views are linkable: `#boys-6a`, `#girls-state-houston`, `#boys-5a-dfw`, `#boys-state-austin`, `#girls-6a-sanantonio`, `#girls-about` (older `#boys-houston` links still work).
- To try it locally: `cd site && python3 -m http.server`, then open http://localhost:8000.

## Rank movement
`site/build.py` saves each day's ranks to `data/rank_history_<gender>.csv` (one snapshot per Central date, last 21
days kept) and gives every team `prev_state` (its statewide rank at the last update that changed the rankings) and
`week_state` (its statewide rank 7 days ago; kept in the data, no longer shown). The table's three rank columns are
Texas (statewide), Metro and District, each with an arrow for its change since the last update: the page works out
the district rank, and each team's metro and district position at the last update, by ordering teams by their
statewide rank now and at `prev_state`. The top-three cards keep the rank and arrow for the view shown. The history was seeded on Dec 1,
2026 from the published rankings of Nov 29 and Nov 30 and, for Nov 24-28, from the model re-run as of each day.

