"""Checks data/ before it reaches the app. Run: python tools/check_data.py [folder]
Exit code 1 on errors (nothing is published then); warnings are only printed."""
import collections
import datetime
import json
import pathlib
import re
import sys
from urllib.parse import urlparse

DATA = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else pathlib.Path(__file__).resolve().parent.parent / "data")
errors, warnings, ids = [], [], {}
err, warn = errors.append, warnings.append

# The only hosts the app loads anything from by itself (Net.hosts in the app).
LOADED = {"raw.githubusercontent.com", "clan.steamstatic.com"}
# Pages that may be named as a source. Shops that sell levels or camos never are, and nobody links to them.
LINKED = {
    "www.callofduty.com", "support.activision.com", "store.steampowered.com", "steamcommunity.com", "trello.com", "callofdutyleague.com", "x.com", "www.youtube.com",
    "github.com", "codmunity.gg", "codcentral.net", "gamerant.com", "www.gamerfuzion.com", "mw4.gg", "gamesatlas.com", "www.gamesatlas.com", "ggranked.com", "www.breakingpoint.gg", "breakingpoint.gg",
    "docs.google.com", "rankkd.com", "www.rankkd.com", "hub.eeht.ch", "conquestcapped.com", "www.conquestcapped.com", "www.pcgamesn.com", "www.dexerto.com", "game8.co", "callofduty.fandom.com",
    "wzstats.gg", "wzhub.gg", "senseos.gg", "metaradar.gg", "codexhq.gg", "bestloadout.com", "www.2ndshift.gg", "happygamer.com", "www.theclick.gg", "twistedvoxel.com",
    "www.gamer.org", "gamingpromax.com", "tposegaming.com", "bestmw4.com", "mw4tools.com", "mw4.mgn.gg",
    "gaminghq.eu", "patchbot.io", "www.gamesradar.com", "dotesports.com", "www.charlieintel.com", "insider-gaming.com", "news.xbox.com", "truegamedata.com",
}

