import os
import tempfile
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QFileDialog, QProgressBar, QButtonGroup, QSizePolicy,
)
from PySide6.QtCore import QThread
from PySide6.QtGui import QFontDatabase
from downloader import YtDlpDownloader
from theme import CheckBox
from utils import (
    get_ffmpeg_status,
    get_persistent_ffmpeg_dir,
    get_bundled_ffmpeg_dir,
    parse_urls,
    sanitize_log_text,
)


QUALITIES = [
    ("Migliore", "best"), ("1080p", "1080p"), ("720p", "720p"),
    ("480p", "480p"), ("Minima", "worst"),
]


def _caption(text):
    label = QLabel(text)
    label.setProperty("role", "caption")
    return label


def _set_property(widget, name, value):
    """Cambia una proprietà usata dal foglio di stile e aggiorna l'aspetto."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("yt-dlp GUI - ChiricoG 2025")
        self.setMinimumSize(700, 560)
        self.resize(760, 640)
        self.is_downloading = False
        self.worker = None
        self.download_thread = None
        self._closing = False
        self._completed, self._total = 0, 1
        self._init_ui()

    def _init_ui(self):
        central = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(6)

        layout.addWidget(_caption("Link dei video"))
        self.url_input = QPlainTextEdit()
        self.url_input.setPlaceholderText("Incolla uno o più link, uno per riga")
        self.url_input.setTabChangesFocus(True)
        self.url_input.setFixedHeight(84)
        layout.addWidget(self.url_input)
        layout.addSpacing(12)

        self.format_group = QButtonGroup(self)
        self.radio_both = self._segment("Audio + Video", self.format_group)
        self.radio_audio = self._segment("Solo audio", self.format_group)
        self.radio_video = self._segment("Solo video", self.format_group)
        self.radio_both.setChecked(True)

        self.quality_group = QButtonGroup(self)
        self.quality_buttons = {
            value: self._segment(text, self.quality_group) for text, value in QUALITIES
        }
        self.quality_buttons["best"].setChecked(True)
        # L'audio viene sempre estratto alla qualità migliore
        self.radio_audio.toggled.connect(self._update_quality_enabled)

        choices = QHBoxLayout()
        choices.addLayout(self._segment_row("Formato", self.format_group))
        choices.addStretch(1)
        choices.addLayout(self._segment_row("Qualità", self.quality_group))
        layout.addLayout(choices)
        layout.addSpacing(12)

        layout.addWidget(_caption("Salva in"))
        path_layout = QHBoxLayout()
        self.dest_path = QLineEdit()
        self.dest_path.setPlaceholderText("Scegli la cartella di destinazione")
        self.browse_button = QPushButton("Sfoglia…")
        self.browse_button.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Minimum)
        self.browse_button.clicked.connect(self.choose_folder)
        path_layout.addWidget(self.dest_path)
        path_layout.addWidget(self.browse_button)
        layout.addLayout(path_layout)
        layout.addSpacing(8)

        checks = QHBoxLayout()
        checks.setSpacing(24)
        self.checkbox_subs = CheckBox("Scarica sottotitoli")
        self.checkbox_simulate = CheckBox("Simula, senza scaricare")
        checks.addWidget(self.checkbox_subs)
        checks.addWidget(self.checkbox_simulate)
        checks.addStretch(1)
        layout.addLayout(checks)
        layout.addSpacing(12)

        self.download_button = QPushButton("Avvia download")
        self.download_button.setObjectName("primary")
        self.download_button.clicked.connect(self.on_download_button_clicked)
        layout.addWidget(self.download_button)
        layout.addSpacing(10)

        status = QHBoxLayout()
        self.progress_label = QLabel("Pronto")
        self.progress_detail = QLabel("")
        self.progress_detail.setProperty("role", "caption")
        status.addWidget(self.progress_label)
        status.addStretch(1)
        status.addWidget(self.progress_detail)
        layout.addLayout(status)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setRange(0, 1000)
        layout.addWidget(self.progress_bar)
        layout.addSpacing(12)

        layout.addWidget(_caption("Dettagli"))
        self.log_output = QPlainTextEdit()
        self.log_output.setObjectName("log")
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        layout.addWidget(self.log_output, 1)

        central.setLayout(layout)
        self.setCentralWidget(central)

        if not get_ffmpeg_status():
            self.log(
                f"[ATTENZIONE] ffmpeg non trovato (né di sistema, né in {get_persistent_ffmpeg_dir()}, "
                f"né in {get_bundled_ffmpeg_dir()}). Alcune funzionalità potrebbero non funzionare."
            )

    @staticmethod
    def _segment(text, group):
        button = QPushButton(text)
        button.setCheckable(True)
        button.setProperty("segment", "true")
        group.addButton(button)
        return button

    @staticmethod
    def _segment_row(title, group):
        column = QVBoxLayout()
        column.setSpacing(6)
        column.addWidget(_caption(title))
        row = QHBoxLayout()
        row.setSpacing(4)
        for button in group.buttons():
            row.addWidget(button)
        column.addLayout(row)
        return column

    def _update_quality_enabled(self):
        for button in self.quality_buttons.values():
            button.setEnabled(not self.radio_audio.isChecked())

    def _selected_quality(self):
        return next(v for v, b in self.quality_buttons.items() if b.isChecked())

    def _set_status(self, text, state=""):
        self.progress_label.setText(text)
        _set_property(self.progress_label, "state", state)

    def _set_running(self, running):
        self.download_button.setText("Annulla download" if running else "Avvia download")
        self.download_button.setEnabled(True)
        _set_property(self.download_button, "running", "true" if running else "false")
        self.progress_detail.setText("")

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Scegli cartella destinazione")
        if folder:
            self.dest_path.setText(folder)

    def log(self, msg):
        self.log_output.appendPlainText(sanitize_log_text(msg))

    def update_progress(self, current, total):
        self._completed, self._total = current, total
        self.progress_bar.setValue(int(1000 * current / total) if total else 0)
        self.progress_detail.setText("")
        if current < total:
            self._set_status(
                f"Video {current + 1} di {total}" if total > 1 else "Download in corso"
            )

    def update_item_progress(self, percent, speed, eta):
        # yt-dlp scrive "Unknown" finché velocità o tempo non sono noti
        parts = [] if "Unknown" in speed else [speed]
        if any(c.isdigit() for c in eta):
            parts.append(f"{eta} rimanenti")
        if percent >= 0:
            self.progress_bar.setValue(
                int(10 * (100 * self._completed + percent) / self._total)
            )
            parts.insert(0, f"{percent:.0f}%")
        self.progress_detail.setText(", ".join(parts))

    def on_download_button_clicked(self):
        if self.is_downloading:
            if self.worker:
                self.worker.stop_requested = True
            self.download_button.setText("Annullamento…")
            self.download_button.setEnabled(False)
        else:
            self.start_download()

    def _validate_destination(self, simulate):
        if simulate:
            dest = self.dest_path.text().strip() or tempfile.gettempdir()
            return dest

        dest = self.dest_path.text().strip()
        if not dest:
            self._set_status("Seleziona una cartella di destinazione!", "error")
            return None
        if not os.path.isdir(dest):
            self._set_status("La cartella di destinazione non esiste!", "error")
            return None
        if not os.access(dest, os.W_OK):
            self._set_status("La cartella di destinazione non è scrivibile!", "error")
            return None
        return dest

    def start_download(self):
        if self.is_downloading:
            self._set_status("Attendi la fine del download in corso.", "error")
            return

        urls = parse_urls(self.url_input.toPlainText())
        if not urls:
            self._set_status("Inserisci almeno un URL valido!", "error")
            return

        simulate = self.checkbox_simulate.isChecked()
        output_path = self._validate_destination(simulate)
        if output_path is None:
            return

        self.log_output.clear()

        self._set_running(True)
        self.progress_bar.setValue(0)
        self._set_status("Preparazione…")

        if len(urls) > 1:
            self.log("\n=== INIZIO SESSIONE DOWNLOAD ===")
            self.log(f"URLs da scaricare: {len(urls)}")

        options = {
            "urls": urls,
            "audio_only": self.radio_audio.isChecked(),
            "video_only": self.radio_video.isChecked(),
            "quality": self._selected_quality(),
            "output_path": output_path,
            "subs": self.checkbox_subs.isChecked(),
            "simulate": simulate,
        }

        self.download_thread = QThread()
        self.worker = YtDlpDownloader(options)
        self.worker.moveToThread(self.download_thread)

        self.download_thread.started.connect(self.worker.run)
        self.worker.log_signal.connect(self.log)
        self.worker.progress_signal.connect(self.update_progress)
        self.worker.item_progress_signal.connect(self.update_item_progress)
        self.worker.finished.connect(self.download_thread.quit)
        # La GUI si aggiorna solo a thread terminato: rilasciare un QThread
        # ancora in esecuzione fa terminare l'intera applicazione.
        self.download_thread.finished.connect(self.on_download_finished)

        self.is_downloading = True
        self.download_thread.start()

    def on_download_finished(self):
        self.download_thread.wait()
        outcome = self.worker.outcome
        self.is_downloading = False
        self.worker = None
        self.download_thread = None

        if self._closing:
            self.close()
            return

        self._set_running(False)
        if outcome == "ok":
            self._set_status("Completato", "ok")
        elif outcome == "cancelled":
            self.progress_bar.setValue(0)
            self._set_status("Download annullato")
        else:
            self._set_status("Alcuni download non sono riusciti, vedi i dettagli", "error")
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if not self.is_downloading:
            event.accept()
            return

        if self._closing:
            # Seconda richiesta di chiusura: l'utente non vuole attendere oltre.
            os._exit(0)

        # Annulla il download e chiude la finestra appena il thread termina.
        self._closing = True
        self.worker.stop_requested = True
        self.download_button.setText("Chiusura in corso…")
        self.download_button.setEnabled(False)
        self.log(
            "[INFO] Annullamento in corso, la finestra si chiuderà al termine. "
            "Chiudi di nuovo per forzare l'uscita."
        )
        event.ignore()
