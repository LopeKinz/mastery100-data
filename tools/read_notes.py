"""Takes Activision's patch notes into data/patches.json and into the damage of the weapons.

Save the page from the browser (https://www.callofduty.com/patchnotes, "Save as", web page), then run
    python tools/read_notes.py season-1.html            one file or several, the oldest page first
    python tools/read_notes.py --test                   checks the reading itself

It only reads files on this computer, and it starts from the damage that the data has: a page only changes what it names.
Everything about a weapon that it does not understand is printed, and so is every old value that differs from ours: then
something changed without being announced."""
import difflib
import html.parser
import json
import pathlib
import re
import sys

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
MONTHS = {m: i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}
OTHER_MODES = {"DMZ", "GLOBAL", "WARZONE", "CAMPAIGN", "DMZ PVE OPTION"}
HEADS = {"Damage Profiles", "Pre-patch", "Post-patch", "Pre", "Post", "% Change", "% Chagne", "Location Modifiers", "Hit Location Modifiers", "Additional Updates:",
         "Weapon", "Adjustments", "Adjustments:", "Barrels", "Rear Grips", "Ammunition", "Not Specified", "→"}
CLASSES = {"Assault Rifle": "ar", "SMG": "smg", "Shotgun": "shotgun", "LMG": "lmg", "Marksman Rifle": "marksman", "Sniper Rifle": "sniper", "Pistol": "pistol", "Launcher": "launcher"}
ARMS, LEGS = ("Upper Arm", "Lower Arm", "Hand"), ("Upper Leg", "Lower Leg", "Foot")
LOWER_IS_BETTER = re.compile(r"aim down|leave the sights|recoil|kick|flinch received|penalty|\btime\b|delay|spread|sway", re.I)
CHANGE = re.compile(r"-|No Change|Removed|New|-?[\d.]+ ?%?[ ↑↓⇧⇩]*|%[↑↓]")


class Page(html.parser.HTMLParser):
    """The texts of a page in their order."""

    def __init__(self, source):
        super().__init__()
        self.items, self.skip, self.url = [], 0, ""
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"): self.skip += 1
        elif tag == "meta" and a.get("property") == "og:url": self.url = a.get("content", "")

    def handle_endtag(self, tag):
        if tag in ("script", "style"): self.skip -= 1

    def handle_data(self, data):
        text = re.sub(r"[\s\u3164\xa0]+", " ", data).strip()
        if text and not self.skip: self.items.append(text)


def plain(text): return re.sub(r"[^a-z0-9]", "", text.lower())


def number(text):
    m = re.match(r"[+-]?[\d.]+", text)
    return float(m[0]) if m else None


def short(x): return f"{x:g}"


def value(label, text):
    """In one unit: metres for distances, and damage as damage. One page prints inches, and one table prints damage as metres."""
    text = re.sub(r"\s*[⇧⇩↑↓]", "", text).replace("M/s", "m/s").strip()
    if text in ("-", "Removed", "Not Specified", "", "None"): return None
    if "Damage" in label and "Multiplier" not in label:
        n = number(text)
        if n is None: return text
        metres = re.fullmatch(r"[\d.]+ ?m", text)
        if "Range" in label: return f"{short(round(n if metres else n * 0.0254, 2))} m"
        return short(round(n / 0.0254) if metres else n)
    unit = re.search(r" \((ms|m/s|%)\)$", label)
    return text + ("%" if unit[1] == "%" else f" {unit[1]}") if unit and re.fullmatch(r"[\d.]+", text) else re.sub(r"(?<=\d)(ms|s)$", r" \1", text)


