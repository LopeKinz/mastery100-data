"""Looks once a day for official news of Modern Warfare 4 and for multiplayer bugs that Infinity Ward confirms.

Reads two public sources that need no key: the Steam news of Call of Duty and Infinity Ward's Trello board of known
issues. Only title, date and link are kept, and only in data/generated/. Everything else in data/ is written by hand and
never touched here: which weapon or event a patch changes is for a person to decide, so new patches and new bugs end up
in an issue.

Run: python tools/sync_news.py          (stdlib only; used by .github/workflows/sync-news.yml)
     python tools/sync_news.py --test   (checks the filters, touches nothing)
"""
import datetime
import html
import json
import os
import pathlib
import re
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "generated"
STEAM = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=1938090&feeds=steam_community_announcements&count=40"
TRELLO = "https://api.trello.com/1/boards/tocA5kKG/"
KEEP = 60


def fetch(url):
    """Three tries, 5 MB at most, JSON only."""
    for wait in (5, 20, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "mastery100-data"}), timeout=30) as r:
                return json.loads(r.read(5_000_000))
        except (OSError, ValueError) as e:
            if wait is None:
                raise
            print(f"{url.split('?')[0]}: {e}, trying again")
            time.sleep(wait)


def tidy(text, limit=160):
    text = re.sub(r"[®™©]", "", html.unescape(text))
    text = re.sub(r"\s+", " ", re.sub(r"[*_`~]{2,}|\s[—–]\s", " ", text)).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + " ..."


def is_ours(title):
    """The feed also carries Black Ops and Warzone; symbols and capitals differ from post to post."""
    t = tidy(title, 999).lower()
    return "modern warfare 4" in t or re.search(r"\bmw4\b", t) is not None


def kind(title):
    t = tidy(title, 999).lower()
    return "patch" if "patch notes" in t else "season" if re.search(r"\bseason\s*\d", t) else "news"


def news(feed):
    rows = [{"id": n["gid"], "title": tidy(n["title"]), "date": datetime.datetime.fromtimestamp(n["date"], datetime.timezone.utc).strftime("%Y-%m-%d"),
             "kind": kind(n["title"]), "url": f"https://store.steampowered.com/news/externalpost/steam_community_announcements/{n['gid']}"}
            for n in feed["appnews"]["newsitems"] if is_ours(n["title"])]
    return sorted(rows, key=lambda r: (r["date"], r["id"]), reverse=True)


def issues(cards, lists):
    names = {l["id"]: l["name"] for l in lists}
    rows = []
    for c in cards:
        where = names.get(c["idList"], "")
        area = "multiplayer" if where.startswith("MP") else "all modes" if where.startswith("Global") else None
        if area and "Board Note" not in [l["name"] for l in c["labels"]] and re.fullmatch(r"https://trello\.com/c/\w+", c["shortUrl"]):
            rows.append({"id": c["shortUrl"].rsplit("/", 1)[1], "title": tidy(c["name"]), "date": c["dateLastActivity"][:10], "area": area, "url": c["shortUrl"]})
    return sorted(rows, key=lambda r: (r["date"], r["id"]), reverse=True)


def write(name, rows):
    path = OUT / name
    old = json.loads(path.read_text(encoding="utf-8"))["items"] if path.exists() else []
    if rows != old:
        OUT.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"items": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return [r for r in rows if r["id"] not in {o["id"] for o in old}] if old else []


def main():
    report, failed = [], []
    try:
        old = json.loads((OUT / "news.json").read_text(encoding="utf-8"))["items"] if (OUT / "news.json").exists() else []
        rows = news(fetch(STEAM))
        if not rows and old:
            raise ValueError("no post about this game in the feed")
        # The feed only holds the newest posts of all Call of Duty games: what has dropped out of it stays.
        rows += [o for o in old if o["id"] not in {r["id"] for r in rows}]
        for r in write("news.json", sorted(rows, key=lambda r: (r["date"], r["id"]), reverse=True)[:KEEP]):
            if r["kind"] != "news":
                report.append(f"- New {r['kind']} post, {r['date']}: [{r['title']}]({r['url']}). Which entries does it change? Add it to `data/patches.json`.")
    except (OSError, ValueError, KeyError) as e:
        failed.append(f"Steam news: {e}")
    try:
        lists = fetch(TRELLO + "lists?fields=name")
        if not any(l["name"].startswith("MP") for l in lists):
            raise ValueError("the board has no multiplayer list any more")
        for r in write("issues.json", issues(fetch(TRELLO + "cards?fields=name,dateLastActivity,idList,labels,shortUrl"), lists)):
            if r["area"] == "multiplayer":
                report.append(f"- New known bug in multiplayer, {r['date']}: [{r['title']}]({r['url']}). Does it stop a challenge from counting? Then add `bug` to it.")
    except (OSError, ValueError, KeyError) as e:
        failed.append(f"Trello board: {e}")
    if report and os.environ.get("SYNC_REPORT"):
        pathlib.Path(os.environ["SYNC_REPORT"]).write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report) or "Nothing new to look at.")
    for f in failed:
        print(f"::error::{f}. The old list stays.")
    sys.exit(1 if failed else 0)


def test():
    assert is_ours("CALL OF DUTY®: MODERN WARFARE® 4 - Free Trial") and is_ours("MW4 Season 2 Patch Notes")
    assert not is_ours("Call of Duty: Black Ops 7 Season 5") and not is_ours("Call of Duty: Warzone Season 1 Patch Notes") and not is_ours("Call of Duty 4: Modern Warfare")
    assert kind("Call of Duty: Modern Warfare 4 Season 1 Reloaded Patch Notes") == "patch" and kind("Modern Warfare 4 Season 1 Battle Pass") == "season" and kind("Modern Warfare 4 - Free Trial") == "news"
    assert tidy("  a\n b &amp; c™ ") == "a b & c" and len(tidy("word " * 80)) < 170
    feed = {"appnews": {"newsitems": [{"gid": "1", "title": "Modern Warfare 4 Patch Notes", "date": 1790000000}, {"gid": "2", "title": "Black Ops 7", "date": 1790000001}]}}
    assert [r["id"] for r in news(feed)] == ["1"]
    card = lambda i, l, *labels: {"name": "Bug", "dateLastActivity": "2026-12-19T00:38:00Z", "idList": l, "labels": [{"name": x} for x in labels], "shortUrl": f"https://trello.com/c/{i}"}
    lists = [{"id": "m", "name": "MP Known Issues"}, {"id": "d", "name": "DMZ Known Issues"}, {"id": "g", "name": "Global Known Issues"}, {"id": "r", "name": "Resolved"}]
    got = issues([card("a", "m"), card("b", "d"), card("c", "g"), card("e", "r"), card("f", "g", "Board Note")], lists)
    assert sorted((r["id"], r["area"]) for r in got) == [("a", "multiplayer"), ("c", "all modes")]
    print("sync_news: ok")


if __name__ == "__main__":
    test() if "--test" in sys.argv else main()
