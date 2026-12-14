"""Install desktop launchers without replacing an existing installation."""

import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def install(target: str, action: str) -> None:
    if target == "dms":
        link = CONFIG / "dms/plugins/ModelPulse"
        if link.is_symlink() and link.resolve() == ROOT:
            if action == "disable":
                link.unlink()
        elif link.exists() or link.is_symlink():
            raise SystemExit(f"Another installation owns {link}")
        elif action == "enable":
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(ROOT, target_is_directory=True)
        return
    file = CONFIG / "autostart/which-llm-today.desktop"
    exe = str(ROOT / ".venv/bin/which-llm-today")
    if not exe.isprintable() or any(c in exe for c in ['"', "\\", "`", "$", "%"]):
        raise SystemExit(
            "Choose a checkout path without desktop entry escape characters"
        )
    entry = (
        "[Desktop Entry]\nType=Application\nName=Which LLM Today?\n"
        f'Exec="{exe}" tray\nTerminal=false\n'
    )
    if file.is_symlink() or (file.exists() and file.read_text() != entry):
        raise SystemExit(f"Another installation owns {file}")
    if action == "disable":
        file.unlink(missing_ok=True)
    elif not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("x") as handle:
            handle.write(entry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=["dms", "tray"])
    parser.add_argument("action", choices=["enable", "disable"])
    args = parser.parse_args()
    install(args.target, args.action)
