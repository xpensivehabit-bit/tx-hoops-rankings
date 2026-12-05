# Daily game capture: runbook

This runbook is for the scheduled run that keeps `data/master_games.sqlite` up to date with every
Texas varsity boys and girls basketball game on the MaxPreps scoreboard. Follow it step by step.
The person who owns this is not watching. Never ask questions mid-run: finish what you can, then report.

**A run always finishes.** The same task runs at 5:40 AM and whenever someone presses Refresh on the VYPE Homepage.
Whatever happens during capture (a date errors, MaxPreps blocks, the browser is offline, not every game has a score
yet), the run still does steps 5 and 6: rebuild from what the database holds, commit, push and republish the pages.
A problem with one date skips that date only. The only reason to skip steps 5-6 is the one in step 1b (another run is
capturing right now and will publish itself).

## Ground rules
- **Browser:** use the built-in browser on the VYPE computer (tools `mcp__remote-devices__Claude_Browser__*`;
  load them all with one ToolSearch for `mcp__remote-devices__Claude_Browser__`, and read the
  `built-in-browser` skill first). If the browser can't be reached, the computer is asleep or the Claude app
  is closed: skip capture (steps 2-4), still do steps 5 and 6, and say so in the report.
- **Be gentle with MaxPreps:** one scoreboard page per date and gender, one at a time. MaxPreps blocks
  automated requests from the cloud (403), so never fetch it from the shell. If a page comes back blocked,
  shows a CAPTCHA or a sign-in wall, or `extract`/`seed` returns `ERR|http ...` or `ERR|not a scoreboard page`,
  **stop capturing** (load no more MaxPreps pages this run; do not retry another way or work around it) and go
  on to steps 5 and 6. Any other `ERR|...` affects that one job: skip it (no ingest, no ack), note it, and go on
  to the next job.
- **Never retype a row from memory.** Rows go from the browser's output into the snapshot file exactly as
  received. The chunk fingerprints prove the copy is exact; a mismatch means re-pull that chunk.
- Times are Central (CT). Dates on MaxPreps are `MM/DD/YYYY`.

## Steps
1. **Clone and read.** The repo is `xpensivehabit-bit/tx-hoops-rankings`. Work in its clone.
   1b. **Is another run capturing?** `git fetch origin main` and `git log -1 --format='%cI %s' origin/main`. If that
   commit is `Capture in progress` and under 30 minutes old, another run (the 5:40 run or an earlier Refresh) is using
   the browser right now, and two runs sharing it corrupt each other's state. Do not open the browser and do not
   commit; report "a capture is already running; it will rebuild and republish when it finishes" and end. Otherwise,
   right after planning (step 3) push an empty commit `Capture in progress` (`git commit --allow-empty`, then push), and
   push another one every ~20 minutes while capturing (before each busy-day job is a good moment) so a Refresh pressed
   meanwhile sees it.
2. **Open the scoreboard and install the extractor.** Open
   `https://www.maxpreps.com/tx/basketball/scores/` in a new built-in browser tab (`preview_start`).
   Run the full text of `capture/extract.js` with `javascript_tool` in that tab, exactly as written
   (it installs `window.__vype`). It returns `ready|STATE|<last_ack>|...`.
