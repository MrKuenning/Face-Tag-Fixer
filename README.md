<p align="center">
  🚀 <strong><a href="https://mrkuenning.github.io">Explore more apps &amp; tools in the MrKuenning App Portfolio →</a></strong>
</p>

# Photo Face Tag Fixer

<p align="center">
  <img src="assets/app_icon.png" alt="Photo Face Fixer Logo" width="128" />
</p>

<p align="center">
  A desktop photo organizer's companion for viewing, editing, syncing, and cleaning up people and face tags while keeping your original photo dates intact.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.2-blue?style=flat" alt="Version" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat" alt="Python" />
  <img src="https://img.shields.io/badge/UI-PyQt6-41CD52?style=flat" alt="PyQt6" />
  <img src="https://img.shields.io/badge/Engine-ExifTool%20%2B%20PyExifTool-orange?style=flat" alt="ExifTool" />
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey?style=flat" alt="Platform" />
</p>

---

<p align="center">
  <img width="900" alt="Photo Face Fixer Main Interface" src="https://github.com/user-attachments/assets/37c8edb9-91c5-44e1-bf13-0dd42610aff5" />
</p>

## Key Features

- **Sync & Repair People Tags:** Keeps face tags consistent between Picasa and Windows Photo Gallery / Windows File Explorer so every app sees the same names and boxes.
- **Visual Face Box Editor:** Draw new face boxes directly on any photo, drag to reposition or resize them, and type or click a name to label someone in seconds.
- **Instant Conflict Detection:** Spots photos where different apps disagree on who is tagged and lets you pick which version to keep with one click.
- **Smart Name Memory:** Automatically learns family and friend names from your photos, ranks them by recent or frequent use, and offers instant autocomplete.
- **Automatic Date Protection:** Prevents file modification dates from jumping to "today" when saving tags by automatically restoring the oldest valid photo date.
- **One-Click Batch Cleanup:** Sync tags, fix dates, or completely strip all people tags across hundreds of photos at once.

<!-- TODO: Add screenshot of visual face-box editing on a loaded photo -->
<!-- TODO: Add screenshot of conflict resolution / mismatch banner -->

---

## Quick Start

### Prebuilt Release (Windows)
1. Download the latest `Photo Face Fixer v1.0.2.exe` from the **Releases** page.
2. Double-click the executable to launch — no Python installation required.
3. If ExifTool is not bundled or detected on your PC, the app will prompt you to install it automatically or let you browse to your `exiftool.exe`.

<details>
<summary>Install and Run from Source (Windows, macOS, &amp; Linux)</summary>

**Prerequisites:**
- **Python 3.10+**
- **ExifTool:**
  - **Windows:** Installed at `C:\Exiftool\exiftool.exe`, via `winget install OliverBetz.ExifTool`, or available on `PATH` (the app can also prompt to install it on first run).
  - **macOS:** `brew install exiftool`
  - **Linux:**
    - Ubuntu / Debian: `sudo apt install libimage-exiftool-perl`
    - Fedora: `sudo dnf install perl-Image-ExifTool`
    - Arch Linux: `sudo pacman -S perl-image-exiftool`

**Windows:**
1. Clone or download this repository.
2. Double-click `Install (Windows).bat` to create a `.venv` virtual environment and install dependencies.
3. Double-click `Run (Windows).bat` to start the app (or pass photo/folder paths on the command line):
   ```bat
   "Run (Windows).bat" "C:\Path\To\Photos"
   ```

**macOS & Linux:**
1. Clone or download this repository and open a terminal in the project folder.
2. Make the scripts executable and run the installer:
   ```bash
   chmod +x "Install (Linux & macOS).sh" "Run (Linux & macOS).sh"
   ./"Install (Linux & macOS).sh"
   ```
3. Launch the app:
   ```bash
   ./"Run (Linux & macOS).sh"
   ```
   You can also pass photo or folder paths as arguments:
   ```bash
   ./"Run (Linux & macOS).sh" /path/to/photos
   ```

