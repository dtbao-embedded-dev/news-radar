# Changelog

Everything notable in this project, newest first.

Entries are written **by hand, in the same commit as the change**, into the
`Unreleased` section below. `python scripts/release.py <version>` renames that
section to the version being cut and opens a fresh empty one; the CI release
workflow publishes a version's section as that release's notes.

Only technical changes are recorded here — a change to what the software does or
how it is built and shipped. Documentation, chores, CI plumbing, tests and
formatting are not. The full rule is `docs/memory-ai/rule/changelog.md`.

Never add a `## v...` heading by hand: `release.py` owns those, and a hand-written
one makes the file and the tags disagree.

## Unreleased

## v0.5.0 - 2026-12-28

### Features

- **sources**: the `AI Model Release` group reads two more trackers beside
  Opper: `models_dev` (`https://models.dev/rss.xml`, an open-source database
  where every listing is a commit) and `vakati_releases`
  (`https://vakati-tech.ai/new-models/feed.xml`, new OpenRouter listings). Opper
  alone had 14 of the 19 models OpenRouter added between 2026-12-07 and 12-28;
  the three together have all 19, plus models from ByteDance, SenseTime and
  StepFun that neither Opper nor OpenRouter lists. **Deployments must add both
  feeds to their own `config.yaml` and `~models_dev` / `~vakati_releases` to the
  group in their own `frequency_words.txt`.**
- **notify**: in a group pinned with `~source_id`, a model listed by several
  trackers is sent once. Rows are matched on the model's name without its vendor
  or punctuation, so `Kimi K3.2 Flash — Moonshot`, `Kimi K3.2 Flash
  (moonshotai)` and `Kimi K3.2 Flash` are one message, also when the second
  tracker lists it days later. A tracker that gives a model a different name
  still causes a second message.

## v0.4.1 - 2026-12-28

### Fixes

- **notify**: a keyword group pinned with `~source_id` is no longer clustered,
  by shared words or by headline vectors. A release tracker titles its entries
  `<Model> - <Vendor>`, so two models of one vendor looked like one event and
  only the first was sent: `Claude Sonnet 5.6` was dropped behind
  `Claude Opus 5.6`, and `GPT-6.2 Cyber` behind `GPT-Ada`. Every other group
  clusters as before. **A deployment that runs the tracker group on its own
  should also set `rank.max_age_days: 7` and `@0` on that group**: the tracker
  lists some models more than a day after their release date, and at `1` those
  never pass the age cut (19 of 60 entries between 2026-12-07 and 12-28).

## v0.4.0 - 2026-12-04

### Added

- **keywords**: a `~source_id` line pins a keyword group to one or more fixed
  feeds. Only items from those feeds may join the group, and the search
  templates no longer query for it. A group with a `~source_id` and a
  `=> Label` needs no term or regex: it then takes every entry of the feed. A
  `~source_id` that names no enabled feed is logged as an error every cycle and
  withholds the heartbeat, because the group would otherwise stay empty.

### Changed

- **docker**: the `ollama` sidecar is capped at `cpus: 2`. The host is shared
  with a voice service that needs about three cores to read in real time;
  unlimited, one embedding batch took 336% CPU and pushed the load to 10 on six
  cores. Embedding is only a little slower. Deployments re-fetch
  `docker/docker-compose.yml` to take it.
- **sources**: the `AI Model Release` group now comes from exactly one source,
  the Opper model-release tracker (`opper_releases`,
  `https://opper.ai/model-releases/rss.xml`, new in the shipped feed list).
  It replaces two headline regexes run over every source, which caught
  write-ups of a launch rather than the launch and missed releases whose
  headline names no version. A launch reported by a news site now lands in its
  vendor group (`Qwen`, `GLM`, ...) or `AI`. The group no longer costs a search
  request: 26 -> 24 searches a cycle. **Deployments must add the
  `opper_releases` feed to their own `config.yaml` and the new group body to
  their own `frequency_words.txt`**; both files are local and an upgrade does
  not touch them.

## v0.3.0 - 2026-10-08

### Added

- **similar**: messages can cluster on headline *meaning*, not only on shared
  words. With `similar.enabled: true`, each cycle sends the day's headlines to an
  OpenAI-compatible `/v1/embeddings` once, and two headlines whose cosine
  reaches `similar.threshold` (default 0.75) count as one event. Replayed over
  the stories pushed on 2026-10-06 and 10-07, that took 157 and 143 messages to
  133 and 125. Word overlap had joined 2 pairs on 10-07, a day with seven
  write-ups of one ChatGPT launch. Only the messages change; the page and the
  store keep every write-up. Off by default. If the endpoint fails, the cycle
  logs one warning and clusters on words alone, as before.
- **docker**: an `ollama` service behind the `similar` profile
  (`ollama/ollama:0.34.2`, model `all-minilm`, 45 MB, CPU only). It is reachable
  over the compose network only and pulls its model on start. Embedding a whole
  day's 529 headlines measured 3.1 s on the homelab.

### Changed

- **sources**: `vnexpress_sohoa` and `tinhte` ship **disabled**, so no
  Vietnamese source ships enabled (`genk` and the `google_news` hl=vi template
  already did not). On the homelab store over 2026-09-06..2026-10-08, 11 of
  10998 matched stories came from a Vietnamese source and nowhere else, and 1
  of 2727 in the last week. A deployment's own `config.yaml` is not touched by
  an upgrade; set `enabled: false` there to follow.

## v0.2.12 - 2026-10-06

### Changed

- The fixed feeds and the search queries are fetched as one schedule that
  sends the busiest free host next. The per-host `request_interval_ms` gap was
  being slept through before every Google News query, because all thirteen were
  queued back to back after the fixed feeds; now the other hosts' requests fill
  it. Same 38 requests, same items in the same order, and the fetch takes ~28 s
  instead of ~57 s at the shipped 2000 ms.
- A host that fails twice in a row after its retries (429, 5xx, timeout, DNS)
  is skipped for the rest of the cycle, instead of every remaining query to it
  retrying and waiting up to 60 s apiece. Each skipped source is still reported
  as failed.
- The schedule interval is measured start to start. It used to begin after the
  cycle finished, so a 30-minute schedule ran every 30 minutes plus the length
  of a cycle and drifted later all day.
- Telegram and Discord are sent side by side instead of one after the other,
  each keeping its own 3.5 s gap, so a busy cycle's notifications take the
  slower channel's time instead of the sum of both.

## v0.2.11 - 2026-09-14

### Fixed