# What the app decodes (Model/Content.swift): "?" = may be missing or null, "*" = list, "%" = object with free keys. One wrong
# type makes the app refuse the whole download, so every field it reads is listed here.
FACT = "standing:str checked:str sources:Source* values:Value%? "
SCHEMA = {
    "Manifest": "schemaVersion:int updated:str files:str*",
    "Source": "url:str date:str",
    "Value": "standing:str note:str? sources:Source*? checked:str?",
    "Picture": "url:str crop:int* credit:str?",
    "Task": "kind:str? amount:int? each:int? text:str equip:str? bug:Bug?",
    "Bug": "text:str url:str since:str",
    "Class": FACT + "id:str name:str short:str one:str goldNeeded:int platinum:Task harmonic:Task",
    "Classes": "classes:Class*",
    "Stats": "damage:int? range:int? accuracy:int? mobility:int? handling:int?",
    "Detail": "name:str value:str",
    "Damage": "steps:Step* times:num%?",
    "Step": "amount:int until:num?",
    "Apex": "id:str name:str text:str blocks:str* fireRate:int? rounds:int? reserve:int? change:Stats? damage:Damage? how:str? note:str? picture:Picture?",
    "Special": "id:str name:str level:int? task:Task tint:str? picture:Picture? standing:str note:str? sources:Source*?",
    "Weapon": FACT + "id:str name:str season:int unlockLevel:int? unlockText:str? maxLevel:int rounds:int? reserve:int? fireRate:int? stats:Stats? damage:Damage? "
              "details:Detail*? slots:str* apex:Apex* military:int* special:Special* picture:Picture?",
    "Weapons": "class:str weapons:Weapon*",
    "Stage": FACT + "id:str name:str group:str tint:str task:Task? text:str? picture:Picture?",
    "Camos": "stages:Stage*",
    "Hint": "mode:str text:str",
    "Kind": FACT + "id:str name:str classes:str*? counts:str* not:str* modes:Hint* tips:str* equip:str?",
    "Kinds": "kinds:Kind*",
    "Attachment": FACT + "id:str name:str slot:str type:str? traits:str*? blocks:str*? needs:str*? how:str? text:str? pros:str* cons:str* picture:Picture?",
    "Attachments": "attachments:Attachment*",
    "Fit": "id:str level:int? change:Stats? fireRate:int? rounds:int? reserve:int? details:Detail*? needs:str*? elsewhere:bool?",
    "Fits": "weapon:str asOf:str standing:str note:str? sources:Source* attachments:Fit*",
    "Type": "id:str name:str slot:str text:str change:Stats? traits:str*?",
    "Types": FACT + "measuredOn:str types:Type*",
    "Moment": "date:str? time:str? zone:str? standing:str note:str?",
    "Event": FACT + "id:str name:str start:Moment? end:Moment text:str task:Task? counts:str? rewards:str* repeats:str? every:int?",
    "Events": "events:Event*",
    "Playlist": "name:str text:str? maps:str* good:str*",
    "Playlists": "checked:str standing:str sources:Source* playlists:Playlist*",
    "Patch": "date:str title:str url:str affects:str* changes:Change*?",
    "Change": "id:str apex:str? part:str? name:str before:str? after:str better:bool?",
    "Patches": "patches:Patch*",
    "Map": FACT + "id:str name:str kind:str added:str page:str? hardpoint:str* bombs:Spots? flags:Spots? starts:str*? usable:str* names:str*?",
    "Spots": "a:str? b:str? c:str?",
    "Maps": "maps:Map*",
    "Mode": FACT + "id:str name:str minutes:num? score:int? rounds:bool? text:str added:str",
    "Modes": "modes:Mode*",
    "Card": "name:str text:str? tiers:int*? standing:str note:str?",
    "CardSet": FACT + "id:str name:str group:str count:int cards:Card*",
    "Cards": "sets:CardSet*",
    "Operator": "id:str name:str faction:str? how:str way:str task:Task?",
    "Operators": FACT + "operators:Operator*",
    "ReticleGroup": "id:str name:str optics:int each:int",
    "Reticles": FACT + "perStep:int groups:ReticleGroup*",
    "Unlock": "level:int name:str kind:str",
    "Levels": FACT + "levels:int prestiges:int masterMax:int dailies:str unlocks:Unlock*",
    "NewsItem": "id:str title:str date:str kind:str url:str",
    "News": "items:NewsItem*",
    "Issue": "id:str title:str date:str area:str url:str",
    "Issues": "items:Issue*",
}
SCHEMA = {t: [re.fullmatch(r"(\w+):(\w+)([*%]?)(\??)", f).groups() for f in fields.split()] for t, fields in SCHEMA.items()}
KINDS = {"classes.json": "Classes", "camos.json": "Camos", "tasks.json": "Kinds", "attachments.json": "Attachments", "events.json": "Events", "playlists.json": "Playlists",
         "patches.json": "Patches", "maps.json": "Maps", "modes.json": "Modes", "cards.json": "Cards", "operators.json": "Operators", "reticles.json": "Reticles",
         "levels.json": "Levels", "types.json": "Types", "generated/news.json": "News", "generated/issues.json": "Issues"}
FOLDERS = {"weapons/": "Weapons", "attachments/": "Fits"}
STANDING = {"official", "in-game", "two-sources", "one-source", "conflict"}
NEEDS = {"official": 1, "in-game": 0, "two-sources": 2, "one-source": 1, "conflict": 2}
SLOTS = {"optic", "muzzle", "barrel", "underbarrel", "magazine", "rear-grip", "comb", "stock", "laser", "ammunition", "bolt", "guard", "trigger-action", "cylinder", "fire-mods"}
# What a wish can ask for by name ("with a suppressor", "no visible laser").
TRAITS = {"suppressor", "scope", "thermal", "bipod", "launcher", "underbarrel-shotgun", "visible-laser", "large-magazine", "small-magazine", "akimbo", "no-stock"}


