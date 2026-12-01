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
| `snapshots/directory/maxpreps_2025-26.txt` | MaxPreps school id, city and name for every Texas team on the 2025–26 rankings lists | `capture/directory.js` in the built-in browser, fingerprint-verified |

## Rules
- **Metros** (OMB Bulletin 23-01, July 2023): Houston = Austin, Brazoria, Chambers, Fort Bend, Galveston,
  Harris, Liberty, Montgomery, San Jacinto, Waller. DFW = Collin, Dallas, Denton, Ellis, Hunt, Johnson,
  Kaufman, Parker, Rockwall, Tarrant, Wise (Dallas and Fort Worth are one metro). Austin (Austin-Round
  Rock-San Marcos) = Bastrop, Caldwell, Hays, Travis, Williamson. San Antonio (San Antonio-New Braunfels) =
  Atascosa, Bandera, Bexar, Comal, Guadalupe, Kendall, Medina, Wilson. Austin and San Antonio were added on
  Dec 1, 2026 by setting the metro on the existing `schools.csv` rows; the next full build gives the same result.
- **County** comes from the school's mailing city (majority county of that city's ISD high-school campuses).
- **Region** is the UIL region implied by the district number (1–8 I, 9–16 II, 17–24 III, 25–32 IV).
- **Private/Other** = not a UIL member (TAPPS, SPC, TCAL, homeschool and similar). Their own leagues come next.
- `directory/overrides.csv` always wins: fix a match by adding the team key with the UIL name, or set a
  county or metro directly. Rerun the build after editing.
- Match types in `schools.csv`: `auto` (name and county agree), `auto-name` (exact unique name),
  `auto-suffix` (UIL short name, e.g. "Pasadena Rayburn" → Sam Rayburn), `manual` (overrides.csv), `none`.

## Private schools
`capture/private_divisions.js` (run in the built-in browser) reads MaxPreps' division-filtered scoreboards for
TAPPS 1A–6A, SPC, TCAL, TCSAAL, TAIAO and TCAF on several dates. A school is placed in a division, per gender,
when every one of its games on those dates appears on that division's page and there were at least 3 games.
Result: `snapshots/directory/private_divisions_2026-27.txt`. Schools not yet placed show as
"Private (unverified)". Rerun the scan with more dates later in the season (more games = more placements),
and pin known schools in `overrides.csv` (class column).
