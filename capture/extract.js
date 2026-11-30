// VYPE basketball game capture: runs inside a MaxPreps Texas scoreboard page
// (https://www.maxpreps.com/tx/basketball[/girls]/scores/?date=MM/DD/YYYY).
// Installs window.__vype, then: __vype.extract({full}) -> header, __vype.chunk(i) -> rows,
// __vype.ack(batchId) after the rows are safely in the database.
// Row:   G|gameKey|team1Key|team1Score|team2Key|team2Score|status   (team1 = listed first, team2 = listed second)
// Unres: U|gameKey|key1,key2   (both sides lacked a logo id: assign by name later)
// Team:  T|teamKey|name (teamKey = first 8 hex of MaxPreps schoolId)                                  (only teams this browser has not sent before)
// Check: C|chunkIndex|rowCount|fnv32                                 (fnv32 over the chunk's lines joined by \n)
(() => {
  const LS_SENT = 'vype_sent_v1', LS_TEAMS = 'vype_teams_v1', LS_PEND = 'vype_pending_v1';
  const CHUNK = 300;
  const fnv = s => { let h = 0x811c9dc5; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); };
  const load = k => { try { return JSON.parse(localStorage.getItem(k) || '{}'); } catch (e) { return {}; } };
  const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } };
  const b64guid = b => {
    try {
      const bin = atob(b.replace(/-/g, '+').replace(/_/g, '/') + '==');
      const x = [...bin].map(c => c.charCodeAt(0).toString(16).padStart(2, '0'));
      if (x.length !== 16) return null;
      return [x[3] + x[2] + x[1] + x[0], x[5] + x[4], x[7] + x[6], x[8] + x[9], x.slice(10).join('')].join('-');
    } catch (e) { return null; }
  };
  const clean = s => (s || '').replace(/[|\r\n\t]+/g, ' ').replace(/\s+/g, ' ').trim();
  const STATUS = { 'boxscore': 'F', 'score-not-reported': 'M', 'placeholder': 'P' };

  // doc: a scoreboard Document (the open page, or one fetched for another date)
  function parsePage(doc, date, gender) {
    if (!date) {
      const url = new URL(location.href);
      date = url.searchParams.get('date');
      gender = /\/basketball\/girls\//.test(url.pathname) ? 'girls' : 'boys';
    }
    const summary = clean(doc.querySelector('p.summary')?.textContent || '');
    const m = summary.match(/There (?:were|was|are|is) (\d+) games?/);
    const games = new Map(), teams = new Map();
    // MaxPreps answers a date with no games by showing another date's scoreboard (now: today's): check the page's own date.
    // The summary names it ("... on Sat, 11/28/2026." or "... today."); the title no longer carries a date.
    const todayCT = new Date().toLocaleDateString('en-US', { timeZone: 'America/Chicago', month: '2-digit', day: '2-digit', year: 'numeric' });
    const pageDate = (summary.match(/\bon \w+, (\d{2}\/\d{2}\/\d{4})/) || [])[1]
      || (/\btoday\b/i.test(summary) ? todayCT : null)
      || ((doc.title || '').match(/(\d{2}\/\d{2}\/\d{4})/) || [])[1] || null;
    if (pageDate && pageDate !== date) return { date, gender, summaryCount: 0, games, teams, redirectedTo: pageDate };
    for (const li of doc.querySelectorAll('li.c[data-contest-id]')) {
      const cid = li.dataset.contestId;
      if (games.has(cid)) continue;
      const box = li.querySelector('.contest-box-item');
      const rawState = box?.dataset.contestState || '';
      const live = box?.dataset.contestLive === '1';
      const ids = (li.dataset.teams || '').split(',').filter(Boolean).map(b64guid).filter(Boolean);
      const sides = [...li.querySelectorAll('ul.teams > li')].map(t => {
        const im = t.querySelector('.image');
        const img = (im?.getAttribute('data-lazy-image') || '') + ' ' + (im?.getAttribute('style') || '');
        const g = (img.match(/school-mascot\/[0-9a-f]\/[0-9a-f]\/[0-9a-f]\/([0-9a-f-]{36})/) || [])[1] || null;
        return { guid: g, name: clean(t.querySelector('.name')?.textContent), score: clean(t.querySelector('.score')?.textContent) };
      });
      // data-teams is NOT in display order: only use it when exactly one side has no logo id
      while (sides.length < 2) sides.push({ guid: null, name: 'TBA', score: '' });
      const used = new Set(sides.map(s => s.guid).filter(Boolean));
      const spare = ids.filter(g => !used.has(g));
      const missing = sides.filter(s => !s.guid);
      if (missing.length === 1 && spare.length === 1) missing[0].guid = spare[0];
      const key = g => g ? g.replace(/-/g, '').slice(0, 8) : null;
      const [a, b] = sides;
      for (const s of [a, b]) if (s.guid) teams.set(key(s.guid), { guid: s.guid, name: s.name });
      // a side with no id: 'x:Name' (no school, e.g. non-varsity) or 'u:Name' (ids exist but order unknown)
      const unresolved = !a.guid && !b.guid && spare.length > 0;
      const fld = s => s.guid ? key(s.guid) : (unresolved ? 'u:' : 'x:') + s.name;
      let st = live ? 'L' : (STATUS[rawState] || ('?' + rawState));
      let row = ['G', cid.replace(/-/g, '').slice(0, 12), fld(a), a.score, fld(b), b.score, st].join('|');
      if (unresolved) row += '\nU|' + cid.replace(/-/g, '').slice(0, 12) + '|' + spare.map(key).join(',');
      games.set(cid, row);
    }
    return { date, gender, summaryCount: m ? +m[1] : null, games, teams };
  }

  let batch = null;
  window.__vype = {
    // date 'MM/DD/YYYY' and gender 'boys'|'girls' fetch that scoreboard; omit both to read the open page
    async extract({ date = null, gender = null, full = false } = {}) {
      let doc = document;
      if (date) {
        const path = gender === 'girls' ? '/tx/basketball/girls/scores/' : '/tx/basketball/scores/';
        const res = await fetch(path + '?date=' + date, { credentials: 'include' });
        if (!res.ok) return 'ERR|http ' + res.status;
        doc = new DOMParser().parseFromString(await res.text(), 'text/html');
        if (!doc.querySelector('p.summary') && !doc.querySelector('li.c')) return 'ERR|not a scoreboard page (blocked or changed?)';
      }
      const p = parsePage(doc, date, gender);
      if (p.redirectedTo) full = true; // no games on this date: a full (empty) capture clears any stale rows
      const sent = load(LS_SENT), seen = load(LS_TEAMS);
      const k = p.gender + '|' + p.date;
      const prev = sent[k] || {};
      const lines = [];
      for (const [, row] of p.games) {
        const gk = row.split('|')[1];
        if (full || prev[gk] !== row) lines.push(...row.split('\n'));
      }
      const newTeams = [];
      for (const [tk, t] of p.teams) if (full || !seen[tk]) newTeams.push(['T', tk, t.name].join('|'));
      const all = newTeams.concat(lines);
      const chunks = [];
      for (let i = 0; i < all.length; i += CHUNK) chunks.push(all.slice(i, i + CHUNK));
      const id = (p.gender[0] + p.date.replace(/\//g, '') + '-' + Date.now().toString(36));
      batch = { id, key: k, chunks, page: p };
      const keysFnv = fnv([...p.games.values()].map(r => r.split('|')[1]).sort().join(','));
      const nG = lines.filter(l => l.startsWith('G|')).length;
      const header = ['H', id, p.date, p.gender, p.games.size, p.summaryCount, nG, newTeams.length, chunks.length, full ? 'full' : 'delta', keysFnv].join('|');
      return header;
    },
    chunk(i) {
      if (!batch || !batch.chunks[i]) return 'ERR|no such chunk';
      const body = batch.chunks[i].join('\n');
      return body + '\nC|' + i + '|' + batch.chunks[i].length + '|' + fnv(body);
    },
    ack(id) {
      if (!batch || batch.id !== id) return 'ERR|batch mismatch';
      const sent = load(LS_SENT), seen = load(LS_TEAMS);
      const rows = {};
      for (const [, row] of batch.page.games) rows[row.split('|')[1]] = row;
      sent[batch.key] = rows;
      // keep only dates within 21 days of the newest one (daily rechecks look back 5 days before yesterday)
      const t = k => { const [m, d, y] = k.split('|')[1].split('/'); return Date.UTC(+y, +m - 1, +d); };
      const newest = Math.max(...Object.keys(sent).map(t));
      for (const k of Object.keys(sent)) if (t(k) < newest - 21 * 864e5) delete sent[k];
      for (const [tk] of batch.page.teams) seen[tk] = 1;
      const ok = save(LS_SENT, sent) && save(LS_TEAMS, seen);
      if (ok) localStorage.setItem('vype_last_ack', id);
      return ok ? 'ACK|' + id : 'ERR|storage';
    },
    // the last batch this browser marked as sent; the run compares it with the database's captures
    state() { return 'STATE|' + (localStorage.getItem('vype_last_ack') || 'none') + '|' + Object.keys(load(LS_SENT)).length + ' dates|' + Object.keys(load(LS_TEAMS)).length + ' teams'; },
    reset() { for (const k of [LS_SENT, LS_TEAMS, LS_PEND, 'vype_last_ack']) localStorage.removeItem(k); return 'RESET'; }
  };
  return 'ready|' + window.__vype.state();
})();
