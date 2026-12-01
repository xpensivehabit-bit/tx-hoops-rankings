# tx-hoops-rankings

VYPE's internal Texas high school basketball rankings tool. Boys and girls are always kept separate.
Metros: full Houston metro; DFW is one metro (Dallas and Fort Worth combined); Austin metro; San Antonio metro.

- Scheduled game-capture runs follow `RUNBOOK.md` exactly.
- Never edit `data/master_games.sqlite` by hand or retype game rows: changes go through `capture/ingest.py`
  from a verified snapshot.
- Rankings (when built): our computer ratings are the default; outside rankings (TABC, MaxPreps, On3) are
  only a check that produces a discrepancy list for VYPE to review; manual moves on the master sheet
  override the system.
