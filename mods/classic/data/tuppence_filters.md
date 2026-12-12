# Tuppence filters

How Tuppence's filters work, for any program that wants to give the same
rows as the addon's price window from a Tuppence export. The addon
(`mods/classic/Tuppence/Tuppence.lua`, the "Filters" part) is the first
word; this page and `tuppence_export.schema.json` follow it, and a change
to one is a change to all three.

`tuppence_filter_cases.json`, beside this page, is the same thing as data
to test against: a small set of prices and lists, what the addon makes of
typed words, and the rows its window shows for sets of filters. It is
written by `mods/classic/tools/tuppence_filter_cases.py`, which runs the
addon's own code, and the repository's tests fail if the file and the addon
disagree.

This is **filter version 1**, the `filterVersion` of an export. The number
goes up when a kind of filter, a field, an op or an `at` value is added. A
program that knows a lower number should keep a filter it doesn't know as it
is and mark its query as not supported, not drop it. A change to what an
existing filter means is a new export `version` instead.

## The rows

The window lists the items of one game and realm that have a price at one
house or more. For each row:

| Value | What it is |
|---|---|
| price at H, A, S | The lowest buyout for one, in copper, or none. |
| quantity at H, A, S | How many were on sale, or none (not counted, or no price there). |
| houses | How many of the three houses have a price: 1, 2 or 3. |
| spread | The dearest house's price minus the cheapest's, in copper. None with one house. |
| spreadPercent | `floor(spread / cheapest * 100 + 0.5)`, a whole number. None with one house. |
| quality | 0 poor to 5 legendary, or none for an item with no name. |
| name | The item's name. An item with no name is called `Item <id>`, or `Item <id>:<suffix>`. |
| category | The game's class and sub-class numbers, or none. |

A price counts however old it is. Age greys a cell in the window and no
filter reads it.

## The filters

In the export's words (the schema has each shape in full); the addon's
saved record is beside it.

| Export | Addon | Holds when |
|---|---|---|
| `{kind: "category", classId, subClassId}` | `{k="cat", class, sub}` | The item's class is `classId` and, unless `subClassId` is null, its sub-class is `subClassId`. An item with no category fails. |
| `{kind: "list", list: "favourites"}` | `{k="list", list="fav"}` | The item is a favourite. |
| `{kind: "list", list: "watch"}` | `{k="list", list="watch"}` | The item is on the watch list. |
| `{kind: "list", list: "group", group}` | `{k="list", list="g:<name>"}` | The item is in the group of that name, whatever the case of the letters. A group that doesn't exist holds nothing. |
| `{kind: "house", house}` | `{k="house", m}` | The item has a price at that house. |
| `{kind: "name", text}` | `{k="name", text}` | The name in lower case has `text` in it, as plain letters (no patterns). `text` is in lower case. |
| `{kind: "number", field, op, value, to, at}` | `{k="num", f, op, v, v2, at}` | The number compares as asked: see below. |

Every filter has `not` (`no = true` in the addon), which turns it round.

### Number filters

`field` is `quantity` (`qty` in the addon), `price`, `spread`,
`spreadPercent` (`pct`), `houses` or `quality`.

`op` is `<`, `<=`, `>`, `>=`, `=` or `range`. A range holds from `value` to
`to`, both included.

**A number that isn't there fails**, whatever the op: the spread of an item
at one house, a quantity that wasn't counted, the quality of an item with
no name, the price at a house with no price.

`at` is for `quantity` and `price` only, and null for the others:

| `at` | Holds when |
|---|---|
| `any` | It holds at one house or more. A range must hold whole at one house. |
| `H`, `A`, `S` | It holds at that house. |
| `sum` | Quantity only: it holds for the houses' quantities added up (those that have one; none at all is "not there"). |

### Putting filters together

1. Every filter with `not` must fail its plain test. Each on its own.
2. Of the rest, three kinds are "either of these": the category filters,
   the list filters, and the quality filters with op `=`. Where a kind has
   any, one of them must hold.
3. All the others must hold: house, name, and every other number filter
   (quality with `<`, `>=` or `range` included).

Two filters that test the same thing can't both be in a set: adding one
replaces the other, `not` or no `not`.

The window's search box is apart from the filters and isn't saved: its
whole text must be in the name, after the text is put in lower case, its
quote marks are taken out and the spaces at its ends are dropped.

Rows that are equal in the column sorted by go by item number, then suffix.
A row with no value for that column comes last.

## Typed filters

What the window's search box and `/tuppence filter` read. Text is split at
spaces into words.

