"""Exercise the installed distribution away from the source tree and user settings."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def smoke(tmp: Path) -> None:
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.update(
        XDG_CONFIG_HOME=str(tmp / "config"),
        XDG_CACHE_HOME=str(tmp / "cache"),
        UV_TOOL_DIR=str(tmp / "tools"),
        UV_TOOL_BIN_DIR=str(tmp / "bin"),
    )

    def run(*args: str | Path) -> str:
        return subprocess.check_output(args, cwd=tmp, env=env, text=True)

    run("uv", "build", ROOT, "--out-dir", tmp)
    (wheel,) = tmp.glob("*.whl")
    with ZipFile(wheel) as package:
        for part in (
            "widgets/Tray.qml",
            "widgets/PulsePanel.qml",
            "METHOD.md",
            "workload.csv",
            "studies.csv",
            "licenses/LICENSE",
            "licenses/NOTICE",
        ):
            assert any(n.endswith("/" + part) for n in package.namelist()), part
    cli = tmp / "bin/which-llm-today"
    env["PATH"] = str(cli.parent) + os.pathsep + env["PATH"]
    run("uv", "tool", "install", ROOT)
    assert json.loads(run(cli, "--demo", "--json", "show"))["demo"]
    run(cli, "workload", "creative")
    run(cli, "view", "ct")
    run("uv", "tool", "install", "--reinstall", wheel)
    report = json.loads(run(cli, "--json", "show"))
    assert (
        report["version"] == 2
        and report["view"] == "ct"
        and report["workload"] == "creative"
        and report["ranked"] == 3
    )
    run(cli, "export", "chart.svg")
    assert "cfahlgren1" in (tmp / "chart.svg").read_text()
    for target, destination in [
        ("dms", "dms/plugins/ModelPulse"),
        ("tray", "autostart/which-llm-today.desktop"),
    ]:
        command = (sys.executable, ROOT / "scripts/desktop.py", target)
        path = tmp / "config" / destination
        run(*command, "enable")
        run(*command, "enable")
        assert path.exists()
        run(*command, "disable")
        assert not path.exists()
        path.write_text("another installation")
        for action in ("enable", "disable"):
            try:
                run(*command, action)
            except subprocess.CalledProcessError:
                assert path.read_text() == "another installation"
            else:
                raise AssertionError("Desktop installer did not detect conflict")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        smoke(Path(folder))
    print("Install, reinstall, export and desktop checks passed.")
