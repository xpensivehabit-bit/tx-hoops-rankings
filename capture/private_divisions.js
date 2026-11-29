// VYPE private-school divisions: run inside any maxpreps.com page (built-in browser).
// For each private-league division MaxPreps offers (TAPPS 1A-6A, Southwest Prep (SPC), TCAL, TCSAAL, TAIAO, TCAF)
// and a few busy dates, loads the division-filtered Texas scoreboard. A team is a MEMBER of a division when every
// game it played on those dates appears on that division's page (an opponent from outside the division appears
// on only some). Result rows: P|teamKey|gender|division|gamesSeen. One page per second.
// __vypePriv.run(['11/10/2026', ...]) in the background; __vypePriv.result; __vypePriv.chunk(i).
(() => {
  const fnv = s => { let h = 0x811c9dc5; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const PRIVATE = /TAPPS|Southwest Prep|TCAL|TCSAAL|TAIAO|TCAF/;
  const teamKeys = li => [...li.querySelectorAll('ul.teams > li .image')].map(im => ((im.getAttribute('data-lazy-image') || '') + (im.getAttribute('style') || '')).match(/school-mascot\/.\/.\/.\/([0-9a-f]{8})/)).filter(Boolean).map(m => m[1]);
  async function page(url) {
    const res = await fetch(url, { credentials: 'include' });
    if (!res.ok) throw new Error('http ' + res.status + ' ' + url);
    return new DOMParser().parseFromString(await res.text(), 'text/html');
  }
  function games(doc) {
    const out = new Map();   // contestId -> [teamKeys]
    for (const li of doc.querySelectorAll('li.c[data-contest-id]')) out.set(li.dataset.contestId, teamKeys(li));
    return out;
  }
  let rows = [], chunks = [];
  window.__vypePriv = {
    result: 'idle',
    async run(dates) {
      this.result = 'running';
      const total = new Map(), ok = new Map();   // gender|key -> games on these dates; gender|key -> {division -> games on its page}
      for (const gender of ['boys', 'girls']) {
        const base = gender === 'girls' ? '/tx/basketball/girls/scores/' : '/tx/basketball/scores/';
        const first = await page(base + '?date=' + dates[0]); await sleep(1000);
        const divs = [...first.querySelectorAll('#division_filter option')].filter(o => PRIVATE.test(o.textContent)).map(o => ({ name: o.textContent.replace(/^Division\s+/, '').trim(), id: o.value, qsb: o.getAttribute('data-qsb') }));
        for (const date of dates) {
          const all = games(date === dates[0] ? first : await page(base + '?date=' + date));
          if (date !== dates[0]) await sleep(1000);
          for (const [, ks] of all) for (const k of ks) total.set(gender + '|' + k, (total.get(gender + '|' + k) || 0) + 1);
          for (const dv of divs) {
            if (dv.dead) continue;
            let doc;
            try { doc = await page('/list/schedules_scores.aspx?' + dv.qsb + '&statedivisionid=' + dv.id + '&date=' + date); }
            catch (e) { if (/http 404/.test(e.message)) { dv.dead = true; await sleep(1000); continue; } throw e; }   // stale division id
            await sleep(1000);
            const t = (doc.title || '').match(/(\d{2}\/\d{2}\/\d{4})/);
            if (t && t[1] !== date) continue;   // this division had no games on this date
            for (const [cid, ks] of games(doc)) for (const k of ks) {
              const key = gender + '|' + k;   // MaxPreps lists some divisions twice: count each game once
              if (!ok.has(key)) ok.set(key, {});
              (ok.get(key)[dv.name] || (ok.get(key)[dv.name] = new Set())).add(cid);
            }
          }
        }
      }
      // a member: every game the team played on these dates is on that division's page (at least 2 games)
      rows = [];
      for (const [gk, byDiv] of ok) {
        const n = total.get(gk) || 0;
        const full = Object.entries(byDiv).filter(([, c]) => c.size === n && n >= 2).map(([d]) => d);
        if (full.length) { const [gender, k] = gk.split('|'); rows.push(['P', k, gender, [...new Set(full)].join('+'), n].join('|')); }
      }
      rows.sort();
      chunks = [];
      for (let i = 0; i < rows.length; i += 400) chunks.push(rows.slice(i, i + 400));
      this.result = ['PRIV', dates.join(','), rows.length, chunks.length].join('|');
      return this.result;
    },
    chunk(i) {
      if (!chunks[i]) return 'ERR|no such chunk';
      const body = chunks[i].join('\n');
      return body + '\nC|' + i + '|' + chunks[i].length + '|' + fnv(body);
    }
  };
  return 'private division reader ready';
})();
