"""Compatibility entry point for installations using the original JSON helper."""

import sys

from which_llm_today.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["--json", *sys.argv[1:]]))
