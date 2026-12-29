from PySide6.QtCore import QObject, Signal
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled
import os
import time
from utils import (
    get_bundled_deno_path,
    get_ffmpeg_location_for_ytdlp,
    get_ffmpeg_snapshot,
    get_local_ffmpeg_path,
    sanitize_log_text,
)

class YtDlpDownloader(QObject):
    log_signal = Signal(str)
    progress_signal = Signal(int, int)  # (current, total)
    item_progress_signal = Signal(float, str, str)  # (percentuale, velocità, tempo restante)
    finished = Signal()

    def __init__(self, options):
        super().__init__()
        self.options = options
        self.current_url_index = 0
        self.total_urls = len(options["urls"])
        self.stop_requested = False
        self.outcome = "error"  # "ok", "cancelled" o "error"
        self._last_progress_log = 0.0
        self._last_progress_pct = ""

    def _log(self, msg):
        self.log_signal.emit(sanitize_log_text(msg))

    def run(self):
        # "finished" va emesso sempre, altrimenti la GUI resta bloccata in download
        try:
            self._run()
        except Exception as e:
            self._log(f"[ERRORE] Errore imprevisto: {e}")
        finally:
            self.finished.emit()

    def _run(self):
        snap = get_ffmpeg_snapshot()
        if snap["local_valid"]:
            self._log(
                f"[INFO] OK - ffmpeg {snap['local_kind']}: {get_local_ffmpeg_path()}"
            )
        elif snap["system"]:
            self._log("[INFO] OK - ffmpeg di sistema (PATH)")
        else:
            self._log(
                "[WARNING] ffmpeg non trovato - merge/conversione potrebbero fallire!"
            )

        ydl_opts = {
            "format": self._build_format(),
            "outtmpl": os.path.join(self.options["output_path"], "%(title)s.%(ext)s"),
            "quiet": True,
            "noprogress": True,
            "no_color": True,
            "simulate": self.options["simulate"],
            "writesubtitles": self.options["subs"],
            "writeautomaticsub": self.options["subs"],
            "progress_hooks": [self._hook],
            "match_filter": self._check_cancelled,
            "keepvideo": False,
            "logger": self,
        }

        ffmpeg_location = get_ffmpeg_location_for_ytdlp()
        if ffmpeg_location:
            ydl_opts["ffmpeg_location"] = ffmpeg_location

        # Runtime JavaScript richiesto da yt-dlp per YouTube
        deno_path = get_bundled_deno_path()
        if deno_path:
            ydl_opts["js_runtimes"] = {"deno": {"path": deno_path}}

        if self.options["audio_only"]:
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
        elif self.options["video_only"]:
            ydl_opts["postprocessors"] = []
        else:
            ydl_opts["merge_output_format"] = "mp4"
            # L'unione audio+video la aggiunge yt-dlp quando serve: inserire qui
            # FFmpegMerger la eseguirebbe due volte, facendo fallire il download.
            ydl_opts["postprocessors"] = [
                {"key": "FFmpegVideoConvertor", "preferedformat": "mp4"},
            ]

        errore_rilevato = False
        annullato = False
        success_count = 0

        if self.total_urls > 1:
            self._log(f"Inizio download di {self.total_urls} URL...")
        else:
            self._log("Inizio download...")

        self.progress_signal.emit(0, self.total_urls)

        with YoutubeDL(ydl_opts) as ydl:
            for i, url in enumerate(self.options["urls"]):
                if self.stop_requested:
                    annullato = True
                    break

                self.current_url_index = i + 1
                self._last_progress_pct = ""
                self._last_progress_log = 0.0

                if self.total_urls > 1:
                    self._log(
                        f"\n[{self.current_url_index}/{self.total_urls}] "
                        f"Elaborazione: {url[:50]}{'...' if len(url) > 50 else ''}"
                    )
                else:
                    self._log(
                        f"Elaborazione: {url[:50]}{'...' if len(url) > 50 else ''}"
                    )

                try:
                    ydl.download([url])
                    success_count += 1
                    if self.total_urls > 1:
                        self._log(
                            f"[OK] [{self.current_url_index}/{self.total_urls}] Completato!"
                        )
                    else:
                        self._log("[OK] Download completato!")

                except DownloadCancelled:
                    annullato = True
                    break

                except Exception as e:
                    msg = str(e)
                    errore_rilevato = True
                    if "[WinError 2]" in msg:
                        self._log(
                            f"[ERRORE] [{self.current_url_index}/{self.total_urls}] "
                            "FFmpeg non trovato o non configurato correttamente."
                        )
                    else:
                        self._log(
                            f"[ERRORE] [{self.current_url_index}/{self.total_urls}] {msg}"
                        )

                self.progress_signal.emit(self.current_url_index, self.total_urls)

        self._log("\n" + "=" * 50)
        if annullato:
            self.outcome = "cancelled"
            if self.total_urls > 1:
                self._log(
                    f"[ANNULLATO] {success_count}/{self.total_urls} download completati "
                    "prima dell'interruzione."
                )
            else:
                self._log("[ANNULLATO] Download annullato dall'utente.")
        elif not errore_rilevato:
            self.outcome = "ok"
            if self.total_urls > 1:
                self._log(
                    f"[OK] COMPLETATO - tutti i {self.total_urls} download eseguiti con successo!"
                )
            else:
                self._log("[OK] COMPLETATO - download eseguito con successo!")
        else:
            if self.total_urls > 1:
                self._log(
                    f"[ATTENZIONE] COMPLETATO CON ERRORI - "
                    f"{success_count}/{self.total_urls} download riusciti."
                )
            else:
                self._log("[ERRORE] Download fallito.")

    def _build_format(self):
        q = self.options["quality"].lower()

        if self.options["audio_only"]:
            return "bestaudio/best"

        if self.options["video_only"]:
            if q == "best":
                return "bestvideo[ext=mp4]/bestvideo"
            if q == "worst":
                return "worstvideo[ext=mp4]/worstvideo"
            if q.endswith("p") and q[:-1].isdigit():
                height = q[:-1]
                return (
                    f"bestvideo[height<={height}][ext=mp4]/"
                    f"bestvideo[height<={height}]"
                )
            return "bestvideo[ext=mp4]/bestvideo"

        if q == "worst":
            return "worstvideo+worstaudio/worst"
        if q.endswith("p") and q[:-1].isdigit():
            height = q[:-1]
            return (
                f"bestvideo[height<={height}][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={height}]+bestaudio/"
                f"best[height<={height}][ext=mp4]/best[height<={height}]/best"
            )

        return (
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
            "bestvideo+bestaudio/best[ext=mp4]/best"
        )

    def _check_cancelled(self, info_dict=None, *, incomplete=False):
        """Usato anche come match_filter: ferma playlist e simulazioni, dove gli
        hook di avanzamento non vengono chiamati. None = scarica il video."""
        if self.stop_requested:
            raise DownloadCancelled("Download annullato dall'utente")
        return None

    def _hook(self, d):
        self._check_cancelled()

        if d["status"] == "downloading":
            percent = sanitize_log_text(d.get("_percent_str", "N/A").strip())
            now = time.time()
            if percent == self._last_progress_pct and now - self._last_progress_log < 1.0:
                return
            self._last_progress_pct = percent
            self._last_progress_log = now

            speed = sanitize_log_text(d.get("_speed_str", "N/A").strip())
            eta = sanitize_log_text(d.get("_eta_str", "N/A"))
            try:
                value = float(percent.rstrip("%"))
            except ValueError:
                value = -1.0  # dimensione totale sconosciuta
            self.item_progress_signal.emit(value, speed, eta)

        elif d["status"] == "finished":
            if self.total_urls > 1:
                self._log(
                    f"[{self.current_url_index}/{self.total_urls}] "
                    "Post-processing in corso..."
                )
            else:
                self._log("Post-processing in corso...")

    def debug(self, msg):
        if msg.startswith("[debug] "):
            return
        self._log(f"[DEBUG] {msg}")

    def warning(self, msg):
        self._log(f"[WARN] {msg}")

    def error(self, msg):
        msg_str = str(msg)
        if "WinError 2" in msg_str:
            return
        self._log(f"[ERROR] {msg}")
