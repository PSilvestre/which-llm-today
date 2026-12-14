# Which LLM Today? data feed

The [benchmark dashboard](https://which-llm-today.pedrosilvestre.com/) uses this branch’s `data.json`. The interface lives in the same Astro project as pedrosilvestre.com.

Run the following from a clean release checkout of `main`, adjusting the path to this branch’s checkout.

```sh
uv run --locked python ../which-llm-today-pages/build.py
```

The builder reads the CLI’s version 2 report in temporary XDG directories. It runs one sync and checks all seven views for each of four workloads. It rejects a changed input for the same model, metric, workload and release date.

- `views` holds the Coding aggregate. Quality comes from Arena Code and LiveNerf, cost from Arena medians and relative time from three Vals AI studies.
- `studies` holds Terminal-Bench, Vibe Code and Code Migration. Each uses its own score, price and time across all toggles.
- `radar` holds the independent GPT-6.3 Astra Max daily series from Codex Radar. A missing context feed leaves rankings intact.

The refresh workflow on `main` runs every six hours once the repository is public and the repository variable `BENCHMARKS_APPROVED` is set to `true`. Only the final job can write to Git, and it updates only `data.json` on the `site` branch. GitHub Pages stays disabled.

See the [method and credits](https://github.com/PSilvestre/which-llm-today/blob/main/which_llm_today/METHOD.md) for the original datasets, transformations and licenses.