3. **Plan.** `python3 capture/plan.py data/master_games.sqlite <last_ack>`
   - First line `SYNC|reset`: run `__vype.reset()` in the tab before anything else (the browser remembers
     a batch the database never received).
   - **Seed every job, every run** (whatever the first line says): the browser's memory of what it sent lives in
     MaxPreps' site storage, which the built-in browser clears between sessions (12/02: found empty twice), and a
     run must not depend on it. The database is the record. Before each job's extract, in this order (keys only
     ever come from `seed.py`, never typed by hand):
     1. `python3 capture/seed.py data/master_games.sqlite <date> <gender>` → the database's fingerprint (b256).
     2. `await __vype.seed({date, gender, b256: '<that output>'})` → `SEED|date|gender|pageGames|matched|groups`.
     3. If `groups` is not empty: `python3 capture/seed.py data/master_games.sqlite <date> <gender> --keys <groups>`
        → a JSON list; pass it as `__vype.seedKeys({date, gender, keys: <list>})` → `SEEDKEYS|...`.
        (A long list can be joined into one string and split in the call with `.match(/.{12}/g)`.)
     4. Then the job's `extract` as below, within 5 minutes so it reuses the day `seed` loaded.
     Only the groups that differ from the database are sent, and games gone from MaxPreps come back as `R|`
     (normal days only). On a busy day start `seed` with `__vype.start('seed', {...})` and read `__vype.result()`.
   - Each following line is a job: `<date> <gender> <delta|full> <reason>`, in the order to do them.
4. **For each job, in order:**
   1. `await __vype.extract({date: '<date>', gender: '<gender>', full: <true if full>})` → a header line
      `H|batch|date|gender|pageGames|summaryCount|gameRows|teamRows|chunks|mode|keysFnv|slices=N`.
      - `ERR|...` → skip this job, or stop capturing if it is a block (see ground rules).
      - Start it with `__vype.start('extract', {...})` (and `__vype.start('seed', {...})` in step 3) and read it with
        `__vype.result()` a few seconds later (`running` means not yet): a busy day outlasts one browser tool call.
        `result()` returns the header followed by every chunk.
      - **Busy days.** A MaxPreps scoreboard page shows at most 500 games (sometimes it reports 499 at the cap).
        When a date shows 490 or more, the extractor
        loads it again one slice at a time (`slices=N`, ~1 s apart) and joins them: every Division (UIL 1A-6A and
        the private divisions), every Metro, and every Association that is under the cap (MaxPreps removed the
        region filter the extractor used until 12/02/2026). A busy day takes about 45 page loads and 90 s. Statewide
        games no slice carries are kept from the statewide page. The slices cannot see every school (no division and
        outside every MaxPreps Texas metro, e.g. Marshall Christian Academy), so **a busy day never removes games**:
        the extractor sends no `R|` rows and `ingest.py` ignores removals and `full` there (it reports them as
        `removals_held`). Late scores, new games and changes on busy days are applied as usual. `slices=0` is a normal
        day. On a busy day `summaryCount` stays 500 and `pageGames` is the real count; that's expected.
      - Delta captures also carry `R|<gameKey>` rows for games the browser sent before that are no longer on
        the date's scoreboard; `ingest.py` marks them removed (only while the game is still filed under that
        date, so a game MaxPreps moved to another day is updated there instead). If more than 20 games and more
        than a tenth of the date would come back as `R|` at once, extract returns `ERR|...` instead: that is a short
        page, not real removals.
   2. Write the header as the first line of `snapshots/<YYYY-MM-DD>/<gender>_<batch>.txt`.
   3. For `i` = 0 … chunks−1: run `__vype.chunk(i)` and append its text, unchanged, to that file
      (a quoted heredoc such as `cat >> FILE <<'EOF_CHUNK'` keeps every character). Then run
      `python3 capture/verify_chunks.py FILE`. On a mismatch, rewrite the file from the header and the
      chunks that verified, pull that chunk again, and re-verify. Two mismatches on the same chunk:
      skip this job (no ack) and note it.
   4. `python3 capture/ingest.py data/master_games.sqlite FILE`
      - Prints JSON with `added`, `changed`, `complete`. An `error` means nothing was written: don't ack.
      - `complete: false` means the database and the page disagree about which games exist that day.
        Do the same job once more with `full: true` right away (normal days only; on a busy day `ingest` already
        counts it complete when every game the slices saw is stored).
   5. Only after a clean ingest: `__vype.ack('<batch>')` → `ACK|<batch>`.
   6. **No row budget:** do every job the planner lists, every run: yesterday, the 13-day recheck
      (the 13 days before yesterday) and any waiting dates. Never defer a job to the next run for size.
