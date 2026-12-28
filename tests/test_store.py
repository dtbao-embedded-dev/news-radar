#!/usr/bin/env python3
"""Checks for src/news_radar/store.py - plain asserts, no test framework.

    python tests/test_store.py

Standard library only: `sqlite3` ships with Python, and `store.py` imports no
config and reads no clock, so every timestamp below is fixed and every
assertion about ordering, windows and retention is exact rather than
approximate.
"""

from __future__ import annotations

import datetime as dt
import pathlib
import hashlib
import sqlite3
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from news_radar import store as mod  # noqa: E402
from news_radar.item import dedup_key, key_for_title, new_item  # noqa: E402
from news_radar.rank import Story  # noqa: E402

FAILURES = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="news-radar-store-"))
COUNTER = [0]

NOW = dt.datetime(2026, 9, 5, 12, 0, tzinfo=dt.timezone.utc)
HOUR = dt.timedelta(hours=1)
DAY = dt.timedelta(days=1)


def check(name, condition, detail=""):
    if not condition:
        FAILURES.append("{}{}".format(name, ": " + detail if detail else ""))


def eq(name, got, want):
    check(name, got == want, "got {!r}, want {!r}".format(got, want))


def data_dir():
    COUNTER[0] += 1
    return TMP / "run{}".format(COUNTER[0])


def item(title, url, source_id, published_at=None):
    return new_item(title, url, source_id, NOW, published_at=published_at)


def story(it, labels, sources=None, published_at=None, score=1.0):
    return Story(item=it, source_ids=tuple(sources or (it.source_id,)),
                 labels=tuple(labels),
                 published_at=published_at if published_at is not None
                 else it.published_at,
                 score=score)


def counts(conn, table):
    return conn.execute("SELECT count(*) FROM {}".format(table)).fetchone()[0]


# -- open_db: the directory, the schema, the migration ----------------------

root = data_dir()
conn = mod.open_db(root)

check("open_db creates the data directory", root.is_dir())
check("open_db creates news.db inside it", (root / "news.db").is_file())
eq("a fresh store is at the current schema version",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)