def label(text):
    """Our name of a value, and its place in the damage profile or in the list of multipliers."""
    if m := re.fullmatch(r"(Full-Auto )?(Max|Mid|Min)(?:imum|dium)?(?:edium)? Damage( Range)?(?: (\d))?", text.replace("Medium", "Mid")):
        step = {"Max": 0, "Mid": int(m[4] or 1), "Min": 99}[m[2]]
        name = ("Highest" if step == 0 else "Lowest" if step == 99 else "Middle") + " damage" + (f" {step}" if 0 < step < 99 else "")
        name += " up to" if m[3] else ""
        return ("Full auto: " + name.lower(), None) if m[1] else (name, ("until" if m[3] else "amount", step))
    if m := re.fullmatch(r"(Head|Neck|Upper Torso|Lower Torso|(?:Left|Right) (?:Upper Arm|Lower Arm|Hand|Upper Leg|Lower Leg|Foot))(?: Damage Multiplier)?", text): return m[1], ("times", m[1])
    names = {"ADS In Time": "Aim down sights", "ADS In Speed (ms)": "Aim down sights", "ADS Out Time": "Leave the sights", "Recoil Control Penalty (%)": "Recoil penalty"}
    text = re.sub(r"^ADS (?=Move|Strafe)", "Aiming ", re.sub(r" \((?:ms|m/s|%)\)$", "", text)) if text not in names else names[text]
    return text[:1].upper() + text[1:].lower(), None


