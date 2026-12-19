"""Build a QML console and optional audience window for one match, also usable with an injected application."""
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QFontDatabase
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonType
from PySide6.QtQuickControls2 import QQuickStyle
from shiboken6 import isValid

from .bridge import MatchBridge


class Appearance(QObject):
    """Window-local light/dark choice; starts dark and is intentionally not persisted."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self._dark = True

    @Property(bool, notify=changed)
    def dark(self):
        return self._dark

    @Slot()
    def toggle(self):
        self._dark = not self._dark
        self.changed.emit()

_WINDOWS_FONTS = (
    "segoeui.ttf",
    "segoeuib.ttf",
    "seguisb.ttf",
    "consola.ttf",
    "consolab.ttf",
    "bahnschrift.ttf",
)


_THEME_URL = QUrl.fromLocalFile(str(Path(__file__).with_name("Theme.qml")))
_theme_registered = False


def destroy_window(engine, bridge):
    """Stop dispatch, then release QML while its context properties are still alive."""
    try:
        bridge.close()
    finally:
        if isValid(engine):
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(engine, QEvent.DeferredDelete)


def create_window(app, match, *, visible=True, preview_width=960, open_audience=False):
    """Take ownership of the match, including cleanup if startup fails."""
    try:
        _prepare_qml()
        engine = QQmlApplicationEngine()
        bridge = MatchBridge(match)
    except Exception:
        match.close()
        raise
    try:
        engine.addImageProvider("match", bridge.images)
        context = engine.rootContext()
        context.setContextProperty("ui", bridge)
        context.setContextProperty("flow", bridge.flow)
        context.setContextProperty("telestration", bridge.telestration)
        engine._appearance = Appearance()  # Keep it alive until QML has been destroyed.
        context.setContextProperty("appearance", engine._appearance)
        engine.setInitialProperties({"visible": visible, "width": max(820, preview_width + 340)})
        engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("Main.qml"))))
        if not engine.rootObjects():
            raise RuntimeError("Qt registration window failed to load.")
        if open_audience and visible:
            bridge.setAudienceOpen(True)
        app.aboutToQuit.connect(bridge.close)
    except Exception:
        destroy_window(engine, bridge)
        raise
    return engine, bridge


def _prepare_qml():
    global _theme_registered
    if not _theme_registered:
        QQuickStyle.setStyle("Basic")
        qmlRegisterSingletonType(_THEME_URL, "MatchTheme", 1, 0, "Theme")
        _theme_registered = True
    fonts_dir = Path("C:/Windows/Fonts")
    for filename in _WINDOWS_FONTS:
        font_path = fonts_dir / filename
        if font_path.is_file():
            QFontDatabase.addApplicationFont(str(font_path))