- `title_key()` now strips a publisher byline that contains a dash, or that runs
  past 40 characters. Both were refused before, so the **same article from the
  same publisher** kept two dedup keys and was pushed twice: `- How-To Geek` and
  `- Geeky Gadgets` against `- howtogeek.com` and `- geeky-gadgets.com`, and
  `- International Business Times, Singapore Edition` at 46 characters. The tail
  may not hold another spaced separator, which anchors the strip to the last one
  rather than the first.

### Added

- `notify.cluster()` groups the near-duplicate headlines several outlets write
  about one event, and a channel is sent only the best-scoring member of each.
  Measured over the 548 stories pushed on 2026-09-13 and 09-14: 19 clusters and
  39 same-event messages, the worst of them one BRICS open-source-AI
  announcement carried by **18 outlets**. It runs before the `@n` cap, so a cap
  buys distinct events; a cluster is eligible only while every member is unsent,
  or the event returns each time another outlet files its own version.
- Schema **v4**, migrated from v3 by re-running `_reseed_reported()`: the byline
  fix above changes `title_key()`, so every stored key for a headline carrying a
  byline is stale, and without the re-seed the first cycle after the upgrade
  pushes the store again.

### Changed

- A group's `@n` is now the **day's** budget on a notification channel, not the
  cycle's. `notify.pick()` takes a `caps` mapping and slices each group's rows
  before the seen-set diff, so a story already sent still holds its slot;
  previously every 30-minute run handed out a fresh `n` and `@12` allowed up to
  576 stories a day. Unlimited (`0` or no cap) is unchanged, and the slice is a
  no-op in `report.mode: current` and `incremental`, where `rank_groups()` has
  already capped the single run. Replayed over the 25 runs of 2026-09-14: 344
  messages become 167.

## v0.2.10 - 2026-09-12

### Features

- **notify**: a story is now **its own message** on Telegram and Discord,
  instead of a bullet in a message holding a whole group. The group name is
  repeated as the heading of every message, so each one is readable on its own,
  and a story too long for the channel is clipped rather than split across two.

  A send is spaced 3.5 s apart, from a Fetcher `_notify()` builds for itself
  rather than the crawl's: `advanced.request_interval_ms` is 2 s, which is
  tuned for reading feeds and is over Telegram's ~20-a-minute group limit once
  a busy cycle posts twenty messages in a row. A 429 ends the channel for the
  cycle, so the gap is what stops the tail of a run being lost - and
  `report.mode: daily` is what re-offers it when one is.

- **keywords**: two new groups in the shipped template, and a much narrower
  `Firmware`.

  `STM32` is a group of its own rather than four terms added to `ESP32`,
  because a group's first plain term is what the search templates query and a
  second family inside one group would never be asked for. Measured 2026-09-12
  with no query of its own, STM32 appeared in 3 of 1269 stored items - the same
  shape DeepSeek had before it was given a group (7 mentions without a query,
  67 with one).

  `AI Model Release` answers "what shipped", which the `AI` group cannot: it is
  two regexes, one for a versioned model name and one for a release verb beside
  a model word, and it sits ahead of the vendor groups so a Qwen3.8 release is
  sent under a heading that says so. It matched 129 of the 1269 stored items,
  and neither `ESP-IDF Release v5.2.8` nor `Canon Announces Firmware Updates`.

  `Firmware` matched 94 stored items and **36 of them were consumer-device
  firmware** - Nikon ZR 2.00 in eight spellings, Canon EOS R5, a Sony car
  stereo, PlayStation 5 14.0, Beats 360, an Apple 140 W power adapter. The
  measured exclusion list takes it to 60 with none of them left. An ESP32
  camera build loses its place here and keeps the one it already had in the
  `ESP32` group above.

  `[GLOBAL_FILTER]` gains the crypto and market terms the vendor groups were
  carrying - Zcash whale trades, SK Hynix share moves, DeepSeek IPO filings.
  `!crypto` and `!ipo` are deliberately absent: matching is substring, and they
  would eat *cryptography* and *LiPo*.

### Fixes

- **dedup**: a story is now identified by its **normalised headline**, with a
  trailing `- Publisher` byline stripped, instead of by its canonical URL.

  A URL looks like the stronger key and is not one. Google News answers the
  same article with a different opaque `news.google.com/rss/articles/CBMi...`
  redirect on every query, so one story was stored - and sent - under as many
  as **nine** different keys. Measured on the live store 2026-09-12: **121 of
  1269 items (9.6%) were duplicates of another row**, across 84 groups, and not
  one of those groups mixed two different stories. Keying on the headline also
  collapses what no URL rule could: the same piece from `cnx-software.com` and
  from Google News' copy of it, or a Bloomberg story on Hacker News beside the
  same one carrying its byline.

  Known ceiling: two genuinely different articles with a byte-identical
  normalised headline become one story. None was found in those 1269 items, and
  real recurring columns carry a date or a version in the title.

- **store**: schema version 3. `open_db()` now runs migrations **as a chain** -
  a v1 store runs the v1→v2 step and then the v2→v3 one, instead of jumping
  straight to the current number and skipping what happened in between. The new
  v2→v3 step re-seeds `reported` with each already-sent story's new key, so the
  dedup change does not make the first cycle after the upgrade push a whole day
  again, one message per story. Verified against a copy of the production
  store: 1241 already-sent stories, 0 re-sent.

- **config**: the shipped template narrows the window to a day. Both Google
  News templates ask `when:1d` instead of `when:7d`, and `rank.max_age_days`
  drops from 14 to 1 - the half that also binds `hn_algolia`, which has no date
  filter in its url, and the fixed feeds, which are read whole. A rolling 24
  hours rather than the calendar day; at 08:00 a calendar cut would leave the
  radar almost empty. Expect the slow groups to look thin - ESP32 and RISC-V
  see a handful of stories a day, and a section of one or two items is the
  window working.

## v0.2.9 - 2026-09-08

### Features

- **summary**: a model that fails now falls through to the next one the
  endpoint says it serves for free, instead of taking the summaries down until
  a human edits a config file. `ai.model` is still asked first and its answer
  still ends the cycle, so a working pin costs the same single request it
  always did; only a failure fetches `/v1/models`, keeps the `:free` ids, drops
  the ones structurally incapable of a summary (code models, safety
  classifiers, embedders, rerankers) and asks the rest in the order the
  provider gave - newest first - up to three models a cycle.

  The **domain fine-tunes are kept**, which was not the expectation: a health
  tune and a finance tune were the first things excluded, and measured twice on
  the real 20-story prompt the health one answered 20 of 20 in idiomatic
  Vietnamese about GPUs and datacentres in 13 s - four times faster than
  anything else on the free list.

  The outage that produced it, measured on the homelab: OpenRouter withdrew the
  free tier of `minimax/minimax-m3` and the pinned `:free` slug answered
  `404 This model is unavailable for free` on **every cycle for nine hours**.
  Nothing broke and nothing alerted, by design - the page and both channels
  went out exactly as before, with no sentence under any story, behind one
  WARNING a cycle. An endpoint that publishes no `:free` model at all -
  `api.openai.com`, a local Ollama - gets `[]` back and behaves as it did
  before this existed.

  The log line for a successful summary now names the model that wrote it: with
  a fallback in play, "20 of 20 answered" without a name cannot tell an
  operator their pin has died.