def is_type(v, kind):
    # Swift reads neither NaN nor numbers of any length, and then refuses everything.
    number = isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= 1_000_000_000
    return {"str": isinstance(v, str), "bool": isinstance(v, bool), "int": number and isinstance(v, int), "num": number}[kind]


def check_shape(obj, kind, where):
    if kind not in SCHEMA:
        if not is_type(obj, kind): err(f"{where}: must be {kind}, got {str(obj)[:60]!r}")
        elif kind == "str" and not obj.strip(): err(f"{where}: empty text")
        return
    if not isinstance(obj, dict): return err(f"{where}: must be an object")
    known = {f[0] for f in SCHEMA[kind]}
    for extra in obj.keys() - known: err(f"{where}: the app does not know '{extra}'")
    for name, sub, many, optional in SCHEMA[kind]:
        v = obj.get(name)
        if v is None:
            if not optional: err(f"{where}: missing '{name}'")
        elif many == "*":
            if not isinstance(v, list): err(f"{where}.{name}: must be a list"); continue
            for i, e in enumerate(v): check_shape(e, sub, f"{where}.{name}[{(e.get('id') or i) if isinstance(e, dict) else i}]")
        elif many == "%":
            if not isinstance(v, dict): err(f"{where}.{name}: must be an object"); continue
            for k, e in v.items(): check_shape(e, sub, f"{where}.{name}.{k}")
        else: check_shape(v, sub, f"{where}.{name}")


def load(rel, kind):
    def no_twins(pairs):
        for k, n in collections.Counter(k for k, _ in pairs).items():
            if n > 1: err(f"{rel}: '{k}' appears {n} times in one object")
        return dict(pairs)
    def no_constant(text): raise ValueError(f"{text} is no number")
    try: d = json.loads((DATA / rel).read_text(encoding="utf-8"), object_pairs_hook=no_twins, parse_constant=no_constant)
    except (OSError, ValueError) as e: return err(f"{rel}: cannot read ({e})")
    check_shape(d, kind, rel)
    return d


def finish():
    for w in warnings[:60]: print("WARN", w)
    if len(warnings) > 60: print(f"WARN ... {len(warnings) - 60} more")
    for e in errors[:200]: print("ERROR", e)
    print(f"{len(errors)} errors, {len(warnings)} warnings, {len(ids)} ids")
    sys.exit(1 if errors else 0)


# ---- Files and field types. Everything after this block may rely on them.
manifest = load("manifest.json", "Manifest")
if errors: finish()
listed = set(manifest["files"])
on_disk = {p.relative_to(DATA).as_posix() for p in DATA.rglob("*.json")} - {"manifest.json"}
for f in sorted(on_disk - listed): err(f"{f}: exists but is not listed in manifest.json")
for f in sorted(listed - on_disk): err(f"manifest.json lists missing file {f}")
for f in sorted(listed):
    if not re.fullmatch(r"[A-Za-z0-9_\-./]+\.json", f) or ".." in f or f.startswith("/"): err(f"manifest.json: unsafe file name {f}")
if len(manifest["files"]) != len(listed): err("manifest.json: a file is listed twice")
if len(listed) > 400: err("manifest.json: the app accepts at most 400 files")
files = {}
for f in sorted(listed & on_disk):
    kind = KINDS.get(f) or next((k for p, k in FOLDERS.items() if f.startswith(p)), None)
    if kind: files[f] = load(f, kind)
    else: err(f"{f}: the app does not know this file")
for f in ("classes.json", "camos.json", "tasks.json", "events.json", "playlists.json", "patches.json"):
    if f not in files: err(f"manifest.json: {f} is missing")
if errors: finish()

# ---- Rules shared by all files
TODAY = datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=1)


def day(text, where, future=False):
    try: d = datetime.date.fromisoformat(text)
    except ValueError: return err(f"{where}: not a date like 2026-12-22: {text!r}")
    if not future and d > TODAY: err(f"{where}: lies in the future: {text}")
    if d.year < 2026: err(f"{where}: older than the game: {text}")
    return d


