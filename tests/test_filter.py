#!/usr/bin/env python3
"""Checks for src/news_radar/filter.py - plain asserts, no test framework.

    python tests/test_filter.py

Standard library only. Keyword groups come from real files written to a temp
directory and parsed by `keywords.parse()`, not from hand-built objects: the
match engine has to work on what the shipped file syntax actually produces.
"""

from __future__ import annotations

import datetime as dt
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from news_radar import filter as mod  # noqa: E402
from news_radar import keywords  # noqa: E402
from news_radar.item import new_item  # noqa: E402

FAILURES = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="news-radar-filter-"))
COUNTER = [0]
NOW = dt.datetime(2026, 9, 5, 12, 0, tzinfo=dt.timezone.utc)


def check(name, condition, detail=""):
    if not condition:
        FAILURES.append("{}{}".format(name, ": " + detail if detail else ""))


def eq(name, got, want):
    check(name, got == want, "got {!r}, want {!r}".format(got, want))


def parse(text):
    COUNTER[0] += 1
    path = TMP / "kw{}.txt".format(COUNTER[0])
    path.write_text(text, encoding="utf-8")
    return keywords.parse(path)


def item(title, url=None, source_id="hn"):
    return new_item(title, url or "https://example.com/" + str(abs(hash(title))),
                    source_id, NOW)


# --- the global filter runs before any group ------------------------------

GROUPS, GLOBAL = parse("""\
ESP32
@10
=> ESP32

[GLOBAL_FILTER]
!giveaway
!khuyen mai
""")

check("a global term blocks the item",
      mod.blocked(item("Win an ESP32 giveaway"), GLOBAL))
check("an item with no global term is not blocked",
      not mod.blocked(item("ESP32-S3 released"), GLOBAL))
check("the global filter folds diacritics too",
      mod.blocked(item("ESP32 khuyến mãi tháng 9"), GLOBAL))
check("an empty global filter blocks nothing",
      not mod.blocked(item("Win an ESP32 giveaway"), []))

eq("a blocked item never reaches a group it would have matched",
   mod.select([item("Win an ESP32 giveaway")], GROUPS, GLOBAL), [])
eq("the same item passes when the global filter is empty",
   [labels for _, labels in mod.select([item("Win an ESP32 giveaway")], GROUPS, [])],
   [["ESP32"]])


# --- folding: case and Vietnamese diacritics ------------------------------

VN, _ = parse("""\
dien tu
=> Điện tử
""")

check("a keyword typed without diacritics matches a title with them",
      mod.group_matches(item("Điện tử công nghiệp Việt Nam"), VN[0]))
check("a keyword matches regardless of case",
      mod.group_matches(item("ĐIỆN TỬ 2026"), VN[0]))
check("an unrelated title does not match",
      not mod.group_matches(item("Rust 1.90 released"), VN[0]))

PUNCT, _ = parse("""\
ESP32-S3
=> ESP32-S3
""")

check("punctuation survives folding, so a hyphenated part number still matches",
      mod.group_matches(item("New ESP32-S3 devkit"), PUNCT[0]))


# --- a /regex/ runs against the original title, not the folded one --------

RX, _ = parse("""\
zzz-no-such-term
/CVE-\\d{4}-\\d+/
=> Security
""")

check("the regex matches the original title",
      mod.group_matches(item("CVE-2026-1234 in the ESP-IDF TLS stack"), RX[0]))
check("the same title lowercased does not match - the regex saw the original",
      not mod.group_matches(item("cve-2026-1234 in the esp-idf tls stack"), RX[0]))
check("a title matching neither the term nor the regex does not match",
      not mod.group_matches(item("Zephyr 4.0 released"), RX[0]))


# --- + required, ! excluded ----------------------------------------------

REQ, _ = parse("""\
ESP32
+firmware
=> Firmware

ESP32
!hiring
=> ESP32
""")
required_group, excluding_group = REQ

check("a required term that is absent blocks the match",
      not mod.group_matches(item("ESP32 news roundup"), required_group))
check("a required term that is present allows it",
      mod.group_matches(item("ESP32 firmware 2.1 released"), required_group))
check("every required term must hit, not just one",
      not mod.group_matches(item("ESP32 firmware"),
                            parse("ESP32\n+firmware\n+ota\n")[0][0]))