5. **Export, rate and save.** `python3 capture/export.py data/master_games.sqlite data`, then rebuild the
   ratings and the rankings page's data:
   ```
   python3 ratings/model.py boys && python3 ratings/model.py girls
   python3 benchmarks/tabc.py          # Mondays and Tuesdays only (TABC posts on Mondays)
   python3 benchmarks/compare.py boys && python3 benchmarks/compare.py girls
   python3 site/build.py
   ```
   If any of these fails, still commit and push the capture, skip step 6, and say so in the report.
   The page's ranks are list positions after the head-to-head rule (`model.H2H`, applied by `site/build.py`); the
   ratings and `data/ratings_<gender>.csv` stay pure computer order. `ratings/model.py` also writes
   `data/drivers_<gender>.json` (the team panel's "What's driving the rating" and the head-to-head wins): commit it with `data/`.
   Team names on the rankings page link to each school's MaxPreps boys or girls page (the `mp` column
   `site/build.py` adds from `snapshots/directory/maxpreps_<season>.txt`). This is a permanent part of the page:
   `build.py` stops with `MaxPreps school links: only N found` rather than publish data without them. Treat that
   like any other build failure (skip step 6, report it).
   Commit `data/`, `snapshots/` and `site/data/` with a message like `Capture 11/28: +612 games, 14 late scores` and push:
   `git -c push.negotiate=true push origin main`. If the push is rejected because `main` moved, run
   `git fetch --depth=50 origin main` and `git diff --name-only HEAD...origin/main`: if none of the new
   commits touch `data/` or `snapshots/` (for example, ratings code was added), `git rebase origin/main` and push
   again. If they do touch `data/` or `snapshots/` (another capture run pushed first), do not merge the
   database: report it, and the next run will see `SYNC|reset` and re-send. Any other push failure: say so
   in the report, same recovery.