## v0.2.8 - 2026-09-07

### Changed

- **keywords**: the `RTOS` group is **removed** from
  `config/frequency_words.txt.example`, and five model groups take its place -
  `Claude`, `ChatGPT`, `GLM`, `Qwen`, `DeepSeek`, `@6` apiece. Not a breaking
  change: a deployment's own `config/frequency_words.txt` is gitignored and
  untouched, so an existing radar keeps hunting exactly what it hunted
  yesterday. Only a fresh install, or a deployment that copies the new template
  by hand, sees the difference.

- **sources**: the `google_news` (hl=vi) template ships **disabled**. It pays a
  request per keyword group, and the keyword file now has eleven of them: over
  the six shipped groups it had returned 53 usable stories of which 49 were the
  AI group, and 0 for ESP32, RTOS and GitHub Trending. Eleven requests every ten
  minutes at the host already known to throttle first, for coverage the five new
  model groups replace. The budget holds at **34 requests a cycle** against 33
  before. `vnexpress_sohoa` and `tinhte` still carry Vietnamese tech news.

### Features

- **keywords**: five model groups - `Claude`, `ChatGPT`, `GLM`, `Qwen`,
  `DeepSeek` - each one its own group rather than five terms in one, because a
  group's first plain term is its only search query. Measured: on the fixed
  feeds alone GLM appeared once, Qwen twice and DeepSeek seven times in 2,239
  items; with a query each they return 8, 20 and 67. A single group with a broad
  query was tried and rejected - `"chatbot"` surfaced 36 vendor mentions but
  only ChatGPT and Claude, `"LLM"` six. Plain terms, no regexes: `Claude` and
  `GLM` were the ambiguity worry (Monet, the OpenGL maths library) and across
  2,655 live items all 135 Claude hits and all 11 GLM hits were about the model.
  The groups sit **ahead of the AI group** on purpose, so `notify.pick()` sends
  a story labelled `Claude` rather than `AI`.

- **rank**: `rank_groups()` takes a `max_age_days` cut and drops stories past it
  **before** anything is scored, with `fresh_enough()` deciding one story at a
  time. It is the floor the score cannot express: freshness decays as
  `0.5 ** (age / half_life)` and reaches 0 after about two days, so past that a
  three-day-old story and a three-year-old one are the same number, and a group
  short of fresh matches fills its cap from whatever archive a feed ships.
  Measured on the shipped template: 12 of 68 shortlisted stories were over 30
  days old, five of them Hugging Face posts taking half of `AI Repos`, the
  oldest **27,466 hours**. **A story with no `published_at` is kept at every
  threshold** - the same rule `score()` follows from the other end, and
  load-bearing besides, since `gh_trending` dates not one of its entries. The
  cut runs on the whole pool before groups are filled, so a section stays at its
  cap while fresh candidates remain and only empties when a keyword really has
  nothing recent.
- **config**: `rank.max_age_days` switches the above on. The code default is
  `0`, no cut, so an upgrade that never mentioned `rank` reports exactly what it
  did before; the template ships **14**. Measured end to end on a real cycle:
  the oldest story reaching the store went from **27,466 h to 284 h** and
  nothing over 336 h survived, while `AI`, `AI Repos`, `ESP32`, `Firmware`,
  `RISC-V` and `GitHub Trending` all stayed at their caps - only `RTOS` shrank,
  8 stories to 4, because four of its eight really were over a fortnight old.
  That is the section going quiet, which the report has always been built to
  show.

- **filter**: matching can now read an item's **excerpt** as well as its title,
  **per source**. `group_matches()`, `blocked()` and `select()` take the switch;
  it is off everywhere unless a source asks for it, so nothing about an existing
  config changes. It exists because the GitHub trending feed titles every entry
  `owner/repo` and puts the description in the excerpt: title-only matching
  passed **1 of 18** entries, with the excerpt **10**. Blanket widening was
  measured and rejected - across twelve live sources it found 42% more matches
  and the extras were noise (`An Alien Mind` from Hacker News, `Kernel prepatch
  7.3-rc2` from LWN). The exclusion half widens with it: a source whose matching
  reads the excerpt but whose `!` terms and `[GLOBAL_FILTER]` do not could not
  filter back out what the wider reading let in.
- **sources**: the shipped template gains five feeds - `gh_trending` (GitHub
  trending, the one feed with `match_excerpt: true`), `openai`, `huggingface`,
  `esp_idf_releases` and `cnx_esp32` - and `frequency_words.txt.example` gains a
  regex-only **GitHub Trending** group that matches a bare `owner/repo` title
  and nothing else (18 of 18 trending entries, 0 of 2,300 items across the other
  eleven sources). The group exists because a dateless feed scores at most
  `0.5 x weight` and the AI group cuts at 0.55, so trending repos matched there
  and were then dropped every cycle; on their own they now fill their `@8`. Caps
  widened with the supply: `ESP32` and `AI` to 12, `AI Repos` to 10. Cost is
  measured: 34 requests and ~59s a cycle, up from 26 and ~48s.
- **config**: `feeds[].match_excerpt` and `search_templates[].match_excerpt`
  (bool, default `false`) switch the above on for one source.
  `__main__._excerpt_sources()` collects the ids and hands them to
  `filter.select()`, the same way `_source_weights()` already hands down
  `rank_weight` - layer 3 does not import `config`. A config that never
  mentions the key matches exactly as it did before.

## v0.2.7 - 2026-09-07

### Features

- **report**: new `report.html` key turns the HTML report off, and the shipped
  `config.yaml.example` now ships it **off**. Off does not merely stop writing
  the page: the next cycle **deletes** `output/index.html` and
  `output/days/*.html`, so the web server has nothing left to serve. A frozen
  page is worse than none - a reader cannot tell yesterday's report from a
  working one. `output/news.db` and the backups are never touched, a `days/`
  holding anything else is left alone, and a cycle that finds nothing to remove
  logs nothing. The code default is `true`, so an upgrade that never mentions
  the key keeps publishing exactly as before. `scripts/setup.py` and the README
  stop sending a fresh install to `http://localhost:8088` for a page that is
  not there.

### Fixes

