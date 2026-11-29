"""Compare our ratings with the TABC rankings and write the weekly discrepancy list for VYPE to review.

Usage: python3 benchmarks/compare.py boys   (needs data/ratings_boys.csv and data/benchmarks/tabc_boys.csv)
Output: data/review/discrepancies_<gender>.csv. Our ratings stay the default; this list is only what to look at.

Flags (UIL classes, ranks within class):
  tabc_higher   TABC ranks a team 12+ spots above us (or in its top 10 when we have it outside our top 30)
  ours_higher   we have a team in our class top 10 that TABC leaves out of its top 25
  big_gap       ranks differ by 12+ either way
  missing_games TABC's record shows 3+ more games than we have: a capture gap to check first
Private buckets (TABC top 10 only): order disagreements of 4+ places among the teams TABC lists.
"""
import csv, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
GAP = 12


def main(gender):
    ours = {r['team_key']: r for r in csv.DictReader(open(ROOT / f'data/ratings_{gender}.csv', encoding='utf-8'))}
    tabc = list(csv.DictReader(open(ROOT / f'data/benchmarks/tabc_{gender}.csv', encoding='utf-8')))
    out = []
    by_class = {}
    for t in tabc:
        by_class.setdefault(t['class'], []).append(t)
    for cls, lst in by_class.items():
        uil = cls in ('6A', '5A', '4A', '3A', '2A', '1A')
        if uil:
            listed = set()
            for t in lst:
                o = ours.get(t['team_key'])
                listed.add(t['team_key'])
                tr = int(t['rank'])
                rec = f"{t['wins']}-{t['losses']}"
                row = {'class': cls, 'team': t['our_name'] or t['tabc_name'], 'team_key': t['team_key'], 'tabc_rank': tr,
                       'tabc_record': rec, 'our_rank': o['rank_class'] if o else '', 'our_rating': o['rating'] if o else '',
                       'our_record': f"{o['wins']}-{o['losses']}" if o else '', 'flags': ''}
                flags = []
                if o is None:
                    flags.append('not_rated_yet')
                else:
                    orr = int(o['rank_class'])
                    if orr - tr >= GAP or (tr <= 10 and orr > 30):
                        flags.append('tabc_higher')
                    if tr - orr >= GAP:
                        flags.append('ours_higher')
                    if int(t['wins']) + int(t['losses']) - int(o['games']) >= 3:
                        flags.append('missing_games')
                if flags:
                    row['flags'] = ' '.join(flags); out.append(row)
            for o in ours.values():
                if o['class'] == cls and int(o['rank_class']) <= 10 and o['team_key'] not in listed:
                    out.append({'class': cls, 'team': o['name'], 'team_key': o['team_key'], 'tabc_rank': 'unranked',
                                'tabc_record': '', 'our_rank': o['rank_class'], 'our_rating': o['rating'],
                                'our_record': f"{o['wins']}-{o['losses']}", 'flags': 'ours_higher'})
        else:
            rated = [(float(ours[t['team_key']]['rating']), t) for t in lst if t['team_key'] in ours]
            order = {t['team_key']: i for i, (r, t) in enumerate(sorted(rated, key=lambda x: -x[0]), 1)}
            for t in lst:
                o = ours.get(t['team_key'])
                tr = int(t['rank'])
                flags = 'not_rated_yet' if o is None else ('order_gap' if abs(order[t['team_key']] - tr) >= 4 else '')
                if flags:
                    out.append({'class': cls, 'team': t['our_name'] or t['tabc_name'], 'team_key': t['team_key'], 'tabc_rank': tr,
                                'tabc_record': f"{t['wins']}-{t['losses']}", 'our_rank': order.get(t['team_key'], ''),
                                'our_rating': o['rating'] if o else '', 'our_record': f"{o['wins']}-{o['losses']}" if o else '',
                                'flags': flags})
    (ROOT / 'data/review').mkdir(parents=True, exist_ok=True)
    cols = ['class', 'team', 'tabc_rank', 'our_rank', 'tabc_record', 'our_record', 'our_rating', 'flags', 'team_key']
    with open(ROOT / f'data/review/discrepancies_{gender}.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(out)
    from collections import Counter
    print(gender, len(out), 'rows to review', dict(Counter(f for r in out for f in r['flags'].split())))


if __name__ == '__main__':
    main(sys.argv[1])
