---
title: News Sources and Search Paths
category: data
purpose: Every source news-radar pulls from - the fixed feed list, the keyword-driven search URL templates, and what each one returns.
status: active
updated: 2026-12-28
source: config/config.yaml.example, src/news_radar/fetch/feeds.py, src/news_radar/fetch/search.py
confidence: confirmed
verified_at: 2026-12-28
keywords: sources, feeds, opper_releases, models_dev, models.dev, vakati_releases, vakati, openrouter rss, opper, model releases, RSS, Atom, match_excerpt, gh_trending, openai, huggingface, esp_idf_releases, cnx_esp32, hnrss, lobste.rs, hackaday, lwn, reddit, vnexpress, genk, tinhte, google news rss, hn algolia, search url, user-agent
order: 1
---

# News Sources and Search Paths

> Two kinds of source feed the same pipeline. **Fixed feeds** are fetched whole
> every run and filtered locally. **Search feeds** are built at runtime from each
> keyword group, so the keyword travels into the URL and the source does the
> first cut.

## Fixed feeds

Fetched in full on every run, then matched against `frequency_words.txt`. Adding
one is a config edit, never a code edit.

| id | Name | URL | Format | Language | Notes |
|----|------|-----|--------|----------|-------|
| `hn` | Hacker News front page | `https://hnrss.org/frontpage` | RSS 2.0 | en | Third-party bridge over HN; item `comments` link differs from the story link |
| `lobsters` | Lobsters | `https://lobste.rs/rss` | RSS 2.0 | en | Tags live in the title suffix, not a separate field |
| `hackaday` | Hackaday | `https://hackaday.com/blog/feed/` | RSS 2.0 | en | WordPress feed; full body in `content:encoded` - ignore it, titles only |
| `lwn` | LWN headlines | `https://lwn.net/headlines/rss` | RSS 2.0 | en | Subscriber-only items appear with a `[$]` title prefix |
| `r_embedded` | r/embedded | `https://www.reddit.com/r/embedded/.rss` | Atom | en | **Requires a real User-Agent**; the default Python one gets HTTP 403. **Needs its own resolver**: `www.reddit.com` failed to resolve on this homelab - host *and* container - so the crawl service sets `dns: [1.1.1.1, 8.8.8.8]` in `docker-compose.yml`. `reddit.com` resolves and then 301s to the name that will not; `old.reddit.com` resolves and then serves 350 kB of HTML rather than the feed. Neither is a workaround, the resolver is |
| `vnexpress_sohoa` | VnExpress So hoa | `https://vnexpress.net/rss/so-hoa.rss` | RSS 2.0 | vi | **Ships disabled since 2026-10-08** - see *No Vietnamese source ships enabled* below. Description carries an `<img>` tag - strip HTML before matching |
| `genk` | GenK | `https://genk.vn/rss/home.rss` | RSS 2.0 | vi | **Ships disabled**: carries no `pubDate` (0 of 61 on 2026-09-07), so it scores at most 0.30 and never placed. Mixed tech and consumer news |
| `tinhte` | Tinh te | `https://tinhte.vn/rss` | RSS 2.0 | vi | **Ships disabled since 2026-10-08**. Forum-flavoured; heavier duplicate rate than the others |
| `gh_trending` | GitHub Trending | `https://mshibanami.github.io/GitHubTrendingRSS/daily/all.xml` | RSS 2.0 | en | Third-party mirror - GitHub publishes no trending feed. **The only source with `match_excerpt: true`**: every entry is titled `owner/repo` and the description is the only matchable text (1 of 18 matched on the title, 10 with the excerpt). Carries **no dates at all**, so its freshness term is always 0 and `rank_weight` is its whole score. Its own `GitHub Trending` keyword group is what keeps it out of the AI group's way |
| `openai` | OpenAI News | `https://openai.com/news/rss.xml` | RSS 2.0 | en | The full archive, ~1,170 entries every fetch, ~700 kB. A primary source: weighted 1.0 |
| `huggingface` | Hugging Face Blog | `https://huggingface.co/blog/feed.xml` | RSS 2.0 | en | ~860 entries every fetch. **Carries no descriptions at all**, so `match_excerpt` would be inert here even if set |
| `esp_idf_releases` | ESP-IDF Releases | `https://github.com/espressif/esp-idf/releases.atom` | Atom | en | Always the same ten releases, old point releases included, and none of them ages out. At a 12 h half-life anything older than ~2 days scores 0 for freshness, so all ten score identically - weight 1.0 put ten of them in the ESP32 group's twelve slots. Weighted 0.8, only a genuinely fresh release clears the cut, which is the wanted behaviour and means the source shows nothing on a quiet week |
| `cnx_esp32` | CNX Software (ESP32) | `https://www.cnx-software.com/tag/esp32/feed/` | RSS 2.0 | en | Already narrowed by the source's own tag: 27 of 32 entries matched a shipped group on 2026-09-07 |
| `opper_releases` | Opper Model Releases | `https://opper.ai/model-releases/rss.xml` | RSS 2.0 | en | **One of the three sources of the `AI Model Release` group** (alone from 2026-12-04 to 12-28). 60 entries, one per model, titled `<Model> — <Vendor>`, dated day-level at 12:00 UTC, description `<Vendor> released <Model> on <date>.` plus sometimes an Artificial Analysis index. ~3 a day, 10 on a busy one; covers image/audio/robotics models too. Chosen over llm-releases.com, vakati-tech and Simon Willison's `llm-release` tag - see *Model releases: three trackers* below |
| `models_dev` | models.dev | `https://models.dev/rss.xml` | RSS 2.0 | en | Second source of the group since 2026-12-28. 50 entries (~5 weeks), titled with the bare model name, dated midnight UTC, with a one-line description. Open-source database, `github.com/anomalyco/models.dev` (MIT, 8.1k stars): each listing is a commit. Mostly language models |
| `vakati_releases` | Vakati New Models | `https://vakati-tech.ai/new-models/feed.xml` | RSS 2.0 | en | Third source since 2026-12-28. 50 entries (~7 weeks) of new OpenRouter listings, titled `<Model> (<vendor slug>)`, dated to the minute, price and context in the description. Built from OpenRouter: 48 of 48 base models in its span, none missing |

