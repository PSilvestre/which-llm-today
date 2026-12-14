# How Which LLM Today? makes a pick

The default asks which tracked coding model has the strongest recent quality evidence. A point is a local ranking unit. It is neither a pass percentage nor the probability that a model wins. The three toggles select what matters. Each recommendation uses the same calculation and date as the corresponding chart point.

## Source audit

Reviewed 14 December 2026. Priority reflects the usefulness of each measurement for the decision. Several sources cannot meaningfully share a scale. Only the first two enter the quality calculation.

| Priority | Publisher and evidence | Role and limits |
| --- | --- | --- |
| 1 | [Agent Arena](https://arena.ai/resources/agent-arena-signals) covers real agent sessions across many workloads. The [published dataset](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) includes dates, session counts and intervals. | The overall Max-effort index supplies the entire baseline. User mix and overlapping sessions limit comparisons. Irregular releases can miss short outages. |
| 2 | [LiveNerf by ninjahawk](https://github.com/ninjahawk/livenerf) repeats a fixed 78-question panel in Claude Code. | Limited adjustment of up to 2.4 points in either direction. The small repeated panel was selected for Opus. Fable's bridge uses the same items. Neither generalizes to every task. Astra receives no adjustment. |
| 3 | [One-Shot 3D Bench by cfahlgren1](https://huggingface.co/datasets/cfahlgren1/oneshot-3d-bench/tree/6ed20f3b4b569dfb4c8ff760eed72a8c8479c64c) runs the same two Blender tasks across models. | The only source of workload cost and wall time. No quality vote. One run per model per task gives no reliable estimate of variance. |
| 4 | [MarginLab](https://marginlab.ai/methodology/) runs fixed SWE-Bench Pro tasks. | Optional context only. We read its [daily status feed](https://marginlab.ai/status.json) at High effort. Different harnesses, a short local history and separate [noncommercial terms](https://marginlab.ai/license/) limit use. |
| 5 | [Tokrate](https://tokrate.dev/methodology) aggregates contributor telemetry. | Response speed in tokens per second. The median includes first-token wait and excludes tool runs. Mixed effort, workloads, tokenizers and sample sizes make this unsuitable for scoring task duration or quality. |

### Independent evidence

We take one overall Arena series per model. Task categories, other effort levels, filtered leaderboards and copies of the same index supply no extra votes. LiveNerf's measured and bridge files describe different models on one panel. We reject ambiguous duplicate dates and exclude a model appearing in both files. We skip controls, per-family rows, served-model mismatches, unknown CLI or harness versions and runs with fewer than 70 scored questions.

The [Tokrate public board](https://tokrate.dev/openapi.public.json) contributes a single provider-specific series for Codex with OpenAI or Claude Code with Anthropic. We omit unknown providers and mixed clients. Dates use the UTC midpoint of rolling 24-hour buckets on its 30-day board. See [Tokrate's terms](https://tokrate.dev/terms).

We omit republished composites, complaint counts, social sentiment and archives without verified reuse terms. We also leave out short probes with changing tasks or too little comparable history. Adding a feed requires a documented access route, evidence of what it measures independently and an offline parser test.

## Quality

1. Use the latest publication in Arena's overall Max series. Only models present on that release can rank. Ignore earlier releases for the current pick, even if a watched model disappears. Withhold the pick when the release is more than 14 UTC days old.
2. Divide the published index by 10 to put changes on a convenient point scale.
3. For each model with a matching LiveNerf series, compare its mean score over the release day and preceding two days with the preceding 14 days. Require at least two recent days, including the release day or the previous day, and five earlier days. Stop at the first change in CLI version, test arm or harness hash.
4. Clip the difference to ±10 percentage points and multiply by 0.24. Add that to the baseline. A five-point drop subtracts 1.2 ranking points. Missing evidence leaves the baseline unchanged. The adjustment stays absent in the report.

The multiplier is a judgment about the limited reach of a repeated panel. It bounds the effect of a few unusual days. It is not a fitted probability or a 24% share of a weighted average. The panel's change calculation is our own. The widget does not reproduce LiveNerf's statistical test.

## Cost and time

The [bundled table](workload.csv) contains the two published cost and time pairs for each of 15 models from the 11 December 2026 edition of One-Shot 3D Bench. The date identifies the source revision. Individual runs may have occurred earlier. Each agent wrote Blender code for an aircraft and a locomotive at High effort. We average the two dollar amounts and the two durations in minutes separately. Claude and GPT figures estimate API list-price equivalents for subscription runs. Other agents use the costs reported by Pi. Runtime depends on hardware, tool calls and provider load. The score gives no credit for the quality of the generated 3D models.

| View | Rule |
| --- | --- |
| Quality | Highest adjusted quality |
| Cost | Lowest mean USD per task |
| Time | Lowest mean minutes per task |
| Cost + Time | Lowest product of mean USD and mean minutes |
| Quality plus Cost or Time or both | Highest quality after the selected trade-offs below |

For each selected trade-off, subtract `penalty × log2(cost / 10 USD)` or `penalty × log2(minutes / 20)`. The reference values set the score origin. They have no effect on ordering. The default penalty is two points per doubling, so a model twice as expensive needs two extra quality points to tie. A model twice as expensive and twice as fast breaks even when both matter equally.

A mixed view pairs **Max quality** with **High workload measurements**. It cannot tell you how long a Max-effort session would take. The fixed edition applies only to Arena releases on or after its publication. Cost-only, time-only and cost × time charts have one sample for that edition. Missing required inputs exclude the model. Ties use watchlist order.

## Reading uncertainty

- **Coverage** counts eligible models. One eligible model provides no head-to-head evidence.
- **Close call** means a gap of at most two quality points, at most 5% relative to the runner-up in lower-is-better views, or overlapping intervals with a challenger.
- **Intervals** come from Arena. We divide both endpoints by ten. For the overlap check we shift them by the same adjustments as the score. That treats the adjustments as fixed and ignores their uncertainty. The result is a warning, not a significance test.
- **Sensitivity** reruns the pick at 0, 0.12, 0.24 and 0.36 points per percentage point of drift. Mixed views also halve and double the penalty, one change at a time.
- **Backtest** compares today's rule and Arena alone with the raw leader on the next release. Each trial requires at least two tracked models on the first date and all of those models on the next. New arrivals wait until the following trial. Later observations cannot change a historical pick. Publishers can revise history and adjacent releases may share sessions. A hit measures persistence of a leaderboard result, not success on your task.

## Dates, storage and network

All dates are UTC. The graph shows up to 30 days. Source charts end at the newest watched reading. The latest date for each model appears separately. Overview quality charts end today and can have gaps after the latest release. A dot is an observation. Solid lines connect adjacent observations. Dashed lines bridge missing days or extend an isolated point for visibility. Missing values stay `null` in JSON and never enter a mean.

A first sync reads published history where available. Subsequent checks normally run every six hours. The client uses conditional requests when supported, honors numeric Retry-After delays, and backs off after failures. Manual refreshes respect a minimum interval of 60 seconds or one hour for MarginLab. The client identifies itself and fetches the same feeds for every watchlist. No account, prompts, model keys or watchlist are sent. Publishers still see ordinary HTTP request metadata.

The optional MarginLab feed is off by default. Enabling it stores at most 120 daily observations locally per model. **Source: [MarginLab (marginlab.ai)](https://marginlab.ai/)**. Review its [license](https://marginlab.ai/license/) before enabling it. Commercial use or redistribution requires separate permission. Its data never enters exported charts.

Disabling a feed hides its cached rows and stops requests. Delete `model-pulse/public-v2.json` in your XDG cache to clear all cached feeds. On first use, older model names, view and penalty settings can be read without importing measurement history. Invalid settings fall back to defaults and the next edit saves the old file as `public.invalid.json`.

## Reuse and attribution

Arena's leaderboard dataset and cfahlgren1's One-Shot 3D Bench are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We filter and rescale the Arena data, extract and average the task figures and combine them as described above. LiveNerf publishes its project under [MIT](https://github.com/ninjahawk/livenerf). Data publishers do not endorse the picks. Keep the credits and links when sharing adapted results. The software's Apache 2.0 license does not relicense third-party measurements.