6. **Refresh the pages.** This step runs on every run, the 5:40 AM one and any run started from the Refresh
   button on the VYPE Homepage's Refresh tab (that button fires this same scheduled task). `site/index.html` in
   the repo is the one source for the rankings page's layout: each run puts it on both the Rankings page and the
   Homepage's Rankings tab, so a change pushed to `site/index.html` reaches both the next morning or on the
   next Refresh. After the push, update the pages below and nothing else:
   - **Rankings page** "VYPE Texas Hoops Rankings" (`https://claude.ai/artifact/HrouysAFWqZsiLoCvasfum`,
     slug `88869321-c644-40ec-8eac-f4ebab54310c`): the page itself from `site/index.html`, plus
     `data/meta.json`, `data/boys.json`, `data/girls.json`, `data/games_boys.json`, `data/games_girls.json`,
     each from `site/data/`.
   - **Internal TABC check** "TABC Check (internal)" (`https://claude.ai/artifact/QwTXRMKwntqyZHo5CF2yfN`,
     slug `c1dcb2f5-0677-4bc3-975a-2bc31d5e6379`): `data/review.json` from `site/review/data/`.
     TABC data goes only to this page, never to the rankings page.
   - **VYPE Homepage, Rankings tab** (`https://claude.ai/artifact/W8DynE44nf9SniH1TcsZ8K`,
     slug `ebdb39e1-99bf-49bd-8592-dee392588468`, shared with named people): the same five files from
     `site/data/`, served there as `hoops/data/meta.json`, `hoops/data/boys.json`, `hoops/data/girls.json`,
     `hoops/data/games_boys.json`, `hoops/data/games_girls.json`; and its Rankings tab's page code, rebuilt
     from `site/index.html` by `site/homepage_tab.py` (step 2b below). Other desks share this page and publish
     their own files to it: send only these five files plus the page with only its Rankings tab changed; never
     remove or change anything else.

   **How to publish.** Scheduled runs don't have the `mcp__claude-artifacts__` tools; they have the built-in
   `Artifact` tool (tested 11/29 on the Homepage: other files kept, page unchanged). For each page, one at a time:
   1. `Artifact` with `action: "read"` and the page's `url`. This is required before any publish to it. The
      result names the saved file that holds the live page.
   2. `python3 site/unwrap_page.py <that saved file> .publish/<page>.html` (e.g. `.publish/homepage.html`).
      The built-in tool wraps every page it publishes in an extra outer document; this strips those layers so
      they don't pile up day after day. If it exits with an error, skip this page and say so in the report.
      For the Rankings page, skip this unwrap: its `file_path` is `site/index.html` itself.
   2b. Homepage only: `python3 site/homepage_tab.py .publish/homepage.html site/index.html`. It replaces only
      the Rankings tab (its `<template id="t-rankings">` and `VYPE.def("rankings")` script) with the current
      `site/index.html`, adapted for the tab, and prints `tab: updated` or `tab: unchanged`. If it exits with an
      error, re-run `unwrap_page.py` so `.publish/homepage.html` is the live page untouched, publish the data
      files with it as usual, and say in the report that the Homepage tab's layout wasn't updated.
   3. `Artifact` publish with `url`, `file_path` = `site/index.html` for the Rankings page or
      `.publish/<page>.html` for the others (required: a publish of `files`
      alone is refused), and `files` mapping each served path above to its local file, for the Homepage
      `{"hoops/data/meta.json": "site/data/meta.json", "hoops/data/boys.json": "site/data/boys.json", ...}`.
      Every source file must be inside the working directory (the clone); copy it there first if not.
      Files left out are kept. If a publish is refused because the page changed meanwhile, start again at
      1 once. Never pass `force`, `title`, `icon`, `capabilities` or `contract`, and never map a path to
      `null`. The only page edits a run makes are the two above: `site/index.html` as the Rankings page, and
      the Rankings tab inside the Homepage via `homepage_tab.py`.
   4. Check: `Artifact` with `action: "list"`, `scope: "files"` and the page's `url`: every file you sent
      must show the new sha256, and the page's other files must still be there (for the Homepage about 84
      files, including `index.html`, `thumbs/` and `styles/`).
   `.publish/` is scratch: don't commit it.
   If the `mcp__claude-artifacts__` tools are available instead (an interactive session), use
   `publish_files` with mode `patch`, `base_version` from `get_artifact` and `shared_live` set to the
   page's `read` value whenever that is not `owner`. Never use mode `replace`.
   The Homepage's `read` asks for every line of its saved page (~4,900 lines) to be read before a republish. A run
   may hand the Homepage's steps 1-4 to a subagent with exactly these steps and the five file mappings (tested 12/02:
   98 files before and after, page unchanged), so the run's own context stays small.
   A page that fails to publish doesn't stop the others. If publishing fails, the repo is still correct: say which
   pages weren't updated in the report.
7. **Report** in 3–5 lines: dates captured per gender, games added and scores changed, games still missing
   a score, how many new dates are still waiting (the planner's last line), and anything that stopped the run.

## What's in the database
- `games`: one row per MaxPreps game (`game_key` = first 12 hex of the MaxPreps contest id), gender, date,
  team1 (listed first on the scoreboard) and team2 (listed second), scores, status
  (`F` final, `M` missing score, `P` placeholder, `L` live), and `removed` if MaxPreps later dropped it.
- `teams`: `team_key` = first 8 hex of the MaxPreps school id, with the scoreboard name. Names are not
  unique ("Madison", "Memorial"): always join on `team_key`. `00000000` is MaxPreps' "TBA" opponent.
  Labels starting `x:` are opponents with no school id (non-varsity, out-of-state tournament teams).
- `game_unresolved`: games where neither side had a logo id; the two team keys are known but not which
  side is which. Match them by name against `teams`.
- `game_changes`: every score or status change after first capture (late scores, corrections), with when.
- `captures`: every run's batch, with the page's game count and whether the database matched it exactly.
