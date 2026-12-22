"""Writes the list of files and the time into data/manifest.json. Apps download the data when that time changes."""
import datetime
import json
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
path = DATA / "manifest.json"
manifest = json.loads(path.read_text(encoding="utf-8"))
manifest["files"] = sorted(p.relative_to(DATA).as_posix() for p in DATA.rglob("*.json") if p != path)
manifest["updated"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