class Notes:
    def __init__(self, weapons):
        self.weapons = weapons
        self.tables, self.changes, self.profiles, self.unread, self.surprises = [], {}, {}, [], []

    def find(self, name):
        """The weapon behind "ODEN", "Jak 12" or "Mar-9"."""
        return next((w for w in self.weapons if plain(w["name"]) == plain(name)), None)

    def target(self, weapon, title):
        """What a table is about: the weapon, one of its Apex attachments or an ordinary attachment."""
        rest = re.sub(r"\s*\b(Weapon|Ap+ex|Attach[a-z]*|Ad[a-z]*ments?)\b", "", title).strip(" -")
        if re.search(r"\bAp+ex\b", title):
            own = lambda n: plain(n).replace(plain(weapon["name"]), "") or plain(n)
            alike = lambda a: difflib.SequenceMatcher(None, own(a["name"]), own(rest)).ratio()
            best = max(weapon["apex"], key=alike, default=None)
            # One that our data does not have yet must not end up under the name of another.
            return (weapon["id"], best["id"], None) if best and alike(best) > 0.6 else None
        if m := re.search(r"only apply to the (.+?)\.?$", title): return weapon["id"], None, m[1]
        # Their spelling varies ("Cronent Squall").
        same = " - " not in rest and difflib.SequenceMatcher(None, plain(rest), plain(weapon["name"])).ratio() > 0.8
        return weapon["id"], None, None if same else re.sub(r" \([^)]*\)$", "", rest.split(" - ", 1)[-1])

    def read(self, page):
        T, i = page.items, 0
        day = weapon = target = None
        ours = False
        rows = {}

        def flush():
            nonlocal rows
            if target and rows: self.tables.append((day, target, rows))
            rows = {}

        while i < len(T):
            t, after = T[i], T[i + 1] if i + 1 < len(T) else ""
            if m := re.fullmatch(r"([A-Z][a-z]+) (\d+)(?:st|nd|rd|th)? ?, (\d{4})", t):
                if m[1] in MONTHS: flush(); day, weapon, target, ours = f"{m[3]}-{MONTHS[m[1]]:02}-{int(m[2]):02}", None, None, False
            elif t.upper() == "MULTIPLAYER": flush(); weapon, target, ours = None, None, True
            elif t.upper() in OTHER_MODES: flush(); weapon, target, ours = None, None, False
            elif not ours or not day: pass
            elif t == "Weapon:":
                flush(); weapon = self.find(after); target = (weapon["id"], None, None) if weapon else None
                if not weapon: self.unread.append((day, f"unknown weapon {after!r}"))
                i += 2; continue
            elif (m := re.fullmatch(r"(.+) Flinch Adjustments", t)) and m[1] in CLASSES: flush(); weapon, target = None, (f"class-{CLASSES[m[1]]}", None, None)
            elif t == "Weapon Attachment Adjustments": flush(); weapon, target = None, ("attachments", None, None)
            elif i + 3 < len(T) and T[i + 2] == "→" and t not in HEADS and after not in HEADS:
                if target: rows[t] = (after, T[i + 3])
                i += 4
                while i < len(T) and CHANGE.fullmatch(T[i]): i += 1
                continue
            elif weapon and (after in ("Damage Profiles", "Pre-patch", "Pre", "Location Modifiers", "Hit Location Modifiers") and t not in HEADS or re.search(r"(Ad[a-z]*ments|Attach[a-z]*)$", t) and t not in HEADS or t.startswith("The below changes only apply to")):
                flush(); target = self.target(weapon, t)
                if not target: self.unread.append((day, f"unknown Apex attachment {t!r}"))
            elif target and (m := re.fullmatch(r"(.+?) (?:in|de)creased from (.+?) to (.+?)\.?", t)): rows[m[1]] = (m[2], m[3])
            elif target and (m := re.fullmatch(r"(.+?) (in|de)creased by ([\d.]+) ?%\.?", t)): rows[m[1]] = (None, ("+" if m[2] == "in" else "-") + m[3] + "%")
            elif target and target[0] == "attachments" and (m := re.fullmatch(r"(In|De)crease to (.+) by ([\d.]+)%", after)):
                rows[f"{t}: {m[2]}"] = (None, ("+" if m[1] == "In" else "-") + m[3] + "%"); i += 2; continue
            elif t in ("BUG FIXES", "Bug Fixes", "UI/UX", "Gameplay", "Audio", "Modes") or t.startswith(("Fixed ", "Addressed ")): flush(); weapon = target = None
            elif target and t not in HEADS and t.rstrip("s") not in CLASSES and not t.startswith("All weapons in this category"): self.unread.append((day, t))
            i += 1
        flush()

    def stored(self, wid, apex):
        """The profile as the data has it, so that a page only changes what it names. `since`: what is older is in there already."""
        weapon = next((w for w in self.weapons if w["id"] == wid), {})
        damage = (next((a for a in weapon.get("apex", []) if a["id"] == apex), {}) if apex else weapon).get("damage")
        p = {"amount": {}, "until": {}, "times": {}, "day": "", "full": False, "since": ""}
        if not damage: return p
        for n, s in enumerate(damage["steps"]):
            key = 99 if n == len(damage["steps"]) - 1 else n
            p["amount"][key] = s["amount"]
            if s.get("until") is not None: p["until"][key] = s["until"]
        for name, n in (damage.get("times") or {}).items():
            joints = {"arms": ARMS, "legs": LEGS}.get(name)
            for j in [f"{side} {j}" for side in ("Left", "Right") for j in joints] if joints else [{"chest": "Upper Torso", "stomach": "Lower Torso"}.get(name, name.capitalize())]: p["times"][j] = n
        source = ((weapon.get("values") or {}).get("damage") or {}).get("sources") or [{"date": ""}]
        return p | {"full": True, "since": source[0]["date"], "day": source[0]["date"]}

    def finish(self):
        """Oldest day first, while a page starts with the newest."""
        for day, target, rows in sorted(self.tables, key=lambda t: t[0]): self.take(day, target, rows)

    def take(self, day, target, rows):
        """One table: keeps what changed, and carries the damage profile on."""
        wid, apex, part = target
        profile = None
        if part is None and not wid.startswith("class-") and wid != "attachments":
            if (wid, apex) not in self.profiles: self.profiles[(wid, apex)] = self.stored(wid, apex)
            profile = self.profiles[(wid, apex)]
            if day < profile["since"]: profile = None
        found = []
        for text, (old, new) in rows.items():
            name, place = label(text)
            a, b = value(text, old) if old is not None else None, value(text, new)
            if place and profile is not None:
                kind, key = place
                known = profile[kind].get(key)
                if known is not None and a is not None and known not in (number(a), number(b or "")): self.surprises.append(f"{day} {wid}{'/' + apex if apex else ''} {name}: we had {short(known)}, the notes start from {a}")
                if b is None: profile[kind].pop(key, None)
                else: profile[kind][key] = number(b)
                if key == 0 and kind == "amount": profile["full"] = True
                profile["day"] = day
            if a != b: found.append([name, a, b])
        # Arms and legs are printed left and right, joint by joint.
        for group, joints in (("Arms", ARMS), ("Legs", LEGS)):
            hits = [r for r in found if r[0].split(" ", 1)[-1] in joints and r[0].startswith(("Left ", "Right "))]
            if hits and len({(r[1], r[2]) for r in hits}) == 1:
                at = found.index(hits[0])
                found = [r for r in found if r not in hits]
                found.insert(at, [group if len({r[0].split(" ", 1)[-1] for r in hits}) == 3 else f"{hits[0][0].split(' ', 1)[-1]}s", *hits[0][1:]])
        for name, a, b in found:
            x, y = number(a or "0"), number(b or "")
            if a is None and y is not None and not b.endswith("%") and "damage" not in name: self.unread.append((day, f"{wid} {name}: {b}")); continue
            better = None if x is None or y is None else (y < x) == bool(LOWER_IS_BETTER.search(name))
            if name in ("Head", "Neck", "Upper Torso", "Lower Torso", "Arms", "Legs") or name.endswith((" Arms", " Legs", "Hands", "Feet")): name = f"Damage to {name.lower()}"
            row = {"id": wid, "apex": apex, "part": part, "name": name, "before": a, "after": b or "removed", "better": better}
            self.changes.setdefault(day, []).append({k: v for k, v in row.items() if v is not None})

    def damage(self, key):
        """The damage by distance, if every step of it is known."""
        p = self.profiles.get(key)
        if not p or not p["full"] or 99 not in p["amount"]: return None
        steps = sorted(p["amount"])
        if any(s not in p["until"] for s in steps[:-1]): return None
        steps = [s for s, following in zip(steps, steps[1:] + [None]) if following is None or p["amount"][s] != p["amount"][following]]
        times = {}
        for name, n in p["times"].items():
            joint = name.split(" ", 1)[-1]
            # A change of the upper arms alone is no value of the whole arm.
            if any(joint in all_ and not all(f"{side} {j}" in p["times"] for side in ("Left", "Right") for j in all_) for all_ in (ARMS, LEGS)): continue
            times.setdefault("arms" if joint in ARMS else "legs" if joint in LEGS else {"Upper Torso": "chest", "Lower Torso": "stomach"}.get(name, name.lower()), set()).add(n)
        return {"steps": [{"amount": int(p["amount"][s]), **({"until": p["until"][s]} if s != 99 else {})} for s in steps],
                **({"times": {k: v.pop() for k, v in sorted(times.items()) if len(v) == 1}} if times else {})}