Each entry in `config.yaml` carries an `id`, a `name`, a `url`, `enabled`, and an
optional `rank_weight` (default `1.0`) that feeds the ranking in
[[news-search]].

## Model releases: three trackers

Opper was the only one from 2026-12-04; `models_dev` and `vakati_releases` joined
on 2026-12-28.

Measured 2026-12-04, four live trackers against 15 probe models of the
previous fortnight (first date each listed it):

| Feed | Entries / span | Probes listed | Notes |
|------|----------------|---------------|-------|
| `opper.ai/model-releases/rss.xml` | 60 / 19 days | 12 of 15 | Same-day dates (GPT-6.2 on 11-17); one entry per model |
| `llm-releases.com/feed.xml` | 60 / 11 days | 6 of 15 | Missed MiniMax M4, GLM-5.4, Qwen4; GPT-6.2 dated 12-01; one entry per size (T-Decision x5), plus deprecations and pricing notes |
| `vakati-tech.ai/new-models/feed.xml` | 50 / 52 days | 10 of 15 | OpenRouter listings only - no open-weights model OpenRouter does not serve (Molmo, MedGemma) |
| `simonwillison.net/tags/llm-release.atom` | 30 / 127 days | 2 of 15 | ~1 a week, and mixes `llm-*` plugin releases in |

Re-measured 2026-12-28 on the live homelab, entries dated 12-07..12-25: 🟢

- **It lists late.** 19 of 60 entries never passed `max_age_days: 1`, so they
  were listed more than 24 h after their 12:00 UTC release date (every cycle
  read 60 entries, matched 60 and kept at most 8 of `@10`, which leaves only
  the age cut). How late is not measured.