check("an excluded term blocks its own group",
      not mod.group_matches(item("ESP32 firmware engineer hiring"), excluding_group))
eq("an excluded term blocks that group only, not the others",
   [labels for _, labels in
    mod.select([item("ESP32 firmware engineer hiring")], REQ, [])],
   [["Firmware"]])


# --- one item, several groups; an item matching none is dropped -----------

MULTI, _ = parse("""\
ESP32
=> ESP32

firmware
=> Firmware

RISC-V
=> RISC-V
""")

selected = mod.select(
    [item("ESP32 firmware update"), item("Postgres 18 is out")], MULTI, [])
eq("only the matching item survives", len(selected), 1)
eq("it carries every group it matched, in file order",
   selected[0][1], ["ESP32", "Firmware"])
eq("the item itself comes back untouched",
   selected[0][0].title, "ESP32 firmware update")


# --- ~source_id pins a group to its sources -------------------------------

PIN_GROUPS, PIN_GLOBAL = parse("""\
~tracker
!deprecated
@10
=> Releases

~tracker
~blog
ESP32
=> ESP32 pinned

[GLOBAL_FILTER]
!giveaway
""")
pin_only, pin_terms = PIN_GROUPS
check("a source-only group takes any title from its source",
      mod.group_matches(item("MiniMax M4 — MiniMax", source_id="tracker"), pin_only))
check("...and nothing from another source, however well it reads",
      not mod.group_matches(item("MiniMax M4 — MiniMax", source_id="hn"), pin_only))
check("its ! exclusions still apply",
      not mod.group_matches(item("Solar Mini 4 deprecated", source_id="tracker"), pin_only))
check("a pinned group with terms needs the source AND a term",
      mod.group_matches(item("ESP32 news", source_id="blog"), pin_terms))
check("...so a source of its own without the term is not enough",
      not mod.group_matches(item("Rust news", source_id="blog"), pin_terms))
check("...and the term from an unlisted source is not enough either",
      not mod.group_matches(item("ESP32 news", source_id="hn"), pin_terms))
eq("the global filter still runs first for a pinned source",
   mod.select([item("ESP32 giveaway", source_id="tracker")], PIN_GROUPS, PIN_GLOBAL), [])


# --- the shipped keyword file ---------------------------------------------

# The template, not the working copy: `config/frequency_words.txt` is a local
# file a deployment tunes and git ignores, so a CI checkout only has `.example`.
SHIPPED = (pathlib.Path(__file__).resolve().parent.parent
           / "config" / "frequency_words.txt.example")
if SHIPPED.is_file():
    sgroups, sfilter = keywords.parse(SHIPPED)
    picked = mod.select([
        item("ESP32-C6 gets Zephyr support"),
        item("Anthropic ships Claude Opus 4.5 with a longer context"),
        item("Google races ahead in AI, technology chief says"),
        item("Show HN: Argus, open-source AI agents for testing web apps"),
        item("He said the chain of failures was detailed in an email"),
        item("Free giveaway: ten ESP32 boards"),
        item("Ranked: the best coffee in Hanoi"),
    ], sgroups, sfilter)
    titles = {i.title: labels for i, labels in picked}
    eq("the shipped file picks up the ESP32 story",
       titles.get("ESP32-C6 gets Zephyr support"), ["ESP32"])
    # A model story matches its own group and the AI group. The order matters
    # beyond the page: `notify.pick()` sends it once, under the first label
    # here, so "Claude" has to come before "AI" in the keyword file.
    eq("a model story is claimed by its own group before the AI group",
       titles.get("Anthropic ships Claude Opus 4.5 with a longer context"),
       ["Claude", "AI"])
    eq("the shipped AI group catches a bare AI token",
       titles.get("Google races ahead in AI, technology chief says"), ["AI"])
    eq("an open-source AI project lands in both AI groups",
       titles.get("Show HN: Argus, open-source AI agents for testing web apps"),
       ["AI", "AI Repos"])
    # The whole reason the AI group is a regex rather than a plain `AI` term:
    # matching is substring, and this sentence contains said, chain, fail,
    # detailed and email.
    check("the substring 'ai' inside ordinary words matches nothing",
          "He said the chain of failures was detailed in an email" not in titles)
    check("the shipped global filter drops the giveaway",
          "Free giveaway: ten ESP32 boards" not in titles)
    check("an unrelated story is dropped",
          "Ranked: the best coffee in Hanoi" not in titles)
    # The release group takes its stories from the tracker alone. The same
    # launch headline from Google News goes to the vendor group, not here.
    eq("a launch headline from a news source is no longer a model release",
       titles.get("Anthropic ships Claude Opus 4.5 with a longer context"),
       ["Claude", "AI"])
    tracked = dict((i.title, labels) for i, labels in mod.select(
        [item("MiniMax M4 — MiniMax", source_id="opper_releases"),
         item("Qwen4 35B A3B — Alibaba", source_id="opper_releases"),
         item("Qwen4 35B A3B released", source_id="google_news_en")],
        sgroups, sfilter))
    eq("every tracker entry is a model release, even one no regex could read",
       tracked.get("MiniMax M4 — MiniMax"), ["AI Model Release"])
    eq("...and it heads the labels, so a message sends it as a release",
       tracked.get("Qwen4 35B A3B — Alibaba"), ["AI Model Release", "Qwen"])
    eq("the same model from a news search stays in its vendor group",
       tracked.get("Qwen4 35B A3B released"), ["Qwen"])
