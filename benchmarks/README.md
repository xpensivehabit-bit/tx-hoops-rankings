# Benchmarks (outside rankings as a check, never as an input)

1. `python3 benchmarks/tabc.py`: reads the four TABC ranking pages (UIL and private, boys and girls), saves them
   under `snapshots/benchmarks/tabc/<date>/`, and matches each ranked team to `data/schools.csv` within its class.
   Unsure matches are marked `review`; settle them permanently in `benchmarks/tabc_matches.csv`.
2. `python3 ratings/model.py boys` (and `girls`): our ratings, `data/ratings_<gender>.csv`.
3. `python3 benchmarks/compare.py boys` (and `girls`): `data/review/discrepancies_<gender>.csv`, the list of
   teams where we and TABC disagree most, plus teams whose TABC record shows games we haven't captured.

Still to add: the MaxPreps computer rating (once its 2026-27 lists are posted) and the On3 composite.
