#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "============================================"
echo " Installing Photo Face Fixer (Linux & macOS)"
echo "============================================"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 was not found. Please install Python 3.10+ and try again."
    exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "Creating virtual environment in .venv..."
    python3 -m venv .venv
else
    echo "Virtual environment .venv already exists."
fi

echo "Upgrading pip..."
".venv/bin/python" -m pip install --upgrade pip || true

echo "Installing dependencies from app/requirements.txt..."
".venv/bin/python" -m pip install -r "app/requirements.txt"

chmod +x "Run Photo Face Fixer (Linux & macOS).sh" 2>/dev/null || true

echo ""
if ! command -v exiftool >/dev/null 2>&1; then
    echo "Note: ExifTool was not found on PATH."
    echo "Install it using your package manager:"
    echo "  macOS (Homebrew):  brew install exiftool"
    echo "  Ubuntu / Debian:   sudo apt install libimage-exiftool-perl"
    echo "  Fedora:            sudo dnf install perl-Image-ExifTool"
    echo "  Arch Linux:        sudo pacman -S perl-image-exiftool"
else
    echo "ExifTool detected: $(command -v exiftool)"
fi

echo ""
echo "============================================"
echo " Installation complete!"
echo " Run ./\"Run Photo Face Fixer (Linux & macOS).sh\" to start."
echo "============================================"
