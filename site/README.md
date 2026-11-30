# Rankings page

`site/index.html` is the VYPE Texas hoops rankings page: boys/girls, statewide, each UIL class, private
schools, Houston, DFW, the TABC check list and a "How it works" note. Click a team for its game log.

- Data: `python3 site/build.py` writes `site/data/*.json` from `data/ratings_*.csv`, `data/games_*.csv`,
  `data/benchmarks/tabc_*.csv`, `data/review/discrepancies_*.csv` and `ratings/backtest_latest.json`.
  The page only reads those files.
- Hosting: the private Claude artifact "Texas Hoops Rankings",
  https://claude.ai/artifact/HrouysAFWqZsiLoCvasfum (slug 88869321-c644-40ec-8eac-f4ebab54310c).
  The daily run (RUNBOOK step 6) republishes the five data files after each capture.
- Views are linkable: `#boys-6a`, `#girls-houston`, `#boys-tabc`, `#girls-about`, ...
- To try it locally: `cd site && python3 -m http.server`, then open http://localhost:8000.