tables = {r[0] for r in conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table'")}
eq("every table the contract names exists",
   {"items", "item_sources", "matches", "reported", "runs"} - tables, set())

run_id = mod.start_run(conn, NOW)
check("start_run returns an id", bool(run_id))
eq("start_run writes exactly one row", counts(conn, "runs"), 1)
conn.close()

# Reopening must not re-run the migration: a second CREATE would either fail or
# silently empty the store, and the whole point of P3 is that a restart keeps
# what the morning found.
conn = mod.open_db(root)
eq("reopening keeps the schema version", conn.execute(
    "PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
eq("reopening keeps the rows already written", counts(conn, "runs"), 1)
conn.close()


# -- save: the shape one run writes ----------------------------------------

conn = mod.open_db(data_dir())
r1 = mod.start_run(conn, NOW)

esp = item("ESP32-S3 gets a new SDK", "https://example.com/esp32", "hn",
           published_at=NOW - HOUR)
quiet = item("Rust in the kernel", "https://example.com/rust", "lobsters")

written = mod.save(conn, r1, {
    "ESP32": [story(esp, ["ESP32"], score=0.91)],
    "Rust": [story(quiet, ["Rust"], score=0.42)],
    "Security": [],
}, NOW)

eq("save reports the number of match rows it wrote", written, 2)
eq("one items row per distinct story", counts(conn, "items"), 2)
eq("one matches row per (story, group)", counts(conn, "matches"), 2)
eq("an empty group writes nothing", counts(conn, "item_sources"), 2)

row = conn.execute("SELECT * FROM items WHERE dedup_key=?",
                   (dedup_key(esp),)).fetchone()
eq("the title is stored as published", row["title"], "ESP32-S3 gets a new SDK")
eq("the url is stored as published", row["url"], "https://example.com/esp32")
eq("the canonical url is stored too", row["canonical_url"], esp.canonical_url)


# -- re-sighting: what moves and what does not -----------------------------

r2 = mod.start_run(conn, NOW + HOUR)
mod.save(conn, r2, {
    # Same story, a second source, an *earlier* timestamp, seen an hour later.
    "ESP32": [story(item("ESP32-S3 gets a new SDK", "https://example.com/esp32",
                         "lobsters", published_at=NOW - 3 * HOUR),
                    ["ESP32"], sources=("lobsters",), score=0.77)],
}, NOW + HOUR)

row = conn.execute("SELECT * FROM items WHERE dedup_key=?",
                   (dedup_key(esp),)).fetchone()
eq("first_seen_at never moves once set", row["first_seen_at"],
   mod.to_db(NOW))
eq("published_at keeps the earliest of every sighting", row["published_at"],
   mod.to_db(NOW - 3 * HOUR))
eq("a second sighting adds no second items row", counts(conn, "items"), 2)

sources = {r["source_id"] for r in conn.execute(
    "SELECT source_id FROM item_sources WHERE dedup_key=?", (dedup_key(esp),))}
eq("item_sources accumulates the union", sources, {"hn", "lobsters"})

# A sighting with no timestamp must not wipe the one a real source gave us.
r3 = mod.start_run(conn, NOW + 2 * HOUR)
mod.save(conn, r3, {
    "ESP32": [story(item("ESP32-S3 gets a new SDK", "https://example.com/esp32",
                         "genk"), ["ESP32"], score=0.5)],
}, NOW + 2 * HOUR)
row = conn.execute("SELECT published_at FROM items WHERE dedup_key=?",
                   (dedup_key(esp),)).fetchone()
eq("a NULL published_at never overwrites a real one", row["published_at"],
   mod.to_db(NOW - 3 * HOUR))


# -- day_matches: the read-back the page renders ---------------------------

day = mod.day_matches(conn, NOW - HOUR, NOW + 6 * HOUR)

eq("day_matches keys by group label", set(day), {"ESP32", "Rust"})
eq("one row per story per group, not one per sighting", len(day["ESP32"]), 1)

hit = day["ESP32"][0]
eq("the best score across the day's runs wins", hit["score"], 0.91)
eq("the sources are joined into the row", set(hit["sources"]),
   {"hn", "lobsters", "genk"})
eq("published_at comes back as an aware datetime", hit["published_at"],
   NOW - 3 * HOUR)
eq("first_seen_at comes back as an aware datetime", hit["first_seen_at"], NOW)
eq("the title travels with the row", hit["title"], "ESP32-S3 gets a new SDK")

older = mod.day_matches(conn, NOW - 2 * DAY, NOW - DAY)
eq("a window with no run in it is empty, not an error", older, {})

# A run outside the window contributes nothing, even for a story that is also
# inside it - the page shows a day, not everything ever matched.
r_old = mod.start_run(conn, NOW - 3 * DAY)
mod.save(conn, r_old, {"Rust": [story(quiet, ["Rust"], score=9.9)]},
         NOW - 3 * DAY)
eq("a run outside the window cannot raise today's score",
   mod.day_matches(conn, NOW - HOUR, NOW + 6 * HOUR)["Rust"][0]["score"], 0.42)


# -- run_matches: the read-back a notification sends ------------------------

# The page shows a day; a message shows a run. Same row shape, different
# window - and a different score, because a run reports what *it* scored the
# story at rather than the best any run managed today.
this_run = mod.run_matches(conn, r2)

eq("run_matches sees only the groups that run matched", set(this_run), {"ESP32"})
eq("one row per story per group", len(this_run["ESP32"]), 1)
eq("the row carries that run's own score, not the day's best",
   this_run["ESP32"][0]["score"], 0.77)
eq("the row shape is the one the page already renders",
   set(this_run["ESP32"][0]), set(day["ESP32"][0]))
eq("the accumulated sources travel with it",
   set(this_run["ESP32"][0]["sources"]), {"hn", "lobsters", "genk"})
eq("a run id nothing was saved under is empty, not an error",
   mod.run_matches(conn, "20990101T000000Z"), {})


# -- the seen-set ----------------------------------------------------------

keys = [dedup_key(esp), dedup_key(quiet)]
eq("nothing is reported before anything is sent",
   set(mod.unreported(conn, keys, "telegram")), set(keys))

mod.mark_reported(conn, [dedup_key(esp)], "telegram", NOW)
eq("a sent story drops out of the channel's unreported list",
   mod.unreported(conn, keys, "telegram"), [dedup_key(quiet)])
eq("another channel is untouched by it",
   set(mod.unreported(conn, keys, "discord")), set(keys))

mod.mark_reported(conn, [dedup_key(esp)], "telegram", NOW + HOUR)
eq("marking the same story twice writes one row", counts(conn, "reported"), 1)
eq("unreported on an empty key list is empty",
   mod.unreported(conn, [], "telegram"), [])


# -- finish_run ------------------------------------------------------------

mod.finish_run(conn, r1, NOW + HOUR, items_fetched=597, items_matched=209,
               errors=[("r_embedded", "Name or service not known")])
row = conn.execute("SELECT * FROM runs WHERE run_id=?", (r1,)).fetchone()
eq("finish_run records what the cycle fetched", row["items_fetched"], 597)
eq("finish_run records what survived the filter", row["items_matched"], 209)
check("the failing sources are recorded as JSON",
      "r_embedded" in (row["errors"] or ""), row["errors"])
eq("finish_run stamps the end", row["finished_at"], mod.to_db(NOW + HOUR))
conn.close()


# -- retention -------------------------------------------------------------

root = data_dir()
conn = mod.open_db(root)
days = root / "days"
days.mkdir(parents=True, exist_ok=True)
(days / "2026-09-05.html").write_text("today", encoding="utf-8")
(days / "2026-07-01.html").write_text("ancient", encoding="utf-8")

fresh = item("Fresh story", "https://example.com/fresh", "hn")
stale = item("Stale story", "https://example.com/stale", "hn")
r_now = mod.start_run(conn, NOW)
mod.save(conn, r_now, {"ESP32": [story(fresh, ["ESP32"])]}, NOW)
r_then = mod.start_run(conn, NOW - 60 * DAY)
mod.save(conn, r_then, {"ESP32": [story(stale, ["ESP32"])]}, NOW - 60 * DAY)
mod.mark_reported(conn, [dedup_key(stale)], "telegram", NOW - 60 * DAY)

eq("retention_days 0 keeps everything - rows",
   mod.prune(conn, root, 0, NOW), (0, 0))
eq("retention_days 0 keeps everything - items", counts(conn, "items"), 2)
check("retention_days 0 keeps every day file",
      (days / "2026-07-01.html").is_file())

rows, files = mod.prune(conn, root, 30, NOW)
check("prune reports what it deleted", rows > 0 and files == 1,
      "rows={} files={}".format(rows, files))
eq("the story past the window is gone", counts(conn, "items"), 1)
eq("its sources go with it", counts(conn, "item_sources"), 1)
eq("its matches go with it", counts(conn, "matches"), 1)
eq("its seen-set entry goes with it", counts(conn, "reported"), 0)
eq("the run past the window is gone", counts(conn, "runs"), 1)
check("the day file past the window is deleted",
      not (days / "2026-07-01.html").exists())
check("the current day file survives", (days / "2026-09-05.html").is_file())
eq("the story inside the window survives",
   conn.execute("SELECT title FROM items").fetchone()["title"], "Fresh story")
conn.close()


# -- backup: a copy of the store, outside the served directory --------------

root = data_dir()
conn = mod.open_db(root)
backups = root.parent / "backups{}".format(COUNTER[0])
kept = item("Backed up", "https://example.com/b", "hn")
run = mod.start_run(conn, NOW)
mod.save(conn, run, {"ESP32": [story(kept, ["ESP32"])]}, NOW)

path, removed = mod.backup(conn, backups, NOW, 7)
check("backup writes a file", path is not None and path.is_file(), repr(path))
eq("named for the day it covers, so the name is the rotation key",
   path.name, "news-2026-09-05.db")
eq("nothing to rotate away on the first day", removed, 0)

# The point of a backup is being openable when the original is not, so this
# reads it as a store rather than comparing bytes.
copy = sqlite3.connect(str(path))
copy.row_factory = sqlite3.Row
eq("the copy is a real store at the same schema version",
   copy.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
eq("...carrying the row that was in the original",
   copy.execute("SELECT title FROM items").fetchone()["title"], "Backed up")
copy.close()

# A cycle every thirty minutes must not mean 48 copies of the same day.
before = sorted(p.name for p in backups.glob("*.db"))
path2, removed2 = mod.backup(conn, backups, NOW + HOUR, 7)
eq("a second cycle the same day writes no second file", path2, None)
eq("...and rotates nothing", removed2, 0)
eq("...leaving the directory as it was",
   sorted(p.name for p in backups.glob("*.db")), before)

# Rotation: three days, keep two.
mod.backup(conn, backups, NOW + DAY, 2)
_, removed3 = mod.backup(conn, backups, NOW + 2 * DAY, 2)
eq("keeping 2 over 3 days drops exactly one", removed3, 1)
eq("...and the two newest are what is left",
   sorted(p.name for p in backups.glob("*.db")),
   ["news-2026-09-06.db", "news-2026-09-07.db"])

# `keep: 0` is the off switch, and it must not delete what is already there.
off = root.parent / "backups-off{}".format(COUNTER[0])
eq("keep 0 backs nothing up", mod.backup(conn, off, NOW, 0), (None, 0))
check("...and creates no directory to do it", not off.exists())
eq("keep 0 against an existing directory still writes nothing",
   mod.backup(conn, backups, NOW + 3 * DAY, 0), (None, 0))
eq("...and deletes nothing either", len(list(backups.glob("*.db"))), 2)
conn.close()


# -- a store written by a newer version is refused, never downgraded --------

root = data_dir()
conn = mod.open_db(root)
conn.execute("PRAGMA user_version = {}".format(mod.SCHEMA_VERSION + 1))
conn.commit()
conn.close()
try:
    mod.open_db(root).close()
    check("a store from a newer schema is refused", False, "open_db returned")
except mod.StoreError:
    check("a store from a newer schema is refused", True)
except sqlite3.Error as exc:
    check("a store from a newer schema is refused", False,
          "raised sqlite3.Error instead: {}".format(exc))


# -- a store from an older schema is refused too, until someone migrates it --

# `SCHEMA_VERSION` is 1, so `0 < version < SCHEMA_VERSION` is the empty set and
# this branch cannot be reached with the real constant. Raising it here is the
# only way to exercise the case the day it becomes reachable - which is the day
# somebody bumps the constant and expects `open_db` to do something about it.
root = data_dir()
mod.open_db(root).close()          # a real store at the current version
real = mod.SCHEMA_VERSION
try:
    mod.SCHEMA_VERSION = real + 1  # as if this build had moved on
    try:
        mod.open_db(root).close()
        check("a store from an older schema is refused, not silently used",
              False, "open_db returned a connection at version {}".format(real))
    except mod.StoreError as exc:
        check("a store from an older schema is refused, not silently used", True)
        text = str(exc)
        check("...and the message names both versions",
              str(real) in text and str(real + 1) in text, text)
finally:
    mod.SCHEMA_VERSION = real

# The two paths that must stay open: a fresh file, and one already at the
# current version.
fresh = data_dir()
conn = mod.open_db(fresh)
eq("a fresh store is still created at the current version",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
conn.close()
conn = mod.open_db(fresh)
eq("reopening a current store still works",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
conn.close()


# -- v1 -> v2: the two summary columns, added without touching a row --------

# A homelab that has been collecting since P4 has a v1 store full of stories,
# and there is nothing in it worth throwing away for two nullable columns.
old = data_dir()
old.mkdir(parents=True, exist_ok=True)
raw = sqlite3.connect(str(old / mod.DB_NAME))
raw.executescript("""
CREATE TABLE items (
    dedup_key     TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    url           TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    published_at  TEXT
);
CREATE TABLE item_sources (dedup_key TEXT, source_id TEXT,
                           PRIMARY KEY (dedup_key, source_id));
CREATE TABLE matches (dedup_key TEXT, group_name TEXT, score REAL,
                      run_id TEXT, PRIMARY KEY (dedup_key, group_name, run_id));
CREATE TABLE reported (dedup_key TEXT, channel TEXT, reported_at TEXT,
                       PRIMARY KEY (dedup_key, channel));
CREATE TABLE runs (run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT,
                   items_fetched INTEGER, items_matched INTEGER, errors TEXT);
""")
raw.execute("INSERT INTO items (dedup_key, title, url, canonical_url,"
            " first_seen_at, published_at) VALUES ('old', 'Yesterday',"
            " 'https://e.invalid/o', 'https://e.invalid/o', ?, NULL)",
            (mod.to_db(NOW - DAY),))
raw.execute("PRAGMA user_version = 1")
raw.commit()
raw.close()

conn = mod.open_db(old)
eq("a v1 store is migrated rather than refused",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
eq("...and the rows it held are still there",
   conn.execute("SELECT title FROM items").fetchone()[0], "Yesterday")
eq("...with no summary yet, which is what 'not asked' means",
   conn.execute("SELECT ai_summary FROM items").fetchone()[0], None)
conn.close()
conn = mod.open_db(old)
eq("reopening a migrated store is a no-op",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
conn.close()


# -- v2 -> v3: the seen-set survives the rekey ------------------------------

# v0.2.10 moved `dedup_key` off the canonical url and onto the normalised
# title. Every key in a v2 store is therefore stale, and without this migration
# the first cycle after the upgrade would look at a full day of already-sent
# stories, find none of their new keys in `reported`, and push the lot again -
# one message each, now that a story is its own message.
old2 = data_dir()
old2.mkdir(parents=True, exist_ok=True)
raw = sqlite3.connect(str(old2 / mod.DB_NAME))
raw.executescript("""
CREATE TABLE items (
    dedup_key     TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    url           TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    published_at  TEXT,
    excerpt       TEXT,
    ai_summary    TEXT
);
CREATE TABLE item_sources (dedup_key TEXT, source_id TEXT,
                           PRIMARY KEY (dedup_key, source_id));
CREATE TABLE matches (dedup_key TEXT, group_name TEXT, score REAL,
                      run_id TEXT, PRIMARY KEY (dedup_key, group_name, run_id));
CREATE TABLE reported (dedup_key TEXT, channel TEXT, reported_at TEXT,
                       PRIMARY KEY (dedup_key, channel));
CREATE TABLE runs (run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT,
                   items_fetched INTEGER, items_matched INTEGER, errors TEXT);
""")
SENT = "Anthropic says Yemen group used Claude in missile development"
UNSENT = "ESP32-C5 Pico board follows the Raspberry Pi Pico form factor"
for key, title in (("url-key-1", SENT), ("url-key-2", UNSENT)):
    raw.execute("INSERT INTO items (dedup_key, title, url, canonical_url,"
                " first_seen_at, published_at) VALUES (?, ?, ?, ?, ?, NULL)",
                (key, title, "https://e.invalid/" + key,
                 "https://e.invalid/" + key, mod.to_db(NOW - HOUR)))
raw.execute("INSERT INTO reported VALUES ('url-key-1', 'telegram', ?)",
            (mod.to_db(NOW - HOUR),))
raw.execute("PRAGMA user_version = 2")
raw.commit()
raw.close()

conn = mod.open_db(old2)
eq("a v2 store is migrated rather than refused",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
eq("a story already sent is not offered again under its new key",
   mod.unreported(conn, [key_for_title(SENT)], "telegram"), [])
eq("a story that was never sent is still unreported",
   mod.unreported(conn, [key_for_title(UNSENT)], "telegram"),
   [key_for_title(UNSENT)])
eq("the other channel is untouched - it never saw the story either",
   mod.unreported(conn, [key_for_title(SENT)], "discord"),
   [key_for_title(SENT)])
eq("the old row is kept, not rewritten - it ages out with retention",
   counts(conn, "items"), 2)
conn.close()
conn = mod.open_db(old2)
eq("reopening a rekeyed store is a no-op",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
eq("...and does not double-write the seed",
   counts(conn, "reported"), 2)
conn.close()


# -- v3 -> v4: the same rekey, for the widened byline strip -----------------

# v0.2.11 widened `_PUBLISHER_SUFFIX` so a byline containing a dash, or longer
# than 40 characters, is stripped like every other. That changes `title_key()`,
# so a v3 key for such a headline is stale in exactly the way a v2 url key was -
# and the seen-set has to be carried across again or the store re-pushes.
old3 = data_dir()
old3.mkdir(parents=True, exist_ok=True)
raw = sqlite3.connect(str(old3 / mod.DB_NAME))
raw.executescript(mod.SCHEMA)
# A byline v3 could not strip: `How-To Geek` holds a dash, so the v3 key was
# the digest of the headline WITH the byline still on it.
DASHED = "5 ESP32 projects that make everyday routines feel a little more magical - How-To Geek"
stale = hashlib.sha1(
    ("t:" + "5 esp32 projects that make everyday routines feel a little more "
     "magical how to geek").encode("utf-8")).hexdigest()
raw.execute("INSERT INTO items (dedup_key, title, url, canonical_url,"
            " first_seen_at, published_at) VALUES (?, ?, ?, ?, ?, NULL)",
            (stale, DASHED, "https://e.invalid/d", "https://e.invalid/d",
             mod.to_db(NOW - HOUR)))
raw.execute("INSERT INTO reported VALUES (?, 'telegram', ?)",
            (stale, mod.to_db(NOW - HOUR)))
raw.execute("PRAGMA user_version = 3")
raw.commit()
raw.close()

check("the v3 key really is stale under this build", stale != key_for_title(DASHED))
conn = mod.open_db(old3)
eq("a v3 store is migrated rather than refused",
   conn.execute("PRAGMA user_version").fetchone()[0], mod.SCHEMA_VERSION)
eq("the story is not offered again under its newly stripped key",
   mod.unreported(conn, [key_for_title(DASHED)], "telegram"), [])
conn.close()


# -- the excerpt, and the summary written once per story --------------------

root = data_dir()
conn = mod.open_db(root)
run = mod.start_run(conn, NOW)

with_text = new_item("With a teaser", "https://e.invalid/1", "hn", NOW,
                     excerpt="The source's own description.")
without = new_item("No teaser", "https://e.invalid/2", "hn", NOW)
mod.save(conn, run, {"ESP32": [story(with_text, ["ESP32"], score=0.9),
                               story(without, ["ESP32"], score=0.8)]}, NOW)

rows = {r["dedup_key"]: r for r in mod.run_matches(conn, run)["ESP32"]}
k1, k2 = dedup_key(with_text), dedup_key(without)
eq("the feed's description survives into the row",
   rows[k1]["excerpt"], "The source's own description.")
eq("a story without one carries an empty string, never None",
   rows[k2]["excerpt"], "")
eq("no summary yet reads as an empty string on the row",
   rows[k1]["ai_summary"], "")

# A second source carrying the same story may be the one with a description.
later = new_item("No teaser", "https://e.invalid/2", "lobsters", NOW,
                 excerpt="Found on the second sighting.")
mod.save(conn, run, {"ESP32": [story(later, ["ESP32"], score=0.8)]}, NOW)
rows = {r["dedup_key"]: r for r in mod.run_matches(conn, run)["ESP32"]}
eq("an excerpt arriving late fills an empty one",
   rows[k2]["excerpt"], "Found on the second sighting.")

blank = new_item("With a teaser", "https://e.invalid/1", "lobsters", NOW)
mod.save(conn, run, {"ESP32": [story(blank, ["ESP32"], score=0.9)]}, NOW)
rows = {r["dedup_key"]: r for r in mod.run_matches(conn, run)["ESP32"]}
eq("...but an empty one never overwrites a real one",
   rows[k1]["excerpt"], "The source's own description.")

eq("every story starts unsummarised, in the caller's order",
   mod.unsummarised(conn, [k1, k2]), [k1, k2])
eq("no keys is no query", mod.unsummarised(conn, []), [])

eq("save_summaries reports what it wrote",
   mod.save_summaries(conn, {k1: "Câu tóm tắt.", k2: ""}), 2)
eq("a summarised story is not asked about again",
   mod.unsummarised(conn, [k1, k2]), [])

rows = {r["dedup_key"]: r for r in mod.run_matches(conn, run)["ESP32"]}
eq("the sentence is on the row the page and the senders read",
   rows[k1]["ai_summary"], "Câu tóm tắt.")
eq("a story the model said nothing about reads as empty, not None",
   rows[k2]["ai_summary"], "")

# The one that would otherwise cost a completion every thirty minutes forever.
eq("an empty answer still counts as asked",
   mod.unsummarised(conn, [k2]), [])
eq("writing nothing writes nothing", mod.save_summaries(conn, {}), 0)
conn.close()


# --- reported_titles: what a channel was told, by the source that said it ---

conn = mod.open_db(tempfile.mkdtemp(prefix="news-radar-store-"))
run = mod.start_run(conn, NOW)
pair = [new_item("Kimi K3.2 Flash (moonshotai)", "https://e.invalid/k", "vakati", NOW),
        new_item("Kimi beats a benchmark", "https://e.invalid/n", "hn", NOW),
        new_item("Hy4.1 flash", "https://e.invalid/h", "models_dev", NOW)]
mod.save(conn, run, {"R": [Story(item=i, source_ids=(i.source_id,), labels=("R",),
                                 published_at=NOW, score=0.5) for i in pair]}, NOW)
trackers = ["vakati", "models_dev"]
eq("nothing sent, nothing told", mod.reported_titles(conn, "telegram", trackers), [])
mod.mark_reported(conn, [dedup_key(pair[0]), dedup_key(pair[1])], "telegram", NOW)
eq("only what this channel was sent, and only from the named sources",
   mod.reported_titles(conn, "telegram", trackers), ["Kimi K3.2 Flash (moonshotai)"])
eq("another channel was told nothing",
   mod.reported_titles(conn, "discord", trackers), [])
eq("no source is no query", mod.reported_titles(conn, "telegram", []), [])
conn.close()


# --------------------------------------------------------------------------

if FAILURES:
    print("FAIL - {} check(s):".format(len(FAILURES)))
    for f in FAILURES:
        print("  - {}".format(f))
    sys.exit(1)

print("OK")
