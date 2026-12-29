"""Prova la GUI reale contro un server locale. Uso: smoke_test.py <scenario>"""
import functools, http.server, os, subprocess, sys, tempfile, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.stdout.reconfigure(encoding="utf-8")

if sys.argv[1] == "deno":
    # Uso: smoke_test.py deno <cartella _MEIxxxx di un eseguibile in esecuzione>
    sys.frozen, sys._MEIPASS = True, sys.argv[2]
    import downloader
    seen = []

    class Spy(downloader.YoutubeDL):
        def __init__(self, params):
            super().__init__(params)
            seen.append(self._js_runtimes["deno"].info)

    downloader.YoutubeDL = Spy
    downloader.YtDlpDownloader({
        "urls": [], "output_path": ".", "simulate": True, "subs": False,
        "audio_only": False, "video_only": False, "quality": "best"}).run()
    info = seen[0]
    print(info)
    ok = info and info.supported and info.path.startswith(sys.argv[2])
    js = subprocess.run([info.path, "eval", "console.log(6*7)"], capture_output=True, text=True) if ok else None
    print("ESITO:", "OK" if ok and js.stdout.strip() == "42" else f"FALLITO {js}")
    sys.exit(0 if ok and js.stdout.strip() == "42" else 1)

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import ui_main
from utils import get_local_ffmpeg_path

SCENARIOS = {  # nome: (percorso, modalità, file atteso)
    "muxed": ("muxed.mp4", "both", "muxed.mp4"),
    "dash": ("dash.mpd", "both", "dash.mp4"),
    "webm": ("webm.mpd", "both", "webm.mp4"),
    "audio": ("muxed.mp4", "audio", "muxed.mp3"),
    "video": ("dash.mpd", "video", "dash.mp4"),
    "cancel": ("slow.mp4", "both", None),
    "close": ("slow.mp4", "both", None),
    "youtube": ("https://www.youtube.com/watch?v=jNQXAC9IVRw", "both", "Me at the zoo.mp4"),
}


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if "slow" not in self.path:
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", "50000000")
        self.end_headers()
        try:
            while True:
                self.wfile.write(b"\0" * 20000)
                time.sleep(0.05)
        except OSError:
            pass


def make_media(folder):
    src = ["-f", "lavfi", "-i", "testsrc=d=3:s=320x240:r=10", "-f", "lavfi", "-i", "sine=d=3"]
    h264 = ["-c:v", "libx264", "-c:a", "aac"]
    vp9 = ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-c:a", "libopus"]
    for args in (
        [*h264, "muxed.mp4"],
        [*h264, "-f", "dash", "-init_seg_name", "h$RepresentationID$i.m4s",
         "-media_seg_name", "h$RepresentationID$-$Number$.m4s", "dash.mpd"],
        [*vp9, "-f", "dash", "-dash_segment_type", "webm", "webm.mpd"],
    ):
        subprocess.run([get_local_ffmpeg_path(), "-v", "error", "-y", *src, *args], cwd=folder, check=True)


if sys.argv[1] == "screenshot":
    # Uso: smoke_test.py screenshot <cartella>
    from theme import apply_theme
    app = QApplication([])
    for scheme in ("light", "dark"):
        apply_theme(app, dark=scheme == "dark")
        window = ui_main.MainWindow()
        window.show()
        window.url_input.setPlainText("https://www.esempio.it/video/123")
        window.checkbox_subs.setChecked(True)
        window._set_running(True)
        window.update_progress(0, 1)
        window.update_item_progress(43.0, "2.10MiB/s", "00:12")
        app.processEvents()
        assert window.grab().save(os.path.join(sys.argv[2], f"{scheme}.png"))
    sys.exit(0)

name = sys.argv[1]
path, mode, expected = SCENARIOS[name]
media, out = tempfile.mkdtemp(), tempfile.mkdtemp()
if not path.startswith("http"):
    make_media(media)
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=media))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    path = f"http://127.0.0.1:{server.server_port}/{path}"

app = QApplication([])
window = ui_main.MainWindow()
window.show()
getattr(window, f"radio_{mode}").setChecked(True)
window.url_input.setPlainText(path)
window.dest_path.setText(out)
window.start_download()
if name == "cancel":
    QTimer.singleShot(3000, window.on_download_button_clicked)
if name == "close":
    QTimer.singleShot(3000, window.close)
timer = QTimer()
timer.timeout.connect(lambda: None if window.is_downloading else app.quit())
timer.start(100)
QTimer.singleShot(100000, lambda: os._exit(9))
app.exec()

log = window.log_output.toPlainText()
print("\n".join(line for line in log.splitlines() if "% @" not in line))
files = os.listdir(out)
print("FILE:", files)
if expected:
    ok = files == [expected] and "[OK] COMPLETATO" in log
else:
    ok = "[ANNULLATO]" in log
print("ESITO:", "OK" if ok else "FALLITO")
sys.exit(0 if ok else 1)
