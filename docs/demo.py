"""Record the actual shared panel using deterministic, offline example data."""

import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPoint, Qt, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

from which_llm_today.demo import TODAY, sample
from which_llm_today.report import DEFAULT, build

DOCS = Path(__file__).resolve().parent
PANEL = DOCS.parent / "which_llm_today/widgets/PulsePanel.qml"


def record(folder: Path) -> None:
    state = sample()
    view = QQuickView()
    view.setColor(QColor("#10191f"))
    view.setInitialProperties(
        {
            "report": build(state, DEFAULT, TODAY),
            "colors": ["#74e4cf", "#ffb879", "#c5a8ff", "#83c5ff"],
            "width": 492,
            "height": 630,
        }
    )
    view.setSource(QUrl.fromLocalFile(str(PANEL)))
    panel = view.rootObject()

    def action(verb: str, value: str) -> None:
        args = {verb: value}
        panel.setProperty("report", build(state, DEFAULT, TODAY, **args))

    panel.action.connect(action)
    view.show()
    QTest.qWait(150)
    frame = 0
    point = QPoint(40, 114)

    def capture(pause: int = 1, pressed: bool = False) -> None:
        nonlocal frame
        content = view.grabWindow()
        scale = view.devicePixelRatio()
        content.setDevicePixelRatio(scale)
        image = QImage(round(524 * scale), round(662 * scale), QImage.Format_RGB32)
        image.setDevicePixelRatio(scale)
        image.fill(view.color())
        with QPainter(image) as painter:
            painter.translate(16, 16)
            painter.drawImage(0, 0, content)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor("#f2fffc"), 1.5))
            painter.setBrush(QColor("#bd74e4cf" if pressed else "#b01c3439"))
            radius = 10 if pressed else 5
            painter.drawEllipse(point, radius, radius)
        filename = folder / f"{frame:04d}.png"
        assert image.save(str(filename))
        for index in range(1, pause):
            (folder / f"{frame + index:04d}.png").hardlink_to(filename)
        frame += pause

    def move(x: int, y: int, steps: int = 7) -> None:
        nonlocal point
        start = point
        for i in range(1, steps + 1):
            t = 0.5 - 0.5 * math.cos(math.pi * i / steps)
            point = start + (QPoint(x, y) - start) * t
            QTest.mouseMove(view, point)
            QTest.qWait(22)
            capture()

    def click(x: int, y: int, pause: int = 17) -> None:
        move(x, y)
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, point)
        QTest.qWait(65)
        capture(2, True)
        capture(pause)

    capture(17)
    move(120, 220)
    move(382, 220, 22)
    capture(9)
    click(243, 96)
    assert panel.property("mode") == "qc"
    click(405, 96)
    assert panel.property("mode") == "qct"
    click(80, 96)
    click(245, 96)
    assert panel.property("mode") == "t"
    click(186, 14, 8)
    click(244, 52, 10)
    click(363, 125, 17)
    assert panel.property("feed")["key"] == "tokrate"
    click(77, 14, 4)
    click(80, 96, 6)
    click(411, 96, 6)
    assert panel.property("mode") == "q"
    click(438, 14, 6)
    click(245, 54, 12)
    assert panel.property("report")["workload"] == "general"
    click(438, 14, 4)
    click(81, 54, 6)
    move(40, 114)
    view.close()


def main() -> None:
    app = QGuiApplication([])
    with TemporaryDirectory() as tmp:
        record(Path(tmp))
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-framerate",
                "12",
                "-i",
                f"{tmp}/%04d.png",
                "-c:v",
                "libwebp_anim",
                "-lossless",
                "1",
                "-pix_fmt",
                "bgra",
                "-loop",
                "0",
                str(DOCS / "demo.webp"),
            ],
            check=True,
        )
    app.quit()


if __name__ == "__main__":
    main()