**Building a Standalone Windows `.exe`:**
- Run `releases\Compile EXE.bat` to package a standalone executable into `releases\Photo Face Fixer v1.0.2.exe`.

</details>

---

## Usage Guide

### 1. Adding & Filtering Photos
- Drag and drop photos or entire folders **anywhere** onto the app window, or use **`+ Photos`** / **`+ Folder`** in the top bar.
- Check **`Clear on drop`** if you want newly dropped photos to replace your current queue instead of appending to it.
- Use the filter dropdown above the photo list (**All Photos**, **Needs Sync / Mismatch**, **Has Faces**, **No Faces**, **Unsaved Changes**) to focus on photos that still need attention.

<!-- TODO: Add screenshot of loaded photo queue with status badges and filter dropdown -->

### 2. Drawing, Moving & Renaming Face Boxes
- **Draw a box:** Left-click and drag over any empty area of a photo.
- **Select & move:** Click any box to select it, then drag inside the box to reposition it.
- **Resize:** Drag any of the 8 corner/edge handles on a selected box.
- **Rename:** Double-click a box (or press `F2`), type a name with autocomplete, and press `Enter` (or click **`Set`**).
- **Remove:** Select a box and press `Delete` / `Backspace` (or click **`Remove`**).
- **Navigate & zoom:** Scroll the mouse wheel to zoom; right-drag, middle-drag, or hold `Space` + left-drag to pan.

<!-- TODO: Add screenshot of drawing/resizing a face box with color-coded labels -->

### 3. Using Remembered Names
- Names from loaded and saved photos are automatically saved for quick reuse.
- Click any name in the **Remembered Names** list to immediately assign it to the currently selected face box.
- Sort names by **Recent**, **Frequent**, or **A-Z**, filter them as you type, or use **`+`** / **`−`** next to the filter box to manually save or forget a name.

### 4. Resolving Tag Mismatches
- When a photo's Picasa and Standard tags differ, a red banner appears in the right panel.
- Click **`Load Picasa Only`** or **`Load Standard Only`** to choose which set of faces to keep, then save the photo to sync both formats.

### 5. Saving & Batch Operations
- Click **`Save (Ctrl+S)`** to write changes to the current photo, or **`Save & Next`** (`Ctrl+Enter`) to save and advance to the next photo.
- Click **`Options ▸`** in the bottom-right panel to toggle tag-writing targets (**Picasa**, **Standard**), **Fix Date to Oldest**, and **Remove NOTAG** (all enabled by default).
- Use the top-right batch buttons to process your entire loaded list at once:
  - **`Batch: Sync All + Dates`** — Syncs tags across both formats, cleans up `NOTAG`, and restores oldest dates.
  - **`Batch: Fix Dates`** — Restores file modification dates without altering face tags.
  - **`Batch: Strip Tags`** — Permanently removes all people tags from every photo in the list.

