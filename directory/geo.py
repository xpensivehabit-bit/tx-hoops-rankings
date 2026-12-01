"""City -> county and county -> metro lookups.

Metros follow the OMB July 2023 delineations (OMB Bulletin 23-01):
  Houston = Houston-Pasadena-The Woodlands MSA (10 counties, San Jacinto added in 2023)
  DFW     = Dallas-Fort Worth-Arlington MSA (11 counties; Dallas and Fort Worth are one metro)
  Austin  = Austin-Round Rock-San Marcos MSA (5 counties; the metro, not Austin County, which is in Houston)
  San Antonio = San Antonio-New Braunfels MSA (8 counties)
City -> county comes from the TEA school directory (mailing city of every campus serving grade 12,
weighted by campus count), with Census 2020 places as a fallback.
"""
import csv, collections, re

METROS = {
    'Houston': {'AUSTIN', 'BRAZORIA', 'CHAMBERS', 'FORT BEND', 'GALVESTON', 'HARRIS', 'LIBERTY',
                'MONTGOMERY', 'SAN JACINTO', 'WALLER'},
    'DFW': {'COLLIN', 'DALLAS', 'DENTON', 'ELLIS', 'HUNT', 'JOHNSON', 'KAUFMAN', 'PARKER', 'ROCKWALL',
            'TARRANT', 'WISE'},
    'Austin': {'BASTROP', 'CALDWELL', 'HAYS', 'TRAVIS', 'WILLIAMSON'},
    'San Antonio': {'ATASCOSA', 'BANDERA', 'BEXAR', 'COMAL', 'GUADALUPE', 'KENDALL', 'MEDINA', 'WILSON'},
}


def norm_city(s):
    s = s.upper().replace('-', ' ').replace('.', '').replace("'", '')
    s = re.sub(r'\b(SAINT)\b', 'ST', s)
    s = re.sub(r'^MT\b', 'MOUNT', s)
    s = {'MOUNT BELVIEU': 'MONT BELVIEU'}.get(s, s)
    s = re.sub(r'\b(CITY|TOWN|CDP|VILLAGE)$', '', s).strip() if not s in ('TEXAS CITY', 'GARDEN CITY', 'JERSEY VILLAGE') else s
    return re.sub(r'\s+', ' ', s).strip()


def metro_of(county):
    c = (county or '').upper().replace(' COUNTY', '').strip()
    for m, cs in METROS.items():
        if c in cs:
            return m
    return ''


def load_city_county(tea_csv, census_txt):
    counts = collections.defaultdict(collections.Counter)
    for r in csv.DictReader(open(tea_csv, encoding='utf-8-sig', errors='replace')):
        if '12' not in (r.get('Grade Range') or '') or r.get('District Type') != 'INDEPENDENT':
            continue  # charters list mailing cities in other counties; ISD campuses give a clean city -> county
        counts[norm_city(r['School City'])][r['County Name'].replace(' COUNTY', '').strip()] += 1
    census = collections.defaultdict(collections.Counter)
    for r in csv.DictReader(open(census_txt, encoding='utf-8', errors='replace'), delimiter='|'):
        if r['STATE'] != 'TX':
            continue
        name = re.sub(r'\s+(city|town|village|CDP)$', '', r['PLACENAME'])
        census[norm_city(name)][r['COUNTYNAME'].upper().replace(' COUNTY', '').strip()] += 1
    out = {}
    for city in set(counts) | set(census):
        src = counts.get(city) or census.get(city)
        top = src.most_common(1)[0][1]
        src = collections.Counter({c: n for c, n in src.items() if n >= max(1, top * 0.25)})
        county, n = src.most_common(1)[0]
        metros = {metro_of(c) for c in src}
        out[city] = {'county': county, 'all_counties': sorted(src), 'source': 'TEA' if city in counts else 'Census',
                     'metro': metro_of(county), 'metro_mixed': len(metros) > 1}
    return out
