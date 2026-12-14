[private]
default:
    @just --list

# Install the widget's Python dependencies.
install:
    uv sync --locked --inexact

# Install Git hooks for development.
install-dev: install
    prek install

# Check tracked files and the dependency lock.
lint:
    uv lock --check
    prek run --all-files

# Run offline tests.
test:
    uv run --locked --inexact python -m unittest -v

check: lint test

# Launch the optional system tray.
tray:
    uv run --locked --extra tray which-llm-today tray

# Rebuild the README animation with offline sample data.
demo:
    QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QT_SCALE_FACTOR=2 uv run --locked --extra tray python docs/demo.py

# Link this checkout to DMS. Enable the widget in DMS settings.
install-dms: install
    .venv/bin/python scripts/desktop.py dms enable

uninstall-dms:
    python3 scripts/desktop.py dms disable

# Start the tray on login. Pass disable to remove the launcher.
tray-autostart action:
    if [ {{quote(action)}} = enable ]; then uv sync --locked --extra tray; fi
    python3 scripts/desktop.py tray {{quote(action)}}

# Build and reinstall an isolated command line tool.
smoke:
    python3 scripts/smoke.py