- **ops**: with `report.html` off, the `ops.site_url` check is **skipped**
  rather than run against a page that no longer exists. Left as it was, a
  deployment that turned the report off would GET a 404 every cycle - which
  withholds the heartbeat ping *and* counts as a failed cycle, so `ops.Health`
  would alert after two of them and the dead-man's switch would trip on a radar
  that was working perfectly. The url in `config.yaml` is left untouched, so
  turning the page back on restores the check with nothing to remember; the log
  says once per cycle that the check was skipped.

### Changed

- **sources**: `genk` ships **disabled**. It carries no `pubDate` - 0 of 61
  entries had one on 2026-09-07 - and `published_at = None` scores 0 for
  freshness by design, so the source tops out at `0.5 x 0.6 = 0.30` against a
  lowest measured group cut of 0.40. It matched 11 items a cycle and placed
  none: disabling it removed 61 fetched items and left the shortlist **byte for
  byte the same**, 68 stories across the same seven groups. The entry stays in
  the file, switched off, so the reason travels with it; raising `rank_weight`
  to compensate was rejected as the same guess `rank.py` refuses to make about a
  missing date. `vnexpress_sohoa` and `tinhte` are unaffected - both date every
  entry and both place.

- **schedule**: the shipped `config.yaml.example` now polls every **10
  minutes** instead of 30. The code default stays 30, so a config that never
  mentions `schedule` keeps the half-hour it already had - an upgrade must not
  triple a running deployment's request rate on its own. A cycle costs 35-57s
  for the 22 requests the shipped feed list makes, so the process is still idle
  most of the interval; what does change is the traffic at Google News and HN
  Algolia, the two sources already known to throttle. An existing deployment
  opts in by editing its own `config.yaml`.

## v0.2.6 - 2026-09-07

### Fixes

- **notify**: a story matching two keyword groups is sent **once**, under the
  first group in the keyword file's own order. Reported from a real Telegram
  message: one Nvidia/Hugging Face story matched both `AI` and `AI Repos` and
  arrived twice in the same message - identical headline, link, AI sentence and
  timestamp. Fixed in `notify.pick()`, so both channels get it; the dedup runs
  after the seen-set diff, and the key still enters `reported` once. The
  **page** is deliberately unchanged: it is browsed by topic, so a story
  belonging to two topics still appears in both sections.
- **keywords**: a group may now have **no plain term**, provided it has at
  least one `/regex/` and a `=> Label` - the label is then what the search
  templates query. This is the only way to hunt for a term without also
  matching it loosely, and without it the shipped `RTOS` group could not be
  fixed: matching folds case, so `RTOs` (Indian Regional Transport Offices) is
  the same string as `RTOS`, and 4 of that group's 10 live stories were
  e-rickshaw enforcement and licence backlogs. Adding a regex *beside* the
  plain term does not help - `filter.group_matches()` ORs terms with regexes,
  so a regex only ever widens a group. `config/frequency_words.txt.example`
  now ships the group as three word-boundary regexes with the query still
  coming from `=> RTOS`: measured 0 of 3 noise kept, 4 of 4 real stories kept.
  A group with neither a plain term nor a labelled regex is still refused.

## v0.2.5 - 2026-09-07

### Fixes

- **release**: `release.py` tags the `chore(release): vX.Y.Z` commit instead of
  `main`'s merge commit. `git tag` with no target tags `HEAD`, which at that
  point in the chain is the merge - so every tag from `v0.1.0` to `v0.2.4`
  names a commit whose subject is `chore(release): merge developing into main`.
  Nothing broke, because the two commits have identical trees, but
  `git describe`, the GitHub Release page and `git log --decorate` on the
  release branch all named the merge. The tag is still created **last**, after
  both merges, so a merge that fails halfway leaves no tag behind for the
  preflight to refuse on the retry. Existing tags are not moved.

### Changed

- **ai**: the summary is now **one sentence under each story** instead of one
  paragraph per keyword group. The old shape sent the day twice - a paragraph
  at the top of the page plus one message a local day, *and* the list of links
  the reader was going to read anyway. The sentence now rides with the story it
  describes, in the same position on the page, on Telegram and on Discord.
  Removed with it: the separate daily summary message, `ai.notify_at_hour`,
  `ai.max_per_topic` and `summarize.daily_key()`.
- **ai**: `ai.max_per_run` (default 20) caps the stories one cycle will pay to
  summarise; the rest wait for the next cycle. Replaces `ai.max_per_topic`.
- **notify**: a story is three lines instead of one when it has a summary -
  title, the sentence, then the time. A run therefore makes more messages than
  it used to, most visibly on Discord's 1900-character budget. A story with no
  summary renders exactly the one line it did before, timestamp included - the
  time only moves to its own line when there is a sentence between them to move
  it - which is every story while `ai.enabled` is false.

### Added

- **fetch**: the feed's own description is parsed and kept. `entry.summary` and
  Atom `content` (longest wins), plus Algolia's `story_text`, land on
  `NewsItem.excerpt` - stripped of markup and cut to 600 characters - and are
  stored on `items.excerpt`. It is what the model is shown alongside the
  headline; a source that carries none is summarised from its title alone.
- **store**: `items.ai_summary` caches the model's sentence, and
  `unsummarised()` / `save_summaries()` are the two functions around it. The
  page is rebuilt from the whole local day every cycle, so without this a story
  on the page all day would be paid for forty-eight times. An answer of `""` is
  written too: a headline no model can say anything about is never re-asked.
- **store**: schema version 2, with a real `1 -> 2` migration in `open_db()` -
  two nullable `ALTER TABLE`s, no row rewritten. A v1 store from an older build
  opens and carries on.

## v0.2.4 - 2026-09-07

### Fixes

- **deploy**: the `watchtower` service runs the maintained fork,
  `ghcr.io/nicholas-fedor/watchtower:1.22.0`, instead of
  `containrrr/watchtower:1.7.1`. The latter is unmaintained and its Docker
  client speaks API 1.25, which a modern daemon refuses - measured on Docker
  29.6.0, it crash-looped 8 times on `client version 1.25 is too old. Minimum
  supported API version is 1.40` before it was stopped. The fork reports
  `using Docker API v1.55`, takes the same `WATCHTOWER_*` variables, and
  `WATCHTOWER_LABEL_ENABLE` still narrows it to one container (`scanned=1` of
  three). `tests/test_deploy.py` pins the fork and pins that the tag is exact,
  which is all a YAML check can do - that an image can talk to a daemon is not
  something a test file can know.

## v0.2.3 - 2026-09-07

### Breaking Changes

