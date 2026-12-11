import ctypes
import io
import math
import os
import random
import re
import shutil
import ssl
import subprocess
import sys
import urllib.request
import webbrowser
from pathlib import Path

# Prevent crashes in PyInstaller --noconsole mode where stdout/stderr are None
if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

# Hide flashing black CMD windows on Windows when yt-dlp spawns ffmpeg/ffprobe/deno
if os.name == "nt":
    _orig_popen = subprocess.Popen

    class _QuietPopen(_orig_popen):
        def __init__(self, *args, **kwargs):
            if "creationflags" not in kwargs or kwargs["creationflags"] == 0:
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)

    subprocess.Popen = _QuietPopen

from PyQt6.QtCore import (
    QPointF,
    QRectF,
    QSettings,
    Qt,
    QThread,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import yt_dlp

# =====================================================================
# BRANDING & CONSTANTS
# =====================================================================
APP_TITLE = "Nebula Maker - By RA"
APP_SUBTITLE = "Cozy YouTube-to-MP3 & High-Definition MP4 Studio"
APP_ID = "ra.nebulamaker.studio.1.1"
COFFEE_URL = "https://www.paypal.com/ncp/payment/VT3V6ALUF2UQA"

MP3_QUALITIES = [
    ("Studio Ultra — 320 kbps (Best Audio Quality)", "320"),
    ("Cozy High — 256 kbps (Rich & Warm)", "256"),
    ("Standard — 192 kbps (Recommended Balance)", "192"),
    ("Compact — 128 kbps (Everyday / Podcasts)", "128"),
    ("Featherlight — 96 kbps (Smallest File Size)", "96"),
]

MP4_QUALITIES = [
    ("4K Ultra HD — 2160p (Best Available)", "2160"),
    ("2K Quad HD — 1440p (Crisp High Bitrate)", "1440"),
    ("Full HD — 1080p (Recommended Sweet Spot)", "1080"),
    ("HD Ready — 720p (Fast & Clean)", "720"),
    ("Standard — 480p (Balanced Medium)", "480"),
    ("Compact — 360p (Low Size / Quick Share)", "360"),
]

AUTH_OPTIONS = [
    ("cookies.txt File  (Works with Chrome, Edge, Brave & All Browsers)", "cookiefile"),
    ("Firefox Browser  (Auto-Read Signed-In Firefox Session)", "firefox"),
    ("Edge Browser  (Direct Read — Close Edge Completely First)", "edge"),
    ("Chrome Browser  (Direct Read — May Hit Windows Encryption Lock)", "chrome"),
    ("Brave Browser  (Direct Read — May Hit Windows Encryption Lock)", "brave"),
    ("No Cookies  (Guest Mode — Public Unflagged IPs Only)", "none"),
]

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text or "")


def app_base_dir() -> Path:
    """Folder containing Nebula Maker.exe (frozen) or nebula_maker.py (script)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(filename: str) -> Path:
    """Locate bundled assets in PyInstaller (--onefile) or local script folder."""
    candidates = []
    if hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / filename)
    candidates.append(app_base_dir() / filename)
    candidates.append(Path.cwd() / filename)

    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def discover_default_cookiefile() -> str:
    """Auto-detect cookies.txt placed next to the .exe, .py script, or working dir."""
    for folder in (app_base_dir(), Path.cwd()):
        for name in ("cookies.txt", "youtube_cookies.txt"):
            candidate = folder / name
            if candidate.is_file():
                return str(candidate)
    return ""


def build_auth_ydl_opts(auth_mode: str, cookie_file: str, force_ipv4: bool) -> dict:
    """Build yt-dlp authentication & network options dictionary."""
    opts: dict = {}
    if force_ipv4:
        opts["source_address"] = "0.0.0.0"

    if auth_mode == "cookiefile":
        if cookie_file and os.path.isfile(cookie_file):
            opts["cookiefile"] = cookie_file
    elif auth_mode in ("firefox", "edge", "chrome", "brave"):
        opts["cookiesfrombrowser"] = (auth_mode,)

    return opts


def discover_external_tools() -> tuple[str | None, bool]:
    """
    Locate ffmpeg and deno binaries across bundled PyInstaller temp dir,
    app folder, system PATH, or WinGet installation folders.
    """
    search_dirs: list[Path] = []
    if hasattr(sys, "_MEIPASS"):
        search_dirs.append(Path(sys._MEIPASS))
    search_dirs.append(app_base_dir())

    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            winget_links = Path(local_app) / "Microsoft" / "WinGet" / "Links"
            if winget_links.exists():
                search_dirs.append(winget_links)
            winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
            if winget_pkgs.exists():
                for exe_match in winget_pkgs.rglob("ffmpeg.exe"):
                    search_dirs.append(exe_match.parent)
                    break
                for deno_match in winget_pkgs.rglob("deno.exe"):
                    search_dirs.append(deno_match.parent)
                    break

    current_path = os.environ.get("PATH", "")
    path_parts = current_path.split(os.pathsep)
    for d in reversed(search_dirs):
        d_str = str(d)
        if d.exists() and d_str not in path_parts:
            os.environ["PATH"] = d_str + os.pathsep + os.environ.get("PATH", "")

    ffmpeg_exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    ffmpeg_found: str | None = None
    for d in search_dirs:
        candidate = d / ffmpeg_exe
        if candidate.exists():
            ffmpeg_found = str(candidate)
            break
    if not ffmpeg_found:
        ffmpeg_found = shutil.which("ffmpeg")

    js_found = any(
        shutil.which(rt) is not None for rt in ("deno", "node", "bun", "qjs")
    )
    return ffmpeg_found, js_found


def generate_fallback_nebula_pixmap(size: int = 128) -> QPixmap:
    """Paints a warm cozy glowing nebula emblem if logo.png/logo.ico are not placed yet."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    rect = QRectF(2, 2, size - 4, size - 4)
    bg = QLinearGradient(0, 0, size, size)
    bg.setColorAt(0.0, QColor("#2D1B10"))
    bg.setColorAt(0.5, QColor("#492915"))
    bg.setColorAt(1.0, QColor("#1D110A"))

    path = QPainterPath()
    path.addRoundedRect(rect, size * 0.22, size * 0.22)
    p.fillPath(path, QBrush(bg))

    glow = QRadialGradient(size * 0.5, size * 0.48, size * 0.42)
    glow.setColorAt(0.0, QColor(246, 184, 88, 235))
    glow.setColorAt(0.45, QColor(228, 128, 51, 165))
    glow.setColorAt(1.0, QColor(120, 52, 24, 0))
    p.setBrush(QBrush(glow))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(size * 0.5, size * 0.48), size * 0.38, size * 0.38)

    p.save()
    p.translate(size * 0.5, size * 0.5)
    p.rotate(-24)
    ring_pen = QPen(QColor("#FAD8A6"), max(2.0, size * 0.045))
    p.setPen(ring_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(0, 0), size * 0.34, size * 0.14)
    p.restore()

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#FFF5E4"))
    p.drawEllipse(QPointF(size * 0.5, size * 0.49), size * 0.11, size * 0.11)

    border_pen = QPen(QColor("#ECA844"), max(1.5, size * 0.03))
    p.setPen(border_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect, size * 0.22, size * 0.22)
    p.end()
    return pix


