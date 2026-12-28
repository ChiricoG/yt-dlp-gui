import os
import tempfile
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton,
    QComboBox, QFileDialog, QCheckBox, QProgressBar, QButtonGroup,
)
from PySide6.QtCore import QThread
from downloader import YtDlpDownloader
from utils import (
    get_ffmpeg_status,
    get_persistent_ffmpeg_dir,
    get_bundled_ffmpeg_dir,
    parse_urls,
    sanitize_log_text,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("yt-dlp GUI - ChiricoG 2025")
        self.setMinimumSize(600, 500)
        self.is_downloading = False
        self.worker = None
        self.download_thread = None
        self._closing = False
        self._init_ui()

    def _init_ui(self):
        central = QWidget()
        layout = QVBoxLayout()

        self.url_input = QPlainTextEdit()
        self.url_input.setPlaceholderText("Incolla uno o più URL (uno per riga, oppure separati da spazi)")
        self.url_input.setMaximumHeight(80)
        layout.addWidget(QLabel("URL Video:"))
        layout.addWidget(self.url_input)

        format_layout = QHBoxLayout()
        self.radio_audio = QRadioButton("Solo Audio")
        self.radio_video = QRadioButton("Solo Video")
        self.radio_both = QRadioButton("Audio + Video")
        self.radio_both.setChecked(True)
        self.format_group = QButtonGroup(self)
        self.format_group.addButton(self.radio_audio)
        self.format_group.addButton(self.radio_video)
        self.format_group.addButton(self.radio_both)
        format_layout.addWidget(self.radio_audio)
        format_layout.addWidget(self.radio_video)
        format_layout.addWidget(self.radio_both)
        layout.addLayout(format_layout)

        layout.addWidget(QLabel("Qualità desiderata:"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["best", "worst", "1080p", "720p", "480p"])
        layout.addWidget(self.quality_combo)

        path_layout = QHBoxLayout()
        self.dest_path = QLineEdit()
        self.dest_path.setPlaceholderText("Cartella destinazione")
        self.browse_button = QPushButton("Sfoglia")
        self.browse_button.clicked.connect(self.choose_folder)
        path_layout.addWidget(self.dest_path)
        path_layout.addWidget(self.browse_button)
        layout.addLayout(path_layout)

        self.checkbox_subs = QCheckBox("Scarica sottotitoli")
        self.checkbox_simulate = QCheckBox("Simula (non scarica)")
        layout.addWidget(self.checkbox_subs)
        layout.addWidget(self.checkbox_simulate)

        self.progress_label = QLabel("Pronto per il download")
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)

        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        layout.addWidget(QLabel("Log download:"))
        layout.addWidget(self.log_output)

        self.download_button = QPushButton("Avvia Download")
        self.download_button.clicked.connect(self.on_download_button_clicked)
        layout.addWidget(self.download_button)

        central.setLayout(layout)
        self.setCentralWidget(central)

        if not get_ffmpeg_status():
            self.log(
                f"[ATTENZIONE] ffmpeg non trovato (né di sistema, né in {get_persistent_ffmpeg_dir()}, "
                f"né in {get_bundled_ffmpeg_dir()}). Alcune funzionalità potrebbero non funzionare."
            )

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Scegli cartella destinazione")
        if folder:
            self.dest_path.setText(folder)

    def log(self, msg):
        self.log_output.appendPlainText(sanitize_log_text(msg))

    def update_progress(self, current, total):
        if total > 0:
            progress_percent = int((current / total) * 100)
            self.progress_bar.setValue(progress_percent)
            self.progress_label.setText(
                f"Progresso: {current}/{total} completati ({progress_percent}%)"
            )
        else:
            self.progress_bar.setValue(0)
            self.progress_label.setText("Pronto per il download")

    def on_download_button_clicked(self):
        if self.is_downloading:
            if self.worker:
                self.worker.stop_requested = True
            self.download_button.setText("Annullamento...")
            self.download_button.setEnabled(False)
        else:
            self.start_download()

    def _validate_destination(self, simulate):
        if simulate:
            dest = self.dest_path.text().strip() or tempfile.gettempdir()
            return dest

        dest = self.dest_path.text().strip()
        if not dest:
            self.log("[ERRORE] Seleziona una cartella di destinazione!")
            return None
        if not os.path.isdir(dest):
            self.log("[ERRORE] La cartella di destinazione non esiste!")
            return None
        if not os.access(dest, os.W_OK):
            self.log("[ERRORE] La cartella di destinazione non è scrivibile!")
            return None
        return dest

    def start_download(self):
        if self.is_downloading:
            self.log("[ERRORE] Attendi la fine del download in corso.")
            return

        urls = parse_urls(self.url_input.toPlainText())
        if not urls:
            self.log("[ERRORE] Inserisci almeno un URL valido!")
            return

        simulate = self.checkbox_simulate.isChecked()
        output_path = self._validate_destination(simulate)
        if output_path is None:
            return

        self.log_output.clear()

        self.download_button.setText("Annulla download")
        self.download_button.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Inizializzazione...")

        if len(urls) > 1:
            self.log("\n=== INIZIO SESSIONE DOWNLOAD ===")
            self.log(f"URLs da scaricare: {len(urls)}")

        options = {
            "urls": urls,
            "audio_only": self.radio_audio.isChecked(),
            "video_only": self.radio_video.isChecked(),
            "quality": self.quality_combo.currentText(),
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
        self.worker.finished.connect(self.download_thread.quit)
        # La GUI si aggiorna solo a thread terminato: rilasciare un QThread
        # ancora in esecuzione fa terminare l'intera applicazione.
        self.download_thread.finished.connect(self.on_download_finished)

        self.is_downloading = True
        self.download_thread.start()

    def on_download_finished(self):
        self.download_thread.wait()
        self.is_downloading = False
        self.worker = None
        self.download_thread = None

        if self._closing:
            self.close()
            return

        self.download_button.setText("Avvia Download")
        self.download_button.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_label.setText("Download terminato - puoi avviarne un altro")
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
        self.download_button.setText("Chiusura in corso...")
        self.download_button.setEnabled(False)
        self.log(
            "[INFO] Annullamento in corso, la finestra si chiuderà al termine. "
            "Chiudi di nuovo per forzare l'uscita."
        )
        event.ignore()
