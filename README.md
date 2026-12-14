# Which LLM Today? on GitHub Pages

Open `index.html` for the last preview. It works offline. The screenshots are captures of the release widget with public measurements.

## Refresh locally

From a clean checkout of the release repository’s main branch, run the following command with the path to this branch’s checkout.

```sh
uv run --locked python ../which-llm-today-pages/build.py
```

The builder reads the CLI’s version 2 report. It runs one sync in temporary XDG directories and requests all seven views from that cache. It saves only public dates, names, scores and recommendation metadata. A missing feed or an unknown report format stops the build before it replaces the snapshot. The page flags checks older than a day and withholds a quality pick after 14 days without an Arena release.

## Deployment

The release repository’s `pages.yml` workflow builds a new Pages artifact every six hours. It checks out the current `main` and `site` branches separately. It never commits generated data. A failed build leaves the previous deployment intact. The preview in Git tracks only the last manual build.

For launch after approval, the release repository must be public, Pages must use GitHub Actions and the repository variable `PAGES_APPROVED` must be set to `true`. The workflow can then run manually on `main` or on its schedule. Keep Pages disabled for private testing.

See [the scoring method and dataset credits](https://github.com/PSilvestre/which-llm-today/blob/main/which_llm_today/METHOD.md). The [project license](https://github.com/PSilvestre/which-llm-today/blob/main/LICENSE) covers the code.
