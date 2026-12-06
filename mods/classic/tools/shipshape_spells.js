// Gathers what class trainers sell from Wowhead, for tools/shipshape_spells.py.
//
// Open https://www.wowhead.com/classic/spells/abilities/priest (or /forever/...)
// in a browser, set GAME below, paste all of this into the console, and save
// the text it gives as a file:
//   python tools/shipshape_spells.py take <game> <file>
// In a browser's own console, `copy(text)` puts the text on the clipboard.
//
// For each class it reads two list pages, abilities and talents (a trainer
// sells the later ranks of some talents), and keeps every row whose name a
// trainer sells (Wowhead marks those with source 6).
(async () => {
  const GAME = 'classic'; // or 'forever'
  const CLASSES = ['warrior', 'paladin', 'hunter', 'rogue', 'priest', 'shaman', 'mage', 'warlock', 'druid'];
  const encName = n => encodeURIComponent(n).replace(/[!~*'()._$-]/g, c => '%' + c.charCodeAt(0).toString(16).toUpperCase());
  const parts = [];
  for (const c of CLASSES) {
    const rows = [];
    const seen = new Set();
    for (const kind of ['abilities', 'talents']) {
      const html = await fetch('/' + GAME + '/spells/' + kind + '/' + c).then(r => r.text());
      const m = html.match(/listviewspells\s*=\s*(\[[\s\S]*?\]);/);
      if (!m) throw new Error('no list of spells on the ' + c + ' ' + kind + ' page');
      for (const r of (0, eval)('(' + m[1] + ')')) {
        if (!seen.has(r.id)) { seen.add(r.id); rows.push(r); }
      }
    }
    const sold = new Set(rows.filter(r => (r.source || []).includes(6)).map(r => r.name));
    const groups = new Map();
    for (const r of rows) {
      if (!sold.has(r.name)) continue;
      if (!groups.has(r.name)) groups.set(r.name, []);
      const rank = /^Rank (\d+)$/.exec(r.rank || '');
      groups.get(r.name).push([
        r.id,
        rank ? rank[1] : (r.rank ? 'x' : 0),
        r.level == null ? -1 : r.level,
        r.trainingcost == null ? -1 : r.trainingcost,
        (r.source || []).includes(6) ? 1 : 0,
      ].join('.'));
    }
    parts.push(c + '=' + [...groups].map(([n, rs]) => encName(n) + '~' + rs.join('_')).join('!'));
  }
  const text = parts.join('$');
  console.log(text);
  return text;
})();