def link(url, where, hosts):
    u = urlparse(url)
    if u.scheme != "https" or not u.netloc or re.search(r"\s", url): err(f"{where}: not an https link: {url!r}")
    elif u.netloc not in hosts: err(f"{where}: {u.netloc} is not on the list of allowed pages")


def known(value, pool, where):
    if value is not None and value not in pool: err(f"{where}: unknown '{value}'")


def unique(i, where):
    if i in ids: err(f"{where}: duplicate id '{i}' (also in {ids[i]})")
    ids[i] = where


def standing(row, where, inherited=(), more=frozenset()):
    """A value needs as many sources as its standing claims; a contradiction has to say what the other side says."""
    known(row["standing"], STANDING | more, f"{where}.standing")
    sources = row.get("sources") or []
    for s in sources: link(s["url"], f"{where}.sources", LINKED); day(s["date"], f"{where}.sources")
    if len({urlparse(s["url"]).netloc for s in sources or inherited}) < NEEDS.get(row["standing"], 0): err(f"{where}: '{row['standing']}' needs {NEEDS[row['standing']]} source(s) from different sites")
    if row["standing"] == "conflict" and not row.get("note") and "values" not in row: err(f"{where}: 'conflict' needs a note that says what the other source says")
    if row.get("checked"): day(row["checked"], f"{where}.checked")


def fact(row, where):
    standing(row, where)
    for field, v in (row.get("values") or {}).items():
        if field.split(".")[0] not in row: err(f"{where}.values: there is no field '{field}'")
        standing(v, f"{where}.values.{field}", row["sources"])


def picture(p, where):
    if not p: return
    link(p["url"], f"{where}.picture", LOADED)
    if len(p["crop"]) != 4 or min(p["crop"]) < 0 or p["crop"][2] < 40 or p["crop"][3] < 40: err(f"{where}.picture: crop is x, y, width, height")


def tint(c, where):
    if c and not re.fullmatch(r"#[0-9A-F]{6}", c): err(f"{where}: colour must look like #1C4DB8")


kinds = {k["id"]: k for k in files["tasks.json"]["kinds"]}


def task(t, where, group=None):
    if not t: return
    # `classes` says which weapons can do it at all. The app promises a daily challenge only with those.
    can = kinds.get(t.get("kind"), {}).get("classes")
    if group and can and group not in can: err(f"{where}: tasks.json says that '{group}' cannot do '{t['kind']}'")
    if (t.get("amount") is not None and t["amount"] < 1) or (t.get("each") is not None and t["each"] < 1): err(f"{where}: amount and each start at 1")
    # The app compares tasks by the kills they need: ten double kills are twenty.
    several = re.match(r"Get (\d+) kills .+, \d+ times$", t["text"])
    each = 2 if t.get("kind") == "double-kill" else int(several[1]) if several else None
    if each and t.get("each") != each: err(f"{where}: '{t['text']}' needs each {each}")
    # A new kind of task must not stop new data: the app shows its text.
    if t.get("kind") and t["kind"] not in kinds: warn(f"{where}: tasks.json does not explain '{t['kind']}'")
    if t.get("bug"): link(t["bug"]["url"], f"{where}.bug", LINKED); day(t["bug"]["since"], f"{where}.bug")


# ---- Weapon classes and camos
classes = {c["id"]: c for c in files["classes.json"]["classes"]}
for c in classes.values():
    w = f"classes.json:{c['id']}"
    unique(f"class-{c['id']}", w); fact(c, w); task(c["platinum"], w, c["id"]); task(c["harmonic"], w, c["id"])
stages = files["camos.json"]["stages"]
for s in stages:
    w = f"camos.json:{s['id']}"
    unique(f"camo-{s['id']}", w); fact(s, w); tint(s["tint"], w); picture(s.get("picture"), w); task(s.get("task"), w)
    known(s["group"], {"military", "completionist", "account", "mastery", "prestige", "hidden"}, f"{w}.group")