- **deploy**: the Cloudflare Tunnel is gone. The `cloudflared` service,
  `docker/cloudflared.yml`, `NEWS_RADAR_TUNNEL_ID` and the credentials-file
  detection that used to switch on the `tunnel` compose profile
  (`scripts/setup.py`) are all removed. **The report is served on the LAN and
  published nowhere**: `NEWS_RADAR_HTTP_PORT` (8088) is the only way in, and it
  is no longer "for local debugging". Anything that used to answer on the public
  hostname stops answering the moment the connector is stopped. `--profile
  tunnel` still parses and is now a no-op - it starts exactly what `up -d`
  starts - so an old command in somebody's shell history does nothing
  surprising. Two follow-ups for an existing deployment: point `ops.site_url` at
  `http://caddy:8080/` (it resolves over the compose network and needs no
  published port), and delete `docker/tunnel-credentials.json`. `.gitignore`
  keeps ignoring that path deliberately, so a machine that still has one cannot
  commit it by accident. Putting the report back on the internet is now a
  decision for whatever fronts it, made outside this project.

- **deploy**: `docker/cloudflared.yml` no longer names this deployment. The
  tunnel id moved to `NEWS_RADAR_TUNNEL_ID` in `.env` and is passed as the
  argument to `run`, and the ingress hostname is gone entirely - a single
  catch-all rule sends everything arriving on the tunnel to `caddy:8080`, and
  which hostname that is already lives in Cloudflare DNS. The id could not stay
  in the file as a variable because **cloudflared does not expand environment
  variables inside its own config**, while Compose does expand them in
  `command:`. **An existing deployment must set `NEWS_RADAR_TUNNEL_ID` before
  starting `--profile tunnel`**, or the connector starts with no tunnel to run
  and the site goes back to Cloudflare `1033`. `cloudflared tunnel list` prints
  the id; the credentials file already carries the same one. What this gives up
  is the `http_status:404` rule that used to sit behind the named one, which
  only ever guarded against the account owner routing a stray hostname here.
  Verified with cloudflared itself: `tunnel ingress validate` answers `OK` and
  `tunnel ingress rule <url>` matches rule #0 to `http://caddy:8080`.

- **keywords**: `config/frequency_words.txt` is now a local file created from
  `config/frequency_words.txt.example`, exactly like `config.yaml`, and is
  gitignored. It holds no secret; the reason is the upgrade. A tracked file that
  a deployment edits cannot survive the `git checkout <tag>` every deploy runs.
  **Upgrading goes one of two bad ways**, both measured on a throwaway clone: a
  file left as the release shipped it is **deleted** by the checkout, because it
  was tracked in the old commit and is not in the new one - the radar would then
  match nothing and every search feed would be skipped; a file the deployment
  **edited** makes git refuse the checkout outright (`error: Your local changes
  to the following files would be overwritten by checkout ... Aborting`) and the
  upgrade stops. Untracking it is what removes both. After checking out this
  version, run
  `python scripts/setup.py` (or copy the `.example` by hand) **before** starting
  the stack; `setup.py --check` now fails while the file is absent rather than
  calling the checkout ready. Changing the groups for everyone still means
  editing the `.example` and cutting a version.

### Fixes

- **store**: `open_db()` refuses a store whose `user_version` sits between `0`
  and `SCHEMA_VERSION` instead of returning a connection to it. That case fell
  through all three branches, so a build with a newer schema would have read an
  older file as if it matched - a query silently reading a column that means
  something else now. Unreachable today (`SCHEMA_VERSION` is `1`), and the point
  is that the day someone bumps it is a loud one: the error names both versions
  and says to write the migration first.

### Features

- **deploy**: `docker-compose.yml` reads every directory a deployment owns -
  `config/`, `output/`, `backups/` - from one variable, `NEWS_RADAR_HOME`,
  resolved relative to the compose file. Unset it is `..`, the repository root,
  which is exactly where those directories already are: a dev checkout behaves
  as before. A deployment sets it to `.` and keeps its data beside the compose
  file, with no git checkout on that machine at all - which is the point, since
  the way this project has already lost a file is `git checkout <tag>` deleting
  a path the new commit does not carry. The crawl service also names a published
  image, `ghcr.io/dtbao-embedded-dev/news-radar:${NEWS_RADAR_VERSION:-latest}`,
  keeping `build:` beside it so a checkout still builds what it is editing.
  `caddy`'s `/srv` mount moved with the others: leaving it behind would have the
  crawl publish to one directory and the web server serve another.
- **deploy**: pushing a `v*` tag now publishes that image. `.github/workflows/
  image.yml` builds `linux/amd64` and pushes `<version>` and `latest` to GHCR,
  refusing a tag the `VERSION` file disagrees with - `VERSION` is baked into the
  image, so a mismatch would have the running container report a version that
  was never published. The image name is spelled out in both the workflow and
  the compose file, and `tests/test_deploy.py` pins that the two agree.
- **deploy**: the stack can update itself. A `watchtower` service behind the new
  `autoupdate` compose profile polls GHCR once a day, pulls a newer `:latest`
  and recreates **only** the crawl container - it is the one carrying
  `com.centurylinklabs.watchtower.enable`, because caddy is `2-alpine` and
  cloudflared is pinned to an exact version and neither should upgrade itself
  unreviewed. The profile is opt-in for the same reason the tunnel one is: on a
  dev checkout this would pull `:latest` over the image just built. A recreate
  re-attaches the same bind mounts, so an update still cannot touch anything
  under `NEWS_RADAR_HOME`. Freezing a deployment is `NEWS_RADAR_VERSION` on its
  own: watchtower polls the tag the running container was created from, and a
  version tag does not move. **This does not have a safety net yet.** A release
  that fails to load its config exits before `ops.Health` is ever constructed,
  so a crash-looping container alerts nobody - measured, 9 restarts in 45
  seconds with zero health lines - and `ops.heartbeat_url` ships empty. Arm a
  monitor before turning `autoupdate` on.
- **crawl**: `python -m news_radar --check` reports config keys the shipped
  template has and the running config does not, then exits - `1` when there is
  one, `0` when there is not. This is the half of `scripts/setup.py --check`
  that a deployment still needs after it stops being a checkout: the image
  carries `config.yaml.example` at `/app/config-templates/`, deliberately not
  under `/app/config`, which the deployment's own directory is mounted over. The
  rules are the same as `setup.py`'s - missing keys only, never differing
  values, and never keys inside a list item - and the two implementations stay
  separate on purpose: `setup.py` runs before anything is installed and may not
  `import yaml`, while the image has PyYAML and can parse properly.
- **setup**: `scripts/setup.py` names every key that `config.yaml.example` has
  and the local `config.yaml` does not, and `--check` exits `1` when there is
  one. The documented contract already claimed this and no code had ever done
  it, which is how a deployment ran a whole release on `report.mode:
  incremental` after the template had moved on. Missing keys only, never
  differing values: `ops.site_url` and the `ai.*` endpoint are meant to differ
  on a real deployment, and a check that fires every upgrade is one nobody
  reads. Reported in every mode, fatal only under `--check` - an absent key
  still falls back to the code default, so the stack starts either way.