- **Coverage.** Of 19 new models OpenRouter listed since 12-07, Opper had 14.
  Missing: Hy4.1 flash (Tencent), SubQ Savant 1.5, Nex-IC, Juice 1, Toolcall
  Fast. Also missing, outside OpenRouter: Seed 2.2 Turbo (ByteDance),
  SenseNova 6.9 Flash. No Anthropic, OpenAI, Google, Meta, Mistral, DeepSeek or
  Moonshot model on that list was missing.

**Which trackers were added, and why** (2026-12-28, 29 probes: the 19 OpenRouter
models since 12-07 plus 10 reported elsewhere): 🟢

| Feeds | Probes covered |
|-------|----------------|
| Opper | 14 |
| Opper + vakati | 19 |
| Opper + models.dev | 20 |
| all three | 23 |

- **models.dev is the most reliable of the three**, by its git history: 10 of 12
  December releases were committed on the release day, SubQ Savant 1.5 a day
  later and SenseNova 6.9 Flash three days later.
- **Not covered by any:** ZONOS3-Small, Hy Image 3.5, HappyOyster 1.5, Midjourney
  V9, Suno v6.1, and Muse Video 2 (Opper listed it, then dropped it).
- **Looked at and not used:** OpenRouter's own feed
  (`openrouter.ai/api/v1/models?use_rss=true`, the drop-in if vakati stops, but
  one entry per `(batch)`/`(TEE)`/`(free)` variant); `newaimodels.org` (widest,
  134 entries in December, no feed); `llm-releases.com` (mixes in retirements and
  price notes); DemandSphere's tracker feed (20 entries, flagships only);
  `artificialanalysis.ai`, `llmgateway.io`, `pricepertoken.com` (no feed).

Before this the group was two headline regexes over every source; they
caught write-ups of a launch (mostly `google_news_en`) and missed any title
without a version or a release verb. 🟢

## Search feeds

For every keyword group in `frequency_words.txt`, the group's **primary term**
(the first line of the group) is substituted into each enabled template. One
group with three templates enabled produces three requests per run.

| id | Template | Returns | Substitution |
|----|----------|---------|--------------|
| `google_news` | `https://news.google.com/rss/search?q={kw}+when:1d&hl=vi&gl=VN&ceid=VN:vi` | RSS 2.0 | **Ships disabled since the keyword file reached eleven groups** (thirteen since 2026-09-12) - see the row below. `{kw}` percent-encoded; a multi-word term is wrapped in `%22...%22` to search the phrase. `when:1d` is not optional - without it the engine answers relevance-first and returns hits aged months. It was `when:7d` until 2026-09-12: a week is not a radar, and this template was the one carrying the same story back three and four days running |
| `google_news_en` | the same url with `hl=en&gl=US&ceid=US:en` | RSS 2.0 | Not a duplicate: the locale decides which press is searched. Measured 2026-09-05 over the six shipped groups, `hl=vi` returned 48 usable stories and **all of them were the AI group** - the Vietnamese press does not cover ESP32, RTOS or RISC-V; `hl=en` returned 218 across all six. A template costs one request **per keyword group**, so at thirteen groups `hl=vi` would spend thirteen requests a cycle at the host most likely to throttle, for coverage the five model groups replace - it is switched off. A month later `hl=en` alone carried 8938 of 10998 matched stories on the homelab |
| `hn_algolia` | `https://hn.algolia.com/api/v1/search_by_date?query={kw}&tags=story&typoTolerance=false` | **JSON**, not a feed | `{kw}` percent-encoded; read `hits[]`, fields `title`, `url`, `created_at`, `objectID`. `search_by_date` orders chronologically, so the window needs no epoch computing; `tags=story` drops comment hits, whose title is not a headline. **`typoTolerance=false` is required, not cosmetic**: with it on, Algolia matches 41,612 stories for `RTOS` and `FreeToken` for `FreeRTOS`, and a date sort then returns the most recent of that noise - `RTOS` yielded 0 usable of 20. Off, it is strictly better on every shipped group: 97 usable a cycle instead of 77 |
| `reddit_search` | `https://www.reddit.com/search.rss?q={kw}&sort=new` | Atom | `{kw}` percent-encoded; same User-Agent requirement, and the same resolver requirement |