def main(paths):
    files = {p: json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "weapons").glob("*.json"))}
    notes, url = Notes([w for d in files.values() for w in d["weapons"]]), {}
    for path in paths:
        page = Page(pathlib.Path(path).read_text(encoding="utf-8", errors="replace"))
        if not page.url.startswith("https://www.callofduty.com/patchnotes/"): sys.exit(f"{path}: this is not a page of Activision's patch notes")
        old = len(notes.tables)
        notes.read(page)
        for day, *_ in notes.tables[old:]: url[day] = page.url
    notes.finish()
    for d in files.values():
        for w in d["weapons"]:
            for owner, key in [(w, (w["id"], None))] + [(a, (w["id"], a["id"])) for a in w["apex"]]:
                if (damage := notes.damage(key)) is None:
                    if (key in notes.profiles) and any(notes.profiles[key][k] for k in ("amount", "until", "times")): print("NOT CARRIED OVER", *filter(None, key), "the notes name single values, but not the whole damage by distance")
                    continue
                owner["damage"] = damage
                day = notes.profiles[key]["day"]
                if day not in url: continue
                if owner is w: w["values"] = dict(sorted({**(w.get("values") or {}), "damage": {"standing": "official", "sources": [{"url": url[day], "date": day}]}}.items()))
    path = DATA / "patches.json"
    patches = json.loads(path.read_text(encoding="utf-8"))
    for day, rows in notes.changes.items():
        patch = next((p for p in patches["patches"] if p["date"] == day), None)
        if patch is None: patches["patches"].append(patch := {"date": day, "title": "Weapon tuning", "url": "", "affects": []})
        patch["url"] = url[day]
        # What somebody added by hand stays.
        patch["affects"] = sorted({r["id"] for r in rows}) + [a for a in patch["affects"] if a not in {r["id"] for r in rows}]
        named = lambda r: (r["id"], r.get("apex"), r.get("part"), r["name"])
        patch["changes"] = rows + [c for c in patch.get("changes") or [] if named(c) not in {named(r) for r in rows}]
    patches["patches"].sort(key=lambda p: p["date"], reverse=True)
    for p, d in [*files.items(), (path, patches)]: p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for s in notes.surprises: print("UNANNOUNCED", s)
    for day, t in notes.unread: print("NOT READ", day, t[:140])
    print(f"{sum(map(len, notes.changes.values()))} changes on {len(notes.changes)} days, damage of {sum(notes.damage(k) is not None for k in notes.profiles)} weapons and Apex attachments")


