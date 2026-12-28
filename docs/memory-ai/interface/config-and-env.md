---
title: Config Keys, Keyword File and Environment
category: interface
purpose: Every key in config.yaml, the frequency_words.txt syntax, and every environment variable news-radar reads.
status: active
updated: 2026-12-28
source: src/news_radar/config.py, src/news_radar/keywords.py, config/config.yaml.example, config/frequency_words.txt.example, src/news_radar/summarize.py
confidence: confirmed
verified_at: 2026-12-28
keywords: config.yaml, ~source_id, pinned group, opper_releases, match_excerpt, max_age_days, when:1d, today only, STM32, AI Model Release, NEWS_RADAR_HOME, NEWS_RADAR_VERSION, NEWS_RADAR_HTTP_PORT, WATCHTOWER_POLL_INTERVAL, ops, heartbeat_url, site_url, site_check_url, backup_dir, backup_keep, retention_days, ai, ai.enabled, ai.api_url, similar, similar.enabled, similar.api_url, similar.model, similar.threshold, similar.timeout_s, ai.model, max_per_run, OPENAI_API_KEY, frequency_words.txt, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, DISCORD_WEBHOOK_URL, TZ, NEWS_RADAR_CONFIG, schedule.interval_minutes, report.html, rank weights, GLOBAL_FILTER
order: 1
---

# Config Keys, Keyword File and Environment

> `config.yaml` holds behaviour and is safe to commit as a template.
> `frequency_words.txt` holds what to hunt for. The environment holds every
> secret, and nothing else.

## config.yaml

Loaded from `NEWS_RADAR_CONFIG`, default `config/config.yaml`. Any key omitted
falls back to the default below.

**The Default column is `config.py`'s `DEFAULTS`, not what the template ships**,
and the two disagree on purpose in seven places (marked inline). A default is what
an *absent* key falls back to, so it has to be the harmless value: an upgrade
that never mentioned `storage.retention_days` must not start deleting rows, and a
clone with no `feeds` should fail the "nothing to hunt" gate rather than silently
inherit somebody's feed list. The template is free to be opinionated because
someone chose it.

