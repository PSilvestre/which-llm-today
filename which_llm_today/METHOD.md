# How Which LLM Today? makes a pick

The default asks which tracked coding model has the strongest recent quality evidence. A point is a local ranking unit. It is neither a pass percentage nor the probability that a model wins. The three toggles select what matters. Each recommendation uses the same calculation and date as the corresponding chart point.

## Effort levels

Arena comparisons use Max for all models except Gemini 4 Neon, which uses xHigh for both quality and cost. These labels refer to provider settings and do not imply equal compute. Every reference to Arena Max below follows that selection. We exclude Neon High runs, even on dates without xHigh results. The Blender study has no Neon row. Its missing values exclude Neon from comparisons requiring that study.

## Source audit

Reviewed 14 December 2026. Priority reflects the usefulness of each measurement for the decision. Several sources cannot meaningfully share a scale. Only the first two enter aggregate coding quality. Named studies use their own published scores.

| Priority | Publisher and evidence | Role and limits |
| --- | --- | --- |
| 1 | [Agent Arena](https://arena.ai/resources/agent-arena-signals) covers real agent sessions across many workloads. The [published dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) includes dates, session counts and intervals. | The Code or Overall Max-effort index supplies the baseline. A separate [cost series](https://arena.ai/blog/agent-categories-and-cost) supplies median USD per task across workloads at Max. User mix and overlapping sessions limit comparisons. Irregular releases can miss short outages. |
| 2 | [LiveNerf by ninjahawk](https://github.com/ninjahawk/livenerf) repeats a fixed 78-question panel in Claude Code. | Coding only. Limited adjustment of up to 2.4 points in either direction. The small repeated panel was selected for Opus. Fable's bridge uses the same items. Neither generalizes to every task. Astra receives no adjustment. |
| 3 | [Vals AI](#coding-duration) reports three fixed task suites. | One relative time input to Coding. Named workloads each use one suite for all three metrics. |
| 4 | [One-Shot 3D Bench by cfahlgren1](https://huggingface.co/datasets/cfahlgren1/oneshot-3d-bench/tree/6ed20f3b4b569dfb4c8ff760eed72a8c8479c64c) runs the same two Blender tasks across models. | Creative cost and time only. No quality vote. One run per model per task gives no reliable estimate of variance. |
| 5 | [MarginLab](https://marginlab.ai/methodology/) runs fixed SWE-Bench Pro tasks. | Optional context only. We read its [daily status feed](https://marginlab.ai/status.json) at High effort. Different harnesses, a short local history and separate [noncommercial terms](https://marginlab.ai/license/) limit use. |
| 6 | [Tokrate](https://tokrate.dev/methodology) aggregates contributor telemetry. | Response speed in tokens per second. The median includes first-token wait and excludes tool runs. Mixed effort, workloads, tokenizers and sample sizes make this unsuitable for scoring task duration or quality. |
| 7 | [Codex Radar](https://codexradar.com/#intelligence-trends) publishes run scores and individual task intervals. | Daily context only. Four selected tasks and one model family cannot represent general coding performance. |

### Independent evidence

Use one Arena series per model and workload. The `agent_capability` file supplies the index and intervals. The `agent` file supplies only `cost_per_task_p50`. Its older quality score has a different scale and never enters the ranking. Task categories, other effort levels, filtered leaderboards and copies of the same index supply no extra votes. LiveNerf's measured and bridge files describe different models on one panel. We reject ambiguous duplicate dates and exclude a model appearing in both files. We skip controls, per-family rows, served-model mismatches, unknown CLI or harness versions and runs with fewer than 70 scored questions.

The [Tokrate public board](https://tokrate.dev/openapi.public.json) contributes a single provider-specific series for Codex with OpenAI or Claude Code with Anthropic. We omit unknown providers and mixed clients. Dates use the UTC midpoint of rolling 24-hour buckets on its 30-day board. See [Tokrate's terms](https://tokrate.dev/terms).

We omit republished composites, complaint counts, social sentiment and archives without verified reuse terms. We also leave out short probes with changing tasks or too little comparable history. Adding a feed requires a documented access route, evidence of what it measures independently and an offline parser test.

## Quality

1. Use the latest Max release in Arena's `code` category for Coding or `overall` for General. Creative uses Overall as an explicitly labelled proxy because the Blender study supplies no compatible quality index. Only models present on that release can rank. Ignore earlier releases for the current pick, even if a watched model disappears. Withhold the pick when the release is more than 14 UTC days old.
2. Divide the published index by 10 to put changes on a convenient point scale.
3. In Coding, for each model with a matching LiveNerf series, compare its mean score over the release day and preceding two days with the preceding 14 days. Require at least two recent days, including the release day or the previous day, and five earlier days. Stop at the first change in CLI version, test arm or harness hash.
4. Clip the difference to ±10 percentage points and multiply by 0.24. Add that to the baseline. A five-point drop subtracts 1.2 ranking points. Missing evidence leaves the baseline unchanged. The adjustment stays absent in the report.

General and Creative use the unadjusted baseline. The Coding multiplier is a judgment about the limited reach of a repeated panel. It bounds the effect of a few unusual days. It is not a fitted probability or a 24% share of a weighted average. The panel's change calculation is our own. The widget does not reproduce LiveNerf's statistical test.

## Cost and time

Coding and General use [Arena task costs](https://arena.ai/blog/agent-categories-and-cost) by default. Arena considers at most the first three tasks per session. Its [leaderboard](https://arena.ai/leaderboard/agent) reports a rolling 60-day median. Consecutive releases can share observations. Cost covers all tasks even when quality uses the Code category. Match Max effort, exact model name and UTC publication date. Skip null costs. A missed day stays missing. Cost-only views stop ranking an Arena cost release after 14 days.

### Coding duration

The [Arena download](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) omits duration. We use [dated results](studies.csv) from three Vals AI studies. The dates follow each leaderboard’s published edition. A six-hour feed refresh does not rerun a study. Hour-and-minute values have minute precision even though we store seconds.

| Workload | Published edition | Harness and limits |
| --- | --- | --- |
| [Terminal-Bench 4.1](https://www.vals.ai/benchmarks/terminal-bench-4-1) | 12 Dec 2026 | Mini-SWE-agent, 66 tasks, three runs. Includes non-software tasks. The 4.1 regrade and original 4.0 runs count once. |
| [Web apps · Vibe Code 1.1.1](https://www.vals.ai/benchmarks/vibe-code-v1-1-1) | 11 Dec 2026 | OpenHands builds web apps against test suites. |
| [Code Migration 1.1](https://www.vals.ai/benchmarks/code-migration-v1-1) | 9 Dec 2026 | Pi migrates existing code. No Gemini 4 Neon result. |

Within a named workload, use its published score in percent, dollars per test and mean minutes per test for every toggle. No Arena baseline, LiveNerf adjustment, confidence interval or next-release backtest applies. Mixed scores use the same two-point default trade-off as Coding. These adjusted scores are no longer percentages.

For Coding, divide each model’s mean minutes by the geometric mean of Fable 5.2, Opus 5.5 and Astra 6.3 on that same study. These three reference models have complete coverage. Changing the watchlist leaves this reference unchanged. Take the geometric mean of the three ratios, which gives each task suite one third of the log weight. This keeps longer migration tasks from dominating shorter tasks. A relative time of 0.80× represents 20% less time than the reference. Models missing any study remain unranked whenever aggregate Time is on. The first complete set is dated 12 December.

The three studies use different harnesses and one publisher. They supply one timing factor, with no additional quality votes. Enabling Time preserves Arena Code, the LiveNerf adjustment and Arena median cost. Effort and tasks may differ between studies and Arena. Combining price and time ranks trade-offs and does not predict an individual bill or session.

### Codex effort comparison

[Codex Radar](https://codexradar.com/data/intelligence-trends.json) reports scores out of 150 for a weighted four-task suite. We use the newest contiguous series with the same compatibility key. Each Medium, High or XHigh run needs a grade and four complete author intervals. Identical intervals for the same model and effort count once.

Group runs by model, effort and UTC date of the last task’s completion. Average the published scores and the elapsed minutes per task separately with equal weight per run. Timings exclude idle gaps and judging. Radar selects successful author intervals, which can bias the times.

The graph and the Radar source’s JSON `lines` and `values` show High minutes per task. The `efforts` array follows watchlist order and maps dates to each available effort’s `score` and `minutes`. The table compares efforts on the same day. A dash means no complete run at that effort. No results carry forward or affect the cross-model pick.

### Local duration references

You can supply either CSV under `$XDG_CONFIG_HOME/model-pulse/` (normally `~/.config/model-pulse/`). No automated requests go to the leaderboard pages. The software license covers the code. Check data terms before redistributing tables or charts.

| Local file | Header | Source and units |
| --- | --- | --- |
| `public-terminal.csv` | `model,date,seconds` | Vals AI Terminal-Bench 4.1 mean seconds per test. Older files with an extra `usd` column also work. We ignore that column. |
| `public-duration.csv` | `model,date,minutes` | [Agent Arena](https://arena.ai/leaderboard/agent) overall P50 minutes per task at Max effort |

Enable the optional local override with `which-llm-today enable local`. A supplied Terminal-Bench file then replaces the aggregate timing input with minutes for Coding only. Use `which-llm-today disable local` to restore the aggregate. Use one row per exact catalog name and UTC publication date in YYYY-MM-DD form. Omit missing measurements. The parser rejects duplicate model dates, future dates and invalid numbers. The study date identifies an edition, not the day every task ran.

General uses local Arena duration. Coding can use that source if Terminal-Bench is disabled or unavailable. Missing models stay unranked when Time is selected. Missing Arena prices never fall back to a different benchmark. Select Creative explicitly to compare Blender tasks.

### Creative

The [bundled table](workload.csv) contains cost and duration pairs for 15 models from the 11 December 2026 edition of One-Shot 3D Bench. Each agent wrote Blender code for an aircraft and a locomotive at High effort. We average the two dollar amounts and the two durations in minutes separately. Claude and GPT figures estimate API list-price equivalents for subscription runs. Other agents use the costs reported by Pi. Runtime depends on hardware, tools and provider load.

### Trade-offs

| View | Rule |
| --- | --- |
| Quality | Highest adjusted quality |
| Cost | Lowest reported USD per task |
| Time | Lowest relative time or minutes per task |
| Cost + Time | Lowest product of USD and the selected time metric |
| Quality plus Cost or Time or both | Highest quality after the selected trade-offs below |

For each selected trade-off, subtract `penalty × log2(cost / 10 USD)` or `penalty × log2(minutes / 20)`. For relative time, the deduction is `penalty × log2(relative time)` with 1× as the reference. The reference values set the score origin. They have no effect on ordering. The default penalty is two points per doubling, so a model twice as expensive needs two extra quality points to tie. A model twice as expensive and twice as fast breaks even when both matter equally.

Time alone shows one point per fixed study edition. Coding and General use the quality release date when Quality is on and the cost release date for Cost or Cost + Time. Each release uses only the latest study published by that date. A newer edition replaces the entire previous cohort. Arena medians instead require exact dates. Missing required inputs exclude the model. Ties use watchlist order.

## Reading uncertainty

- **Coverage** counts eligible models. One eligible model provides no head-to-head evidence.
- **Close call** means a gap of at most two quality points, at most 5% relative to the runner-up in lower-is-better views, or overlapping intervals with a challenger.
- **Intervals** come from Arena. We divide both endpoints by ten. For the overlap check we shift them by the same adjustments as the score. That treats the adjustments as fixed and ignores their uncertainty. The result is a warning, not a significance test.
- **Sensitivity** reruns the pick at 0, 0.12, 0.24 and 0.36 points per percentage point of drift. Mixed views also halve and double the penalty, one change at a time.
- **One date** means one observed quality release for that exact model and category. A new model may rank immediately. It inherits no other model's history and appears in a trial only once its next result exists.

## Validation

`which-llm-today backtest` evaluates quality against the next unadjusted Arena release in the same category. Even when cost or time is selected, this test evaluates quality alone. It compares multipliers 0, 0.12, 0.24 and 0.36. Zero is the baseline. The application never tunes its active multiplier on the evaluation results.

- **Hits** count picks tied for the best next score. **Changed picks** counts differences from the unadjusted recommendation.
- **Gap MAE** is the mean absolute error in predicted pairwise score differences, in ranking points. First average all model pairs on one release, then average releases equally.
- **Mean regret** is the average difference between the best next score and the next score of the model we picked. Zero means no lost points.

Each comparison requires at least two tracked models at the start and all of them on the next release. New arrivals sit out that comparison. The CLI reports how many comparisons included each model. A zero count means no evidence. Adjacent releases can share sessions and an unchanged winner can make hit rate look deceptively good.

**Historical replay** reconstructs picks from today's cache with data dated at or before each release. Publishers can revise old values. **Recorded predictions** use the first locally captured forecast and first observed outcome from consecutive releases. The capture date must precede the target publication date. Skipped releases, changed watchlists and different workloads never form a pair. No retrospective entries are manufactured.

Sync, refresh and settings changes record the day's pick, scores, evidence, settings and candidate weight predictions in `public-predictions.json` beside preferences. Unchanged observations on the same UTC day are deduplicated. The log contains local model names and stays on this machine. Run `which-llm-today predictions --json` for the selected workload, watchlist and LiveNerf setting. Deleting the log clears local predictions. Demo and read-only commands do not record picks.

## Dates, storage and network

All dates are UTC. The graph shows up to 30 days. Source charts end at the newest watched reading. The latest date for each model appears separately. Overview quality charts end today and can have gaps after the latest release. A dot is an observation. Solid lines connect adjacent observations. Dashed lines bridge missing days or extend an isolated point for visibility. Missing values stay `null` in JSON and never enter a mean.

A first sync reads published history where available. Subsequent checks normally run every six hours. The client uses conditional requests when supported, honors numeric Retry-After delays, and backs off after failures. Manual refreshes respect a minimum interval of 60 seconds or one hour for MarginLab. The client identifies itself and fetches the same feeds for every watchlist. No account, prompts, model keys or watchlist are sent. Publishers still see ordinary HTTP request metadata.

The optional MarginLab feed is off by default. Enabling it stores at most 120 daily observations locally per model. **Source: [MarginLab (marginlab.ai)](https://marginlab.ai/)**. Review its [license](https://marginlab.ai/license/) before enabling it. Commercial use or redistribution requires separate permission. Its data never enters exported charts.

Disabling a feed hides its cached rows and stops requests. Delete `model-pulse/public-v3.json` in your XDG cache to clear all cached feeds. On first use, older model names, view and penalty settings can be read without importing measurement history. Invalid settings fall back to defaults and the next edit saves the old file as `public.invalid.json`.

## Reuse and attribution

Arena's leaderboard dataset and cfahlgren1's One-Shot 3D Bench are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We filter and rescale the Arena data, extract and average the task figures and combine them as described above. LiveNerf publishes its project under [MIT](https://github.com/ninjahawk/livenerf). Data publishers do not endorse the picks. Keep the credits and links when sharing adapted results. The software's Apache 2.0 license does not relicense third-party measurements.
