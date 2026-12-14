"""A Qt system tray host for the shared QML panel."""

import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtQml import QJSValue
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QMenu,
    QSystemTrayIcon,
    QTextBrowser,
    QVBoxLayout,
)


def icon() -> QIcon:
    image = QPixmap(64, 64)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#102229"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(1, 1, 62, 62, 16, 16)
        painter.setPen(
            QPen(QColor("#74e4cf"), 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        )
        painter.drawLine(10, 44, 25, 25)
        painter.drawLine(25, 25, 37, 37)
        painter.drawLine(37, 37, 54, 15)
    return QIcon(image)


class Tray:
    def __init__(self, app: QApplication) -> None:
        self.view = QQuickView()
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.setTitle(app.applicationName())
        self.view.setSource(
            QUrl.fromLocalFile(str(Path(__file__).with_name("widgets") / "Tray.qml"))
        )
        self.root = self.view.rootObject()
        if self.root is None:
            raise RuntimeError("Could not load the tray panel")
        self.process = QProcess(app)
        self.process.setProcessChannelMode(QProcess.ForwardedErrorChannel)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        self.root.request.connect(self.request)
        self.root.openMethod.connect(self.method)
        self.item = QSystemTrayIcon(icon(), app)
        self.view.setIcon(self.item.icon())
        self.menu = QMenu()
        self.open_action = self.menu.addAction("Open comparison", self.open)
        self.menu.addAction("Refresh", self.root.refresh.emit)
        self.menu.addSeparator()
        self.menu.addAction("Quit", app.quit)
        self.item.setContextMenu(self.menu)
        self.item.activated.connect(self.activate)
        self.root.summaryChanged.connect(self.update_summary)
        self.update_summary()
        app.aboutToQuit.connect(self.stop)

    def request(self, args: QJSValue) -> None:
        self.process.start(sys.executable, ["-m", "which_llm_today", *args.toVariant()])

    def finished(self, code: int, status: QProcess.ExitStatus) -> None:
        text = bytes(self.process.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )
        self.root.result.emit(text, code == 0 and status == QProcess.NormalExit)

    def process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.FailedToStart:
            self.root.result.emit("", False)

    def update_summary(self) -> None:
        text = self.root.property("summary")
        self.item.setToolTip(text)
        self.open_action.setText(text.replace("&", "&&"))

    def activate(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.open()

    def open(self) -> None:
        self.root.reopened.emit()
        self.view.show()
        self.view.raise_()
        self.view.requestActivate()

    def method(self) -> None:
        dialog = QDialog()
        dialog.setWindowTitle("How scores work")
        dialog.resize(680, 600)
        reader = QTextBrowser(dialog)
        reader.setOpenExternalLinks(True)
        reader.setMarkdown(Path(__file__).with_name("METHOD.md").read_text())
        QVBoxLayout(dialog).addWidget(reader)
        dialog.exec()

    def stop(self) -> None:
        self.item.hide()
        if self.process.state() != QProcess.NotRunning:
            self.process.terminate()
            self.process.waitForFinished(1000)


def run() -> int:
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Which LLM Today?")
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        print(
            "No system tray detected. Enable a tray host or use 'which-llm-today show'.",
            file=sys.stderr,
        )
        return 1
    tray = Tray(app)
    tray.item.show()
    tray.root.reopened.emit()
    return app.exec()