- A leading `-` or `!` turns the word round. So does the word `not` before
  it.
- A word wholly in quotes (`"linen cloth"`) is letters of a name, never a
  filter. Quotes inside a word join it: `name:"linen cloth"`.

Each word is tried as these, in order:

1. `name:<text>`, `group:<name>`, `cat:<name>` or `cat:<class>/<sub>`
2. `<field><op><value>`, op being `<`, `<=`, `>`, `>=` or `=`
3. `<field>:<low>-<high>`, a range
4. `<field>:<value>`, the same as `=`
5. a house: `horde`, `alliance`, `shared`, `neutral`, `goblin`
6. a quality: `poor` `grey` `gray`, `common` `white`, `uncommon` `green`,
   `rare` `blue`, `epic` `purple`, `legendary` `orange`
7. a list: `fav` `favs` `favourite` `favourites` `favorite` `favorites`,
   `watch` `watched` `watchlist`
8. a group's name
9. a category's or a sub-category's name
10. otherwise a word of a name: it stays in the search box. Turned round,
    it becomes a name filter with `not`.

In 2 to 4 the field is `qty` `quantity` `amount`, `price`, `spread` `delta`,
`houses`, or `quality` `q`, and `@<house>` may follow a quantity or a
price: `any`, `horde`, `alliance`, `shared` `neutral` `goblin`, or `all`
`total` (quantity only).

| Field | Its value |
|---|---|
| quantity | A whole number; commas are allowed (`1,000`). |
| price | Coins: numbers each followed by `g`, `s` or `c`, with no spaces, decimals allowed, rounded to copper. `1g50s`, `2.5g`. A number with no letter is refused. |
| spread | `25%` is a percentage (`spreadPercent`). Coins are copper (`spread`). A number alone is a share of the price when it is 1 or less (`.25` is 25, `1` is 100) and a percentage when it is more (`30` is 30). |
| houses | 1, 2 or 3. |
| quality | A quality word, or 0 to 5. |

A range needs both ends of one kind, the lower first.

Names of categories and groups are compared in lower case with everything
but letters and digits taken out, and a last `s` dropped from a word of
more than three letters: `Herb`, `herbs` and `HERBS` are one word, and so
are `Trade Goods` and `tradegoods`. A word that names a class gives the
whole class. Otherwise it gives every sub-class of that name, in whichever
classes have one (several filters, which are "either of these"). Only the
categories of scanned items are known, by the names the game gives in the
player's language. A group is tried by its exact name first.

A word that looks like a filter and can't be read gives a line saying why
and stays in the search box.

| Typed | Filter |
|---|---|
| `rare` | `{kind: "number", field: "quality", op: "=", value: 3, at: null}` |
| `quality>=rare` | `{number, quality, ">=", 3}` |
| `q:2-3` | `{number, quality, "range", value: 2, to: 3}` |
| `price<2g50s` | `{number, price, "<", 25000, at: "any"}` |
| `price@horde:1g-5g` | `{number, price, "range", value: 10000, to: 50000, at: "H"}` |
| `qty@all>=500` | `{number, quantity, ">=", 500, at: "sum"}` |
| `qty<1,000` | `{number, quantity, "<", 1000, at: "any"}` |
| `spread>5s` | `{number, spread, ">", 500}` |
| `spread>25%`, `spread>.25` | `{number, spreadPercent, ">", 25}` |
| `houses>=2` | `{number, houses, ">=", 2}` |
| `horde` | `{kind: "house", house: "H"}` |
| `-goblin` | `{house, "S", not: true}` |
| `fav` | `{kind: "list", list: "favourites"}` |
| `not watch` | `{list, "watch", not: true}` |
| `group:"alchemy mats"` | `{list, "group", group: "Alchemy mats"}` |
| `herbs`, `cat:tradegoods/herb` | `{kind: "category", classId: 7, subClassId: 9}` (Forever; Classic Era's Trade Goods have no sub-classes) |
| `name:cloth` | `{kind: "name", text: "cloth"}` |
| `linen` | no filter: a name search |
| `-linen` | `{name, "linen", not: true}` |
| `cloth` | two filters where two sub-classes are called Cloth: `{category, 4, 1}` and `{category, 7, 5}` |
| `Linen Cloth` | the same two filters, and `Linen` stays as a name search |
| `"linen cloth"` | no filter: a name search for both words together |
| `price<5` | refused: a price needs its coins |
| `price@all<5s` | refused: prices aren't added up |
| `spread@horde>5s` | refused: a spread is between houses |
| `level>5` | refused: not something to filter on |
