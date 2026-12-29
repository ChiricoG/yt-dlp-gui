"""Aspetto dell'applicazione: colori chiari/scuri secondo il tema di sistema."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QCheckBox, QStyle, QStyleOptionButton

LIGHT = {
    "window": "#f3f5f4", "field": "#ffffff", "border": "#cdd5d2", "text": "#17211e",
    "muted": "#5c6a65", "accent": "#0b6b57", "accent_hover": "#085545",
    "on_accent": "#ffffff", "track": "#dde3e1", "error": "#b3261e",
}
DARK = {
    "window": "#171c1a", "field": "#202725", "border": "#3a4541", "text": "#e6ecea",
    "muted": "#9aa8a3", "accent": "#4fc3a1", "accent_hover": "#72d3b6",
    "on_accent": "#08241c", "track": "#2c3532", "error": "#ff8a80",
}

STYLE = """
QLabel[role="caption"] {{ color: {muted}; font-weight: 600; }}
QLabel[state="error"] {{ color: {error}; font-weight: 600; }}
QLabel[state="ok"] {{ color: {accent}; font-weight: 600; }}
QPlainTextEdit, QLineEdit {{
    background: {field}; color: {text}; border: 1px solid {border};
    border-radius: 6px; padding: 7px 9px;
    selection-background-color: {accent}; selection-color: {on_accent};
}}
QPlainTextEdit:focus, QLineEdit:focus {{ border-color: {accent}; }}
QPlainTextEdit#log {{ color: {muted}; }}
QPushButton {{
    background: {field}; color: {text}; border: 1px solid {border};
    border-radius: 6px; padding: 7px 16px;
}}
QPushButton:hover, QPushButton:focus {{ border-color: {accent}; }}
QPushButton:disabled {{ color: {muted}; background: {window}; }}
QPushButton[segment="true"] {{ padding: 7px 13px; }}
QPushButton[segment="true"]:checked {{
    background: {accent}; color: {on_accent}; border-color: {accent}; font-weight: 600;
}}
QPushButton[segment="true"]:checked:disabled {{
    background: {track}; color: {muted}; border-color: {border};
}}
QPushButton#primary {{
    background: {accent}; color: {on_accent}; border-color: {accent};
    font-weight: 600; padding: 11px 16px;
}}
QPushButton#primary:hover, QPushButton#primary:focus {{
    background: {accent_hover}; border-color: {accent_hover};
}}
QPushButton#primary[running="true"] {{
    background: {field}; color: {error}; border-color: {error};
}}
QPushButton#primary:disabled {{
    background: {track}; color: {muted}; border-color: {track};
}}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border: 1px solid {muted};
    border-radius: 4px; background: {field};
}}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {accent}; }}
QProgressBar {{ background: {track}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
"""


class CheckBox(QCheckBox):
    """Disegna il segno di spunta, che il foglio di stile da solo non prevede."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        box = self.style().subElementRect(QStyle.SE_CheckBoxIndicator, option, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(
            self.palette().highlightedText().color(), 2,
            Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolyline([
            QPointF(box.x() + box.width() * x, box.y() + box.height() * y)
            for x, y in ((0.27, 0.52), (0.44, 0.69), (0.75, 0.34))
        ])
        painter.end()


def _apply(app, dark):
    colors = DARK if dark else LIGHT
    palette = QPalette()
    for role, key in (
        (QPalette.Window, "window"), (QPalette.WindowText, "text"),
        (QPalette.Base, "field"), (QPalette.AlternateBase, "window"),
        (QPalette.Text, "text"), (QPalette.Button, "field"),
        (QPalette.ButtonText, "text"), (QPalette.PlaceholderText, "muted"),
        (QPalette.Highlight, "accent"), (QPalette.HighlightedText, "on_accent"),
        (QPalette.ToolTipBase, "field"), (QPalette.ToolTipText, "text"),
        (QPalette.Accent, "accent"), (QPalette.Link, "accent"),
    ):
        palette.setColor(role, QColor(colors[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(colors["muted"]))
    app.setPalette(palette)
    app.setStyleSheet(STYLE.format(**colors))


def apply_theme(app, dark=None):
    """dark=None segue il tema di sistema, anche se cambia con l'app aperta."""
    app.setStyle("Fusion")
    if dark is not None:
        _apply(app, dark)
        return
    hints = app.styleHints()
    _apply(app, hints.colorScheme() == Qt.ColorScheme.Dark)
    hints.colorSchemeChanged.connect(
        lambda scheme: _apply(app, scheme == Qt.ColorScheme.Dark)
    )
