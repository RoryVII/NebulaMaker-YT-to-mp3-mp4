# 🌌 Nebula Maker — By RA

> **Cozy YouTube-to-MP3 & High-Definition MP4 Studio for Windows**

![Python](https://img.shields.io/badge/Python-3.10%2B-EEA843?style=for-the-badge&logo=python&logoColor=white)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-E39535?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-93CC82?style=for-the-badge)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-231710?style=for-the-badge&logo=windows)

Tired of sketchy websites and bloated converters just to save a song or video? **Nebula Maker** is a warm, cozy desktop studio powered by `yt-dlp` and `FFmpeg` that lets you paste any YouTube link, preview it in an animated hearth stage, pick your exact format and quality, and craft clean files straight to your folder.

---

### 🖥️ App Preview

![Nebula Maker App Preview](image.png)

---

### ✨ Features

- 🎵 **MP3 Audio & 🎬 MP4 Video** — Craft crisp audio up to **320 kbps** or high-definition video from **360p up to 4K (2160p)**.
- 🌠 **Cozy Nebula Hearth Stage** — Live animated starfield, 16:9 thumbnail preview, duration/quality badges, and dancing golden equalizer bars while crafting.
- 🎨 **Auto Cover Art & Metadata** — Automatically embeds album thumbnails and track tags into your downloads.
- 🛡️ **Built-In YouTube Bot-Shield** — Supports `cookies.txt`, direct Firefox session reading, and IPv4 forcing to bypass YouTube bot checks smoothly.
- 📂 **Playlist & Quick-Action Bar** — Toggle playlist downloads, browse custom save folders, and play or reveal your crafted file in Explorer with one click.

---

### 🚀 Quick Start

#### Option 1: Standalone `.exe` (No Python Needed)
1. Head over to the [**Releases**](../../releases) page and download **`Nebula Maker.exe`**.
2. Double-click to launch *(if Windows SmartScreen pops up, click **More info → Run anyway**)*.

#### Option 2: Run from Source (`.py`)
1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Install FFmpeg & Deno** *(required for MP3 conversion, 1080p/4K merging, and YouTube JS challenges)*:
   ```powershell
   winget install --id yt-dlp.FFmpeg -e
   winget install --id DenoLand.Deno -e
   ```
3. **Launch Nebula Maker:**
   ```bash
   python nebula_maker.py
   ```

---

### 🛡️ Clearing YouTube's *"Sign in to confirm you're not a bot"* Check

If YouTube blocks anonymous downloads on your network:
1. Turn off any active VPN/proxy.
2. Either sign into YouTube in **Firefox** and select **`Firefox Browser`** in the app's **Bot-Shield** dropdown, **OR** click **`? Guide`** inside the app for a 30-second guide on exporting a `cookies.txt` file and placing it next to `Nebula Maker.exe`.

---

### 🛠️ Building a Single `.exe` Yourself

```cmd
py -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name "Nebula Maker" --icon "logo.ico" --add-data "logo.ico;." --add-data "logo.png;." --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-data certifi --hidden-import mutagen --hidden-import Cryptodome --hidden-import websockets nebula_maker.py
```
*(To build a fully portable `.exe` for other PCs, place `ffmpeg.exe`, `ffprobe.exe`, and `deno.exe` in the folder and include `--add-binary` flags for each.)*

---

### ☕ Support the Journey

Enjoying **Nebula Maker**? If you'd like to support my journey, you can [**Buy Me A Coffee? :3**](https://www.paypal.com/ncp/payment/VT3V6ALUF2UQA)

---

### 📜 Credits & License

Built with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/), [Deno](https://deno.com/), and [PyQt6](https://www.riverbankcomputing.com/software/pyqt/).  
Released under the **MIT License** — see [`LICENSE`](LICENSE) for details.