order = [s["id"] for s in stages]
for need in [f"military-{n}" for n in range(1, 9)] + ["gold", "platinum", "harmonic-break", "divergence"]:
    if need not in order: err(f"camos.json: the app needs '{need}'")

# ---- Weapons
weapons = {}
for f, d in files.items():
    if not f.startswith("weapons/"): continue
    group = d["class"]
    known(group, classes, f)
    if f != f"weapons/{d['class']}.json": err(f"{f}: file name and class differ")
    for x in d["weapons"]:
        w = f"{f}:{x['id']}"
        weapons[x["id"]] = x
        unique(x["id"], w); fact(x, w); picture(x.get("picture"), w)
        if (x.get("unlockLevel") is None) == (x.get("unlockText") is None): err(f"{w}: needs either unlockLevel or unlockText")
        if x.get("unlockLevel") and not 1 <= x["unlockLevel"] <= 55: err(f"{w}: unlockLevel must be 1 to 55")
        for s in x["slots"]: known(s, SLOTS, f"{w}.slots")
        if len(set(x["slots"])) != len(x["slots"]): err(f"{w}: a slot is listed twice")
        if x["maxLevel"] < 1: err(f"{w}: the highest level is at least 1")
        if x.get("stats") is not None and any(x["stats"].get(b) is None for b in ("damage", "range", "accuracy", "mobility", "handling")): err(f"{w}.stats: all five bars or none")
        # Other sites print camos above the highest level of a weapon: that can never be right.
        m = x["military"]
        if len(m) not in (0, 8) or m != sorted(set(m)): err(f"{w}: military needs 8 rising levels, or none if they are not known")
        if m and (m[0] < 1 or m[-1] > x["maxLevel"]): err(f"{w}: a military camo lies above the highest level {x['maxLevel']}")
        if len(x["special"]) != 3: err(f"{w}: expected 3 special camos, got {len(x['special'])}")
        for s in x["special"]:
            v = f"{w}.{s['id']}"
            unique(f"{x['id']}.{s['id']}", v); standing(s, v, x["sources"]); task(s["task"], v, group); tint(s.get("tint"), v); picture(s.get("picture"), v)
            if s["id"] in order: err(f"{v}: this id belongs to a camo that all weapons share")
            if s.get("level") is not None and not 1 <= s["level"] <= x["maxLevel"]: err(f"{v}: level {s['level']} lies above the highest level {x['maxLevel']}")
        # True for all 37 weapons so far. A lower number is usually what one player still had to unlock, not a level.
        if x["maxLevel"] not in [s.get("level") for s in x["special"]]: warn(f"{w}: no special camo opens at the highest level {x['maxLevel']}")
        for a in x["apex"]:
            unique(f"{x['id']}.{a['id']}", w); picture(a.get("picture"), w)
            for b in a["blocks"]: known(b, x["slots"], f"{w}.{a['id']}.blocks")
        for d in filter(None, [x.get("damage"), *(a.get("damage") for a in x["apex"])]):
            amounts, ends = [s["amount"] for s in d["steps"]], [s.get("until") for s in d["steps"]]
            if not amounts or amounts != sorted(set(amounts), reverse=True) or min(amounts) < 1: err(f"{w}.damage: must fall with the distance: {amounts}")
            elif ends[-1] is not None or None in ends[:-1] or ends[:-1] != sorted(set(ends[:-1])): err(f"{w}.damage: distances must rise, and the last step has none: {ends}")
            for k, n in (d.get("times") or {}).items():
                known(k, {"head", "neck", "chest", "stomach", "arms", "legs"}, f"{w}.damage.times")
                if not 0.5 <= n <= 3: err(f"{w}.damage.times: {k} {n} cannot be right")
        for t in [x.get("stats"), *(a.get("change") for a in x["apex"])]:
            for k, n in (t or {}).items():
                if n is not None and not -100 <= n <= 100: err(f"{w}: {k} {n} is outside the bar")
