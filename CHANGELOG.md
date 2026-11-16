# Changelog

All notable changes to **Photo Face Fixer** are documented in this file.

## [Unreleased]

### Changed
- Reorganized project layout: moved application source files into `app/` and icon assets into `assets/`.
- Updated `app/face_fixer.py` resource path resolution to load `assets/app_icon.ico` both from source and when bundled with PyInstaller.
- Moved and renamed `Build EXE.bat` to `releases/Compile EXE.bat`, and updated it to read the version from `app/version.py` and output the standalone executable to `releases/Photo Face Fixer v<version>.exe`.
- Updated `README.md` with cross-platform installation and run instructions for Windows, macOS, and Linux.

### Added
- `app/requirements.txt` listing external Python dependencies (`PyQt6`, `PyExifTool`).
- `Install Photo Face Fixer (Windows).bat` and `Install Photo Face Fixer (Linux & macOS).sh` to create `.venv` and install dependencies.
- `Run Photo Face Fixer (Windows).bat` and `Run Photo Face Fixer (Linux & macOS).sh` to launch the application using `.venv`.
- `.gitignore` to exclude virtual environments, Python cache files, PyInstaller build artifacts, `releases/`, local `remembered_names.json`, and IDE/OS metadata files.

### Removed
- Replaced legacy `Launch Face Fixer.bat` with `Run Photo Face Fixer (Windows).bat`.

## [1.0.1] - 2026-11-13

### Fixed
- Fixed `TypeError` in `PhotoCanvas.paintEvent` where `mapFromScene()` returned `QPoint` instead of `QPointF` when constructing `QRectF` for face boxes and draw rubber-band rectangles.
- Fixed `remembered_names.json` path resolution when running as a frozen PyInstaller `.exe` so remembered names persist next to the executable instead of inside the temporary `_MEIPASS` folder.

### Added
- Version tracking (`version.py`) displayed in the application window title.
- Custom application icon (`app_icon.ico` / `app_icon.png`) wired into the main window and executable build.
- `README.md` and `CHANGELOG.md`.
- `Build EXE.bat` to package a standalone Windows executable via PyInstaller.

## [1.0.0] - 2026-11-13

### Added
- Initial PyQt6 desktop application for viewing, adding, editing, syncing, and stripping Picasa (`XMP-mwg-rs`) and Standard/Windows (`XMP-MP`) face tags.
- Drag-and-drop photo/folder queue with status badges (`Synced`, `Picasa Only`, `Standard Only`, `Mismatch`, `No Faces`) and queue filtering.
- Interactive `PhotoCanvas` with EXIF auto-orientation, zoom/pan, and face-box draw/move/resize/delete.
- Persistent `NameStore` (`remembered_names.json`) with autocomplete and Recent/Frequent/A-Z sorting.
- Automatic oldest-date fixing (`Taken > Created > Modify`) and `NOTAG` keyword cleanup.
- Batch Sync, Batch Fix Dates, and Batch Strip All People Tags modes.