## No Vietnamese source ships enabled

Since 2026-10-08 all four - `vnexpress_sohoa`, `genk`, `tinhte` and the
`google_news` (hl=vi) template - are `enabled: false` in the template, and
`tests/test_config.py` pins both that and that the entries are still there (the
comments carry the reason; deleting them invites re-adding the feed). Measured
read-only on the homelab store, 2026-09-06..2026-10-08, matched stories by
source:

| Source | Matched stories |
|--------|-----------------|
| `google_news_en` | 8938 |
| `hn_algolia` | 1290 |
| `hn` | 551 |
| `google_news` (vi) | 8 |
| `vnexpress_sohoa` | 3 |
| `genk`, `tinhte` | 0 |

Stories reachable **only** through a Vietnamese source: 11 of 10998, 1 of 2727
in the last week, 9 of the 11 in the `AI` group and most of them English
re-posts from vietnam.vn. The first cycle without `vnexpress_sohoa` and `tinhte`
fetched 3010 raw items in 33.2 s against ~3088 before. Why `tinhte` matched
nothing in a month while enabled was not investigated. 🟢

`hl` / `gl` / `ceid` on the Google template pin the result locale to Vietnamese.
Changing them to `hl=en&gl=US&ceid=US:en` gives the English-language cut of the
same query; both may be enabled at once as two separate template entries.

An item from a search feed is tagged with **both** the template id and the keyword
group that produced it, so the report can say why a story was picked up.

## Field mapping

Every source is normalised into the shape in [[news-item]] before anything else
touches it.

| NewsItem field | RSS 2.0 | Atom | HN Algolia JSON |
|----------------|---------|------|-----------------|
| `title` | `item/title` | `entry/title` | `hits[].title` |
| `url` | `item/link` | `entry/link[@rel="alternate"]/@href` | `hits[].url` (may be null for Ask HN - fall back to the item permalink) |
| `published_at` | `item/pubDate` (RFC 822) | `entry/published` or `entry/updated` (RFC 3339) | `hits[].created_at` (RFC 3339) |
| `source_id` | the config `id` | the config `id` | `hn_algolia` |
| `external_id` | `item/guid` if present, else the link | `entry/id` | `hits[].objectID` |

A missing `published_at` is recorded as `None`, never as "now" - freshness ranking
must be able to tell "no date" from "just published".

## Politeness and limits

| Source | Constraint | Consequence for the fetcher |
|--------|-----------|-----------------------------|
| Reddit (both entries) | Blocks the default Python User-Agent with HTTP 403 | Send an identifying UA such as `news-radar/<version> (+https://news.dtbao.org)` |
| Google News RSS | Throttles repeated queries from one IP; no documented quota | Keep the per-host interval at 2 s or more; a run with 20 keyword groups is 20 requests |
| HN Algolia | Documented ~10 000 requests/hour per IP | Not a practical limit here |
| All | No API keys anywhere | Nothing to store in `.env` for fetching; secrets are notification-only |

The per-host minimum interval is a single config value
(`advanced.request_interval_ms`, default 2000) applied by hostname, not by source
id - `hn` and `hn_algolia` are different hosts, the two Reddit entries are not.

## Adding a source later

1. Add an entry under `feeds:` (fixed) or `search_templates:` (search) in
   `config/config.yaml`.
2. If it returns something that is neither RSS, Atom, nor a JSON shape already
   handled, it needs a parser in `fetch/` - that is a code change and a new task.
3. Record it in the table above and restamp `updated`.
