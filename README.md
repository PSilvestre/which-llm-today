# Which LLM Today? data feed

The [benchmark dashboard](https://which-llm-today.pedrosilvestre.com/) uses this branch’s `data.json`. The interface lives in the same Astro project as pedrosilvestre.com.

Run the following from a clean release checkout of `main`, adjusting the path to this branch’s checkout.

```sh
uv run --locked python ../which-llm-today-pages/build.py
```

The builder reads the CLI’s version 2 report. It runs one sync in temporary XDG directories and requests all seven views from that cache. The output contains public dates, names, scores and recommendation metadata. A missing feed or an unknown report format stops the build before it replaces the snapshot.

The refresh workflow on `main` runs every six hours once the repository is public and the repository variable `BENCHMARKS_APPROVED` is set to `true`. Only the final job can write to Git, and it updates only `data.json` on the `site` branch. GitHub Pages stays disabled.

See the [method and credits](https://github.com/PSilvestre/which-llm-today/blob/main/which_llm_today/METHOD.md) for the original datasets, transformations and licenses.