def build_app_icon() -> QIcon:
    """Combines logo.ico and logo.png so taskbar, titlebar, and Alt+Tab stay razor-sharp."""
    ico_path = resource_path("logo.ico")
    png_path = resource_path("logo.png")
    icon = QIcon()

    if ico_path.exists():
        icon = QIcon(str(ico_path))

    if png_path.exists():
        src_pix = QPixmap(str(png_path))
        if not src_pix.isNull():
            for sz in (16, 24, 32, 48, 64, 128, 256):
                icon.addPixmap(
                    src_pix.scaled(
                        sz,
                        sz,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )

    if icon.isNull():
        fallback = generate_fallback_nebula_pixmap(256)
        for sz in (16, 32, 48, 64, 128, 256):
            icon.addPixmap(
                fallback.scaled(
                    sz,
                    sz,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
    return icon


def load_rounded_logo(size: int = 52, radius: int = 11) -> QPixmap:
    """Loads logo.png (or logo.ico fallback) with smooth anti-aliased rounded corners."""
    dpr = 2.0
    target = int(size * dpr)
    rad = radius * dpr

    png_path = resource_path("logo.png")
    ico_path = resource_path("logo.ico")
    raw = QPixmap()

    if png_path.exists():
        raw = QPixmap(str(png_path))
    if raw.isNull() and ico_path.exists():
        raw = QIcon(str(ico_path)).pixmap(target, target)
    if raw.isNull():
        raw = generate_fallback_nebula_pixmap(target)

    scaled = raw.scaled(
        target,
        target,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - target) // 2)
    y = max(0, (scaled.height() - target) // 2)
    cropped = scaled.copy(x, y, target, target)

    rounded = QPixmap(target, target)
    rounded.fill(Qt.GlobalColor.transparent)
    painter = QPainter(rounded)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, target, target), rad, rad)
    painter.setClipPath(clip)
    painter.drawPixmap(0, 0, cropped)
    painter.end()

    rounded.setDevicePixelRatio(dpr)
    return rounded


def enable_windows_dark_titlebar(hwnd: int) -> None:
    """Forces native dark Windows 10/11 titlebar matching the screenshot."""
    if os.name != "nt":
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(1)
        res = dwmapi.DwmSetWindowAttribute(
            ctypes.wintypes.HWND(hwnd),
            20,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
        if res != 0:
            dwmapi.DwmSetWindowAttribute(
                ctypes.wintypes.HWND(hwnd),
                19,
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
    except Exception:
        pass


def format_duration(seconds: int | float | None) -> str:
    if not seconds:
        return "LIVE / --:--"
    total = int(seconds)
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def format_views(count: int | None) -> str:
    if not count:
        return ""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M views"
    if count >= 1_000:
        return f"{count / 1_000:.1f}K views"
    return f"{count} views"


# =====================================================================
# BACKGROUND THREADS (METADATA FETCH & DOWNLOADER)
# =====================================================================
class SilentYtdlpLogger:
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


class MetadataWorker(QThread):
    fetched = pyqtSignal(dict, QImage)
    failed = pyqtSignal(str)

    def __init__(self, url: str, allow_playlist: bool, auth_opts: dict):
        super().__init__()
        self.url = url
        self.allow_playlist = allow_playlist
        self.auth_opts = auth_opts

    def run(self):
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": not self.allow_playlist,
            "extract_flat": "in_playlist" if self.allow_playlist else False,
            "logger": SilentYtdlpLogger(),
        }
        opts.update(self.auth_opts)

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(self.url, download=False)

            if not info:
                self.failed.emit("Could not read media details from that link.")
                return

            is_playlist = info.get("_type") == "playlist"
            entries = info.get("entries") or []
            first_entry = None
            if is_playlist and entries:
                for item in entries:
                    if item:
                        first_entry = item
                        break

            title = info.get("title") or "Untitled YouTube Media"
            uploader = (
                info.get("uploader")
                or info.get("channel")
                or (first_entry.get("uploader") if first_entry else None)
                or "YouTube Creator"
            )
            duration = info.get("duration") or (
                first_entry.get("duration") if first_entry else None
            )
            view_count = info.get("view_count")
            playlist_count = len(entries) if is_playlist else 0

            thumb_url = None
            source_obj = first_entry if (is_playlist and first_entry) else info
            thumbs = source_obj.get("thumbnails") or info.get("thumbnails") or []
            for t in reversed(thumbs):
                u = t.get("url", "")
                if ".jpg" in u.lower() or ".png" in u.lower():
                    thumb_url = u
                    break
            if not thumb_url:
                vid_id = source_obj.get("id") or info.get("id")
                if vid_id and not is_playlist:
                    thumb_url = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                else:
                    thumb_url = source_obj.get("thumbnail") or info.get("thumbnail")

            qimg = QImage()
            if thumb_url:
                try:
                    ctx = ssl.create_default_context()
                    req = urllib.request.Request(
                        thumb_url,
                        headers={"User-Agent": "Mozilla/5.0"},
                    )
                    with urllib.request.urlopen(req, timeout=7, context=ctx) as resp:
                        raw_bytes = resp.read()
                    qimg.loadFromData(raw_bytes)
                except Exception:
                    pass

            summary = {
                "title": title,
                "uploader": uploader,
                "duration_str": (
                    f"{playlist_count} tracks"
                    if is_playlist and playlist_count
                    else format_duration(duration)
                ),
                "views_str": (
                    "Playlist Collection"
                    if is_playlist
                    else format_views(view_count)
                ),
                "is_playlist": is_playlist,
            }
            self.fetched.emit(summary, qimg)
        except Exception as exc:
            self.failed.emit(strip_ansi(str(exc)))


class DownloadWorker(QThread):
    progress = pyqtSignal(float, str, str)
    meta_ready = pyqtSignal(dict, QImage)
    finished_ok = pyqtSignal(str, str)
    cancelled = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(
        self,
        url: str,
        output_dir: str,
        mode: str,
        quality: str,
        embed_metadata: bool,
        allow_playlist: bool,
        ffmpeg_path: str | None,
        auth_opts: dict,
    ):
        super().__init__()
        self.url = url
        self.output_dir = output_dir
        self.mode = mode
        self.quality = quality
        self.embed_metadata = embed_metadata
        self.allow_playlist = allow_playlist
        self.ffmpeg_path = ffmpeg_path
        self.auth_opts = auth_opts
        self._cancel_flag = False
        self._final_path: str | None = None

    def request_cancel(self):
        self._cancel_flag = True

    def _progress_hook(self, d: dict):
        if self._cancel_flag:
            raise yt_dlp.utils.DownloadCancelled("Cancelled by user.")

        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            if total > 0:
                pct = min(99.0, (downloaded / total) * 100.0)
            else:
                pct_str = strip_ansi(d.get("_percent_str", "0%")).replace("%", "").strip()
                try:
                    pct = float(pct_str)
                except ValueError:
                    pct = 0.0

            speed = d.get("speed")
            eta = d.get("eta")
            speed_str = f"{speed / (1024 * 1024):.2f} MB/s" if speed else "-- MB/s"
            eta_str = f"ETA {format_duration(eta)}" if eta is not None else "ETA --:--"

            info_dict = d.get("info_dict") or {}
            pl_idx = info_dict.get("playlist_index")
            pl_cnt = info_dict.get("n_entries") or info_dict.get("playlist_count")
            prefix = f"[{pl_idx}/{pl_cnt}] " if (pl_idx and pl_cnt) else ""

            self.progress.emit(
                pct,
                f"{prefix}Gathering cosmic stream...",
                f"{speed_str}  •  {eta_str}",
            )
        elif status == "finished":
            self.progress.emit(
                99.5,
                "Weaving final media by the hearth (FFmpeg)...",
                "Almost ready ✨",
            )

    def _postprocessor_hook(self, d: dict):
        if d.get("status") == "finished":
            info_dict = d.get("info_dict") or {}
            fp = info_dict.get("filepath")
            if fp and os.path.exists(fp):
                self._final_path = fp

    def run(self):
        os.makedirs(self.output_dir, exist_ok=True)
        outtmpl = os.path.join(self.output_dir, "%(title)s.%(ext)s")

        ydl_opts: dict = {
            "outtmpl": outtmpl,
            "windowsfilenames": True,
            "noplaylist": not self.allow_playlist,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "logger": SilentYtdlpLogger(),
            "progress_hooks": [self._progress_hook],
            "postprocessor_hooks": [self._postprocessor_hook],
        }
        ydl_opts.update(self.auth_opts)

        if self.ffmpeg_path:
            ydl_opts["ffmpeg_location"] = self.ffmpeg_path

        postprocessors = []

        if self.mode == "mp3":
            ydl_opts["format"] = "bestaudio/best"
            postprocessors.append(
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": self.quality,
                }
            )
            if self.embed_metadata and self.ffmpeg_path:
                ydl_opts["writethumbnail"] = True
                postprocessors.extend(
                    [
                        {"key": "FFmpegThumbnailsConvertor", "format": "jpg"},
                        {"key": "FFmpegMetadata", "add_metadata": True},
                        {"key": "EmbedThumbnail"},
                    ]
                )
        else:
            h = int(self.quality)
            if self.ffmpeg_path:
                if h <= 1080:
                    ydl_opts["format"] = (
                        f"bestvideo[height<={h}][vcodec^=avc1]+bestaudio[ext=m4a]/"
                        f"bestvideo[height<={h}]+bestaudio[ext=m4a]/"
                        f"bestvideo[height<={h}]+bestaudio/"
                        f"best[height<={h}][ext=mp4]/best[height<={h}]/best"
                    )
                else:
                    ydl_opts["format"] = (
                        f"bestvideo[height<={h}]+bestaudio[ext=m4a]/"
                        f"bestvideo[height<={h}]+bestaudio/"
                        f"best[height<={h}]/best"
                    )
                ydl_opts["merge_output_format"] = "mp4"
                if self.embed_metadata:
                    postprocessors.append(
                        {"key": "FFmpegMetadata", "add_metadata": True}
                    )
            else:
                ydl_opts["format"] = (
                    f"best[height<={h}][ext=mp4]/best[ext=mp4]/best[height<={h}]/best"
                )

        if postprocessors:
            ydl_opts["postprocessors"] = postprocessors

        try:
            self.progress.emit(2.0, "Connecting to YouTube nebula...", "Preparing...")
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=True)
                if not info:
                    self.failed.emit("No media information returned.")
                    return

                title = info.get("title") or "Nebula Media"

                thumb_img = QImage()
                vid_id = info.get("id")
                thumb_url = (
                    f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                    if vid_id and info.get("_type") != "playlist"
                    else info.get("thumbnail")
                )
                if thumb_url:
                    try:
                        req = urllib.request.Request(
                            thumb_url, headers={"User-Agent": "Mozilla/5.0"}
                        )
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            thumb_img.loadFromData(resp.read())
                    except Exception:
                        pass

                self.meta_ready.emit(
                    {
                        "title": title,
                        "uploader": info.get("uploader")
                        or info.get("channel")
                        or "YouTube Creator",
                        "duration_str": format_duration(info.get("duration")),
                        "views_str": format_views(info.get("view_count")),
                        "is_playlist": info.get("_type") == "playlist",
                    },
                    thumb_img,
                )

                final_file = self._final_path
                if not final_file or not os.path.exists(final_file):
                    prepared = Path(ydl.prepare_filename(info))
                    ext = ".mp3" if self.mode == "mp3" else ".mp4"
                    candidate = prepared.with_suffix(ext)
                    if candidate.exists():
                        final_file = str(candidate)
                    elif prepared.exists():
                        final_file = str(prepared)
                    else:
                        final_file = self.output_dir

                self.progress.emit(100.0, "Crafted & saved warmly! ✨", "100%")
                self.finished_ok.emit(final_file, title)

        except yt_dlp.utils.DownloadCancelled:
            self.cancelled.emit()
        except Exception as exc:
            if self._cancel_flag:
                self.cancelled.emit()
            else:
                self.failed.emit(strip_ansi(str(exc)))


# =====================================================================
# CUSTOM COZY GRAPHICS WIDGETS
# =====================================================================
class CozyComboBox(QComboBox):
    """Custom QComboBox that paints a crisp warm golden chevron arrow."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor("#EEA843"), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        cx = self.width() - 20
        cy = self.height() / 2.0
        path = QPainterPath()
        path.moveTo(cx - 5, cy - 2.5)
        path.lineTo(cx, cy + 2.8)
        path.lineTo(cx + 5, cy - 2.5)
        painter.drawPath(path)
        painter.end()


class NebulaStageWidget(QWidget):
    """
    Animated cozy amber nebula & firefly starfield canvas.
    Displays breathing warm cosmic clouds, twinkling ember stars,
    rounded 16:9 video thumbnail preview, and live equalizer bars while crafting.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(215)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._phase = 0.0
        self._is_active = False
        self._progress = 0.0
        self._thumbnail: QPixmap | None = None
        self._duration_badge = ""
        self._mode_badge = "MP3 • 320 kbps"

        rng = random.Random(42)
        self._stars = [
            {
                "x": rng.uniform(0.04, 0.96),
                "y": rng.uniform(0.06, 0.94),
                "r": rng.uniform(1.0, 2.5),
                "speed": rng.uniform(0.6, 1.8),
                "offset": rng.uniform(0, math.tau),
                "warmth": rng.choice(["#FFF3DF", "#FAD69D", "#F4AD53", "#F8C78C"]),
            }
            for _ in range(38)
        ]

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(35)

    def set_thumbnail(self, img: QImage, duration_text: str = ""):
        if not img.isNull():
            self._thumbnail = QPixmap.fromImage(img)
        else:
            self._thumbnail = None
        self._duration_badge = duration_text
        self.update()

    def set_badge(self, badge_text: str):
        self._mode_badge = badge_text
        self.update()

    def set_active_state(self, active: bool, progress: float = 0.0):
        self._is_active = active
        self._progress = progress
        self.update()

    def _tick(self):
        if not self.isVisible():
            return
        self._phase += 0.045 if not self._is_active else 0.11
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = float(self.width())
        h = float(self.height())
        outer = QRectF(1.0, 1.0, w - 2.0, h - 2.0)

        clip = QPainterPath()
        clip.addRoundedRect(outer, 13.0, 13.0)
        p.save()
        p.setClipPath(clip)

        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#140C08"))
        bg.setColorAt(0.5, QColor("#21140C"))
        bg.setColorAt(1.0, QColor("#150D08"))
        p.fillRect(outer, QBrush(bg))

        c1_x = w * (0.28 + 0.08 * math.sin(self._phase * 0.5))
        c1_y = h * (0.38 + 0.07 * math.cos(self._phase * 0.4))
        neb1 = QRadialGradient(c1_x, c1_y, max(w, h) * 0.55)
        neb1.setColorAt(0.0, QColor(238, 168, 67, 58))
        neb1.setColorAt(0.5, QColor(202, 102, 41, 28))
        neb1.setColorAt(1.0, QColor(30, 18, 11, 0))
        p.fillRect(outer, QBrush(neb1))

        c2_x = w * (0.74 + 0.07 * math.cos(self._phase * 0.45))
        c2_y = h * (0.65 + 0.08 * math.sin(self._phase * 0.55))
        neb2 = QRadialGradient(c2_x, c2_y, max(w, h) * 0.5)
        neb2.setColorAt(0.0, QColor(216, 106, 56, 52))
        neb2.setColorAt(0.55, QColor(145, 62, 38, 24))
        neb2.setColorAt(1.0, QColor(24, 14, 9, 0))
        p.fillRect(outer, QBrush(neb2))

        p.setPen(Qt.PenStyle.NoPen)
        for st in self._stars:
            twinkle = 0.35 + 0.65 * (
                0.5 + 0.5 * math.sin(self._phase * st["speed"] + st["offset"])
            )
            col = QColor(st["warmth"])
            col.setAlpha(int(215 * twinkle))
            p.setBrush(col)
            sx = st["x"] * w
            sy = (st["y"] * h - self._phase * 2.2 * st["speed"]) % h
            r = st["r"] * (0.8 + 0.35 * twinkle)
            p.drawEllipse(QPointF(sx, sy), r, r)

        if self._thumbnail and not self._thumbnail.isNull():
            pad = 12.0
            avail_w = w - pad * 2
            avail_h = h - pad * 2
            scaled = self._thumbnail.scaled(
                int(avail_w * 2),
                int(avail_h * 2),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            tw = scaled.width() / 2.0
            th = scaled.height() / 2.0
            tx = (w - tw) / 2.0
            ty = (h - th) / 2.0
            t_rect = QRectF(tx, ty, tw, th)

            glow_rect = t_rect.adjusted(-4, -4, 4, 4)
            p.setBrush(QColor(238, 168, 67, 36))
            p.drawRoundedRect(glow_rect, 12.0, 12.0)

            t_clip = QPainterPath()
            t_clip.addRoundedRect(t_rect, 10.0, 10.0)
            p.save()
            p.setClipPath(t_clip)
            p.drawPixmap(t_rect.toRect(), scaled)

            scrim = QLinearGradient(0, t_rect.bottom() - 54, 0, t_rect.bottom())
            scrim.setColorAt(0.0, QColor(18, 11, 7, 0))
            scrim.setColorAt(1.0, QColor(18, 11, 7, 205))
            p.fillRect(t_rect, QBrush(scrim))
            p.restore()

            p.setPen(QPen(QColor(248, 213, 163, 115), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(t_rect, 10.0, 10.0)

            if self._duration_badge:
                self._draw_pill_badge(
                    p,
                    t_rect.right() - 8,
                    t_rect.bottom() - 8,
                    self._duration_badge,
                    align_right=True,
                )
        else:
            cx, cy = w * 0.5, h * 0.44
            pulse = 1.0 + 0.06 * math.sin(self._phase * 1.1)
            halo = QRadialGradient(cx, cy, 56 * pulse)
            halo.setColorAt(0.0, QColor(246, 186, 92, 160))
            halo.setColorAt(0.45, QColor(224, 124, 48, 75))
            halo.setColorAt(1.0, QColor(36, 20, 12, 0))
            p.setBrush(QBrush(halo))
            p.drawEllipse(QPointF(cx, cy), 56 * pulse, 56 * pulse)

            p.save()
            p.translate(cx, cy)
            p.rotate(-20 + 4 * math.sin(self._phase * 0.4))
            p.setPen(QPen(QColor(250, 216, 166, 190), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, 0), 36, 14)
            p.restore()

            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFF3E0"))
            p.drawEllipse(QPointF(cx, cy), 9.5 * pulse, 9.5 * pulse)

            p.setPen(QColor("#C8B09E"))
            font = QFont("Segoe UI", 9)
            font.setItalic(True)
            p.setFont(font)
            p.drawText(
                QRectF(16, cy + 44, w - 32, 24),
                Qt.AlignmentFlag.AlignCenter,
                "Paste a YouTube link to preview & craft in the nebula",
            )

        self._draw_pill_badge(p, 12, 12, f"✦  {self._mode_badge}", align_right=False)

        if self._is_active:
            bars = 26
            bar_area_w = w - 36
            step = bar_area_w / bars
            bar_w = max(3.0, step * 0.56)
            base_y = h - 10.0
            for i in range(bars):
                wave = (
                    0.45
                    + 0.35 * math.sin(self._phase * 2.4 + i * 0.55)
                    + 0.20 * math.cos(self._phase * 3.7 - i * 0.8)
                )
                bh = 5.0 + 22.0 * max(0.08, wave)
                bx = 18.0 + i * step
                grad = QLinearGradient(bx, base_y - bh, bx, base_y)
                grad.setColorAt(0.0, QColor(252, 218, 164, 235))
                grad.setColorAt(1.0, QColor(232, 142, 48, 210))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(grad))
                p.drawRoundedRect(QRectF(bx, base_y - bh, bar_w, bh), 2.0, 2.0)

        p.restore()

        border_col = QColor("#EEA843") if self._is_active else QColor("#452F21")
        p.setPen(QPen(border_col, 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(outer, 13.0, 13.0)
        p.end()

    def _draw_pill_badge(
        self,
        p: QPainter,
        x: float,
        y: float,
        text: str,
        align_right: bool = False,
    ):
        font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        p.setFont(font)
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(text) + 18
        th = 22.0
        rx = (x - tw) if align_right else x
        ry = (y - th) if align_right else y
        rect = QRectF(rx, ry, tw, th)

        p.setPen(QPen(QColor(248, 213, 163, 110), 1.0))
        p.setBrush(QColor(24, 15, 10, 210))
        p.drawRoundedRect(rect, 11.0, 11.0)

        p.setPen(QColor("#FAD8A6"))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


# =====================================================================
# MAIN APPLICATION WINDOW
# =====================================================================
class NebulaMakerWindow(QMainWindow):
    def __init__(self, app_icon: QIcon):
        super().__init__()
        self.app_icon = app_icon
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon)
        self.setMinimumSize(960, 745)
        self.resize(1020, 775)

        self.settings = QSettings("RA_Studio", "NebulaMaker")
        default_dl = str(Path.home() / "Downloads")
        self.output_dir = self.settings.value("output_dir", default_dl)
        if not os.path.isdir(self.output_dir):
            self.output_dir = default_dl

        # Load or auto-detect cookies.txt
        saved_cookie = self.settings.value("cookie_file", "")
        if saved_cookie and os.path.isfile(saved_cookie):
            self.cookie_file = saved_cookie
        else:
            self.cookie_file = discover_default_cookiefile()

        default_auth = "cookiefile" if self.cookie_file else "none"
        self.auth_mode = self.settings.value("auth_mode", default_auth)
        if self.cookie_file and self.auth_mode == "none":
            self.auth_mode = "cookiefile"

        self.ffmpeg_path, self.js_ready = discover_external_tools()
        self.current_mode = "mp3"
        self.last_crafted_file: str | None = None
        self.meta_worker: MetadataWorker | None = None
        self.dl_worker: DownloadWorker | None = None

        self._auto_fetch_timer = QTimer(self)
        self._auto_fetch_timer.setSingleShot(True)
        self._auto_fetch_timer.setInterval(650)
        self._auto_fetch_timer.timeout.connect(self._auto_fetch_metadata)

        self._apply_stylesheet()
        self._build_ui()
        self._refresh_quality_options()
        self._refresh_auth_ui()

    def showEvent(self, event):
        super().showEvent(event)
        enable_windows_dark_titlebar(int(self.winId()))

    def _apply_stylesheet(self):
        self.setStyleSheet(
            """
            QMainWindow, QWidget#CentralRoot {
                background-color: #18100B;
                color: #FFF7EE;
                font-family: 'Segoe UI';
            }
            QMessageBox {
                background-color: #22160F;
                color: #FFF7EE;
            }
            QMessageBox QLabel {
                color: #FFF7EE;
                font-size: 9.8pt;
            }
            QMessageBox QPushButton {
                background-color: #2E1F15;
                color: #FAD8A6;
                border: 1px solid #6E4C35;
                border-radius: 8px;
                padding: 6px 18px;
                min-width: 74px;
                font-weight: 600;
            }
            QMessageBox QPushButton:hover {
                background-color: #3B281B;
                border-color: #EEA843;
            }
            QFrame#HeaderCard {
                background-color: #231710;
                border: 1px solid #452F21;
                border-radius: 15px;
            }
            QFrame#StudioCard {
                background-color: #22160F;
                border: 1px solid #3D291D;
                border-radius: 14px;
            }
            QLabel#AppTitle {
                color: #FFFFFF;
                font-size: 18pt;
                font-weight: 700;
            }
            QLabel#AppSubtitle {
                color: #A89181;
                font-size: 10pt;
            }
            QLabel#CoffeePrompt {
                color: #B69E8D;
                font-size: 9.5pt;
                font-style: italic;
            }
            QLabel#SectionTitle {
                color: #FAD8A6;
                font-size: 10.5pt;
                font-weight: 700;
            }
            QLabel#MutedText {
                color: #9E8675;
                font-size: 9pt;
            }
            QLabel#MediaTitle {
                color: #FFF7EE;
                font-size: 11.5pt;
                font-weight: 700;
            }
            QPushButton#CoffeeButton {
                background-color: #EEA843;
                color: #1A1008;
                border: 1.5px solid #FAD8A6;
                border-radius: 19px;
                font-size: 10pt;
                font-weight: 700;
                padding: 0px 20px;
                min-height: 38px;
                max-height: 38px;
            }
            QPushButton#CoffeeButton:hover {
                background-color: #F7B95A;
                border: 1.5px solid #FFF0D6;
            }
            QPushButton#CoffeeButton:pressed {
                background-color: #DA9531;
            }
            QLineEdit {
                background-color: #150D08;
                color: #FFF7EE;
                border: 1px solid #422D1F;
                border-radius: 10px;
                padding: 8px 13px;
                font-size: 10pt;
                selection-background-color: #EEA843;
                selection-color: #1A1008;
            }
            QLineEdit:focus {
                border: 1.5px solid #EEA843;
            }
            QPushButton#SecondaryBtn {
                background-color: #2E1F15;
                color: #F3DEC8;
                border: 1px solid #4D3525;
                border-radius: 10px;
                padding: 8px 13px;
                font-size: 9.3pt;
                font-weight: 600;
            }
            QPushButton#SecondaryBtn:hover {
                background-color: #3B281B;
                border: 1px solid #7A543A;
                color: #FFFFFF;
            }
            QPushButton#SecondaryBtn:pressed {
                background-color: #24170F;
            }
            QPushButton#SecondaryBtn:disabled {
                color: #6B5648;
                border-color: #2F2017;
                background-color: #1C130D;
            }
            QPushButton#FormatCard {
                background-color: #19100B;
                color: #C4AC9B;
                border: 1.2px solid #3A271B;
                border-radius: 12px;
                padding: 10px 14px;
                text-align: left;
                font-size: 10.2pt;
                font-weight: 700;
            }
            QPushButton#FormatCard:hover {
                background-color: #261911;
                border-color: #6A4933;
            }
            QPushButton#FormatCard:checked {
                background-color: #332114;
                color: #FFF6E8;
                border: 1.6px solid #EEA843;
            }
            QPushButton#PillToggle {
                background-color: #19100B;
                color: #B49C8B;
                border: 1px solid #3D291D;
                border-radius: 14px;
                padding: 5px 12px;
                font-size: 8.8pt;
                font-weight: 600;
            }
            QPushButton#PillToggle:hover {
                border-color: #6E4C35;
                color: #F2DEC9;
            }
            QPushButton#PillToggle:checked {
                background-color: #352214;
                color: #FAD8A6;
                border: 1.2px solid #EEA843;
            }
            QComboBox {
                background-color: #150D08;
                color: #FFF7EE;
                border: 1px solid #452F21;
                border-radius: 10px;
                padding: 8px 36px 8px 13px;
                font-size: 9.8pt;
                font-weight: 600;
            }
            QComboBox:hover, QComboBox:focus {
                border: 1.4px solid #EEA843;
            }
            QComboBox::drop-down {
                border: none;
                width: 32px;
            }
            QComboBox::down-arrow {
                image: none;
            }
            QComboBox QAbstractItemView {
                background-color: #22160F;
                color: #FFF7EE;
                border: 1px solid #5C3F2B;
                border-radius: 8px;
                padding: 4px;
                selection-background-color: #3B2719;
                selection-color: #FAD8A6;
                outline: 0;
            }
            QPushButton#CraftButton {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #E39535, stop:0.5 #EEA843, stop:1 #F4B957
                );
                color: #1A1008;
                border: 1.5px solid #FAD8A6;
                border-radius: 13px;
                padding: 12px 20px;
                font-size: 11.5pt;
                font-weight: 700;
            }
            QPushButton#CraftButton:hover {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #EDA243, stop:0.5 #F7B856, stop:1 #FCC76E
                );
            }
            QPushButton#CraftButton:pressed {
                background-color: #D58B2B;
            }
            QPushButton#CancelButton {
                background-color: #3D1D17;
                color: #FFD7CE;
                border: 1.4px solid #C96450;
                border-radius: 13px;
                padding: 12px 20px;
                font-size: 11pt;
                font-weight: 700;
            }
            QPushButton#CancelButton:hover {
                background-color: #52261E;
            }
            QProgressBar {
                background-color: #130B07;
                border: 1px solid #3D291D;
                border-radius: 8px;
                min-height: 16px;
                max-height: 16px;
                text-align: center;
                color: transparent;
            }
            QProgressBar::chunk {
                border-radius: 7px;
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #CC6E28, stop:0.55 #EEA843, stop:1 #FAD8A6
                );
            }
            """
        )

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # -----------------------------------------------------------------
        # 1. TOP SIGNATURE HEADER BANNER (Matches Screenshot Layout)
        # -----------------------------------------------------------------
        header = QFrame()
        header.setObjectName("HeaderCard")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(18, 13, 20, 13)
        h_layout.setSpacing(15)

        logo_lbl = QLabel()
        logo_lbl.setPixmap(load_rounded_logo(size=52, radius=11))
        logo_lbl.setFixedSize(52, 52)
        h_layout.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        lbl_title = QLabel(APP_TITLE)
        lbl_title.setObjectName("AppTitle")
        lbl_sub = QLabel(APP_SUBTITLE)
        lbl_sub.setObjectName("AppSubtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        h_layout.addLayout(title_col)

        h_layout.addStretch(1)

        # Symmetrical two-line support text (arrow removed, ends with "you can right here:")
        lbl_coffee = QLabel(
            "Enjoying the app? If you'd like to\n"
            "support my journey, you can right here:"
        )
        lbl_coffee.setObjectName("CoffeePrompt")
        lbl_coffee.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        h_layout.addWidget(lbl_coffee)

        btn_coffee = QPushButton("Buy Me A Coffee? :3")
        btn_coffee.setObjectName("CoffeeButton")
        btn_coffee.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_coffee.clicked.connect(lambda: webbrowser.open(COFFEE_URL))
        h_layout.addWidget(btn_coffee)

        root.addWidget(header)

        # -----------------------------------------------------------------
        # 2. MAIN TWO-COLUMN COZY WORKSPACE
        # -----------------------------------------------------------------
        workspace = QHBoxLayout()
        workspace.setSpacing(14)

        # === LEFT COLUMN: Link, Bot-Shield Auth, Format/Quality, Save Folder ===
        left_col = QVBoxLayout()
        left_col.setSpacing(11)

        # Card A: YouTube Link
        link_card = QFrame()
        link_card.setObjectName("StudioCard")
        lc_layout = QVBoxLayout(link_card)
        lc_layout.setContentsMargins(17, 13, 17, 14)
        lc_layout.setSpacing(9)

        link_top = QHBoxLayout()
        lbl_link_sec = QLabel("✦  YouTube Link")
        lbl_link_sec.setObjectName("SectionTitle")
        link_top.addWidget(lbl_link_sec)
        link_top.addStretch(1)

        self.btn_playlist = QPushButton("Playlist Mode: Off")
        self.btn_playlist.setObjectName("PillToggle")
        self.btn_playlist.setCheckable(True)
        self.btn_playlist.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_playlist.toggled.connect(self._on_playlist_toggled)
        link_top.addWidget(self.btn_playlist)
        lc_layout.addLayout(link_top)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(
            "Paste a YouTube video, song, Shorts, or playlist URL..."
        )
        self.url_input.textChanged.connect(self._on_url_text_changed)
        self.url_input.returnPressed.connect(self._manual_fetch_metadata)
        url_row.addWidget(self.url_input, 1)

        self.btn_paste = QPushButton("Paste")
        self.btn_paste.setObjectName("SecondaryBtn")
        self.btn_paste.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_paste.clicked.connect(self._paste_from_clipboard)
        url_row.addWidget(self.btn_paste)

        self.btn_fetch = QPushButton("Preview")
        self.btn_fetch.setObjectName("SecondaryBtn")
        self.btn_fetch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fetch.clicked.connect(self._manual_fetch_metadata)
        url_row.addWidget(self.btn_fetch)

        lc_layout.addLayout(url_row)
        left_col.addWidget(link_card)

        # Card B: YouTube Bot-Shield (Cookies & Authentication)
        auth_card = QFrame()
        auth_card.setObjectName("StudioCard")
        ac_layout = QVBoxLayout(auth_card)
        ac_layout.setContentsMargins(17, 12, 17, 13)
        ac_layout.setSpacing(8)

        auth_top = QHBoxLayout()
        lbl_auth_sec = QLabel("✦  YouTube Bot-Shield (Sign-In Cookies)")
        lbl_auth_sec.setObjectName("SectionTitle")
        auth_top.addWidget(lbl_auth_sec)
        auth_top.addStretch(1)

        self.lbl_auth_badge = QLabel("")
        auth_top.addWidget(self.lbl_auth_badge)

        self.btn_cookie_help = QPushButton("? Guide")
        self.btn_cookie_help.setObjectName("PillToggle")
        self.btn_cookie_help.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cookie_help.clicked.connect(self._show_cookie_guide)
        auth_top.addWidget(self.btn_cookie_help)
        ac_layout.addLayout(auth_top)

        auth_row = QHBoxLayout()
        auth_row.setSpacing(8)
        self.auth_combo = CozyComboBox()
        self.auth_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        for label, code in AUTH_OPTIONS:
            self.auth_combo.addItem(label, code)
        saved_idx = next(
            (i for i, (_, c) in enumerate(AUTH_OPTIONS) if c == self.auth_mode),
            0,
        )
        self.auth_combo.setCurrentIndex(saved_idx)
        self.auth_combo.currentIndexChanged.connect(self._on_auth_mode_changed)
        auth_row.addWidget(self.auth_combo, 1)

        self.btn_pick_cookie = QPushButton("Pick cookies.txt...")
        self.btn_pick_cookie.setObjectName("SecondaryBtn")
        self.btn_pick_cookie.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pick_cookie.clicked.connect(self._pick_cookie_file)
        auth_row.addWidget(self.btn_pick_cookie)
        ac_layout.addLayout(auth_row)

        left_col.addWidget(auth_card)

        # Card C: Format & Quality
        fmt_card = QFrame()
        fmt_card.setObjectName("StudioCard")
        fc_layout = QVBoxLayout(fmt_card)
        fc_layout.setContentsMargins(17, 13, 17, 14)
        fc_layout.setSpacing(9)

        lbl_fmt_sec = QLabel("✦  Format & Quality")
        lbl_fmt_sec.setObjectName("SectionTitle")
        fc_layout.addWidget(lbl_fmt_sec)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)

        self.btn_mp3 = QPushButton("🎵   MP3 Audio\nWarm music, songs & podcasts")
        self.btn_mp3.setObjectName("FormatCard")
        self.btn_mp3.setCheckable(True)
        self.btn_mp3.setChecked(True)
        self.btn_mp3.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mp3.clicked.connect(lambda: self._select_mode("mp3"))

        self.btn_mp4 = QPushButton("🎬   MP4 Video\nCrisp HD / 4K video + audio")
        self.btn_mp4.setObjectName("FormatCard")
        self.btn_mp4.setCheckable(True)
        self.btn_mp4.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mp4.clicked.connect(lambda: self._select_mode("mp4"))

        cards_row.addWidget(self.btn_mp3, 1)
        cards_row.addWidget(self.btn_mp4, 1)
        fc_layout.addLayout(cards_row)

        lbl_q = QLabel("Select Quality Preset:")
        lbl_q.setObjectName("MutedText")
        fc_layout.addWidget(lbl_q)

        self.quality_combo = CozyComboBox()
        self.quality_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.quality_combo.currentIndexChanged.connect(self._update_stage_badge)
        fc_layout.addWidget(self.quality_combo)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(8)
        self.btn_embed_meta = QPushButton("✦ Embed Art & Tags")
        self.btn_embed_meta.setObjectName("PillToggle")
        self.btn_embed_meta.setCheckable(True)
        self.btn_embed_meta.setChecked(True)
        self.btn_embed_meta.setCursor(Qt.CursorShape.PointingHandCursor)
        opts_row.addWidget(self.btn_embed_meta)

        self.btn_force_ipv4 = QPushButton("✦ Force IPv4")
        self.btn_force_ipv4.setObjectName("PillToggle")
        self.btn_force_ipv4.setCheckable(True)
        self.btn_force_ipv4.setChecked(
            self.settings.value("force_ipv4", "false") == "true"
        )
        self.btn_force_ipv4.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_force_ipv4.toggled.connect(
            lambda checked: self.settings.setValue(
                "force_ipv4", "true" if checked else "false"
            )
        )
        opts_row.addWidget(self.btn_force_ipv4)

        opts_row.addStretch(1)

        engine_txt = "● FFmpeg Ready" if self.ffmpeg_path else "○ FFmpeg Missing"
        engine_col = "#93CC82" if self.ffmpeg_path else "#E59866"
        self.lbl_engine = QLabel(engine_txt)
        self.lbl_engine.setStyleSheet(
            f"color: {engine_col}; font-size: 8.8pt; font-weight: 600;"
        )
        self.lbl_engine.setToolTip(
            f"FFmpeg: {self.ffmpeg_path or 'Not found (install via winget install yt-dlp.FFmpeg)'}\n"
            f"JS Runtime (Deno/Node): {'Detected' if self.js_ready else 'Not detected (install via winget install DenoLand.Deno)'}"
        )
        opts_row.addWidget(self.lbl_engine)
        fc_layout.addLayout(opts_row)

        left_col.addWidget(fmt_card)

        # Card D: Save Destination
        dir_card = QFrame()
        dir_card.setObjectName("StudioCard")
        dc_layout = QVBoxLayout(dir_card)
        dc_layout.setContentsMargins(17, 12, 17, 13)
        dc_layout.setSpacing(8)

        lbl_dir_sec = QLabel("✦  Save Destination")
        lbl_dir_sec.setObjectName("SectionTitle")
        dc_layout.addWidget(lbl_dir_sec)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.dir_input = QLineEdit(self.output_dir)
        self.dir_input.setReadOnly(True)
        dir_row.addWidget(self.dir_input, 1)

        btn_browse = QPushButton("Browse...")
        btn_browse.setObjectName("SecondaryBtn")
        btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_browse.clicked.connect(self._browse_folder)
        dir_row.addWidget(btn_browse)

        btn_open_dir = QPushButton("Open Folder")
        btn_open_dir.setObjectName("SecondaryBtn")
        btn_open_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open_dir.clicked.connect(self._open_output_folder)
        dir_row.addWidget(btn_open_dir)

        dc_layout.addLayout(dir_row)
        left_col.addWidget(dir_card)
        left_col.addStretch(1)

        workspace.addLayout(left_col, 56)

        # === RIGHT COLUMN: Animated Nebula Preview & Craft Controls ===
        right_card = QFrame()
        right_card.setObjectName("StudioCard")
        rc_layout = QVBoxLayout(right_card)
        rc_layout.setContentsMargins(18, 15, 18, 15)
        rc_layout.setSpacing(11)

        lbl_stage_sec = QLabel("✦  Nebula Hearth Preview")
        lbl_stage_sec.setObjectName("SectionTitle")
        rc_layout.addWidget(lbl_stage_sec)

        self.stage = NebulaStageWidget()
        rc_layout.addWidget(self.stage, 1)

        self.lbl_media_title = QLabel("Awaiting your YouTube link...")
        self.lbl_media_title.setObjectName("MediaTitle")
        self.lbl_media_title.setWordWrap(True)
        rc_layout.addWidget(self.lbl_media_title)

        self.lbl_media_sub = QLabel(
            "Choose MP3 or MP4 on the left, pick your quality, and hit Craft."
        )
        self.lbl_media_sub.setObjectName("MutedText")
        rc_layout.addWidget(self.lbl_media_sub)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        rc_layout.addWidget(self.progress_bar)

        status_row = QHBoxLayout()
        self.lbl_status = QLabel("Cozy & ready by the hearth.")
        self.lbl_status.setObjectName("MutedText")
        self.lbl_telemetry = QLabel("")
        self.lbl_telemetry.setObjectName("MutedText")
        self.lbl_telemetry.setAlignment(Qt.AlignmentFlag.AlignRight)
        status_row.addWidget(self.lbl_status, 1)
        status_row.addWidget(self.lbl_telemetry)
        rc_layout.addLayout(status_row)

        action_row = QHBoxLayout()
        self.btn_craft = QPushButton("✦   Download & Craft Media")
        self.btn_craft.setObjectName("CraftButton")
        self.btn_craft.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_craft.clicked.connect(self._start_download)
        action_row.addWidget(self.btn_craft)

        self.btn_cancel = QPushButton("✕   Cancel Craft")
        self.btn_cancel.setObjectName("CancelButton")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self._cancel_download)
        self.btn_cancel.hide()
        action_row.addWidget(self.btn_cancel)

        rc_layout.addLayout(action_row)
        workspace.addWidget(right_card, 44)

        root.addLayout(workspace, 1)

        # -----------------------------------------------------------------
        # 3. BOTTOM RECENT CRAFT BAR
        # -----------------------------------------------------------------
        footer = QFrame()
        footer.setObjectName("StudioCard")
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(18, 9, 18, 9)
        f_layout.setSpacing(10)

        self.lbl_recent = QLabel("✦  Latest Craft: None yet in this session")
        self.lbl_recent.setObjectName("MutedText")
        f_layout.addWidget(self.lbl_recent, 1)

        self.btn_play_last = QPushButton("▶  Play File")
        self.btn_play_last.setObjectName("SecondaryBtn")
        self.btn_play_last.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_play_last.setEnabled(False)
        self.btn_play_last.clicked.connect(self._play_last_file)
        f_layout.addWidget(self.btn_play_last)

        self.btn_reveal_last = QPushButton("📂  Show in Explorer")
        self.btn_reveal_last.setObjectName("SecondaryBtn")
        self.btn_reveal_last.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reveal_last.setEnabled(False)
        self.btn_reveal_last.clicked.connect(self._reveal_last_file)
        f_layout.addWidget(self.btn_reveal_last)

        root.addWidget(footer)

    # =================================================================
    # BOT-SHIELD AUTHENTICATION HELPERS
    # =================================================================
    def _on_auth_mode_changed(self):
        self.auth_mode = self.auth_combo.currentData() or "none"
        self.settings.setValue("auth_mode", self.auth_mode)
        if self.auth_mode == "cookiefile" and not self.cookie_file:
            auto = discover_default_cookiefile()
            if auto:
                self.cookie_file = auto
                self.settings.setValue("cookie_file", auto)
        self._refresh_auth_ui()

    def _refresh_auth_ui(self):
        is_file_mode = self.auth_mode == "cookiefile"
        self.btn_pick_cookie.setVisible(is_file_mode)

        if is_file_mode:
            if self.cookie_file and os.path.isfile(self.cookie_file):
                fname = Path(self.cookie_file).name
                self.lbl_auth_badge.setText(f"● {fname} active")
                self.lbl_auth_badge.setStyleSheet(
                    "color: #93CC82; font-size: 8.8pt; font-weight: 600;"
                )
                self.lbl_auth_badge.setToolTip(self.cookie_file)
            else:
                self.lbl_auth_badge.setText("○ Select cookies.txt")
                self.lbl_auth_badge.setStyleSheet(
                    "color: #E59866; font-size: 8.8pt; font-weight: 600;"
                )
                self.lbl_auth_badge.setToolTip("No cookies.txt loaded yet.")
        elif self.auth_mode == "none":
            self.lbl_auth_badge.setText("○ Guest Mode")
            self.lbl_auth_badge.setStyleSheet(
                "color: #9E8675; font-size: 8.8pt; font-weight: 600;"
            )
        else:
            self.lbl_auth_badge.setText(f"● {self.auth_mode.title()} Session")
            self.lbl_auth_badge.setStyleSheet(
                "color: #93CC82; font-size: 8.8pt; font-weight: 600;"
            )

    def _pick_cookie_file(self):
        start_dir = (
            str(Path(self.cookie_file).parent)
            if self.cookie_file
            else str(app_base_dir())
        )
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Select YouTube cookies.txt (Netscape Format)",
            start_dir,
            "Cookie Files (*.txt);;All Files (*)",
        )
        if chosen:
            self.cookie_file = chosen
            self.settings.setValue("cookie_file", chosen)
            self._refresh_auth_ui()

    def _show_cookie_guide(self):
        QMessageBox.information(
            self,
            "Bot-Shield Cookie Guide",
            "How to fix YouTube's 'Sign in to confirm you're not a bot' check:\n\n"
            "• Fastest if you use Firefox:\n"
            "  Sign into YouTube in Firefox and pick 'Firefox Browser' in Bot-Shield.\n\n"
            "• For Chrome, Edge, Brave, or Opera (30-second setup):\n"
            "  1. Install 'Get cookies.txt LOCALLY' extension & allow it in Incognito.\n"
            "  2. Open a NEW Incognito/Private window and sign in to YouTube.\n"
            "  3. In that same tab, go to:  https://www.youtube.com/robots.txt\n"
            "  4. Click the extension -> Export -> save as cookies.txt next to Nebula Maker,\n"
            "     then immediately CLOSE the Incognito window so tokens never rotate.\n\n"
            "Tip: Turn off VPNs while downloading, as YouTube flags shared VPN IPs.",
        )

    def _current_auth_opts(self) -> dict:
        return build_auth_ydl_opts(
            auth_mode=self.auth_mode,
            cookie_file=self.cookie_file,
            force_ipv4=self.btn_force_ipv4.isChecked(),
        )

    def _format_friendly_error(self, raw_err: str) -> str:
        low = raw_err.lower()
        if "not a bot" in low or "sign in to confirm" in low:
            return (
                "YouTube asked for Bot-Shield verification on your connection.\n\n"
                "How to clear it right away:\n"
                "1. Turn off any active VPN / proxy.\n"
                "2. In 'YouTube Bot-Shield' on the left, select 'cookies.txt File' "
                "(click '? Guide' for the 30-second export) OR 'Firefox Browser'.\n\n"
                f"Raw details:\n{raw_err}"
            )
        if "dpapi" in low or "could not copy" in low or "permission denied" in low:
            return (
                f"Windows blocked direct reading from {self.auth_mode.title()} "
                "(Chromium browsers encrypt and lock live cookies while open).\n\n"
                "Fix: Switch Bot-Shield to 'cookies.txt File' (click '? Guide') "
                "or use 'Firefox Browser' instead.\n\n"
                f"Raw details:\n{raw_err}"
            )
        return f"Something went wrong while downloading:\n\n{raw_err}"

    # =================================================================
    # UI INTERACTIONS & SLOTS
    # =================================================================
    def _select_mode(self, mode: str):
        self.current_mode = mode
        self.btn_mp3.setChecked(mode == "mp3")
        self.btn_mp4.setChecked(mode == "mp4")
        self._refresh_quality_options()

    def _refresh_quality_options(self):
        self.quality_combo.blockSignals(True)
        self.quality_combo.clear()
        items = MP3_QUALITIES if self.current_mode == "mp3" else MP4_QUALITIES
        for label, val in items:
            self.quality_combo.addItem(label, val)
        default_idx = 0 if self.current_mode == "mp3" else 2
        self.quality_combo.setCurrentIndex(default_idx)
        self.quality_combo.blockSignals(False)
        self._update_stage_badge()

    def _update_stage_badge(self):
        val = self.quality_combo.currentData() or ""
        if self.current_mode == "mp3":
            self.stage.set_badge(f"MP3  •  {val} kbps")
        else:
            self.stage.set_badge(f"MP4  •  {val}p")

    def _on_playlist_toggled(self, checked: bool):
        self.btn_playlist.setText(
            "Playlist Mode: On" if checked else "Playlist Mode: Off"
        )

    def _paste_from_clipboard(self):
        clip = QApplication.clipboard().text().strip()
        if clip:
            self.url_input.setText(clip)
            self._manual_fetch_metadata()

    def _on_url_text_changed(self, text: str):
        clean = text.strip()
        if ("youtube.com/" in clean or "youtu.be/" in clean) and len(clean) > 16:
            self._auto_fetch_timer.start()

    def _auto_fetch_metadata(self):
        if self.dl_worker and self.dl_worker.isRunning():
            return
        self._manual_fetch_metadata(silent_errors=True)

    def _manual_fetch_metadata(self, silent_errors: bool = False):
        url = self.url_input.text().strip()
        if not url:
            return
        if self.meta_worker and self.meta_worker.isRunning():
            return

        self.lbl_status.setText("Peering into the nebula for video details...")
        self.btn_fetch.setEnabled(False)
        self.meta_worker = MetadataWorker(
            url=url,
            allow_playlist=self.btn_playlist.isChecked(),
            auth_opts=self._current_auth_opts(),
        )
        self.meta_worker.fetched.connect(self._on_metadata_fetched)
        self.meta_worker.failed.connect(
            lambda err: self._on_metadata_failed(err, silent_errors)
        )
        self.meta_worker.start()

    def _on_metadata_fetched(self, summary: dict, img: QImage):
        self.btn_fetch.setEnabled(True)
        self.lbl_media_title.setText(summary["title"])
        parts = [summary["uploader"]]
        if summary["views_str"]:
            parts.append(summary["views_str"])
        if summary["duration_str"]:
            parts.append(summary["duration_str"])
        self.lbl_media_sub.setText("  •  ".join(parts))
        self.stage.set_thumbnail(img, summary["duration_str"])
        self.lbl_status.setText("Preview loaded — ready to craft!")

    def _on_metadata_failed(self, err: str, silent: bool):
        self.btn_fetch.setEnabled(True)
        self.lbl_status.setText("Could not preview link automatically.")
        if not silent:
            QMessageBox.warning(
                self,
                "Preview Notice",
                self._format_friendly_error(err),
            )

    def _browse_folder(self):
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose Save Folder", self.output_dir
        )
        if chosen:
            self.output_dir = chosen
            self.dir_input.setText(chosen)
            self.settings.setValue("output_dir", chosen)

    def _open_output_folder(self):
        os.makedirs(self.output_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.output_dir)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", self.output_dir])
        else:
            subprocess.Popen(["xdg-open", self.output_dir])

    def _start_download(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.information(
                self,
                "Link Needed",
                "Paste a YouTube link first so Nebula Maker knows what to craft!",
            )
            return

        if self.auth_mode == "cookiefile" and (
            not self.cookie_file or not os.path.isfile(self.cookie_file)
        ):
            auto = discover_default_cookiefile()
            if auto:
                self.cookie_file = auto
                self._refresh_auth_ui()
            else:
                QMessageBox.information(
                    self,
                    "cookies.txt Needed",
                    "Bot-Shield is set to 'cookies.txt File', but no file is selected yet.\n\n"
                    "Click 'Pick cookies.txt...' to choose your exported file, "
                    "click '? Guide' for how to export one, or switch to Firefox / Guest Mode.",
                )
                return

        self.ffmpeg_path, self.js_ready = discover_external_tools()

        if self.current_mode == "mp3" and not self.ffmpeg_path:
            QMessageBox.warning(
                self,
                "FFmpeg Needed for MP3 Conversion",
                "Converting audio into MP3 requires FFmpeg.\n\n"
                "Quick install in PowerShell:\n"
                "winget install --id yt-dlp.FFmpeg -e\n\n"
                "Or place ffmpeg.exe & ffprobe.exe next to Nebula Maker.",
            )
            return

        quality = self.quality_combo.currentData()
        self.progress_bar.setValue(15)
        self.stage.set_active_state(True, 0.0)
        self.btn_craft.hide()
        self.btn_cancel.show()
        self._set_inputs_enabled(False)

        self.dl_worker = DownloadWorker(
            url=url,
            output_dir=self.output_dir,
            mode=self.current_mode,
            quality=quality,
            embed_metadata=self.btn_embed_meta.isChecked(),
            allow_playlist=self.btn_playlist.isChecked(),
            ffmpeg_path=self.ffmpeg_path,
            auth_opts=self._current_auth_opts(),
        )
        self.dl_worker.progress.connect(self._on_dl_progress)
        self.dl_worker.meta_ready.connect(self._on_metadata_fetched)
        self.dl_worker.finished_ok.connect(self._on_dl_finished)
        self.dl_worker.cancelled.connect(self._on_dl_cancelled)
        self.dl_worker.failed.connect(self._on_dl_failed)
        self.dl_worker.start()

    def _cancel_download(self):
        if self.dl_worker and self.dl_worker.isRunning():
            self.lbl_status.setText("Stopping download gently...")
            self.btn_cancel.setEnabled(False)
            self.dl_worker.request_cancel()

    def _on_dl_progress(self, pct: float, status_txt: str, telemetry_txt: str):
        self.progress_bar.setValue(int(pct * 10))
        self.lbl_status.setText(status_txt)
        self.lbl_telemetry.setText(telemetry_txt)
        self.stage.set_active_state(True, pct)

    def _on_dl_finished(self, filepath: str, title: str):
        self._reset_after_job()
        self.progress_bar.setValue(1000)
        self.lbl_status.setText("Craft complete! Ready in your folder. ✨")
        self.lbl_telemetry.setText("100%")

        self.last_crafted_file = filepath
        display_name = Path(filepath).name if os.path.isfile(filepath) else title
        self.lbl_recent.setText(f"✦  Latest Craft:  {display_name}")
        is_file = os.path.isfile(filepath)
        self.btn_play_last.setEnabled(is_file)
        self.btn_reveal_last.setEnabled(os.path.exists(filepath))

    def _on_dl_cancelled(self):
        self._reset_after_job()
        self.progress_bar.setValue(0)
        self.lbl_status.setText("Craft cancelled. Ready whenever you are.")
        self.lbl_telemetry.setText("")

    def _on_dl_failed(self, err: str):
        self._reset_after_job()
        self.progress_bar.setValue(0)
        self.lbl_status.setText("Hit a snag during download.")
        self.lbl_telemetry.setText("")
        QMessageBox.critical(
            self,
            "Nebula Craft Error",
            self._format_friendly_error(err),
        )

    def _reset_after_job(self):
        self.stage.set_active_state(False, 0.0)
        self.btn_cancel.setEnabled(True)
        self.btn_cancel.hide()
        self.btn_craft.show()
        self._set_inputs_enabled(True)

    def _set_inputs_enabled(self, enabled: bool):
        self.url_input.setEnabled(enabled)
        self.btn_paste.setEnabled(enabled)
        self.btn_fetch.setEnabled(enabled)
        self.auth_combo.setEnabled(enabled)
        self.btn_pick_cookie.setEnabled(enabled)
        self.btn_mp3.setEnabled(enabled)
        self.btn_mp4.setEnabled(enabled)
        self.quality_combo.setEnabled(enabled)
        self.btn_playlist.setEnabled(enabled)
        self.btn_embed_meta.setEnabled(enabled)
        self.btn_force_ipv4.setEnabled(enabled)

    def _play_last_file(self):
        if self.last_crafted_file and os.path.isfile(self.last_crafted_file):
            if os.name == "nt":
                os.startfile(self.last_crafted_file)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.last_crafted_file])
            else:
                subprocess.Popen(["xdg-open", self.last_crafted_file])

    def _reveal_last_file(self):
        if not self.last_crafted_file or not os.path.exists(self.last_crafted_file):
            return
        if os.name == "nt":
            if os.path.isfile(self.last_crafted_file):
                subprocess.Popen(
                    ["explorer", "/select,", os.path.normpath(self.last_crafted_file)]
                )
            else:
                os.startfile(self.last_crafted_file)
        else:
            self._open_output_folder()


# =====================================================================
# ENTRY POINT
# =====================================================================
def main():
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("Nebula Maker")
    icon = build_app_icon()
    app.setWindowIcon(icon)

    window = NebulaMakerWindow(icon)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()