for c in classes.values():
    launch = sum(x["season"] == 0 for x in (files.get(f"weapons/{c['id']}.json") or {"weapons": []})["weapons"])
    if launch and c["goldNeeded"] > launch: err(f"classes.json:{c['id']}: needs {c['goldNeeded']} gold weapons, but only {launch} came at launch")

# ---- Attachments
pool = {}
for a in (files.get("attachments.json") or {"attachments": []})["attachments"]:
    w = f"attachments.json:{a['id']}"
    pool[a["id"]] = a
    unique(f"attachment-{a['id']}", w); fact(a, w); picture(a.get("picture"), w); known(a["slot"], SLOTS, f"{w}.slot")
    for t in a.get("traits") or []: known(t, TRAITS, f"{w}.traits")
    for b in a.get("blocks") or []: known(b, SLOTS | TRAITS, f"{w}.blocks")
for a in pool.values():
    for n in a.get("needs") or []: known(n, pool, f"attachments.json:{a['id']}.needs")
types = files.get("types.json")
if types:
    fact(types, "types.json"); known(types["measuredOn"], weapons, "types.json.measuredOn")
    for t in types["types"]:
        w = f"types.json:{t['id']}"
        unique(t["id"], w); known(t["slot"], SLOTS, f"{w}.slot")
        for x in t.get("traits") or []: known(x, TRAITS, f"{w}.traits")
    names = {(t["slot"], t["name"]) for t in types["types"]}
    for a in pool.values():
        if a.get("type") and (a["slot"], a["type"]) not in names: warn(f"attachments.json:{a['id']}: types.json does not explain '{a['type']}'")
for f, d in files.items():
    if not f.startswith("attachments/"): continue
    # "estimated" = calculated and not read in the game. Then the note has to say how.
    known(d["weapon"], weapons, f); standing(d, f, more={"estimated"}); day(d["asOf"], f)
    if d["standing"] == "estimated" and not d.get("note"): err(f"{f}: 'estimated' needs a note that says how the values were worked out")
    if f != f"attachments/{d['weapon']}.json": err(f"{f}: file name and weapon differ")
    seen = collections.Counter(a["id"] for a in d["attachments"])
    x = weapons.get(d["weapon"])
    for a in d["attachments"]:
        w = f"{f}:{a['id']}"
        known(a["id"], pool, w)
        if seen[a["id"]] > 1: err(f"{w}: listed twice")
        if x and a["id"] in pool and pool[a["id"]]["slot"] not in x["slots"]: err(f"{w}: {d['weapon']} has no slot '{pool[a['id']]['slot']}'")
        if x and a.get("level") is not None and not 1 <= a["level"] <= x["maxLevel"]: err(f"{w}: level {a['level']} lies above the highest level {x['maxLevel']}")
        for k, n in (a.get("change") or {}).items():
            if n is not None and not -100 <= n <= 100: err(f"{w}: {k} {n} is outside the bar")
    if not x: continue
    here = {a["id"]: pool[a["id"]] for a in d["attachments"] if a["id"] in pool}
    tops = {a["id"]: a for a in x["apex"]}

    def shuts(a, b): return b["slot"] in (a.get("blocks") or []) or bool(set(a.get("blocks") or []) & set(b.get("traits") or []))
    for a in d["attachments"]:
        me = here.get(a["id"])
        if me is None: continue
        for needs in (a.get("needs"), me.get("needs")):
            for n in needs or []: known(n, pool.keys() | tops.keys(), f"{f}:{a['id']}.needs")
            if needs and not any(n in here and here[n]["slot"] != me["slot"] and not shuts(here[n], me) and not shuts(me, here[n]) or n in tops and me["slot"] not in tops[n]["blocks"] for n in needs):
                err(f"{f}:{a['id']}: nothing it needs fits on this weapon together with it")
    # A level opens one attachment; only at the highest one several have been seen.
    for level, n in collections.Counter(a["level"] for a in d["attachments"] if a.get("level") is not None and a["level"] < x["maxLevel"]).items():
        if n > 1: warn(f"{f}: {n} attachments at level {level}")
    for s in x["slots"]:
        if s not in {a["slot"] for a in here.values()}: warn(f"{f}: nothing listed for the slot '{s}'")
