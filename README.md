<h1 align="center">Which LLM Today?</h1>
<p align="center"><strong>Choose a coding model from your terminal or Linux taskbar.</strong><br>
Compare quality over time, then see what changes when you factor in cost and completion time.</p>

<p align="center">
  <a href="https://which-llm-today.pedrosilvestre.com/">Compare models online</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#desktop">Desktop</a> ·
  <a href="which_llm_today/METHOD.md">Scoring and sources</a> ·
  <a href="LICENSE">Apache 2.0</a>
</p>

<p align="center">
  <img src="docs/demo.webp" width="524" alt="The graph tracks four models. Toggling cost and time changes the recommendation. The Sources tab shows individual measurements."><br>
  <sub>The shared desktop panel with simulated data. Live releases are sparser.</sub>
</p>

Start with **Claude Fable 5.2**, **Claude Opus 5.5**, **GPT-6.3 Astra** and **Gemini 4 Neon**. Add models from the local catalog. Hover over the graph to inspect a day, open **Why?** to see how close the race is, or switch to **Sources** to check the evidence.

Gemini 4 Neon uses Arena’s xHigh runs. The other defaults use Max. Code Migration and Blender have no Neon measurements. Neon can still rank in Web apps, Terminal and the Coding views without Time.

The workload menu changes what the graph measures.

| Workload | Quality | Cost | Time |
| --- | --- | --- | --- |
| **Coding** · default | Arena Code at Max, with a small LiveNerf adjustment when available | Arena median at Max across all workloads | Relative time across three Vals AI studies |
| **Terminal** | Terminal-Bench 4.1 | Same tests | Minutes per test |
| **Web apps** | Vibe Code 1.1.1 | Same tests | Minutes per test |
| **Migration** | Code Migration 1.1 | Same tests | Minutes per test |
| **General** | Arena Overall at Max | Arena median at Max | Local Arena median at Max |
| **Creative** | Arena Overall as a proxy | Two Blender tasks at High | Same Blender runs |

**Turning on Time** keeps the same quality and cost inputs. Coding gives each of the three studies equal weight. A relative time of 0.80× means 20% less time than the [fixed reference](which_llm_today/METHOD.md#coding-duration). All three results are required. Each individual study shows its own quality percentage, USD and minutes. General needs a [local duration reference](which_llm_today/METHOD.md#local-duration-references).

**Sources → Codex Radar** compares Medium, High and XHigh by score out of 150 and minutes per task. The graph tracks High duration. Hover over a day to compare efforts, or run `which-llm-today history radar` for the daily table. These four tasks have no effect on the cross-model recommendation.

**Dashed lines** show missing days. A single point can have a dashed guide across the graph. The label **1 date** means the model has one published quality observation. It can rank today but has no measured trend yet.

## Quick start

On Linux with [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer, run from a checkout.

```sh
uv run --locked which-llm-today --demo show
uv tool install .
which-llm-today
```

The demo works offline after installation. The last command downloads public measurements. No API keys or model calls are needed. The watchlist stays on your machine.

## Desktop

Both widgets share the graph, model list, and settings with the CLI. Toggle **Quality**, **Cost** and **Time** in any combination. Leave at least one on.

| Desktop | Run from this checkout |
| --- | --- |
| Linux system tray | `uv run --locked --extra tray which-llm-today tray` on a desktop with a tray host. Add `--demo` before `tray` for a temporary offline session. |
| DankMaterialShell 2+ | With [just](https://just.systems/), run `just install-dms`. Enable **Which LLM Today?** in Plugins and add it to your bar. Click the transparent pill to open the graph or right-click to refresh. |

Keep the checkout in place. Tray startup is optional. Use `just tray-autostart enable` or `just tray-autostart disable`. To remove the DMS link, run `just uninstall-dms`. The installers leave other installations alone.

## Terminal

```sh
which-llm-today workload coding  # or terminal, web, migration, general, creative
which-llm-today view qc          # quality and cost
which-llm-today why              # intervals, adjustments and sensitivity
which-llm-today history arena    # original index by release date
which-llm-today sources          # ages, configurations, errors and credits
which-llm-today models           # * marks tracked models
which-llm-today add "Claude Sonnet 5.5"
which-llm-today remove "Claude Sonnet 5.5"
which-llm-today disable tokrate  # stop fetching and hide its data
which-llm-today enable tokrate
which-llm-today predictions      # local picks as they appeared
which-llm-today backtest         # winner accuracy, gap error and regret
which-llm-today export pick.svg  # save a new chart with attribution
which-llm-today --json show      # version 2 report from cache
```

Use `q`, `c`, `t`, `qc`, `qt`, `ct` or `qct`. In a mixed quality view, `penalty 2` means doubling either cost or duration costs two points. With Quality off, lower wins. Cost + Time minimizes their product.

Run `sync` to check due feeds or `refresh` to request an earlier check. The widgets check automatically. A failed update keeps the last valid snapshot. After 14 days without an Arena release, quality views withhold the pick. Creative cost and time work offline. The backtest separates historical replay from predictions saved before a later release. It compares four LiveNerf multipliers without tuning them on the test results.

Preferences and recorded picks live under `$XDG_CONFIG_HOME/model-pulse/` in `public.json` and `public-predictions.json`. Measurements live in `$XDG_CACHE_HOME/model-pulse/public-v3.json`. The default roots are `~/.config` and `~/.cache`. To update the standalone CLI after pulling changes, run `uv tool install --reinstall .`. For DMS, rerun `just install-dms`.

## Contributing

Run `just install-dev` once with [prek](https://prek.j178.dev/) installed. Run `just check` for lint and offline tests, `just smoke` for installation checks and `just demo` to rebuild the animation with FFmpeg. Install the optional tray dependency with `uv sync --locked --extra tray` to include the offscreen panel test.

New sources need a published access route, clear reuse terms, an offline fixture, and an explanation of what they measure independently. See the [method and source audit](which_llm_today/METHOD.md).

## Credits

Code © 2026 PSilvestre and contributors, under [Apache 2.0](LICENSE). Keep the [NOTICE](NOTICE) with redistributions. If you share a chart, please keep its project and source credits visible.

[Arena](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) and [One-Shot 3D Bench by cfahlgren1](https://huggingface.co/datasets/cfahlgren1/oneshot-3d-bench) provide the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) data adapted for comparisons. Thanks to [ninjahawk/LiveNerf](https://github.com/ninjahawk/livenerf) and [Tokrate](https://tokrate.dev/) for change and speed data. The fixed studies come from [Vals AI](https://www.vals.ai/benchmarks/terminal-bench-4-1). [Codex Radar](https://codexradar.com/#intelligence-trends) supplies daily scores and task timings. You can supply local [Agent Arena](https://arena.ai/leaderboard/agent) durations. The optional [MarginLab](https://marginlab.ai/license/) feed is off by default and has separate noncommercial terms.