else:
    FAILURES.append(
        "config/frequency_words.txt.example is missing from the checkout")


# --- excerpt matching: opt-in, per source ---------------------------------
#
# The GitHub trending feed titles an entry `owner/repo` and puts the whole
# description in the excerpt, so title-only matching lets 1 of 18 through.
# Measured 2026-09-07 across 12 live sources: reading the excerpt for
# *everything* would have added 42% more matches, and the extras were noise -
# `An Alien Mind` from Hacker News, `Kernel prepatch 7.3-rc2` from LWN. So the
# widening is per source, and off unless a source asks for it.

EX_GROUPS, EX_GLOBAL = parse("""ESP32
@10
=> ESP32

[GLOBAL_FILTER]
!giveaway
""")


def ex_item(title, excerpt, source_id="hn"):
    COUNTER[0] += 1
    return new_item(title, "https://example.com/e{}".format(COUNTER[0]),
                    source_id, NOW, excerpt=excerpt)


buried = ex_item("owner/some-repo", "A tiny ESP32 bootloader written in Rust.")

check("a keyword only in the excerpt does not match by default",
      not mod.group_matches(buried, EX_GROUPS[0]))
check("...and does match when the source asked for it",
      mod.group_matches(buried, EX_GROUPS[0], excerpt=True))
check("a keyword in the title still matches with excerpt on",
      mod.group_matches(ex_item("ESP32-S3 released", "no keyword here"),
                        EX_GROUPS[0], excerpt=True))
check("an item with no excerpt at all is unaffected",
      mod.group_matches(ex_item("ESP32 devkit", None), EX_GROUPS[0], excerpt=True))

# The exclusion half has to widen with it, or noise let in through the excerpt
# could not be filtered back out by the mechanism built for exactly that.
sneaky = ex_item("owner/free-stuff", "Win an ESP32 in our giveaway!")
check("a global term buried in the excerpt does not block by default",
      not mod.blocked(sneaky, EX_GLOBAL))
check("...and does block when the source asked for it",
      mod.blocked(sneaky, EX_GLOBAL, excerpt=True))

# select() is where the two meet: one batch, two sources, one opted in.
mixed = [ex_item("owner/repo-a", "An ESP32 project.", source_id="gh_trending"),
         ex_item("owner/repo-b", "An ESP32 project.", source_id="hn")]
eq("select widens only the sources named, not the whole batch",
   [i.source_id for i, _ in mod.select(mixed, EX_GROUPS, EX_GLOBAL,
                                       ("gh_trending",))],
   ["gh_trending"])
eq("select with no excerpt_sources is the behaviour that shipped",
   mod.select(mixed, EX_GROUPS, EX_GLOBAL), [])
eq("a global term in the excerpt drops the opted-in item in select too",
   mod.select([ex_item("owner/free", "Win an ESP32 giveaway", "gh_trending")],
              EX_GROUPS, EX_GLOBAL, ("gh_trending",)), [])


# --------------------------------------------------------------------------

if FAILURES:
    print("FAIL - {} check(s):".format(len(FAILURES)))
    for f in FAILURES:
        print("  - {}".format(f))
    sys.exit(1)

print("OK")