for x in weapons.values():
    if x["slots"] and f"attachments/{x['id']}.json" not in files: warn(f"{x['id']}: no attachments listed, the app then goes by what each kind does as a rule")

# ---- Tasks, modes, maps
modes = {m["id"] for m in (files.get("modes.json") or {"modes": []})["modes"]}
for k in files["tasks.json"]["kinds"]:
    w = f"tasks.json:{k['id']}"
    unique(f"kind-{k['id']}", w); fact(k, w)
    for h in k["modes"]: known(h["mode"], modes | {"any"}, f"{w}.modes")
    for c in k.get("classes") or []: known(c, classes, f"{w}.classes")
for m in (files.get("modes.json") or {"modes": []})["modes"]: unique(f"mode-{m['id']}", "modes.json"); fact(m, f"modes.json:{m['id']}"); day(m["added"], f"modes.json:{m['id']}")
bombs = collections.defaultdict(list)
for m in (files.get("maps.json") or {"maps": []})["maps"]:
    w = f"maps.json:{m['id']}"
    unique(f"map-{m['id']}", w); fact(m, w); day(m["added"], w); known(m["kind"], {"6v6", "small", "ground-war", "gunfight", "kill-block"}, f"{w}.kind")
    if m.get("page"): link(m["page"], w, {"www.callofduty.com"})
    # Two official maps show a hill twice or the bomb sites of another map.
    for name, n in collections.Counter(m["hardpoint"]).items():
        if n > 1: err(f"{w}: two hills at '{name}'")
    if len(m["hardpoint"]) == 1: err(f"{w}: one hill is no rotation")
    for field in ("bombs", "flags"):
        s = [v for v in (m.get(field) or {}).values() if v]
        if len(set(s)) != len(s): err(f"{w}.{field}: two at the same place")
    if m.get("bombs"): bombs[tuple(sorted((k, v) for k, v in m["bombs"].items() if v))].append(m["id"])
for spots, who in bombs.items():
    if len(who) > 1: err(f"maps.json: {' and '.join(who)} have the same bomb sites")

