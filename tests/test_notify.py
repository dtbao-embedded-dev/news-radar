#!/usr/bin/env python3
"""Checks for src/news_radar/notify/ - plain asserts, no test framework.

    python tests/test_notify.py

Standard library only, and it never leaves the machine: a local http.server
plays the bot API and the webhook, including the answers that must not be
retried. `build()` is pure on both channels, so every escaping and splitting
rule is checked without a socket at all.
"""

from __future__ import annotations

import datetime as dt
import http.server
import json
import pathlib
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from news_radar import notify, render  # noqa: E402
from news_radar.fetch.http import Fetcher  # noqa: E402
from news_radar.notify import discord, telegram  # noqa: E402

FAILURES = []
HITS = {}
BODIES = {}

VN = dt.timezone(dt.timedelta(hours=7))
WHEN = dt.datetime(2026, 9, 6, 2, 30, tzinfo=dt.timezone.utc)  # 09:30 in +07:00


def check(name, condition, detail=""):
    if not condition:
        FAILURES.append("{}{}".format(name, ": " + detail if detail else ""))


def eq(name, got, want):
    check(name, got == want, "got {!r}, want {!r}".format(got, want))


def row(title, key, url="https://example.com/a", sources=("hn",),
        published_at=None, ai_summary=""):
    """The shape `store.run_matches()` hands back, and nothing more."""
    return {"dedup_key": key, "title": title, "url": url,
            "canonical_url": url, "score": 0.9, "published_at": published_at,
            "first_seen_at": None, "sources": sources, "excerpt": "",
            "ai_summary": ai_summary}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        path = self.path
        HITS[path] = HITS.get(path, 0) + 1
        BODIES.setdefault(path, []).append(json.loads(self.rfile.read(
            int(self.headers.get("Content-Length") or 0))))

        if "bad" in path:
            self._reply(400, b'{"message":"Invalid Webhook Token","code":50027}')
            return
        if "flaky" in path and HITS[path] > 1:
            self._reply(400, b'{"ok":false,"description":"too many entities"}')
            return
        if path.startswith("/webhook"):
            # Discord answers a webhook with 204 and no body at all - not the
            # 200 + JSON the bot API sends.
            self.send_response(204)
            self.end_headers()
            return
        self._reply(200, b'{"ok":true}')

    def _reply(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
PORT = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()

telegram.API = "http://127.0.0.1:{}/bot{{token}}/sendMessage".format(PORT)

UA = "news-radar/9.9.9 (+https://news.dtbao.org)"
fetcher = Fetcher(user_agent=UA, timeout_s=5, max_retries=1, backoff_s=0.01,
                  interval_ms=0)


# --- pick: the group order, and the seen-set diff --------------------------

# The store returns a mapping; the keyword file fixes the order. Rendering the
# mapping's own order would shuffle the sections between runs.
BY_LABEL = {"Rust": [row("R1", "r1"), row("R2", "r2")],
            "ESP32": [row("E1", "e1")],
            "Quiet": []}
LABELS = ["ESP32", "Rust", "Quiet", "Never"]

picked = notify.pick(BY_LABEL, LABELS)
eq("the keyword file's order wins, not the mapping's",
   [label for label, _ in picked], ["ESP32", "Rust"])
eq("a group with nothing in it is dropped, not sent empty",
   [label for label, _ in picked], ["ESP32", "Rust"])
eq("every row of a kept group travels", len(picked[1][1]), 2)

# The diff. `keys` is what the seen-set said is still unsent on this channel.
diffed = notify.pick(BY_LABEL, LABELS, {"r2"})
eq("only the unsent stories survive the diff",
   [(label, [r["dedup_key"] for r in rows]) for label, rows in diffed],
   [("Rust", ["r2"])])
eq("a group emptied by the diff disappears with it", len(diffed), 1)
eq("nothing unsent means nothing at all - not an empty message",
   notify.pick(BY_LABEL, LABELS, set()), [])
eq("an empty key set is not the same as no diff at all",
   len(notify.pick(BY_LABEL, LABELS, None)), 2)


# --- one story, one appearance in a message -------------------------------

# Reported from a real Telegram message on 2026-09-07: the Nvidia/Hugging Face
# story matched both `AI` and `AI Repos`, so it arrived twice in one message -
# same headline, same link, same AI sentence, same timestamp. The store is
# right to hold a row per (story, group); a linear message is the wrong place
# to print both.
SHARED = row("NVIDIA Acquires Hugging Face for $13 Billion", "shared",
             url="https://example.com/hf")
BOTH = {
    "AI": [row("Nvidia buys the home shelf of Open AI", "ai1"), SHARED],
    "AI Repos": [SHARED, row("Show HN: an agent runtime", "repo1")],
    "ESP32": [row("A retro clock on an ESP32", "esp1")],
}
ORDER = ["ESP32", "AI", "AI Repos"]

deduped = notify.pick(BOTH, ORDER)
flat = [(label, [r["dedup_key"] for r in rows]) for label, rows in deduped]
eq("a story matching two groups is sent once, under the first group that claims it",
   flat, [("ESP32", ["esp1"]), ("AI", ["ai1", "shared"]),
          ("AI Repos", ["repo1"])])
eq("no key appears twice across the whole message",
   len([k for _, ks in flat for k in ks]),
   len({k for _, ks in flat for k in ks}))
check("the group that lost the duplicate keeps its own stories",
      ["repo1"] == flat[2][1], flat)

# The operator decides which group wins, by ordering `frequency_words.txt` -
# there is no scoring tiebreak to reason about.
reversed_order = notify.pick(BOTH, ["AI Repos", "AI", "ESP32"])
eq("reversing the group order moves the story with it",
   [(l, [r["dedup_key"] for r in rs]) for l, rs in reversed_order],
   [("AI Repos", ["shared", "repo1"]), ("AI", ["ai1"]),
    ("ESP32", ["esp1"])])

# A group emptied by the dedup disappears, like one emptied by the diff.
only_shared = notify.pick({"AI": [SHARED], "AI Repos": [SHARED]},
                          ["AI", "AI Repos"])
eq("a group whose every story was a duplicate is dropped entirely",
   [l for l, _ in only_shared], ["AI"])

# The dedup runs after the seen-set diff, not before: a story excluded by the
# diff must not consume the slot its duplicate would have used.
diffed_dupe = notify.pick(BOTH, ORDER, {"shared", "repo1"})
eq("the diff still decides what is eligible at all",
   [(l, [r["dedup_key"] for r in rs]) for l, rs in diffed_dupe],
   [("AI", ["shared"]), ("AI Repos", ["repo1"])])

# And it reaches both channels, because both build from pick().
tg_once = telegram.build(deduped, VN)
dc_once = discord.build(deduped, VN)
for name, chunks in (("telegram", tg_once), ("discord", dc_once)):
    text = "\n".join(t for t, _ in chunks)
    eq("{}: the shared headline appears exactly once".format(name),
       text.count("Hugging Face"), 1)
    keys = [k for _, ks in chunks for k in ks]
    eq("{}: and its key is carried exactly once".format(name),
       keys.count("shared"), 1)

# Four stories across three groups, so four messages on either channel.
for name, built in (("telegram", tg_once), ("discord", dc_once)):
    eq("{}: one message per story".format(name), len(built), 4)
    eq("{}: one key per message".format(name),
       [len(ks) for _, ks in built], [1, 1, 1, 1])
    check("{}: every message names its own group".format(name),
          all(any(label in text for label in ORDER) for text, _ in built),
          repr([t for t, _ in built]))


# --- cluster: one event, one message ---------------------------------------

# Nine real headlines from 2026-09-13/14, all of them the same announcement.
# The exact-headline key makes nine stories of these; a phone should get one.
BRICS = [
    "China's Xi proposes BRICS 'open-source AI zone'",
    "Xi Jinping Proposes BRICS Open Source AI Zone at Summit",
    "Xi Jinping Pushes Open Source AI Plan At BRICS Summit In Delhi",
    "Xi proposes BRICS ‘open-source AI zone’ - macaubusiness.com",
    "China Proposes Open-Source AI Platform For BRICS At Summit",
    "Xi Jinping proposes BRICS to create an \"open-source AI zone\"",
]
OTHER = [
    "ESP32-C6 board adds Thread and Zigbee to a familiar footprint",
    "Anthropic researcher quits, calls AI an existential threat to humanity",
]
mixed = [row(t, "b%d" % i) for i, t in enumerate(BRICS)]
mixed += [row(t, "o%d" % i) for i, t in enumerate(OTHER)]

clustered = notify.cluster(mixed)
eq("nine write-ups of one announcement become one cluster",
   [len(c) for c in clustered], [len(BRICS), 1, 1])
eq("the cluster is represented by the first (best-scoring) member",
   clustered[0][0]["dedup_key"], "b0")
eq("unrelated headlines are left alone",
   [c[0]["dedup_key"] for c in clustered[1:]], ["o0", "o1"])

# A short headline must not cluster on one accidental shared word.
shorts = [row("Claude 4 ships", "s1"), row("Gemini 4 ships", "s2")]
eq("two short headlines sharing one word stay apart",
   [len(c) for c in notify.cluster(shorts)], [1, 1])

# --- cluster with vectors: what the word overlap cannot see ----------------

# Real pair from 2026-10-07: one event, 0.42 Jaccard (under the 0.5 floor),
# about 0.86 cosine under all-MiniLM-L6-v2. The words cannot join these; a
# model that reads them can. The vectors below are hand-made stand-ins.
PARAPHRASE = [row("Meta and Microsoft Limit Employee Use of Claude AI Tools", "p0"),
              row("Meta and Microsoft take steps to reduce employee usage of Claude AI", "p1"),
              row("ESP32-C3 Adblock", "p2")]
ALIKE = {"p0": [1.0, 0.0], "p1": [0.8, 0.6], "p2": [0.0, 1.0]}   # p0.p1 = 0.8

eq("without vectors a paraphrase is two events",
   [len(c) for c in notify.cluster(PARAPHRASE)], [1, 1, 1])
eq("a vector pair at or above the threshold is one event",
   [len(c) for c in notify.cluster(PARAPHRASE, ALIKE, 0.75)], [2, 1])
eq("below the threshold it is still two",
   [len(c) for c in notify.cluster(PARAPHRASE, ALIKE, 0.85)], [1, 1, 1])

# Vectors only ever add a link. A row the endpoint did not answer for falls
# back to the words, so a half-answered batch clusters no worse than before.
eq("the word overlap still clusters when no vector is present",
   [len(c) for c in notify.cluster(mixed, {"b0": [1.0, 0.0]}, 0.75)],
   [len(BRICS), 1, 1])
eq("a row with no vector is compared on words alone",
   [len(c) for c in notify.cluster(PARAPHRASE, {"p0": [1.0, 0.0]}, 0.75)],
   [1, 1, 1])

eq("pick() hands the vectors to cluster()",
   [r["dedup_key"] for _, rs in notify.pick({"AI": PARAPHRASE}, ["AI"], None,
                                            vectors=ALIKE, threshold=0.75)
    for r in rs], ["p0", "p2"])

# --- pick: a clustered event is sent once, and stays sent -------------------

EVENT = {"AI": mixed}
sent_all = notify.pick(EVENT, ["AI"], None)
eq("the group sends one message per event, not per write-up",
   [r["dedup_key"] for _, rs in sent_all for r in rs], ["b0", "o0", "o1"])

# The rule that matters: eligibility is the whole cluster, not its
# representative. `b0` has gone out, so the event is done - promoting `b1`
# because it happens to be unsent is how one announcement became 21 messages.
tail_unsent = {"b1", "b2", "b3", "b4", "b5", "o0", "o1"}
eq("an event whose representative was sent does not return under a sibling",
   [r["dedup_key"] for _, rs in notify.pick(EVENT, ["AI"], tail_unsent)
    for r in rs], ["o0", "o1"])

# And the cap counts events, because clustering runs first: at @2 the BRICS
# cluster takes one slot rather than all six.
eq("the cap buys events, not write-ups",
   [r["dedup_key"] for _, rs in notify.pick(EVENT, ["AI"], None, {"AI": 2})
    for r in rs], ["b0", "o0"])


# --- pick: a tracker's entries are never one event --------------------------

# Real entries of the Opper feed, 2026-12-21. Two models of one vendor share
# most of a five-word title, so the word rule alone calls these one event and
# Sonnet was never sent. The cosine rule did the same to GPT-6.2 Cyber (0.805
# against GPT-Ada); the vectors below are stand-ins at 1.0.
RELEASES = [row("Claude Opus 5.6 \u2014 Anthropic", "opus"),
            row("Claude Sonnet 5.6 \u2014 Anthropic", "sonnet"),
            row("GPT-Ada \u2014 OpenAI", "ada"),
            row("GPT-6.2 Cyber \u2014 OpenAI", "cyber")]
SAME = {"ada": [1.0, 0.0], "cyber": [1.0, 0.0]}


def released(**kwargs):
    return [r["dedup_key"] for _, rs in notify.pick(
        {"Releases": RELEASES}, ["Releases"], vectors=SAME, threshold=0.75,
        **kwargs) for r in rs]


eq("clustering swallows two of four releases when the group is not a tracker",
   released(), ["opus", "ada"])
eq("a tracker group sends every model",
   released(trackers={"Releases": ()}), ["opus", "sonnet", "ada", "cyber"])
eq("an unsent sibling still goes out after the first one was sent",
   released(trackers={"Releases": ()}, keys={"sonnet", "cyber"}),
   ["sonnet", "cyber"])
eq("the cap then counts models",
   released(trackers={"Releases": ()}, caps={"Releases": 3}),
   ["opus", "sonnet", "ada"])
eq("another group in the same message still clusters",
   [r["dedup_key"] for _, rs in notify.pick(
       {"Releases": RELEASES, "AI": mixed}, ["Releases", "AI"],
       trackers={"Releases": ()}) for r in rs],
   ["opus", "sonnet", "ada", "cyber", "b0", "o0", "o1"])


# --- pick: one model listed by several trackers is one message -------------

LISTED = {"R": [row("Kimi K3.2 Flash \u2014 Moonshot", "k-opper"),
                row("Kimi K3.2 Flash (moonshotai)", "k-vakati"),
                row("Hy4.1 flash (tencent)", "h-vakati"),
                row("Hy4.1 flash", "h-dev")]}


def listed(keys=None, sent=(), caps=None):
    return [r["dedup_key"] for _, rs in notify.pick(
        LISTED, ["R"], keys, caps, trackers={"R": sent}) for r in rs]


eq("three spellings, one message per model, the best row of each",
   listed(), ["k-opper", "h-vakati"])
eq("a second tracker listing a model already sent says nothing",
   listed(keys={"k-vakati", "h-vakati", "h-dev"}), ["h-vakati"])
# The first listing can leave the age window while the second is still in it,
# so the row that was sent is not always there to be compared with.
eq("...even when the row that was sent is no longer in the window",
   listed(keys={"k-opper", "k-vakati", "h-vakati", "h-dev"},
          sent={"kimik32flash"}), ["h-vakati"])
eq("a model already sent still spends its slot",
   listed(keys={"k-vakati", "h-vakati", "h-dev"}, caps={"R": 1}), [])
eq("report.mode current re-sends, sent names or not",
   listed(keys=None, sent={"kimik32flash"}), ["k-opper", "h-vakati"])


# --- pick: @n is the day's budget, not the cycle's -------------------------

# The rows arrive best-first, so the cap is the day's top n. What makes it a
# budget rather than a page size is that it is spent BEFORE the seen-set diff:
# a story already sent still sits in the slice and still holds its slot, or a
# 30-minute cycle would hand out n fresh stories every run and `@12` would mean
# 576 a day.
DAY = {"AI": [row("best", "d1"), row("second", "d2"), row("third", "d3"),
               row("fourth", "d4")]}
CAPS = {"AI": 2}

capped = notify.pick(DAY, ["AI"], None, CAPS)
eq("the cap keeps the day's top n and drops the tail",
   [r["dedup_key"] for _, rs in capped for r in rs], ["d1", "d2"])

# The whole point: d1 and d2 have been sent, so the budget is gone and the
# unsent d3 waits rather than topping the cap up to two again.
spent = notify.pick(DAY, ["AI"], {"d3", "d4"}, CAPS)
eq("a story already sent still spends its slot", spent, [])

# And one still inside the cap is sent exactly once more.
partial = notify.pick(DAY, ["AI"], {"d2", "d3"}, CAPS)
eq("only the unsent half of the slice travels",
   [r["dedup_key"] for _, rs in partial for r in rs], ["d2"])

# No cap, or a cap of 0, is unlimited - `report.max_per_group: 0` is the
# shipped default and must not silently mute every group.
eq("a missing cap does not truncate",
   len(notify.pick(DAY, ["AI"], None)[0][1]), 4)
eq("a cap of 0 means unlimited, not nothing",
   len(notify.pick(DAY, ["AI"], None, {"AI": 0})[0][1]), 4)


# --- one story, one message -----------------------------------------------

# A group used to travel as one message with a bullet per story. It is now one
# message per story, each carrying its own header: a phone shows a story at a
# glance, and a reply or a forward is about that story rather than about a
# wall of ten.
one = notify.messages([("A", [("a1", "k1"), ("a2", "k2")]),
                       ("B", [("b1", "k3")])], 4000)
eq("three stories make three messages", len(one), 3)
eq("each message carries exactly one key",
   [ks for _, ks in one], [("k1",), ("k2",), ("k3",)])
check("every message carries its own group header",
      [t.split("\n")[0] for t, _ in one] == ["A", "A", "B"],
      repr([t for t, _ in one]))
eq("group order is preserved", [t.split("\n")[1] for t, _ in one],
   ["a1", "a2", "b1"])

# A story longer than the channel budget is clipped, never split: half a
# headline with no link is worse than a shortened one.
huge = notify.messages([("HEADER", [("x" * 4000, "k1")])], 120)
eq("an oversized story is still one message", len(huge), 1)
check("...and fits the limit", len(huge[0][0]) <= 120, str(len(huge[0][0])))
check("...and keeps its header", huge[0][0].startswith("HEADER"))
eq("...and keeps its key", huge[0][1], ("k1",))

# The page prints "Security - 0 item(s)" because a reader is looking for the
# keyword that went quiet. A push notification saying nothing happened is spam.
eq("an empty group contributes nothing",
   notify.messages([("Quiet", [])], 4000), [])
eq("nothing at all sends nothing", notify.messages([], 4000), [])

check("the gap between two sends is under telegram's 20/minute group limit",
      notify.NOTIFY_INTERVAL_MS >= 3000, str(notify.NOTIFY_INTERVAL_MS))

eq("a short title is left alone", notify.clip("short"), "short")
long_title = "x" * 500
clipped = notify.clip(long_title)
eq("a long title is clipped to the cap", len(clipped), notify.TITLE_MAX)
check("...and says so", clipped.endswith("…"))


# --- telegram: what a feed title may not do to a message ------------------

hostile = telegram.build([("ESP32", [
    row('<script>alert(1)</script> & "quotes"', "k1")])])
text = hostile[0][0]
check("a tag in a title is escaped", "&lt;script&gt;" in text, text)
check("no raw tag survives", "<script>" not in text, text)
check("an ampersand is escaped, or Telegram drops the whole message",
      "&amp;" in text, text)
check("the group label is a bold tag", text.startswith("<b>ESP32</b>"), text)
check("the link is a real anchor", '<a href="https://example.com/a">' in text)

quoted = telegram.build([("G", [row("t", "k", url='https://x/?a="b"')])])[0][0]
check("a quote in a url cannot break out of href",
      '"' not in quoted.split('href="')[1].split('"')[0], quoted)


# --- the message line is the page's line ----------------------------------

# This file used to pin "the sources travel with the story". The page stopped
# rendering source ids in v0.2.1 and started rendering the local time, so those
# assertions are inverted rather than deleted: a message that spells the same
# story differently from the page is a second report, not the same one.
timed = telegram.build([("ESP32", [row("Timed", "k1", published_at=WHEN)])],
                       VN)[0][0]
check("telegram carries the published time, in the configured zone",
      "09:30 06/09" in timed, timed)
check("...and no source id", "<i>hn</i>" not in timed, timed)

undated = telegram.build([("ESP32", [row("Undated", "k2")])], VN)[0][0]
check("telegram is honest when the source gave no timestamp",
      notify.NO_TIME in undated, undated)

dtimed = discord.build([("ESP32", [row("Timed", "k1", published_at=WHEN)])],
                       VN)[0][0]
check("discord carries the same time", "09:30 06/09" in dtimed, dtimed)
check("...and no source id either", "`hn`" not in dtimed, dtimed)
check("discord is honest about a missing timestamp too",
      notify.NO_TIME in discord.build([("G", [row("Undated", "k2")])],
                                      VN)[0][0])

eq("no timestamp is the same dash the page renders",
   notify.stamp(None, VN), "--")
check("the two halves of layer 5 spell a timestamp the same way",
      notify.stamp(WHEN, VN) in render._when(WHEN, VN),
      "{} vs {}".format(notify.stamp(WHEN, VN), render._when(WHEN, VN)))

# The zone is an argument, not a default read off the host: the same moment
# reads two hours apart in Ho Chi Minh and in UTC, and the page is rendered in
# `app.timezone`.
eq("the stamp is rendered in the zone it is given",
   notify.stamp(WHEN, dt.timezone.utc), "02:30 06/09")


# --- telegram: the wire ---------------------------------------------------

groups = [("ESP32", [row("First", "k1"), row("Second", "k2")]),
          ("Rust", [row("Third", "k3")])]

result = telegram.send(fetcher, groups, "TOKEN", "-100123")
eq("three stories are three messages", result.sent, 3)
eq("nothing failed", result.failed, 0)
eq("the accepted keys come back for mark_reported", set(result.keys),
   {"k1", "k2", "k3"})
eq("the result counts stories", result.stories, 3)

sent = BODIES["/botTOKEN/sendMessage"]
body = sent[0]
eq("the chat id is sent as configured", body["chat_id"], "-100123")
eq("HTML is the declared parse mode", body["parse_mode"], "HTML")
eq("link previews are off - a preview would bury the story under a thumbnail",
   body["disable_web_page_preview"], True)
check("each message carries exactly one group heading",
      [("ESP32" in b["text"], "Rust" in b["text"]) for b in sent]
      == [(True, False), (True, False), (False, True)],
      str([b["text"] for b in sent]))

eq("nothing to send posts nothing at all",
   telegram.send(fetcher, [], "TOKEN", "-100123").sent, 0)
eq("...and asks the API nothing", HITS.get("/botTOKEN/sendMessage"), 3)

# A bad token or a bad chat id answers the same way however many times it is
# asked. Retrying it costs the run three requests for one answer.
bad = telegram.send(fetcher, groups, "-bad", "-100123")
eq("a refused channel sends nothing", bad.sent, 0)
eq("a refused channel is recorded as failed", bad.failed, 1)
eq("a refused channel marks no story as reported", bad.keys, ())
eq("a 400 is not retried", HITS.get("/bot-bad/sendMessage"), 1)

# Half a run delivered is still half a run delivered: those stories must not be
# pushed again tomorrow, and the rest must.
many = [("G{}".format(i), [row("x" * 300, "k{}".format(i))]) for i in range(40)]
eq("forty stories are forty messages", len(telegram.build(many)), 40)
partial = telegram.send(fetcher, many, "-flaky", "-100123")
eq("the accepted message still counts", partial.sent, 1)
eq("the refused one is counted too", partial.failed, 1)
check("only the accepted stories come back for marking",
      0 < len(partial.keys) < 40, str(len(partial.keys)))


# --- discord: markdown is a second escaping problem, not the same one -----

WEBHOOK = "http://127.0.0.1:{}/webhook".format(PORT)

hostile_md = discord.build([("ESP32", [
    row("*bold* _under_ [link] `code` ~strike~ |spoil|", "k1")])])
md = hostile_md[0][0]
check("the group label is bold markdown", md.startswith("**ESP32**"), md)
check("a bracket in a title cannot break the link syntax",
      "\\[link\\]" in md, md)
check("an asterisk in a title is escaped", "\\*bold\\*" in md, md)
check("an underscore in a title is escaped", "\\_under\\_" in md, md)
check("a backtick in a title is escaped", "\\`code\\`" in md, md)
check("a tilde in a title is escaped", "\\~strike\\~" in md, md)
check("a pipe in a title is escaped", "\\|spoil\\|" in md, md)
check("the story is a masked link, so the raw url never widens the line",
      "](https://example.com/a)" in md, md)

paren = discord.build([("G", [row("t", "k", url="https://x/a(b)c")])])[0][0]
check("a closing paren in a url is encoded, not left to end the link early",
      "%29" in paren and "(b)" not in paren, paren)

# The two budgets no longer decide how many messages a run makes - one story is
# one message on either channel. What the smaller budget still decides is how
# much of a long AI sentence survives.
same = [("G{}".format(i), [row("x" * 200, "k{}-{}".format(i, j))
                           for j in range(4)]) for i in range(6)]
eq("both channels send one message per story",
   (len(discord.build(same)), len(telegram.build(same))), (24, 24))
check("every discord message is under the webhook limit",
      all(len(text) <= discord.LIMIT for text, _ in discord.build(same)))

dgroups = [("ESP32", [row("First", "k1"), row("Second", "k2")]),
           ("Rust", [row("Third", "k3")])]

dres = discord.send(fetcher, dgroups, WEBHOOK)
eq("three stories are three webhook posts", dres.sent, 3)
eq("nothing failed", dres.failed, 0)
eq("the accepted keys come back for mark_reported", set(dres.keys),
   {"k1", "k2", "k3"})

posts = BODIES["/webhook"]
dbody = posts[0]
check("the payload is a plain content body", "content" in dbody, str(dbody))
check("no embeds - the 6000-character total is easier to overrun than the "
      "per-embed limit", "embeds" not in dbody, str(dbody))
check("each post carries exactly one group heading",
      [("ESP32" in b["content"], "Rust" in b["content"]) for b in posts]
      == [(True, False), (True, False), (False, True)],
      str([b["content"] for b in posts]))

eq("nothing to send posts nothing at all",
   discord.send(fetcher, [], WEBHOOK).sent, 0)
eq("...and asks the webhook nothing", HITS.get("/webhook"), 3)

dbad = discord.send(fetcher, dgroups, WEBHOOK + "-bad")
eq("a revoked webhook sends nothing", dbad.sent, 0)
eq("a revoked webhook is recorded as failed", dbad.failed, 1)
eq("a revoked webhook marks no story as reported", dbad.keys, ())
eq("a 400 is not retried", HITS.get("/webhook-bad"), 1)


# --- alert(): the operational message, not a story ------------------------

# An alert is read by a human at a bad moment. Nothing in it is allowed to be
# eaten by the channel's own formatting - and the two channels lose different
# characters, so neither escaping rule is reused blindly.
ALERT = "news-radar: 2 cycles failed.\n* the site is down (500) _twice_"

ok = telegram.alert(fetcher, ALERT, "tok", "-100")
eq("telegram accepts the alert", ok, True)
eq("...as exactly one message", HITS.get("/bottok/sendMessage"), 1)
body = BODIES["/bottok/sendMessage"][-1]
eq("the alert text is sent verbatim", body["text"], ALERT)
check("no parse_mode, so nothing in the text can break the message",
      "parse_mode" not in body, repr(body))

ok = discord.alert(fetcher, ALERT, WEBHOOK)
eq("discord accepts the alert", ok, True)
content = BODIES["/webhook"][-1]["content"]
check("markdown that would eat the text is escaped", "\\*" in content, content)
check("...and the underscores too", "\\_" in content, content)
check("the words themselves survive", "the site is down (500)" in content,
      content)

bad = telegram.alert(fetcher, ALERT, "tok-bad", "-100")
eq("a refused alert is reported, not raised", bad, False)
bad = discord.alert(fetcher, ALERT, WEBHOOK + "-bad")
eq("a refused discord alert is reported too", bad, False)


server.shutdown()

# -- the AI sentence, under the headline on both channels -------------------

# The page shows title, sentence, time in that order, and a message that spells
# the same story differently from the page is a second report, not the same one.
GIST = "Bản SDK mới vá lỗi USB trên S3."
tg = telegram.build([("ESP32", [row("SDK 5.5", "k1", published_at=WHEN,
                                    ai_summary=GIST)])], VN)[0][0]
check("telegram carries the sentence", GIST in tg, tg)
check("...on its own line, between the title and the time",
      tg.index("SDK 5.5") < tg.index(GIST) < tg.index("09:30 06/09"), tg)
eq("...so one story is three lines", tg.count("\n"), 3)

dc = discord.build([("ESP32", [row("SDK 5.5", "k1", published_at=WHEN,
                                   ai_summary=GIST)])], VN)[0][0]
check("discord carries the same sentence", GIST in dc, dc)
check("...as subtext, which only works at the start of a line",
      "\n-# " in dc, dc)
check("...still before the time", dc.index(GIST) < dc.index("09:30 06/09"), dc)

# `ai.enabled` is false by default, so this is what almost every deployment
# sends and it must be exactly the message this project sent before.
plain_tg = telegram.build([("ESP32", [row("SDK 5.5", "k1",
                                          published_at=WHEN)])], VN)[0][0]
# One newline in the whole chunk, and it is the one after the group header:
# the story is a single line with its time on it, exactly as before P6-4.
eq("no summary means the one-line shape telegram had before",
   plain_tg.count("\n"), 1)
check("...with the time still on the title's line",
      plain_tg.endswith("</a> <i>09:30 06/09</i>"), plain_tg)
check("...and no empty quotes left behind", "“" not in plain_tg, plain_tg)

plain_dc = discord.build([("ESP32", [row("SDK 5.5", "k1",
                                         published_at=WHEN)])], VN)[0][0]
check("...and no stray subtext marker on discord",
      "-# " not in plain_dc, plain_dc)
eq("...which is one line there too", plain_dc.count("\n"), 1)
check("...with its time on that same line",
      plain_dc.endswith(") `09:30 06/09`"), plain_dc)

# The trust boundary, reached from a new direction: this sentence came off
# somebody else's endpoint, and each channel loses different characters.
hostile_gist = telegram.build([("G", [row(
    "t", "k", ai_summary="<b>bold</b> & <script>alert(1)</script>")])])[0][0]
check("a tag from the model is escaped for telegram",
      "&lt;script&gt;" in hostile_gist and "<script>" not in hostile_gist,
      hostile_gist)

hostile_dgist = discord.build([("G", [row(
    "t", "k", ai_summary="a *starred* [bracket] and `tick`")])])[0][0]
check("markdown from the model is escaped for discord",
      "\\*starred\\*" in hostile_dgist and "\\[bracket\\]" in hostile_dgist,
      hostile_dgist)

# A summarised story is three times the text, so a chunk holds a third as many.
# The budget still has to hold - a story is never split across two messages.
wide = [("G", [row("Story {}".format(i), "k{}".format(i),
                   ai_summary="Câu tóm tắt số {}. ".format(i) * 4)
               for i in range(60)])]
check("every summarised discord chunk is still under the limit",
      all(len(text) <= discord.LIMIT for text, _ in discord.build(wide)),
      str([len(t) for t, _ in discord.build(wide)]))
check("every summarised telegram chunk is too",
      all(len(text) <= telegram.LIMIT for text, _ in telegram.build(wide)))
eq("and no story is lost in the splitting",
   sorted(k for _, keys in discord.build(wide) for k in keys),
   sorted("k{}".format(i) for i in range(60)))


# --------------------------------------------------------------------------

if FAILURES:
    print("FAIL - {} check(s):".format(len(FAILURES)))
    for f_ in FAILURES:
        print("  - {}".format(f_))
    sys.exit(1)

print("OK")
