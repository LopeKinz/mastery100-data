# mastery100-data

The content of **Mastery 100%**, a free, unofficial iPhone companion for the multiplayer of *Call of Duty: Modern Warfare 4* (2026).

The app reads this repository from `raw.githubusercontent.com`. A change on `main` reaches every installed app without a new build, so **this repository has to stay public**.

## Three small files that change every week

All three can be edited on GitHub, also on an iPhone: open the file, tap the pencil, change it, commit to `main`. A check runs on every change. If it finds a mistake, the apps keep the last good data.

**`data/playlists.json`**: which playlists run right now. Set `checked` to the day you looked. After 8 days without a look the app stops naming playlists and only gives general tips.

```json
{ "name": "Shransit", "maps": ["shipment", "shoot-house", "transit-213"], "good": ["any"] }
```

**`data/events.json`**: what ends when. A countdown only appears if `date`, `time` and `zone` are there and `standing` is `official` or `in-game`. If only the day is known, leave `time` out. For an event that comes back, `every` says after how many days; the app then moves on to the next turn by itself for two weeks.

```json
"end": { "date": "2027-01-05", "time": "09:00", "zone": "America/Los_Angeles", "standing": "in-game" }
```

**`data/patches.json`**: newest patch first. `affects` lists ids of weapons or attachments, `class-ar` for a whole class, `maps`, `attachments` or `all`. Entries that were checked before that day then say so in the app.

```json
{ "date": "2026-12-14", "title": "Weapon tuning", "url": "https://...", "affects": ["jak-12", "class-sniper"] }
```

### After a weapon tuning

Activision's [patch notes](https://www.callofduty.com/patchnotes) print old and new values as text. Save the page in a browser on a computer and run

```
python tools/read_notes.py saved-page.html
```

It writes every change into `patches.json` and the new damage by distance into the weapons. A page only changes what it names, and what was added by hand stays. It reads the saved file and never goes online. What it does not understand is printed, and so is every old value that differs from ours: then something changed without being announced. Ordinary attachments are rarely in these notes.

## How sure is a value?

Every entry has `sources` (address and date), `checked` (the day somebody last looked) and `standing`:

| `standing` | Meaning |
|---|---|
| `official` | Activision or Infinity Ward say so |
| `in-game` | seen on a screenshot of the game |
| `two-sources` | two sites say the same |
| `one-source` | only one site says so |
| `conflict` | sources disagree; `note` says what the others say |

A single value can have its own standing under `values`, which then counts more than that of the entry. The end of an event can also be `estimated` or `unknown`. Tips on how to play are experience and need no source.

## Rules

- **Never change an `id`.** Players' progress is stored by it.
- Numbers of camo tasks are those of Multiplayer, not of DMZ or Warzone.
- Levels are weapon levels. Some trackers count "weapon unlocks", which is one less.
- All texts are in English and in our own words.
- A task of a new kind needs no change in the app: it shows the `text`.
- Pictures are not stored here. `picture` holds the address of an official picture and the part of it to show.

## Where the numbers of the attachments come from

The 66 attachments of the Han 86 were read in the game. Everything else is **calculated**, and the files say so (`"standing": "estimated"`):

1. The same attachment does the same on every weapon. With one whole number per attachment and bar, all 129 published example builds of twelve weapons come out exactly, in all five bars.
2. Where the builds leave a choice, an attachment that prints the same effects as a known one gets its values. For the others the printed percentages and milliseconds are turned into points; how much each is worth was learnt from the certain values.
3. As a test every weapon was left out once and its builds were predicted from the others. A whole build of five attachments is then off by 0.7 points in range, 1.6 in accuracy, 0.8 in mobility and 0.9 in handling on average. Accuracy is the weak spot: one point on assault rifles, three on other weapons.

An entry without `change` means that nobody knows it yet, mostly a sight on a sniper rifle. `"change": {}` means that it changes none of the five bars.

`level` is the weapon level that opens an attachment there. One weapon unlocks it for all, so for many only that weapon is known; `elsewhere` means that this weapon never opens it itself. `how` names another way to get it. `blocks` and `needs` say what does not go together; `needs` can also name an Apex attachment, and in the file of a weapon it only counts there.

Names, slots and levels were compared between [COD Central](https://codcentral.net), [ggranked](https://ggranked.com) and the [community workbook by Axolwaffles](https://docs.google.com/spreadsheets/d/1bTeaSbvtP4tEiKPoqLKznznqnu3AzlhVouOJh1gM53w/edit). Their own tables of values are not copied here: for those, visit them.

## Files

| File | Content |
|---|---|
| `data/classes.json` | The nine weapon classes with their Platinum and Harmonic Break tasks |
| `data/weapons/*.json` | All weapons: levels, camo steps, special camos, Apex attachments |
| `data/attachments.json`, `data/types.json` | The attachments by name, and what each kind of them does as a rule |
| `data/attachments/*.json` | What fits on a weapon, the level that opens it and how it changes the five bars |
| `data/camos.json` | The camos that all weapons share, up to Orion Reforged |
| `data/tasks.json` | What counts as a longshot, a point blank kill and so on |
| `data/maps.json`, `data/modes.json` | Order of the hills, bomb sites, flags, things to use; times and score limits |
| `data/levels.json`, `data/operators.json`, `data/cards.json`, `data/reticles.json` | Everything else that counts for 100 percent |
| `data/generated/` | Official news and known bugs: title, date and link. Written once a day by `tools/sync_news.py`, not by hand |
| `data/manifest.json` | List of files and time of the last change. Written by the workflow |

`python tools/check_data.py` checks everything before it is published, for example that no camo lies above the highest level of its weapon, that every entry has its sources and that links only lead to known sites. `python tools/test_check.py` puts such mistakes into a copy and makes sure they are found.

## Once a day

`sync-news` reads the official Steam news and Infinity Ward's public list of known bugs. It opens an issue for a new patch, a new season and a new multiplayer bug, because a person has to decide which entries change. Three start times a day, one success is enough. If a source is down, its list stays as it was.

## Sources and rights

Facts come from official posts and from sites that are named in each entry. The first list of camo tasks was compared with [Divergence](https://github.com/ItchyBeard/Divergence) by ItchyBeard (MIT licence, see [THIRD-PARTY.md](THIRD-PARTY.md)).

Unofficial fan project, not affiliated with or endorsed by Activision or Infinity Ward. Call of Duty and Modern Warfare are trademarks of Activision Publishing, Inc.