- **setup**: `--check` also fails when a file `setup.py` is meant to create is
  missing, instead of printing what it would create and exiting `0`. Same
  documented promise ("required files exist"), same gap between it and the code.

## v0.2.2 - 2026-09-06

### Fixes

- **render**: every day link on a day page reaches the day it names. The
  snapshot in `days/` used to carry `index.html`'s own day list verbatim, and a
  relative href resolves against the file carrying it - so clicking any date on
  `/days/2026-09-06.html` asked for `/days/days/<date>.html` and got a 404. The
  day list is now written for the depth of the page carrying it, which is the
  only block in which the two files differ.
- **config**: the shipped template moves to `report.mode: daily`, so a message
  covers the same window the page does - the whole local day, minus what that
  channel has already been told. Under `incremental` a story missed by one
  refused cycle was never offered again, because the next cycle only reads its
  own run. The **default** for an absent key stays `incremental`: an upgrade
  that never mentioned the key must not change what a phone receives. An
  existing deployment has to set it by hand.
- **notify**: a story on Telegram or Discord is spelled the way the page spells
  it - the title and the local publication time, `--` when the source gave none.
  The source ids left the page in v0.2.1 and now leave the message with it, so a
  reader comparing the two is comparing one report with itself. `notify.stamp()`
  is the shared formatter and the display zone is threaded from `app.timezone`
  down to both channels, so a message cannot read an hour off the page it
  mirrors.
- **render**: a story opens in a new tab instead of replacing the report.
  `rel="noopener noreferrer"` was already on every story link; `target="_blank"`
  is the half it was missing. The group and day navs move around this same
  report and deliberately stay in the tab.

## v0.2.1 - 2026-09-06

- **render**: the page is redesigned around a sticky left rail - the run's
  numbers, the filter, a per-group jump list with counts and the day list stay
  on screen while the stories scroll - in a container 80% of the viewport wide
  (92% below 900px, where the rail stops sticking). A story is now its title and
  its timestamp on one line, nothing else: the relevance score and the source
  ids are no longer rendered, though both remain in the store. The top
  `report.rank_threshold` of each group are marked by a heavier title instead of
  a coloured rule and background. `[hidden] { display: none !important; }` is now
  required and asserted, because `li.story` is a grid and an author `display`
  otherwise beats the browser's `[hidden]` rule and the filter hides nothing.

## v0.2.0 - 2026-09-05

### Fixes

- **release**: `release.py` forces UTF-8 on stdout before it prints anything.
  `--dry-run` shows the changelog section it is about to publish, and this
  project's changelog is this project's own prose - a `Điện tử` in a P2 entry
  was enough to end the run with `UnicodeEncodeError` on a cp1252 Windows
  console, *after* the preflight had reported six green checks. The command
  `release-flow.md` tells you to run first was the one that could not run, and
  a release tool that cannot show the release is a release cut blind
- **deploy**: the crawl service sets its own `dns:` (1.1.1.1, 8.8.8.8) instead
  of borrowing the host's resolver, which brings `r_embedded` back from the
  dead. It had been failing **every cycle** with `Name or service not known` -
  one of the eight fixed feeds gone, and nothing louder than one warning line a
  cycle to say so. The name was the whole problem: `www.reddit.com` did not
  resolve on the homelab **host** either, while `reddit.com` resolved and then
  301'd to the name that would not. Two dead ends were tried and are recorded so
  nobody tries them twice - `reddit.com` inherits the redirect, and
  `old.reddit.com` resolves and then answers 350 kB of HTML instead of the feed.
  A public resolver answers correctly, and the crawl talks to a dozen hosts it
  does not control, so owning its resolution is right regardless. Verified
  2026-09-05: 63,997 bytes of Atom, 25 items parsed
- **notify**: the daily AI summary is sent **before** the story messages, not
  after. A cycle can push dozens of story messages - eighteen of them on
  2026-09-05, when a keyword change made 43 stories newly unsent - and a
  summary behind that is a summary nobody scrolls back up to find. The two
  sends stay independently guarded, so a refused summary still cannot cost the
  stories their turn
- **crawl**: the end-of-cycle line that begins `the page shows ...` was counting
  the store, not the page. The two agree until the keyword file is edited
  mid-day: the store still holds the morning's rows for a group that no longer
  exists, while `render.write()` walks the current label list, so the line
  claimed 110 stories across 9 groups for a page showing 84 across 6. Counted
  over the rendered labels now - a line that says "the page shows" has to mean
  the page. The orphaned rows stay in the store until retention prunes them,
  which is correct: they are history, they are simply not today's report

### Features

- **sources**: a second Google News template, `google_news_en`, and it is not a
  duplicate of the Vietnamese one - the locale decides which press is searched
  at all. Measured on 2026-09-05 across the six shipped groups, `hl=vi&gl=VN`
  returned 48 usable stories and **every one of them was in the AI group**: the
  Vietnamese press does not write about ESP32, RTOS or RISC-V, so five of the
  six requests a cycle were coming back empty. `hl=en&gl=US` returns 218 across
  all six. Both ship enabled, because dropping the Vietnamese one would take
  the local AI coverage with it - eighteen search requests a cycle now instead
  of twelve. Measured but **not** changed: HN Algolia stays on `search_by_date`.
  Relevance-sorted without a window answers with stories a median 2450 days old,
  and relevance with a seven-day window halves the usable yield (77 stories to
  35) because seven days of HN does not hold twenty posts about ESP32
- **sources**: `typoTolerance=false` on the HN Algolia template. Algolia's
  default typo tolerance was matching 41,612 stories for `RTOS` where `ESP32`
  matches 1,308, and `FreeToken` posts for `FreeRTOS`; `search_by_date` then
  returned the most recent of that noise, so the RTOS group came back **0
  usable of 20** every cycle and had done since it was written. Off, it is
  strictly better on all six shipped groups - 97 usable stories a cycle instead
  of 77, and RTOS goes from 0 to 18. The keyword file needed no change: with
  typo tolerance off, `RTOS` beats a longer `FreeRTOS` on both engines, 30
  stories to 14
