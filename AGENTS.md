# Which LLM Today?

This repository provides a CLI, a DMS widget and a Linux tray. Read which_llm_today/METHOD.md for the scoring method and source audit. Run `just install-dev` once and `just check` before handing off changes.

- Keep the DMS plugin ID `modelPulse` and the `model-pulse` cache and configuration paths stable across display name changes.
- Keep parsers in `sources.py`, state in `app.py`, scoring in `report.py` and the versioned JSON interface in `cli.py`. Both desktop adapters share `widgets/`. Keep Qt optional. Type new Python functions.
- Read published data only. Never send prompts, a watchlist, or credentials to providers.
- Count independent measurements once. Document source overlap, weights, units, date windows and missing data rules in METHOD.md.
- Preserve publication dates and keep missing samples null and use dashed guides only for display. Keep response speed separate from task duration.
- Test the report and CLI with offline fixtures. Use temporary XDG directories for tests that change settings. Keep the existing taskbar transparency and check the panel after UI changes.