# ---- What a person keeps up to date by hand
for e in files["events.json"]["events"]:
    w = f"events.json:{e['id']}"
    unique(f"event-{e['id']}", w); fact(e, w); task(e.get("task"), w)
    known(e.get("counts"), {"xp", "kills", "tasks", "leaderboard"}, f"{w}.counts")
    for name in ("start", "end"):
        m = e.get(name)
        if not m: continue
        v = f"{w}.{name}"
        known(m["standing"], STANDING | {"estimated", "unknown"}, f"{v}.standing")
        if m.get("date"): day(m["date"], v, future=True)
        elif m["standing"] != "unknown": err(f"{v}: no date, so its standing is 'unknown'")
        if m.get("time") and not (re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", m["time"]) and m.get("zone")): err(f"{v}: time is HH:MM and needs a zone")
        if m.get("zone"): known(m["zone"], {"America/Los_Angeles", "America/New_York", "Europe/London", "UTC"}, f"{v}.zone")
    if e.get("every") is not None and not (e["every"] > 0 and e.get("repeats") and (e.get("start") or {}).get("date") and e["end"].get("date")): err(f"{w}: 'every' needs a number of days, 'repeats' in words and the days of one turn")
    if e.get("start") and e["start"].get("date") and e["end"].get("date") and e["start"]["date"] > e["end"]["date"]: err(f"{w}: ends before it starts")
playlists = files["playlists.json"]
standing(playlists, "playlists.json")
map_ids = {m["id"] for m in (files.get("maps.json") or {"maps": []})["maps"]}
for p in playlists["playlists"]:
    for m in p["maps"]: known(m, map_ids, f"playlists.json:{p['name']}.maps")
    for k in p["good"]: known(k, set(kinds) | {"any"}, f"playlists.json:{p['name']}.good")
for p in files["patches.json"]["patches"]:
    w = f"patches.json:{p['date']}"
    day(p["date"], w); link(p["url"], w, LINKED)
    for a in p["affects"]: known(a, set(ids) | {"all", "maps", "attachments"}, f"{w}.affects")
    for c in p.get("changes") or []:
        if c["id"] not in p["affects"]: err(f"{w}.changes: '{c['id']}' is missing under affects")
        if c.get("apex"): known(f"{c['id']}.{c['apex']}", ids, f"{w}.changes")
        if c.get("before") == c["after"]: err(f"{w}.changes: {c['id']} {c['name']} did not change")
if [p["date"] for p in files["patches.json"]["patches"]] != sorted((p["date"] for p in files["patches.json"]["patches"]), reverse=True): err("patches.json: newest first")

# ---- Cards, operators, reticles, levels
for s in (files.get("cards.json") or {"sets": []})["sets"]:
    w = f"cards.json:{s['id']}"
    unique(f"cards-{s['id']}", w); fact(s, w)
    if len(s["cards"]) > s["count"]: err(f"{w}: {len(s['cards'])} cards named, but only {s['count']} exist")
    for c in s["cards"]:
        standing(c, f"{w}:{c['name']}", s["sources"])
        if c.get("tiers") and c["tiers"] != sorted(set(c["tiers"])): err(f"{w}:{c['name']}: tiers must rise")
for name in ("operators.json", "reticles.json", "levels.json"):
    if name in files: fact(files[name], name)
opens = {x["name"]: x["unlockLevel"] for x in weapons.values() if x.get("unlockLevel")}
for u in (files.get("levels.json") or {"unlocks": []})["unlocks"]:
    if opens.get(u["name"], u["level"]) != u["level"]: err(f"levels.json: {u['name']} at level {u['level']}, but the weapon itself says {opens[u['name']]}")
for o in (files.get("operators.json") or {"operators": []})["operators"]:
    unique(f"operator-{o['id']}", "operators.json"); known(o["way"], {"free", "multiplayer", "campaign", "dmz", "paid", "level"}, f"operators.json:{o['id']}.way"); task(o.get("task"), f"operators.json:{o['id']}")
for g in (files.get("reticles.json") or {"groups": []})["groups"]: unique(f"reticles-{g['id']}", "reticles.json")
for f in ("generated/news.json", "generated/issues.json"):
    for i in (files.get(f) or {"items": []})["items"]: link(i["url"], f"{f}:{i['id']}", LINKED); day(i["date"], f"{f}:{i['id']}")

# ---- Leftovers in texts people read
BANNED = re.compile(r"\b(TODO|FIXME|TBD|XXX|lorem|ipsum|undefined|null|NaN)\b|https?:|www\.|[—→·]|</?[a-z]+>|\*\*[^*]+\*\*", re.I)
GERMAN = re.compile(r"[äüß]|\b(und|nicht|oder|nach|beim|wird|sind|Waffe|Quelle)\b")


def scan(obj, where):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k not in ("id", "url", "sources", "page"): scan(v, f"{where}.{k}")
    elif isinstance(obj, list):
        for v in obj: scan(v, where)
    elif isinstance(obj, str):
        if hit := BANNED.search(obj): err(f"{where}: leftover {hit.group()!r} in {obj[:80]!r}")
        if GERMAN.search(obj): warn(f"{where}: possibly untranslated: {obj[:80]!r}")
        if obj != obj.strip() or "  " in obj: err(f"{where}: stray spaces in {obj[:80]!r}")


for f, d in files.items():
    if not f.startswith("generated/"): scan(d, f)
finish()