- **keywords**: the shipped `frequency_words.txt` now hunts AI. Two groups
  replace three: **AI** for the news and **AI Repos** for open-source projects,
  while `Embedded Linux`, `Rust on MCU` and `Security` are gone - six groups
  instead of seven. Neither AI group could be written as plain terms, and
  that is worth knowing before editing them: matching is **substring, not word-boundary**, so a term
  `AI` would match said, maintain, chain, fail, email, training and Ukraine.
  The boundary therefore lives in a `/regex/`, which is run against the
  original title where the capitals also help; the plain terms are all long
  phrases (`artificial intelligence`, `large language model`, `tri tue nhan
  tao`) that are safe as substrings. The primary terms were picked from
  measurement rather than taste: quoted as a phrase, `artificial intelligence`
  returned 6 relevant hits of 6 on HN Algolia and `open source AI` returned 6
  open-source AI projects of 6, where a bare `LLM` returned 3 of 6. A
  side-effect worth recording: the eight fixed feeds had contributed **zero**
  matches across the store's first twenty runs, because every group was an
  English embedded term while more than half the fixed items are Vietnamese
  consumer tech - the AI group is broad enough that `hn`, `lobsters` and
  `hackaday` now land on the page for the first time
- **ai**: the day's matches now get a summary, one line per keyword group - the
  group's name and at most two sentences about what actually stood out in it,
  in Vietnamese. It sits above the stories on the page and is rewritten every
  cycle; the same line-per-topic text goes to Telegram and Discord **once a
  local day**, at or after `ai.notify_at_hour`, because a page is somewhere you
  go and a message is something that interrupts you - forty-eight interruptions
  a day saying roughly the same thing is how a channel gets muted, taking the
  outage alerts with it. A group whose day held nothing notable is left out of
  the prompt entirely rather than given a sentence saying so, which is what
  keeps the message a glance. "Once a day" is not remembered in memory: the
  summary rides in the existing `reported` table under `summary:<local date>`,
  per channel, so a container that restarted at noon still knows this morning's
  went out. This task (P6-4) had been recorded as deliberately not built,
  against an API key, a per-run bill and a third runtime dependency - and one
  of those three had quietly expired: `Fetcher.post_json()` already exists, so
  an OpenAI-compatible `/v1/chat/completions` is a POST with a bearer header
  and **no new import**. The other two are opt-in, `ai.enabled` shipping
  `false`, so a config that says nothing about `ai` upgrades untouched and
  never reaches the network. Naming the wire format rather than a vendor is
  what makes the bill optional too: OpenRouter, DeepSeek, Groq and a local
  Ollama all answer the same endpoint - and none of those needs a key, so an
  unset `OPENAI_API_KEY` sends no `Authorization` header at all rather than an
  empty bearer token, and `ai.enabled: true` without one starts fine. That is
  where this section parts company with the notification channels, which are
  fatal without their secrets: a channel cannot work without one, while
  refusing to start here would be the config telling you your own LAN server
  does not exist. And it may never cost a cycle -
  `summarize()` has exactly one failure mode, no summary, and a refused
  endpoint adds nothing to the run's problem list, so it can neither withhold
  the heartbeat ping nor trip an ops alert
- **fetch**: `post_json()` takes caller-supplied headers, which is what lets an
  authenticated endpoint be talked to without a second HTTP client in the tree.
  They are merged *underneath* the transport's own rather than over them, so a
  caller can add a header and can never take one away - losing the User-Agent
  to a typo is the 403 on both Reddit sources arriving from a new direction
- **ops**: a run that fails silently is now visible. A radar cannot report its
  own death - a killed container, a host that lost power and a daemon that never
  came back all look identical from inside: silence. So each clean cycle GETs a
  dead-man's switch (`ops.heartbeat_url`), and the alarm is the ping that stops
  arriving. Immediately before it, the crawl fetches its own published page
  (`ops.site_url`): a non-200 withholds the ping and counts the cycle as failed,
  which is what finally notices the tunnel connector going away while every
  other log line still says success. A ping is a claim that the cycle worked, so
  `crawl()` now returns the reasons it should not be called one - a storage or
  render failure, an unusable keyword file, or every enabled source failing at
  once, none of which used to be more than a line in a log nobody reads. The
  reverse is deliberate too: a monitor that refuses the ping is a warning and
  never an alert, because the radar is fine and the thing that would have told
  you so is the thing that broke. Those same reasons now arrive on Telegram and
  Discord: **two** failed cycles in a row send one message naming them, and the
  first clean cycle after sends one saying it recovered - two messages for an
  outage of any length, because a broken thing repeats every thirty minutes and
  an alert that repeats with it is one you learn to swipe away, taking the next
  real one with it. The alert takes a different escaping rule than a story does
  on each channel: Telegram gets no `parse_mode` at all, so a stray `<` in an
  exception message cannot cost the one message you must not lose, while Discord
  is escaped because it renders Markdown in plain content whether asked to or not.
  Sending an alert logs one `alerted N of M channel(s)` line at `WARNING`,
  including when every channel took it - found by the live run, where a
  successful alert left no trace in `docker logs` but an unexplained two-second
  gap, and the quietest thing in the file should not be the feature whose whole
  purpose is visibility
- **ops**: the store has a backup - one dated copy per day under `backups/`,
  taken with SQLite's own online-backup API rather than by copying the file,
  because the crawl holds the connection open and a `-wal` mid-flush can produce
  a filesystem copy that opens cleanly and is missing the last write. It is
  written under a `.part` name and renamed into place, so an interrupted backup
  is never left looking like a good one, and the newest `ops.backup_keep` are
  kept - the filename *is* the rotation key, so nothing has to parse a name back
  into a date. Two orderings carry the weight: the copy is taken **immediately
  before** the prune and inside the same guard, so a store that cannot be backed
  up is never pruned either; and `backups/` sits outside `storage.data_dir`
  entirely, mounted only into the crawl service, because Caddy serves that
  directory to the public web and a dated copy of the whole archive in it would
  be one Caddyfile line from being downloadable by anyone with the URL. Restore
  stays a documented three-command procedure rather than a flag on the one
  process that must not be running while it happens
- **ops**: the archive has a ceiling - the shipped `config.yaml` now sets
  `storage.retention_days: 90` instead of `0`, so `news.db` and `output/days/`
  stop growing without bound. The *default* for an absent key stays `0`: an
  existing deployment that never mentioned the key must not start deleting rows
  because it was upgraded. A new `ops` section carries the four keys the rest of
  this entry needs - `heartbeat_url`, `site_url`, `backup_dir` and
  `backup_keep` - and all four ship inert or safe, so a config written before
  this version runs unchanged. A mistyped heartbeat url is refused at startup
  rather than at the moment it was supposed to save you: a url that silently
  never reaches its monitor is one more place for exactly the failure the
  heartbeat exists to catch
