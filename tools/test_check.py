"""Puts mistakes into a copy of the data that other sites really have, and makes sure check_data.py finds each of them.
Run: python tools/test_check.py"""
import copy
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def run(folder):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_data.py"), str(folder)], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout


def by_id(rows, i): return next(r for r in rows if r["id"] == i)


def weapon(i): return lambda d: by_id(d["weapons"], i)


def first(d): return next(iter(d.values()))[0]


# file, what is done to it, part of the message that has to come
MISTAKES = [
    ("weapons/pistol.json", lambda d: weapon("50-gs")(d).update(military=[7, 10, 12, 15, 18, 22, 40, 46]), "above the highest level 37"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["special"][2].update(level=80), "lies above the highest level 72"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["special"].pop(), "expected 3 special camos"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d).update(sources=[]), "'official' needs 1 source"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d).update(standing="two-sources"), "'two-sources' needs 2 source"),
    ("weapons/ar.json", lambda d: weapon("m4")(d).update(id="han-86"), "duplicate id 'han-86'"),
    ("classes.json", lambda d: by_id(d["classes"], "ar")["harmonic"].pop("each"), "'Get 25 double kills' needs each 2"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["special"][2]["task"].update(each=2), "'Get 3 kills without dying, 15 times' needs each 3"),
    ("levels.json", lambda d: next(u for u in d["unlocks"] if u["name"] == "VEL 46").update(level=5), "but the weapon itself says 13"),
    ("weapons/ar.json", lambda d: weapon("m4")(d).update(maxLevel="72"), "must be int"),
    ("weapons/ar.json", lambda d: weapon("m4")(d).update(picture={"url": "https://example.com/m4.jpg", "crop": [0, 0, 100, 100]}), "not on the list of allowed pages"),
    ("weapons/ar.json", lambda d: weapon("m4")(d)["sources"].append({"url": "https://unplayed.gg/blog/mw4", "date": "2026-12-22"}), "unplayed.gg is not on the list"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["damage"]["steps"].reverse(), "must fall with the distance"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["damage"]["steps"][0].pop("until"), "distances must rise"),
    ("patches.json", lambda d: next(p for p in d["patches"] if p.get("changes"))["affects"].clear(), "is missing under affects"),
    ("maps.json", lambda d: by_id(d["maps"], "coal").update(hardpoint=["Conveyor", "Conveyor", "Stockpiles"]), "two hills at 'Conveyor'"),
    ("maps.json", lambda d: by_id(d["maps"], "munition").update(bombs=dict(by_id(d["maps"], "lotus")["bombs"])), "have the same bomb sites"),
    ("events.json", lambda d: by_id(d["events"], "war-on-christmas")["end"].pop("date"), "so its standing is 'unknown'"),
    ("events.json", lambda d: by_id(d["events"], "war-on-christmas").pop("end"), "missing 'end'"),
    ("events.json", lambda d: by_id(d["events"], "war-on-christmas")["end"].update(date="5 January"), "not a date"),
    ("events.json", lambda d: by_id(d["events"], "war-on-christmas")["end"].pop("zone"), "needs a zone"),
    ("patches.json", lambda d: d["patches"][0].update(affects=["han-68"]), "unknown 'han-68'"),
    ("patches.json", lambda d: d["patches"].reverse(), "newest first"),
    ("classes.json", lambda d: by_id(d["classes"], "smg").update(goldNeeded=6), "only 5 came at launch"),
    ("camos.json", lambda d: d["stages"].pop(8), "the app needs 'gold'"),
    ("cards.json", lambda d: first(d)["cards"][0].update(tiers=[20, 60, 50, 300]), "tiers must rise"),
    ("tasks.json", lambda d: d["kinds"][0].update(tips=["Siehe https://example.com"]), "leftover"),
    ("tasks.json", lambda d: by_id(d["kinds"], "longshot").update(classes=["sniper"]), "tasks.json says that 'ar' cannot do 'longshot'"),
    ("weapons/launcher.json", lambda d: weapon("pila")(d).update(maxLevel=0), "the highest level is at least 1"),
    ("weapons/ar.json", lambda d: weapon("m4")(d).update(stats={"damage": 26, "range": 45}), "all five bars or none"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["special"][0].update(id="gold"), "belongs to a camo that all weapons share"),
    ("weapons/ar.json", lambda d: weapon("han-86")(d)["damage"]["steps"][0].update(until=float("nan")), "NaN is no number"),
    ("weapons/ar.json", lambda d: weapon("m4")(d).update(fireRate=10 ** 20), "must be int"),
    ("attachments/m4.json", lambda d: d["attachments"][0].update(id="no-such-part"), "unknown 'no-such-part'"),
    ("attachments/m4.json", lambda d: d["attachments"][0].update(level=99), "lies above the highest level 72"),
    ("attachments/m4.json", lambda d: d["attachments"][0].update(needs=["hanbit-lightning-7-465mm"]), "nothing it needs fits on this weapon"),
    ("attachments/m4.json", lambda d: d["attachments"].append(dict(d["attachments"][0])), "listed twice"),
    ("attachments.json", lambda d: by_id(d["attachments"], "akimbo").update(blocks=["optics"]), "unknown 'optics'"),
    ("events.json", lambda d: by_id(d["events"], "joint-fire").pop("repeats"), "'every' needs"),
]


def main():
    code, out = run(ROOT / "data")
    assert code == 0, f"the data itself has mistakes:\n{out}"
    missed = 0
    with tempfile.TemporaryDirectory() as tmp:
        folder = pathlib.Path(tmp) / "data"
        shutil.copytree(ROOT / "data", folder)
        for name, change, message in MISTAKES:
            path = folder / name
            good = json.loads(path.read_text(encoding="utf-8"))
            bad = copy.deepcopy(good)
            change(bad)
            path.write_text(json.dumps(bad), encoding="utf-8")
            code, out = run(folder)
            path.write_text(json.dumps(good), encoding="utf-8")
            if code != 1 or message not in out:
                missed += 1
                print(f"NOT FOUND in {name}: {message}\n{out[-600:]}")
        # A task of a kind that nobody has explained yet is new data, not a mistake.
        path = folder / "weapons" / "ar.json"
        d = json.loads(path.read_text(encoding="utf-8"))
        weapon("m4")(d)["special"][0]["task"]["kind"] = "upside-down"
        path.write_text(json.dumps(d), encoding="utf-8")
        code, out = run(folder)
        if code != 0 or "does not explain 'upside-down'" not in out:
            missed += 1
            print("a new kind of task must only be a warning")
    print(f"test_check: {len(MISTAKES) + 1 - missed} of {len(MISTAKES) + 1} ok")
    sys.exit(1 if missed else 0)


main()