<!-- TODO: Add screenshot of expanded Options panel and Batch progress bar -->

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+S` | Save current photo |
| `Ctrl+Enter` | Save current photo & advance to next |
| `Alt+Left` / `PgUp` | Previous photo |
| `Alt+Right` / `PgDown` | Next photo |
| `F2` | Rename selected face |
| `Delete` / `Backspace` | Remove selected face box |
| `Space` + Left-Drag | Pan image |

---

## All Features (Technical)

<details>
<summary>Click to expand full technical feature list</summary>

- **Framework & Runtime:** Python 3.10+ with **PyQt6** (`Fusion` style, custom dark QSS stylesheet, `QGraphicsView` / `QGraphicsScene` interactive canvas).
- **Concurrency:** Background `QThread` workers (`BatchScanThread`, `BatchActionThread`, `WingetInstallThread`) keep the UI responsive during folder scans, batch metadata writes, and optional `winget` ExifTool installation.
- **Metadata Engine (`app/metadata_engine.py`):**
  - Powered by **ExifTool** via **PyExifTool** (`ExifToolHelper`) with automatic `subprocess` fallback when `PyExifTool` is unavailable.
  - `find_exiftool()` resolves `exiftool` across PyInstaller `_MEIPASS`, application directory, `C:\Exiftool\exiftool.exe`, `C:\Program Files\ExifTool\exiftool.exe`, `%LOCALAPPDATA%\Microsoft\WinGet\Links\exiftool.exe`, and system `PATH`.
- **Dual-Format Face Region Schema:**
  - **Picasa (`XMP-mwg-rs:RegionInfo`):** Normalized center-based coordinates (`Area.X`, `Area.Y`, `Area.W`, `Area.H`, `Type="Face"`).
  - **Standard / Windows Live Photo Gallery (`XMP-MP:RegionInfoMP`):** Normalized top-left `Rectangle` coordinates (`x, y, w, h`), converted losslessly to/from center coordinates.
  - **Tag Stripping:** Cleanly clears `XMP-mwg-rs:RegionInfo`, `XMP-MP:RegionInfoMP`, and `XMP-iptcExt:PersonInImage`.
- **Supported Image Formats:** `.jpg`, `.jpeg`, `.jpe`, `.png`, `.tif`, `.tiff`, `.bmp`, `.webp`, `.heic`, `.heif`, `.dng`, `.cr2`, `.cr3`, `.nef`, `.arw`, `.rw2`.
- **Oldest-Date Preservation & Keyword Cleanup:**
  - Evaluates `DateTimeOriginal` (Taken), `FileCreateDate` (Created), and `FileModifyDate` (Modify) with priority `Taken > Created > Modify`, restoring `FileModifyDate` to the oldest valid timestamp.
  - Automatically removes the `NOTAG` keyword (`IPTC:Keywords` / `XMP-dc:Subject`) when face regions are present.
- **Interactive Canvas (`app/photo_canvas.py`):**
  - Automatic EXIF orientation handling via `QImageReader.setAutoTransform(True)`.
  - Color-coded bounding boxes: Synced (`#2ECC71`), Picasa Only (`#4A90E2`), Standard Only (`#F39C12`), Edited/Unsaved (`#FF4081`).
  - Whole-window drag-and-drop via `QApplication` `eventFilter` supporting files and recursive folder traversal.

</details>

---

## Additional Info

### Configuration & Data Files
- **`remembered_names.json`**: Stores learned person names, usage counts, and last-used timestamps. Saved in `app/remembered_names.json` when running from source, or next to the `.exe` when running the compiled release.
- **`.ExifTool_config`**: Optional ExifTool composite tag configuration located next to `exiftool.exe` or in `C:\Exiftool\`.

### Project Structure

<details>
<summary>View repository directory tree</summary>

```text
App1 - Face Tag Fixer/
├── app/
│   ├── face_fixer.py              # Application entry point & CLI path loader
│   ├── main_window.py             # Main PyQt6 window, queue, batch & tag UI
│   ├── metadata_engine.py         # ExifTool/PyExifTool dual-format tag & date engine
│   ├── name_store.py              # Persistent remembered_names.json manager
│   ├── photo_canvas.py            # Interactive QGraphicsView face-box canvas
│   ├── requirements.txt           # Python dependencies (PyQt6, PyExifTool)
│   └── version.py                 # Application name & version metadata
├── assets/
│   ├── app_icon.ico               # Windows application icon
│   └── app_icon.png               # PNG logo/icon
├── releases/
│   ├── Compile EXE.bat            # PyInstaller build script (outputs versioned .exe)
│   └── Photo Face Fixer v1.0.2.exe
├── Install (Windows).bat          # Creates .venv and installs dependencies (Windows)
├── Install (Linux & macOS).sh     # Creates .venv and installs dependencies (Linux/macOS)
├── Run (Windows).bat              # Launches app via .venv (Windows)
├── Run (Linux & macOS).sh         # Launches app via .venv (Linux/macOS)
├── CHANGELOG.md
├── LICENSE
└── README.md
```

</details>
