# Photo Face Fixer

<p align="center">
  <img src="assets/app_icon.png" width="160" height="160" alt="Photo Face Fixer App Icon" />
</p>

A PyQt6 desktop tool for viewing, editing, syncing, and stripping **Picasa (`XMP-mwg-rs`)** and **Standard/Windows (`XMP-MP`)** people/face tags, with automatic oldest-date preservation.

![Version](https://img.shields.io/badge/version-1.0.1-blue.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-green)
![ExifTool](https://img.shields.io/badge/Metadata-ExifTool-orange)
![PyExifTool](https://img.shields.io/badge/Library-PyExifTool-yellow)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

---

Designed to work alongside Picasa: use Picasa for bulk face recognition, and use **Photo Face Fixer** to bulk-sync tags, fix broken/duplicate people tags, strip unwanted tags, or manually tag faces in old scanned photos.

## Features

- **Dual-Format Reading & Writing**
  - Reads and writes both **Picasa (`XMP-mwg-rs:RegionInfo`)** and **Windows Photo Gallery / Everything Search (`XMP-MP:RegionInfoMP`)** face regions.
  - Detects and highlights mismatches between Picasa and Standard tags, with one-click conflict resolution (`Load Picasa Only` / `Load Standard Only`).
- **Interactive Visual Face Tagging**
  - Left-click and drag on any empty area of a photo to draw a new face bounding box.
  - Click a box to select it; drag to move or drag any of the 8 handles to resize.
  - Double-click a box (or press `F2`) to rename it with instant autocomplete.
  - Press `Delete` / `Backspace` to remove a selected face box.
  - Mouse wheel to zoom; Right-drag, Middle-drag, or `Space`+Left-drag to pan.
- **Remembered Family Names**
  - Automatically learns names from loaded/saved photos into `remembered_names.json` (saved next to the app script or `.exe`).
  - Sort remembered names by **Recent**, **Frequent**, or **A-Z**, filter them, and click any name to assign it to the selected face.
- **Oldest-Date Preservation & `NOTAG` Cleanup**
  - Compares `DateTimeOriginal` (Taken), `FileCreateDate` (Created), and `FileModifyDate` (Modify) and restores `FileModifyDate` to the oldest valid date (priority: Taken > Created > Modify).
  - Removes the `NOTAG` keyword automatically when faces are present.
- **Batch Operations**
  - **Batch: Sync Picasa ↔ Standard + Fix Dates** (bulk-converts and fixes dates across loaded/filtered photos).
  - **Batch: Fix Dates Only**
  - **Batch: Strip All People Tags** (cleanly removes `XMP-mwg-rs:RegionInfo`, `XMP-MP:RegionInfoMP`, and `XMP-iptcExt:PersonInImage`).

## Requirements

- **Python 3.10+** (when running from source)
  - Dependencies listed in `app/requirements.txt` (`PyQt6`, `PyExifTool`) are installed automatically into `.venv` by the install scripts.
- **ExifTool**
  - **Windows**: Installed at `C:\Exiftool\exiftool.exe`, via `winget install OliverBetz.ExifTool`, or available on `PATH` (the app can also prompt to install it on first run).
  - **macOS**: `brew install exiftool`
  - **Linux**:
    - Ubuntu / Debian: `sudo apt install libimage-exiftool-perl`
    - Fedora: `sudo dnf install perl-Image-ExifTool`
    - Arch Linux: `sudo pacman -S perl-image-exiftool`

## Installation & Running

### Windows
1. **Install**: Double-click `Install Photo Face Fixer (Windows).bat` (or run it from Command Prompt / PowerShell).
   This creates a `.venv` virtual environment and installs all required Python packages.
2. **Run**: Double-click `Run Photo Face Fixer (Windows).bat`, or pass photo/folder paths from a terminal:
   ```bat
   "Run Photo Face Fixer (Windows).bat" "C:\Path\To\Photos"
   ```

### macOS & Linux
1. **Install**: Open a terminal in the project folder and run:
   ```bash
   chmod +x "Install Photo Face Fixer (Linux & macOS).sh" "Run Photo Face Fixer (Linux & macOS).sh"
   ./"Install Photo Face Fixer (Linux & macOS).sh"
   ```
   This creates a `.venv` virtual environment and installs all required Python packages.
2. **Run**:
   ```bash
   ./"Run Photo Face Fixer (Linux & macOS).sh"
   ```
   You can also pass photo or folder paths as command-line arguments:
   ```bash
   ./"Run Photo Face Fixer (Linux & macOS).sh" /path/to/photos
   ```

### Building Standalone Windows `.exe`
Run `releases\Compile EXE.bat` to compile a standalone executable into the `releases/` folder with the current version number (for example, `releases\Photo Face Fixer v1.0.1.exe`).

## Project Structure

- `app/` — Application Python source files (`face_fixer.py`, `main_window.py`, `metadata_engine.py`, `name_store.py`, `photo_canvas.py`, `version.py`, `requirements.txt`)
- `assets/` — Application icons (`app_icon.ico`, `app_icon.png`)
- `releases/` — `Compile EXE.bat` and versioned standalone `.exe` builds

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+S` | Save current photo |
| `Ctrl+Enter` | Save current photo & advance to next |
| `Alt+Left` / `PgUp` | Previous photo |
| `Alt+Right` / `PgDown` | Next photo |
| `F2` | Rename selected face |
| `Delete` / `Backspace` | Remove selected face box |
| `Space` + Left-Drag | Pan image |