| Key | Type | Default | Meaning |
|-----|------|---------|---------|
| `app.timezone` | str | `Asia/Ho_Chi_Minh` | Timezone used when rendering timestamps; storage stays UTC |
| `schedule.interval_minutes` | int | `30` *(template ships `10`)* | Sleep between crawls in the in-process loop. The default stays at the half-hour an upgrade inherits - an absent `schedule` section must not triple a running deployment's request rate. A cycle costs 35-57 s for the shipped 22 requests, so ten minutes still leaves the process idle most of the interval; what it does change is the traffic at the two hosts that throttle first, Google News and HN Algolia |
| `schedule.run_on_start` | bool | `true` | Crawl immediately on container start instead of waiting one interval |
| `feeds[]` | list | `[]` *(template ships 16)* | Fixed feeds - see [[news-sources]] |
| `feeds[].id` | str | - | Stable id; used in `sources`, in the report, and as the `reported` key |
| `feeds[].name` | str | - | Display name on the page |
| `feeds[].url` | str | - | Feed URL |
| `feeds[].enabled` | bool | `true` | Skip without deleting the entry |
| `feeds[].rank_weight` | float | `1.0` | Per-source multiplier in the source term of the score |
| `feeds[].match_excerpt` | bool | `false` | Match this source on `title + excerpt` instead of the title alone - the group's `!` terms and `[GLOBAL_FILTER]` widen with it. Opt-in per source because reading the excerpt everywhere was measured at **42% more matches, all noise** (1031 -> 1460 across twelve live sources). One shipped feed sets it, `gh_trending`, whose titles are bare `owner/repo`. An anchored regex in a group that sees such a source needs `(?=
|$)` rather than `$` - see [[news-search]] |
| `search_templates[]` | list | `[]` *(template ships 3)* | Keyword-driven searches - see [[news-sources]] |
| `search_templates[].id` | str | - | Stable id |
| `search_templates[].url` | str | - | Must contain `{kw}`; the only substitution performed |
| `search_templates[].format` | str | `rss` | `rss`, `atom`, or `hn_algolia_json` |
| `search_templates[].enabled` | bool | `true` | `reddit_search` ships **disabled** in the template - it duplicates the fixed Reddit feed heavily |
| `search_templates[].rank_weight` | float | `1.0` *(template ships `0.8`)* | Search hits rank below front-page hits in the shipped template |
| `search_templates[].match_excerpt` | bool | `false` | The same switch as `feeds[].match_excerpt`; no shipped template sets it |
| `keywords.file` | str | `config/frequency_words.txt` | Path to the keyword file. Gitignored and created by `setup.py` from `frequency_words.txt.example`, so `git checkout <tag>` cannot revert a deployment's tuning |
| `report.mode` | str | `incremental` **(template ships `daily`)** | `incremental` (this run's new matches), `current` (this run's whole shortlist, every cycle), `daily` (the whole local day minus what the channel already got). The template ships `daily` because it reads the same window the page renders, so a phone and the page agree on which stories exist - and a story missed by one refused cycle is offered again instead of lost |
| `report.max_per_group` | int | `0` | Global cap per group, `0` = unlimited; a group's own `@n` overrides it |
| `report.rank_threshold` | int | `5` | The first N of each group are highlighted on the page |
| `report.html` | bool | `true` **(template ships `false`)** | The HTML report. `false` does not merely stop writing the page: the next cycle **deletes** `<data_dir>/index.html` and `<data_dir>/days/*.html`, so the web server has nothing left to serve - a frozen page reads as "no news" rather than "the page is off". `news.db`, the backups and any non-page file in `days/` are never touched, and `ops.site_url` stops being checked. The default is the disagreement with teeth: `true` is the only value an absent key can safely mean, because the alternative would have an upgrade delete a deployment's published page for saying nothing |
| `rank.weight_source` | float | `0.5` | Weight of the source term |
| `rank.weight_frequency` | float | `0.3` | Weight of the cross-source frequency term |
| `rank.weight_freshness` | float | `0.2` | Weight of the freshness term |
| `rank.freshness_half_life_hours` | float | `12` | Age at which the freshness term halves |
| `rank.max_age_days` | int | `0` **(template ships `1`)** | Stories older than this are dropped **before** ranking; `0` = no cut. **`1` is what "only today's news" means here** - a rolling 24 hours, not the calendar day, which at 08:00 would leave the radar almost empty. It is also the half of the window that binds `hn_algolia` (no date filter in its url) and the fixed feeds, which are read whole; the two Google News templates carry `when:1d` as well. Expect the slow groups to look thin - ESP32 and RISC-V see a handful of stories a day. The half-life above cannot do this: freshness reaches 0 after ~2 days, so a three-day-old and a three-year-old story score alike and an archive feed fills a thin group's cap. An entry with **no date is always kept**. The default and the template disagree on purpose - an upgrade must not start discarding what it reported yesterday |
| `storage.data_dir` | str | `output` | Where `news.db`, `index.html` and `days/` live |
| `storage.retention_days` | int | `0` **(template ships `90`)** | `0` = keep everything; otherwise prune rows and day files past the window. The default and the template disagree on purpose - an absent key must never make an upgrade start deleting, while a fresh install should have a ceiling |
| `ops.heartbeat_url` | str | `""` | Dead-man's switch pinged after every clean cycle (healthchecks.io / Uptime Kuma push). `""` = no ping |
| `ops.site_url` | str | `""` | GET immediately before the ping; a non-200 withholds the ping and counts as a failed cycle. **Point it at `http://caddy:8080/`**, which resolves over the compose network: it then tests the web server this stack is responsible for. A public URL here turns somebody else's outage into a failed cycle. `""` = no check. **Ignored entirely when `report.html` is `false`** - `Config.site_check_url()` returns `""` there, because a 404 on a page nobody publishes would withhold the ping and alert after two cycles. The value in the file is left as written, so turning the page back on restores the check |
| `ops.backup_dir` | str | `backups` | Where the daily store backup is written. **Never under `storage.data_dir`** - that directory is served to the public web |
| `ops.backup_keep` | int | `7` | Newest N backups kept; `0` = back nothing up |
| `ai.enabled` | bool | `false` | The AI summary - one sentence under each story, on the page and in the message. Off is the shipped case: a config that says nothing about `ai` never reaches the network and never sees a bill |
| `ai.api_url` | str | `https://api.openai.com/v1/chat/completions` | Any endpoint speaking the OpenAI chat-completions wire format - OpenRouter, DeepSeek, Groq, a local Ollama. Must be an http(s) url, and non-empty when `ai.enabled` |
| `ai.model` | str | `gpt-4o-mini` | Model id, passed through verbatim, and asked **first**. On an endpoint that publishes `:free` models a failure falls through to those rather than to no summary - see [[ai-summary]] |
| `ai.max_per_run` | int | `20` | Stories one cycle will pay to summarise. The rest wait for the next cycle, so a first run against a full store does not send one enormous prompt. Must be >= 1: zero is a prompt with nothing in it, and a cap of zero would silently disable a feature `ai.enabled` says is on |
| `ai.timeout_s` | int | `60` | Per-request timeout for the completion only. `advanced.request_timeout_s` stays the feeds' budget; fifteen seconds would time out every summary while looking like an outage. It is now **per model tried**, and the free models that answer at all measured 13 s, 66 s and 111 s on a 20-story prompt - 60 clears the fastest and cuts off the rest, so raise it if the fallback is meant to land |
| `similar.enabled` | bool | `false` | Cluster the messages on headline meaning as well as shared words. Off clusters on words alone, as before. See [[similar]] |
| `similar.api_url` | str | `http://ollama:11434/v1/embeddings` | Any OpenAI-compatible `/v1/embeddings`; the default is the compose `ollama` sidecar (`--profile similar`). Must be an http(s) url, and non-empty when enabled |
| `similar.model` | str | `all-minilm` | The embedding model. `similar.threshold` was measured against this one |
| `similar.threshold` | number | `0.75` | Cosine at or above which two headlines are one event. Must be in (0, 1]; zero would make every group one message |
| `similar.timeout_s` | int | `30` | The embeddings request's own timeout, >= 1 |
| `notification.enabled` | bool | `true` | Master switch; `false` renders the page and sends nothing |
| `notification.channels.telegram.enabled` | bool | `true` | Needs `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` |
| `notification.channels.discord.enabled` | bool | `true` | Needs `DISCORD_WEBHOOK_URL` |
| `advanced.request_interval_ms` | int | `2000` | Minimum gap between two requests **to the same host**. Feeds only: `_notify()` builds its own Fetcher at `notify.NOTIFY_INTERVAL_MS` (3500 ms), because one message per story would otherwise cross Telegram's group rate limit - see [[notify-channels]] |
| `advanced.request_timeout_s` | int | `15` | Per-request timeout; nothing outside the process will kill a hung run |
| `advanced.max_retries` | int | `2` | Retries per request, exponential backoff |
| `advanced.user_agent` | str | `news-radar/{version} (+https://news.dtbao.org)` | `{version}` is substituted from `VERSION`; an anonymous UA gets 403 from Reddit |
| `advanced.debug` | bool | `false` | Verbose per-source logging |

**No secret ever appears in this file.** A leaked `config.yaml` must be harmless.

## frequency_words.txt

**A local file, like `config.yaml`.** `config/frequency_words.txt.example` is
what ships; `setup.py` copies it to `config/frequency_words.txt` on a fresh
checkout and never overwrites it afterwards, and `.gitignore` covers the copy.
The reason is the upgrade, not secrecy. A tracked file a deployment edits cannot
survive the `git checkout <tag>` a deploy used to run, and **the two ways it
fails are opposite** - both measured on a throwaway clone rather than reasoned
about:

| The local file is | `git checkout <new tag>` does |
|-------------------|-------------------------------|
| untouched, as the release shipped it | **deletes it.** The radar then matches nothing and every search feed is skipped |
| edited - a deployment's tuned groups | **refuses.** `error: Your local changes to the following files would be overwritten by checkout ... Aborting`, and the upgrade stops with nothing changed |

So tuning is not silently reverted, as this file used to claim; it is the
*untuned* case that loses a file, and the tuned one that blocks the deploy until
somebody reaches for `git checkout -f` and loses it anyway. Untracking removes
both. Changing the groups **for everyone** means editing the `.example` and
cutting a version - that is still a technical change and still belongs in the
changelog.

Plain text, UTF-8. **A blank line separates one group from the next**, and each
group is counted, capped and displayed independently.

| Line form | Meaning |
|-----------|---------|
| `word` | Match if the title contains this term (case- and diacritic-insensitive) |
| `+word` | **Required**: the title must contain this as well, on top of matching the group |
| `!word` | **Excluded**: a title containing this never matches the group |
| `@n` | Cap this group at `n` items after ranking |
| `/pattern/` | Match by regular expression, against the **original** title |
| `~source_id` | **Pinned**: only items from this fixed feed (a `feeds[].id`) may join the group; several lines allowed. The group is never sent to the search templates |
| `=> Label` | Display name for the group on the page and in messages |
| `# comment` | Ignored |

A group may have **no plain term at all**, provided it has at least one
`/pattern/` and a `=> Label`; the label is then what the search templates query.
That is the only way to hunt for a term without also matching it loosely, and
the reason it exists is in [[news-search]]: a plain term is compared on the
folded title, so `RTOS` and `RTOs` are the same string to it, and a regex placed
*beside* a plain term cannot help because the two are OR-ed. A group with
neither a plain term, a labelled regex nor a labelled `~source_id` is refused.

A group with a `~source_id` and a `=> Label` may have **no term and no regex**:
every entry of its feed(s) then belongs to it (`+`/`!` lines still apply). This
is for a source that already did the finding - the shipped `AI Model Release`
group is `~opper_releases`, `~models_dev`, `~vakati_releases`, `@10` and
`=> AI Model Release`, nothing else.
Search templates skip a pinned group, because every hit they returned would
carry the template's id and be rejected. A `~source_id` that names no enabled
fixed feed is reported by `__main__._unknown_pinned_sources()` as an ERROR
and a cycle problem every cycle (search template ids do not count). 🟢

A pinned group is never clustered: each model is one message, however many of
its feeds list it - see [[similar]]. A deployment that runs a tracker group **alone** wants
`rank.max_age_days: 7` and `@0`: at `1` an entry the tracker lists more than a
day after its release date is never reported, and over a week's window `@10` is
spent by entries already sent. `max_age_days` is global, so beside news groups
it stays at `1` and the late entries are lost. 🟢

The **first plain term** of a group is the group's *primary term*: it is what gets
substituted into the search templates. Later plain terms widen the local match but
generate no extra requests.

A group named `[GLOBAL_FILTER]` is special: its `!` lines are applied to every
item from every source before grouping, and it produces no output section.

Worked shape:

```
# hunt embedded firmware stories, at most 10 per run
ESP32
ESP-IDF
+firmware
!tuyen dung
@10
=> Embedded

[GLOBAL_FILTER]
!coupon
!giveaway
```

Here `ESP32` is the primary term - the search templates are queried with it - while
`ESP-IDF` only widens local matching. `+firmware` narrows both.

## Environment variables

The only place secrets live. In the container they come from the `.env` beside
the compose file - `docker/.env` in a checkout, the deployment root otherwise;
outside it, from the real environment.

| Variable | Required | Default | Read by |
|----------|----------|---------|---------|
| `TELEGRAM_BOT_TOKEN` | when Telegram is enabled | - | `notify/telegram.py` |
| `TELEGRAM_CHAT_ID` | when Telegram is enabled | - | `notify/telegram.py` |
| `DISCORD_WEBHOOK_URL` | when Discord is enabled | - | `notify/discord.py` |
| `OPENAI_API_KEY` | only if the endpoint wants one | - | `__main__.py`, handed to `summarize.summarize()`. Unset (or blank) sends **no `Authorization` header at all**, which is what a LAN SGLang/vLLM/Ollama expects |
| `NEWS_RADAR_CONFIG` | no | `config/config.yaml` | `config.py` |
| `TZ` | no | `Asia/Ho_Chi_Minh` | container clock; `app.timezone` still wins for rendering |

### Read by Compose, not by any Python here

These four never reach the application. Compose substitutes them while it parses
`docker-compose.yml`, so a typo in one is a wrong mount or a wrong image rather
than a config error the code could report.

| Variable | Default | What it decides |
|----------|---------|-----------------|
| `NEWS_RADAR_HOME` | `..` | The directory holding `config/`, `output/` and `backups/`, resolved relative to the compose file. Unset is the repository root, which is a checkout's own layout; a deployment sets `.` and keeps its data beside the compose file with no git checkout on the machine |
| `NEWS_RADAR_VERSION` | `latest` | Which published image the crawl service runs. Pinning it freezes a deployment or rolls one back, **on its own**: watchtower polls the tag the running container was created from, and a version tag does not move. Republishing that same tag is the one thing that gets past it |
| `NEWS_RADAR_HTTP_PORT` | `8088` | Caddy's published host port, for local debugging only |
| `WATCHTOWER_POLL_INTERVAL` | `86400` | Seconds between GHCR polls, when the `autoupdate` profile is on |

**`NEWS_RADAR_HOME` set wrong fails loudly, and leaves a mess.** Measured rather
than assumed, because the first guess written here was that it would come up
clean and publish a report with no history - it does not. Docker **creates** a
bind-mount path that does not exist, as `root`, so the container gets three
empty directories; `load()` then cannot find `config.yaml`, `main()` returns `1`,
and `restart: unless-stopped` loops it - 9 restarts in 45 seconds when measured.
Two consequences worth knowing before the typo happens:

- the failure is in `docker logs` and **nowhere else**. It exits before
  `ops.Health` exists, so no channel is told - see [[crawl-cli]];
- the root-owned directories it left behind cannot be removed without `sudo`,
  which is its own small surprise on a homelab.

The silent version of this failure is a different mistake: copying `config/`
across during a migration but not `output/news.db`. Then the config loads, the
run succeeds, and the page is published with no history. [[setup-homelab]]
carries the value each layout wants and moves nothing.

Startup validation: a channel that is `enabled: true` with its variable missing is
a **fatal config error**, not a warning.

**`ai` is the deliberate exception.** `ai.enabled: true` with no `OPENAI_API_KEY`
starts fine, because a channel genuinely cannot work without its secret while an
endpoint on the LAN authenticates nobody - refusing to start would be the config
file telling the operator their own server does not exist. What the fatal check
was really protecting is visibility, and that is covered: a hosted endpoint with
no key answers 401, and `summarize()` logs it at WARNING every cycle. Only
`ai.api_url` is required when the summary is on. Silently not sending is the failure mode
this project most wants to avoid. `scripts/setup.py` checks the same rule before
the container is ever started - see [[cli-scripts]].
