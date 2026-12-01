# tx-hoops-rankings

VYPE's internal Texas high school basketball rankings tool. Boys and girls are always kept separate.
Metros: the 18 Texas metros as MaxPreps draws them (its "Metros" filter), with Dallas shown as DFW (Dallas and Fort
Worth are one metro). Houston, DFW, Austin and San Antonio come first in the dropdown. See directory/README.md.

- Scheduled game-capture runs follow `RUNBOOK.md` exactly.
- Never edit `data/master_games.sqlite` by hand or retype game rows: changes go through `capture/ingest.py`
  from a verified snapshot.
- Rankings (when built): our computer ratings are the default; outside rankings (TABC, MaxPreps, On3) are
  only a check that produces a discrepancy list for VYPE to review; manual moves on the master sheet
  override the system.
