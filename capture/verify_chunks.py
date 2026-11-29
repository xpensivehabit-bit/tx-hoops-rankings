"""Check every chunk fingerprint in a capture file (run before ingest to find copy errors)."""
import sys
from ingest import fnv
L = open(sys.argv[1], encoding='utf-8').read().rstrip('\n').split('\n')
cur = []
for l in L[1:]:
    if l.startswith('C|'):
        _, k, n, fp = l.split('|'); got = fnv('\n'.join(cur))
        print(f'chunk {k}: {len(cur)}/{n} lines', 'OK' if got == fp and len(cur) == int(n) else f'MISMATCH ({got} vs {fp})'); cur = []
    else:
        cur.append(l)
if cur: print(f'{len(cur)} trailing lines')
