# School directory

`python3 directory/build.py` writes:
- `data/schools.csv`: one row per MaxPreps team key (the same key the game capture uses) with school name,
  city, county, metro, UIL 2026–28 class, basketball district and region, and how the match was made.
- `data/directory_review.csv`: teams with possible UIL matches the builder would not decide on its own.
- `data/uil_unmatched.csv`: UIL schools with a basketball district that no MaxPreps team matched.

## Sources (`directory/sources/`)
| File | What | Where it came from |
|---|---|---|
| `uil_2026_28.csv` | Conference, enrollment and basketball district for every UIL school | `Alpha_26-28.pdf` from uiltexas.org/alignments, parsed by `parse_uil.py` |
| `tea_directory.csv` | Every public and charter campus with city and county | TEA AskTED "Download School and District Data File" |
| `census_place_by_county.txt` | Texas places and their counties (fallback) | Census 2020 national_place_by_county2020.txt |
| `snapshots/directory/maxpreps_metros_2025-26.txt` | MaxPreps metro (DMA) of every Texas school on the 2025–26 metro basketball rankings | read in the built-in browser from `/tx/dma/<metro>/basketball/25-26/rankings/`, fingerprint-verified |
| `snapshots/directory/maxpreps_2025-26.txt` | MaxPreps school id, city and name for every Texas team on the 2025–26 rankings lists | `capture/directory.js` in the built-in browser, fingerprint-verified |

## Rules
- **Metros** are MaxPreps' 18 Texas metros (its "Metros" filter: Abilene, Amarillo, Austin, Beaumont, Corpus
  Christi, Dallas (shown as DFW), El Paso, Harlingen, Houston, Laredo, Lubbock, Odessa, San Angelo, San Antonio,
  Tyler, Victoria, Waco, Wichita Falls & Lawton (shown as Wichita Falls)). `directory/metros.py` puts a school in
  the metro whose 2025–26 MaxPreps basketball rankings list it (`snapshots/directory/maxpreps_metros_2025-26.txt`).
  Schools listed under two metros, or not listed (new or unranked last season), get the metro most of their
  county's listed schools are in; none = no metro (mostly the Texarkana and Shreveport TV markets, which MaxPreps
  doesn't list for Texas). `python3 directory/metros.py` re-sets only the metro column of `schools.csv`;
  `build.py` does the same at the end of a full build. Switched from the OMB county-based Houston, DFW, Austin and
  San Antonio metros on Dec 1, 2026 (no school left those four; they gained the schools MaxPreps adds around them).
  The OMB lists in `geo.py` are still used to score name matches.
- **County** comes from the school's mailing city (majority county of that city's ISD high-school campuses).
- **Region** is the UIL region implied by the district number (1–8 I, 9–16 II, 17–24 III, 25–32 IV).
- **Private/Other** = not a UIL member (TAPPS, SPC, TCAL, homeschool and similar). Their own leagues come next.
- `directory/overrides.csv` always wins: fix a match by adding the team key with the UIL name, or set a
  county or metro directly. Rerun the build after editing.
- Match types in `schools.csv`: `auto` (name and county agree), `auto-name` (exact unique name),
  `auto-suffix` (UIL short name, e.g. "Pasadena Rayburn" → Sam Rayburn), `manual` (overrides.csv), `none`.

## Private schools
**Districts (MaxPreps rosters, preferred).** `snapshots/directory/private_leagues_2026-27.txt` holds every private
league MaxPreps lists for 2026–27 Texas basketball, boys and girls (TAPPS 1A–6A districts, Southwest Prep North and
South, TAIAO, TCAF districts, TCAL, TCSAAL, HCAL), read from each league's standings page. `directory/leagues.py` gives
each roster school its league as `district_boys` / `district_girls` and the association as its class for that gender
(Southwest Prep = SPC). This outranks the scoreboard scan below. A UIL school with a real UIL basketball district keeps
it; a UIL name match with no basketball district is dropped for the league (The Awty International had been matched to
"H International"). Roster schools not yet in `schools.csv` are added. `python3 directory/leagues.py` applies the
rosters in place; `build.py` does the same during a full build. The ratings use the per-gender district. Re-read the
rosters each season (or when MaxPreps realigns) the same way.

**Divisions (scoreboard scan, fallback).** `capture/private_divisions.js` (run in the built-in browser) reads MaxPreps' division-filtered scoreboards for
TAPPS 1A–6A, SPC, TCAL, TCSAAL, TAIAO and TCAF on several dates. A school is placed in a division, per gender,
when every one of its games on those dates appears on that division's page and there were at least 3 games.
Result: `snapshots/directory/private_divisions_2026-27.txt`. Schools not yet placed show as
"Private (unverified)". Rerun the scan with more dates later in the season (more games = more placements),
and pin known schools in `overrides.csv` (class column).