- **deploy**: the tunnel - `https://news.dtbao.org` now serves the report. The
  Cloudflare Tunnel connector runs as a `cloudflared` service inside the compose
  stack rather than on the host, which is what lets the origin be `caddy:8080`
  at all: a tunnel running on the host cannot resolve a docker service name, and
  restarting one that already carries other hostnames costs those too. The
  ingress is a committed file (`docker/cloudflared.yml`) because a tunnel id is
  not a secret; only `docker/tunnel-credentials.json` is, and it is gitignored.
  The service sits behind the `tunnel` compose profile, so a checkout without
  that credentials file starts exactly what it started before instead of a
  container crash-looping on a missing mount. `scripts/setup.py` adds
  `--profile tunnel` by itself when it sees the credentials file, so installing
  is still the same two steps on a machine that publishes and on one that does
  not
- **crawl**: the senders - a cycle that finds something new now pushes it to
  Telegram and Discord instead of only writing the page. Only what is **new**
  goes out: the run is read back out of the store, diffed against the per-channel
  seen-set, and a story is recorded as sent only after the message carrying it
  was accepted - so a crash between the two re-sends rather than losing it, and
  enabling Discord later does not replay everything Telegram already had. A
  cycle with nothing new sends nothing at all rather than an empty message.
  `report.mode` finally does something: `incremental` pushes this run's new
  matches, `current` pushes the whole shortlist every cycle, `daily` pushes
  everything today that has not gone out yet. Messages are split at a group
  boundary first and an item boundary second, never through the middle of a
  story, and every title is escaped for the channel it is going to - Telegram's
  HTML and Discord's Markdown break on different characters, and an unescaped
  one costs the whole message rather than one headline. A throttled channel is
  slept for exactly as long as it asked (`Retry-After`, capped at a minute)
  instead of a guess, and a refused channel costs neither the page nor the
  other channel
- **crawl**: the store and the page - `python -m news_radar --once` now writes
  what it found instead of only printing it. Every shortlisted story lands in
  `output/news.db`, keyed by the same dedup key the ranking uses: the row keeps
  the date it was first seen, the earliest timestamp any source reported for it,
  and the accumulated set of sources that carried it, so a story re-found
  tomorrow is the same row rather than a second one. The page is then rendered
  from the **store**, not from the run in memory - it shows the whole local day,
  which is what makes a restart at noon still publish what the morning found.
  `output/index.html` and an immutable `output/days/<date>.html` are written each
  cycle: one section per keyword group in the keyword file's own order, empty
  groups included, the first `report.rank_threshold` of each highlighted, and
  every title, link and source escaped on the way in. The page carries a dark
  mode that remembers the choice, a search box that folds diacritics the way the
  matcher does, and links to every past day - with no external stylesheet,
  script or image, so it still reads when the network it reports on is down.
  `storage.retention_days` prunes rows and day files past the window in the same
  pass, `0` keeping everything. A locked database or a full disk costs the page,
  never the fetch. Nothing is notified yet
- **crawl**: the selection layer - `python -m news_radar --once` now prints a
  grouped, deduped, ranked shortlist instead of a raw item count. Every item is
  checked against the `[GLOBAL_FILTER]` exclusions first and dropped outright if
  one hits, then matched against each keyword group: plain terms compare on a
  folded title, so a keyword typed `dien tu` finds `Điện tử`, while a `/regex/`
  runs against the original title. `+` terms are all required and any `!` term
  blocks that group alone. Copies of one story collapse onto a single dedup key,
  keeping the earliest timestamp and the union of the sources that carried it,
  and each group is ordered by source weight, how many sources carried the story
  and how fresh it is - weights from `rank.*` - then cut to the group's `@n`,
  falling back to `report.max_per_group`. A story with no timestamp scores zero
  for freshness and one dated in the future scores no more than one published
  now. Nothing is stored, published or notified yet
- **crawl**: the fetch layer - `python -m news_radar --once` now pulls real
  items from the eight fixed feeds and from a search built out of every
  keyword group in `frequency_words.txt`, and prints a count per source.
  Adding a keyword group adds a hunting path with no code change. RSS, Atom
  and the HN Algolia JSON API are all read; a source that times out, is
  blocked or answers with something that is not a feed costs one warning line
  and never the run. Requests carry an identifying User-Agent and are spaced
  per hostname, so Reddit does not answer 403 and Google News does not
  throttle. Nothing is filtered, stored or notified yet
- **docker**: `Dockerfile` for the crawl service, base image pinned by digest,
  so `docker compose up -d` now builds and runs the whole stack
- **crawl**: `python -m news_radar` - the entrypoint and schedule loop, with
  `--once` for a single cycle. `SIGTERM` is honoured mid-interval and one
  failed cycle does not end the service
- **config**: load and validate `config.yaml` against every documented
  default; an enabled notification channel with no secret refuses to start,
  and a feed id that YAML turned into a boolean is rejected with the reason

### Fixes

- **caddy**: the SQLite store is no longer downloadable from the site.
  `output/` holds `news.db` next to the pages because the crawler writes one
  volume, and the file server was handing it to anyone who asked for
  `/news.db` - the whole archive in a single request - while `browse` published
  a listing of everything else in the directory. Requests for the store and its
  `-wal` / `-shm` / `-journal` siblings now answer `404`, and directory listing
  is off; `index.html` already links every day snapshot, so nothing a reader
  needs was behind it. Worth taking before `news.dtbao.org` reaches the public
  internet in P5
- **config**: both shipped search templates now ask for recent stories rather
  than relevant ones, so the freshness half of the ranking finally does
  something. Google News takes a `when:7d` window and Hacker News is queried
  through `search_by_date` with `tags=story`; before this every search hit
  scored exactly the source term and the order inside a group was arbitrary.
  Measured against the shipped keyword file: ten stories now clear that floor
  where none did. It costs volume on Google News - the Vietnamese index holds
  almost no recent embedded coverage, so seven queries return sixteen items
  instead of two hundred and fifty three - but the items that were dropped were
  three to eight months old and were filling whole groups
- **setup**: `--check` reports a blank notification secret and exits non-zero
  instead of calling the checkout ready when it cannot start
- **setup**: flush stdout before handing over to docker, so its output lands
  under the line that announces it instead of above the banner in a piped log

## v0.1.0 - 2026-09-05

### Features

- **setup**: one homelab bootstrap script, same behaviour on Windows and Linux
- **setup**: bring the stack up directly instead of printing the command to run
- **release**: `release.py` with the branch chain, the tag and the push
- **release**: take the changelog from a hand-written `Unreleased` section
  instead of generating it from commit subjects; a release with nothing
  recorded is refused

### Fixes

- **release**: check the tag on the push remote rather than always `origin`
- **setup**: point at the compose command that can actually start
- **docker**: publish Caddy on a free host port; `8080` is taken by ntfy

### Build

- **config**: config templates and the homelab docker stack