def test():
    cell = lambda *c: "<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>"
    page = Page('<meta property="og:url" content="https://www.callofduty.com/patchnotes/x"/><h2>December 14, 2026</h2><h3>MULTIPLAYER</h3><p>Pistol Flinch Adjustments</p><li>Flinch received decreased by 17.8%</li>'
                "<b>Weapon:</b><i>JAK 12</i><b>Adjustments:</b><h4>Jak 12 Weapon Adjustments</h4><table>" + cell("Damage Profiles", "Pre-patch", "Post-patch")
                + cell("Maximum Damage", "100", "→", "100", "No Change") + cell("Max Damage Range", "120", "→", "100 ⇩", "-17% ⇩")
                + cell("Mid Damage 1", "20", "→", "-") + cell("Mid Damage Range 1", "9 m", "→", "Removed") + cell("Min Damage", "0.3 m", "→", "0.33 m", "9</td><td>%↑")
                + cell("Head", "1.3", "→", "1.35", "4%↑") + "".join(cell(f"{s} {j}", "0.9", "→", "1", "11%↑") for s in ("Left", "Right") for j in ("Upper Arm", "Lower Arm", "Hand"))
                + "</table><li>ADS In Time decreased from 330ms to 320ms</li><h4>Jak Barage Apex Attachment Adjustments</h4><table>" + cell("Max Damage", "63", "→", "91", "44%↑") + "</table>"
                "<h3>DMZ</h3><b>Weapon:</b><i>JAK 12</i><h4>Jak 12 Weapon Adjustments</h4><table>" + cell("Max Damage", "1", "→", "2") + "</table>"
                "<h2>December 2, 2026</h2><h3>MULTIPLAYER</h3><b>Weapon:</b><i>JAK 12</i><h4>Jak 12 - Slug Rounds (Ammunition)</h4><table>" + cell("Pre", "→", "Post") + cell("Mid Damage Range 2", "900", "→", "810 ⇩") + "</table><h4>Jak 12</h4><table>" + cell("Pre", "→", "Post") + cell("Max Damage", "90", "→", "95", "6%↑") + cell("Head", "1.2", "→", "1.3", "8%↑") + "</table>")
    n = Notes([{"id": "jak-12", "name": "JAK 12", "apex": [{"id": "jak-other", "name": "JAK Slug"}, {"id": "jak-barrage", "name": "JAK Barrage"}]}])
    n.read(page)
    n.finish()
    got = [(r["id"], r.get("apex"), r["name"], r.get("before"), r["after"], r.get("better")) for r in n.changes["2026-12-14"]]
    want = [("class-pistol", None, "Flinch received", None, "-17.8%", True), ("jak-12", None, "Highest damage up to", "3.05 m", "2.54 m", False), ("jak-12", None, "Middle damage 1", "20", "removed", None),
            ("jak-12", None, "Middle damage 1 up to", "9 m", "removed", None), ("jak-12", None, "Lowest damage", "12", "13", True), ("jak-12", None, "Damage to head", "1.3", "1.35", True),
            ("jak-12", None, "Damage to arms", "0.9", "1", True), ("jak-12", None, "Aim down sights", "330 ms", "320 ms", True), ("jak-12", "jak-barrage", "Highest damage", "63", "91", True)]
    assert got == want, "\n".join(map(str, got))
    assert n.damage(("jak-12", None)) == {"steps": [{"amount": 100, "until": 2.54}, {"amount": 13}], "times": {"arms": 1.0, "head": 1.35}}, n.damage(("jak-12", None))
    assert n.damage(("jak-12", "jak-barrage")) is None and not n.unread, n.unread
    assert n.changes["2026-12-02"][0] == {"id": "jak-12", "part": "Slug Rounds", "name": "Middle damage 2 up to", "before": "22.86 m", "after": "20.57 m", "better": False}, n.changes["2026-12-02"]
    assert n.surprises == ["2026-12-14 jak-12 Highest damage: we had 95, the notes start from 100"], n.surprises
    print("reads the notes as it should")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]: test()
    elif len(sys.argv) > 1: main(sys.argv[1:])
    else: sys.exit(__doc__)
