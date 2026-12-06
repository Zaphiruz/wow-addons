// Gathers the tooltips of food, drinks, potions, bandages and healthstones
// from Wowhead, for tools/pantry_items.py.
//
// Open https://www.wowhead.com/classic/items/consumables/food-and-drinks (or
// /forever/...) in a browser, set GAME below, paste all of this into the
// console, and save the text it gives as a file:
//   python tools/pantry_items.py take <game> <file>
// In a browser's own console, `copy(text)` puts the text on the clipboard.
//
// It reads four list pages, then asks for each item's tooltip (a few hundred
// requests, six at a time). Each line of the text is one item: its number,
// the list it was on, and its tooltip with " | " between the lines. Items
// whose tooltip restores or heals nothing are left out.
(async () => {
  const GAME = 'classic'; // or 'forever'
  const PAGES = ['items/consumables/food-and-drinks', 'items/consumables/potions', 'items/consumables/bandages', 'items/name:Healthstone'];
  const clean = h => h.replace(/<!--[\s\S]*?-->/g, '').replace(/<br\s*\/?>/g, ' | ')
    .replace(/<\/t[dh]>|<\/tr>|<\/table>|<\/div>/g, ' | ').replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ').replace(/&quot;/g, '"').replace(/&amp;/g, '&').replace(/&#0?39;/g, "'")
    .replace(/\s+/g, ' ').replace(/(\| )+/g, '| ').trim();
  const rows = new Map();
  for (const page of PAGES) {
    const html = await fetch('/' + GAME + '/' + page).then(r => r.text());
    const m = html.match(/listviewitems\s*=\s*(\[[\s\S]*?\]);/);
    if (!m) throw new Error('no list of items on ' + page);
    for (const r of (0, eval)('(' + m[1] + ')')) rows.set(r.id, { id: r.id, page: page.split('/').pop() });
  }
  const list = [...rows.values()];
  let at = 0;
  const work = async () => {
    while (at < list.length) {
      const row = list[at++];
      for (let tries = 0; tries < 3 && !row.text; tries++) {
        try {
          const r = await fetch('https://nether.wowhead.com/' + GAME + '/tooltip/item/' + row.id);
          if (!r.ok) throw new Error(r.status);
          row.text = clean((await r.json()).tooltip || '');
        } catch (e) {
          await new Promise(done => setTimeout(done, 500));
        }
      }
      if (!row.text) throw new Error('no tooltip for item ' + row.id);
    }
  };
  await Promise.all([1, 2, 3, 4, 5, 6].map(work));
  const text = list.filter(r => /[Rr]estores|[Hh]eals/.test(r.text)).map(r => [r.id, r.page, r.text].join('\t')).join('\n');
  console.log(text);
  return text;
})();
