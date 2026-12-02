// VYPE basketball game capture: runs inside a MaxPreps Texas scoreboard page
// (https://www.maxpreps.com/tx/basketball[/girls]/scores/?date=MM/DD/YYYY).
// Installs window.__vype, then: __vype.extract({full}) -> header, __vype.chunk(i) -> rows,
// __vype.ack(batchId) after the rows are safely in the database.
// Row:   G|gameKey|team1Key|team1Score|team2Key|team2Score|status   (team1 = listed first, team2 = listed second)
// Unres: U|gameKey|key1,key2   (both sides lacked a logo id: assign by name later)
// Team:  T|teamKey|name (teamKey = first 8 hex of MaxPreps schoolId)                                  (only teams this browser has not sent before)
// Check: C|chunkIndex|rowCount|fnv32                                 (fnv32 over the chunk's lines joined by \n)
// Gone:  R|gameKey   (delta only: a game this browser sent for this date that is no longer on MaxPreps)
// Busy days: MaxPreps lists at most 500 games per scoreboard page. When a date's page shows 490 or more, the date is read
// again as one page per Division (UIL 1A-6A, each private division), per Metro and per Association (those under the cap),
// and the pages are combined (a game in several slices counts once). (Until 12/02/2026 MaxPreps had a region filter,
// #section_filter, that covered every school; it was removed. Divisions alone miss schools with no division, such as
// charters and homeschool teams, so metros and associations are added; from those, only games whose link is a Texas
// game (/tx/...) are kept, because metros such as Wichita Falls & Lawton reach into Oklahoma and New Mexico.)
// Statewide games that no slice carries are kept from the statewide page. The slices cannot see every school (no division
// and outside every MaxPreps Texas metro, e.g. Marshall Christian), so a busy day NEVER sends removals (no R| rows; ingest
// ignores them there too): a game missing from the slices is not proof it is gone. A slice at the cap is used as far as it
// goes. Only a blocked page (http error, not a scoreboard) returns ERR.
// Busy days take ~45 page loads (~90 s), longer than one browser tool call: __vype.start('extract'|'seed', args) runs it
// in the background and __vype.result() returns 'running' or the result (with every chunk appended after a header).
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
    const games = new Map(), teams = new Map(), names = new Map(), where = new Map();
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
      names.set(cid, a.name + ' vs ' + b.name);
      // the game link's first path part is the game's state (/tx/basketball/game/..., /ok/..., /nm/...)
      where.set(cid, ((li.querySelector('a.c-c')?.getAttribute('href') || '').match(/maxpreps\.com\/([a-z]{2})\//) || [])[1] || '');
    }
    return { date, gender, summaryCount: m ? +m[1] : null, games, teams, names, where };
  }

  const CAP = 500, NEAR_CAP = 10, GONE_MAX = 20, sleep = ms => new Promise(r => setTimeout(r, ms));
  async function getDoc(url) {
    const res = await fetch(url, { credentials: 'include' });
    if (!res.ok) return 'ERR|http ' + res.status;
    const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
    if (!doc.querySelector('p.summary') && !doc.querySelector('li.c')) return 'ERR|not a scoreboard page (blocked or changed?)';
    return doc;
  }
  // One date's games: the statewide page, or, when it is at the 500-game cap, every division, metro and association slice combined.
  async function loadDay(date, gender) {
    const path = gender === 'girls' ? '/tx/basketball/girls/scores/' : '/tx/basketball/scores/';
    const doc = await getDoc(path + '?date=' + date);
    if (typeof doc === 'string') return doc;
    const p = parsePage(doc, date, gender);
    p.slices = 0;
    // MaxPreps' cap is not always exactly 500 (12/01: a 663-game day showed "499 games"), so slice near the cap too
    if (p.redirectedTo || p.games.size < CAP - NEAR_CAP) return p;
    // Slices: every Division option (UIL 1A-6A, private divisions), every Metro option, and every Association option that is
    // under the cap. Schools with no division (charters such as IDEA, Harmony, YES Prep; homeschool teams) appear only under
    // their metro or association. Each option names its own query parameter (data-qsn, else its filter's) and query base
    // (data-qsb, else its filter's). The private divisions are listed twice, once without their own data-qsn (those 404)
    // and once with sectiondivisionid: per name, keep the latter.
    const secs = [];
    for (const sel of ['#division_filter', '#dma_filter', '#association_filter']) {
      const box = doc.querySelector(sel), set = box?.closest('[data-qsn]');
      const byName = new Map();
      for (const o of box ? box.querySelectorAll('option') : []) {
        if (!o.value) continue;
        const name = o.textContent.trim(), own = o.getAttribute('data-qsn');
        const qsb = o.getAttribute('data-qsb') || set?.getAttribute('data-qsb') || box.closest('[data-qsb]')?.getAttribute('data-qsb');
        if (!byName.has(name) || own) byName.set(name, [name, qsb + '&' + (own || set?.getAttribute('data-qsn')) + '=' + o.value]);
      }
      if (!byName.size || [...byName.values()].some(([, q]) => /^(null|undefined)|=undefined|&(null|undefined)=/.test(q))) return 'ERR|busy day but the ' + sel.slice(1) + ' is missing (page changed?)';
      for (const [name, q] of byName.values()) secs.push([name, q, sel]);
    }
    const games = new Map(), teams = new Map();
    for (const [name, q, sel] of secs) {
      const extra = sel === '#association_filter', texasOnly = sel !== '#division_filter';
      await sleep(1200);
      const d = await getDoc('/list/schedules_scores.aspx?' + q + '&date=' + date);
      if (typeof d === 'string') return d + ' (slice ' + name + ')';
      const s = parsePage(d, date, gender);
      if (s.redirectedTo) continue;   // no games in this slice on this date
      // an association slice only adds games the others miss: the big ones (UIL, THSCA) are themselves capped, so skip them;
      // a capped division or metro slice is used as far as it goes (the day sends no removals, so nothing unseen is lost)
      if (s.games.size >= CAP - NEAR_CAP) { if (extra) continue; p.capped = (p.capped || 0) + 1; }
      // metros and associations cross the state line (Wichita Falls & Lawton, Amarillo, El Paso): from those keep only
      // Texas games. A Texas school's game across the line still comes from its division slice or the statewide page.
      for (const [k, v] of s.games) {
        if (texasOnly && s.where.get(k) !== 'tx') continue;
        games.set(k, v);
        for (const f of [v.split('|')[2], v.split('|')[4]]) if (s.teams.has(f)) teams.set(f, s.teams.get(f));
      }
      p.slices++;
    }
    // MaxPreps sometimes lists a game statewide that no slice carries (e.g. two schools with no division, metro or association):
    // keep those few from the statewide page; many missing means the slices themselves came back short.
    const missing = [...p.games.keys()].filter(k => !games.has(k));
    for (const k of missing) games.set(k, p.games.get(k));
    for (const [k, v] of p.teams) if (!teams.has(k)) teams.set(k, v);
    return { date, gender, summaryCount: p.summaryCount, games, teams, slices: p.slices, swOnly: missing.length, capped: p.capped || 0 };
  }
  const bucketsOf = rows => { const b = {}; for (const r of [...rows].sort()) { const g = r.split('\n')[0]; (b[g.split('|')[1].slice(0, 2)] ||= []).push(g); } return b; };
  let day = null;   // last day loaded by seed(), reused by seedKeys()

  let batch = null, job = null;
  window.__vype = {
    // date 'MM/DD/YYYY' and gender 'boys'|'girls' fetch that scoreboard; omit both to read the open page
    async extract({ date = null, gender = null, full = false } = {}) {
      // reuse the day seed() loaded moments ago (a busy day is 12 page loads), otherwise load it now
      const fresh = date && day && day.k === gender + '|' + date && Date.now() - day.at < 300000;
      const p = fresh ? day.p : date ? await loadDay(date, gender) : parsePage(document, date, gender);
      if (typeof p === 'string') return p;
      if (p.redirectedTo) full = true; // no games on this date: a full (empty) capture clears any stale rows
      const sent = load(LS_SENT), seen = load(LS_TEAMS);
      const k = p.gender + '|' + p.date;
      const prev = sent[k] || {};
      const lines = [];
      for (const [, row] of p.games) {
        const gk = row.split('|')[1];
        if (full || prev[gk] !== row) lines.push(...row.split('\n'));
      }
      const onPage = new Set([...p.games.values()].map(r => r.split('|')[1]));
      // busy (sliced) days never send removals: the slices cannot see every school
      if (!full && !p.slices) for (const gk of Object.keys(prev)) if (!onPage.has(gk)) lines.push('R|' + gk);
      // a large share of a day's games vanishing at once means a short (capped or partial) page, not real removals
      const gone = lines.filter(l => l.startsWith('R|')).length;
      if (gone > GONE_MAX && gone > Object.keys(prev).length / 10) return 'ERR|' + gone + ' of ' + Object.keys(prev).length + ' games would be removed (page capped or incomplete?)';
      const newTeams = [];
      for (const [tk, t] of p.teams) if (full || !seen[tk]) newTeams.push(['T', tk, t.name].join('|'));
      const all = newTeams.concat(lines);
      const chunks = [];
      for (let i = 0; i < all.length; i += CHUNK) chunks.push(all.slice(i, i + CHUNK));
      const id = (p.gender[0] + p.date.replace(/\//g, '') + '-' + Date.now().toString(36));
      batch = { id, key: k, chunks, page: p };
      const keysFnv = fnv([...p.games.values()].map(r => r.split('|')[1]).sort().join(','));
      const nG = lines.filter(l => l.startsWith('G|')).length;
      const header = ['H', id, p.date, p.gender, p.games.size, p.summaryCount, nG, newTeams.length, chunks.length, full ? 'full' : 'delta', keysFnv, 'slices=' + (p.slices || 0)].join('|');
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
      // keep only dates within 21 days of the newest one (daily rechecks look back 13 days before yesterday)
      const t = k => { const [m, d, y] = k.split('|')[1].split('/'); return Date.UTC(+y, +m - 1, +d); };
      const newest = Math.max(...Object.keys(sent).map(t));
      for (const k of Object.keys(sent)) if (t(k) < newest - 21 * 864e5) delete sent[k];
      for (const [tk] of batch.page.teams) seen[tk] = 1;
      const ok = save(LS_SENT, sent) && save(LS_TEAMS, seen);
      if (ok) localStorage.setItem('vype_last_ack', id);
      return ok ? 'ACK|' + id : 'ERR|storage';
    },
    // Starting point without re-sending a whole day: b256 is the database's fingerprint of this date in 256 groups
    // (capture/seed.py). Page rows in groups that match the database count as already sent; the other groups are
    // sent on the next extract. Returns SEED|date|gender|pageGames|matchedRows|groupsThatDiffer.
    async seed({ date, gender, b256 }) {
      const p = await loadDay(date, gender);
      if (typeof p === 'string') return p;
      const db = {}; for (let i = 0; i < b256.length; i += 6) db[b256.slice(i, i + 2)] = b256.slice(i + 2, i + 6);
      const bk = bucketsOf(p.games.values()), diff = [...new Set([...Object.keys(bk), ...Object.keys(db)])].filter(b => (bk[b] ? fnv(bk[b].join('\n')).slice(0, 4) : null) !== (db[b] || null)).sort();
      const sent = load(LS_SENT), seen = load(LS_TEAMS), k = gender + '|' + date, rows = {};
      let n = 0;
      for (const [, row] of p.games) { const gk = row.split('|')[1]; if (!diff.includes(gk.slice(0, 2))) { rows[gk] = row; n++; for (const f of [row.split('|')[2], row.split('|')[4]]) if (/^[0-9a-f]{8}$/.test(f)) seen[f] = 1; } }
      sent[k] = rows; day = { k, diff, p, at: Date.now() };
      return save(LS_SENT, sent) && save(LS_TEAMS, seen) ? ['SEED', date, gender, p.games.size, n, diff.join(',')].join('|') : 'ERR|storage';
    },
    // Database games in the groups that differ (capture/seed.py --keys): marked as sent with a placeholder so the
    // next extract re-sends them if they are still on MaxPreps, or sends R| if they are gone.
    seedKeys({ date, gender, keys }) {
      const k = gender + '|' + date, sent = load(LS_SENT);
      if (!day || day.k !== k || !sent[k]) return 'ERR|run seed() for this date first';
      for (const gk of keys) if (!(gk in sent[k])) sent[k][gk] = '?';
      return save(LS_SENT, sent) ? 'SEEDKEYS|' + date + '|' + gender + '|' + keys.length : 'ERR|storage';
    },
    // run extract/seed in the background (a busy day outlasts one browser tool call); read it with result()
    start(fn, args) {
      if (!['extract', 'seed'].includes(fn)) return 'ERR|start: extract or seed only';
      job = { done: false, fn };
      this[fn](args).then(r => { job = { done: true, r }; }, e => { job = { done: true, r: 'ERR|js ' + e }; });
      return 'STARTED|' + fn;
    },
    result() {
      if (!job) return 'ERR|nothing started';
      if (!job.done) return 'running';
      if (!job.r.startsWith('H|')) return job.r;
      const n = +job.r.split('|')[8];
      return [job.r, ...Array.from({ length: n }, (_, i) => this.chunk(i))].join('\n');
    },
    // the last batch this browser marked as sent; the run compares it with the database's captures
    state() { return 'STATE|' + (localStorage.getItem('vype_last_ack') || 'none') + '|' + Object.keys(load(LS_SENT)).length + ' dates|' + Object.keys(load(LS_TEAMS)).length + ' teams'; },
    reset() { for (const k of [LS_SENT, LS_TEAMS, LS_PEND, 'vype_last_ack']) localStorage.removeItem(k); return 'RESET'; }
  };
  return 'ready|' + window.__vype.state();
})();
