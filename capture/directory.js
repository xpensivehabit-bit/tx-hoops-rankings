// VYPE school directory pull: run inside any maxpreps.com page (built-in browser).
// Reads the MaxPreps Texas rankings lists (every ranked team, boys and girls) for a season and keeps,
// per school: the 8-hex team key (same key the game capture uses), the city slug from the team link,
// the school's name, and its MaxPreps rank-list appearances. One page per second.
// __vypeDir.pull('25-26') -> summary; __vypeDir.chunk(i) -> "D|key|citySlug|teamSlug|name|genders" rows + C| check line.
(() => {
  const CHUNK = 400;
  const fnv = s => { let h = 0x811c9dc5; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); };
  const clean = s => (s || '').replace(/[|\r\n\t]+/g, ' ').replace(/\s+/g, ' ').trim();
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  let rows = [], chunks = [];
  window.__vypeDir = {
    async pull(season) {
      const schools = new Map();
      const log = [];
      for (const gender of ['boys', 'girls']) {
        const base = gender === 'girls' ? '/tx/basketball/girls/' : '/tx/basketball/';
        for (let page = 1; page <= 120; page++) {
          const res = await fetch(base + season + '/rankings/' + page + '/', { credentials: 'include' });
          if (!res.ok) { log.push(gender + ' p' + page + ' http ' + res.status); break; }
          const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
          const nd = doc.getElementById('__NEXT_DATA__');
          if (!nd) { log.push(gender + ' p' + page + ' no data (blocked or changed?)'); return 'ERR|' + log.join('; '); }
          const list = JSON.parse(nd.textContent).props.pageProps.rankingsListData?.rankings || [];
          if (!list.length) { log.push(gender + ' pages ' + (page - 1)); break; }
          for (const t of list) {
            const key = (t.schoolId || '').replace(/-/g, '').slice(0, 8);
            const m = (t.teamLink || '').match(/maxpreps\.com\/tx\/([^/]+)\/([^/]+)\//);
            if (!key || !m) continue;
            const s = schools.get(key) || { city: m[1], team: m[2], name: clean(t.schoolName), genders: new Set() };
            s.genders.add(gender[0]);
            schools.set(key, s);
          }
          await sleep(1000);
        }
      }
      rows = [...schools].map(([k, s]) => ['D', k, s.city, s.team, s.name, [...s.genders].sort().join('')].join('|')).sort();
      chunks = [];
      for (let i = 0; i < rows.length; i += CHUNK) chunks.push(rows.slice(i, i + CHUNK));
      return ['DIR', season, rows.length, chunks.length, fnv(rows.map(r => r.split('|')[1]).join(','))].join('|') + ' (' + log.join('; ') + ')';
    },
    chunk(i) {
      if (!chunks[i]) return 'ERR|no such chunk';
      const body = chunks[i].join('\n');
      return body + '\nC|' + i + '|' + chunks[i].length + '|' + fnv(body);
    }
  };
  return 'directory reader ready';
})();
