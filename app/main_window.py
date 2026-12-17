"""
Main PyQt6 Window for Photo Face Fixer & Tagger.
Supports batch drag-and-drop, visual face tagging/editing/removal,
dual-format writing (Picasa MWG-RS + Windows/Standard XMP-MP),
persistent remembered names, oldest-date fixing, and bulk sync/strip.
"""

from __future__ import annotations

import copy
import os
import subprocess
from typing import Dict, List, Optional

from PyQt6.QtCore import QEvent, Qt, QStringListModel, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from metadata_engine import (
    EXIFTOOL_PATH,
    IMAGE_EXTENSIONS,
    ExifToolManager,
    FaceTag,
    PhotoMetadata,
)
from name_store import NameStore
from photo_canvas import PhotoCanvas
from version import APP_NAME, __version__


DARK_STYLESHEET = """
QMainWindow, QWidget#CentralWidget, QDialog, QMessageBox {
    background-color: #14171E;
    color: #DCE3EA;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}
QWidget {
    color: #DCE3EA;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}
QLabel, QCheckBox {
    background-color: transparent;
}
QFrame#Panel {
    background-color: #1B1F29;
    border: 1px solid #2A303E;
    border-radius: 8px;
}
QFrame#OptsFrame {
    background-color: #161922;
    border: 1px solid #2A303E;
    border-radius: 6px;
}
QFrame#ConflictFrame {
    background-color: #2A1F24;
    border: 1px solid #C0392B;
    border-radius: 6px;
}
QPushButton {
    background-color: #272D3B;
    color: #DCE3EA;
    border: 1px solid #363E50;
    border-radius: 5px;
    padding: 5px 10px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #323A4C;
    border-color: #4A90E2;
}
QPushButton:pressed {
    background-color: #1F2430;
}
QPushButton:disabled {
    color: #636D7E;
    background-color: #1C2029;
    border-color: #252A36;
}
QPushButton#PrimaryBtn {
    background-color: #2E6FD8;
    border-color: #4A90E2;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #3B7EE8;
}
QPushButton#SuccessBtn {
    background-color: #1F7A4C;
    border-color: #2ECC71;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#SuccessBtn:hover {
    background-color: #25945C;
}
QPushButton#DangerBtn {
    background-color: #7A232D;
    border-color: #C0392B;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#DangerBtn:hover {
    background-color: #962B37;
}
QLineEdit, QComboBox {
    background-color: #12151C;
    color: #FFFFFF;
    border: 1px solid #333A4A;
    border-radius: 5px;
    padding: 5px 8px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #4A90E2;
}
QListWidget {
    background-color: #12151C;
    border: 1px solid #2A303E;
    border-radius: 6px;
    outline: none;
}
QListWidget::item {
    padding: 5px 8px;
    border-bottom: 1px solid #1C202A;
}
QListWidget::item:selected {
    background-color: #263B59;
    color: #FFFFFF;
}
QListWidget::item:hover:!selected {
    background-color: #1D222E;
}
QProgressBar {
    border: 1px solid #333946;
    border-radius: 5px;
    background-color: #12151C;
    text-align: center;
    color: #FFFFFF;
    font-weight: bold;
    height: 16px;
}
QProgressBar::chunk {
    background-color: #4A90E2;
    border-radius: 4px;
}
QCheckBox {
    spacing: 6px;
}
QSplitter::handle {
    background-color: #232834;
    width: 3px;
}
"""

STATUS_BADGES = {
    "synced": ("✓", "#2ECC71", "Synced (Picasa + Standard)"),
    "picasa_only": ("P", "#4A90E2", "Picasa Only"),
    "wlpg_only": ("W", "#F39C12", "Standard/Windows Only"),
    "mismatch": ("!", "#FF5252", "Mismatch (Picasa ≠ Standard)"),
    "none": ("—", "#6C7789", "No People Tags"),
}


class WingetInstallThread(QThread):
    finished_install = pyqtSignal(bool, str)

    def run(self) -> None:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for pkg_id in ("OliverBetz.ExifTool", "PhilHarvey.ExifTool"):
            try:
                res = subprocess.run(
                    [
                        "winget", "install", "--id", pkg_id, "-e",
                        "--accept-source-agreements", "--accept-package-agreements",
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=creationflags,
                    timeout=180,
                )
                if res.returncode == 0:
                    self.finished_install.emit(True, f"Installed {pkg_id} successfully.")
                    return
            except FileNotFoundError:
                self.finished_install.emit(False, "winget is not available on this PC.")
                return
            except Exception as exc:
                last_err = str(exc)
        self.finished_install.emit(False, "Could not install ExifTool via winget. Please install manually.")


class BatchScanThread(QThread):
    file_scanned = pyqtSignal(object)  # PhotoMetadata
    progress = pyqtSignal(int, int, str)
    finished_scan = pyqtSignal(int)

    def __init__(self, file_paths: List[str], exiftool_path: Optional[str] = None):
        super().__init__()
        self.file_paths = file_paths
        self.exiftool_path = exiftool_path
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        et = ExifToolManager(exiftool_path=self.exiftool_path)
        total = len(self.file_paths)
        try:
            for idx, path in enumerate(self.file_paths, start=1):
                if self._cancel:
                    break
                self.progress.emit(idx, total, os.path.basename(path))
                meta = et.read_metadata(path)
                self.file_scanned.emit(meta)
        finally:
            et.close()
        self.finished_scan.emit(total)


class BatchActionThread(QThread):
    progress = pyqtSignal(int, int, str, str)  # current, total, filename, status
    file_updated = pyqtSignal(object)          # refreshed PhotoMetadata
    finished_action = pyqtSignal(str)          # summary

    def __init__(self, mode: str, metas: List[PhotoMetadata], fix_date: bool = True, remove_notag: bool = True):
        super().__init__()
        self.mode = mode  # 'sync' | 'strip' | 'dates'
        self.metas = metas
        self.fix_date = fix_date
        self.remove_notag = remove_notag
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        et = ExifToolManager()
        total = len(self.metas)
        updated_count = 0
        error_count = 0
        try:
            for idx, meta in enumerate(self.metas, start=1):
                if self._cancel:
                    break
                fname = os.path.basename(meta.file_path)
                try:
                    if self.mode == "sync":
                        msg = et.quick_sync_file(meta, fix_date=self.fix_date, remove_notag=self.remove_notag)
                    elif self.mode == "strip":
                        msg = et.strip_all_people(meta, fix_date=self.fix_date)
                    elif self.mode == "dates":
                        if meta.date_needs_update and meta.oldest_date:
                            et._run_execute(["-overwrite_original", f"-FileModifyDate={meta.oldest_date}", meta.file_path])
                            msg = f"Date -> {meta.oldest_date_type}"
                        else:
                            msg = "Date OK"
                    else:
                        msg = "Skipped"
                    if "Matching" not in msg and "OK" not in msg and "No faces" not in msg:
                        updated_count += 1
                    refreshed = et.read_metadata(meta.file_path)
                    self.file_updated.emit(refreshed)
                    self.progress.emit(idx, total, fname, msg)
                except Exception as exc:
                    error_count += 1
                    self.progress.emit(idx, total, fname, f"Error: {exc}")
        finally:
            et.close()
        self.finished_action.emit(f"Batch {self.mode} complete: {updated_count} updated, {error_count} errors (of {total} files).")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{__version__} — Picasa & Windows People Tag Editor")
        self.resize(1380, 860)
        self.setMinimumSize(1060, 680)
        self.setAcceptDrops(True)

        self.et = ExifToolManager()
        self.name_store = NameStore()

        # State
        self._photo_order: List[str] = []
        self._metadata: Dict[str, PhotoMetadata] = {}
        self._working_faces: Dict[str, List[FaceTag]] = {}
        self._dirty: Dict[str, bool] = {}
        self._current_path: Optional[str] = None

        self._scan_thread: Optional[BatchScanThread] = None
        self._batch_thread: Optional[BatchActionThread] = None
        self._winget_thread: Optional[WingetInstallThread] = None
        self._pending_scan_paths: List[str] = []

        self._build_ui()
        self._enable_global_drop()
        self._setup_shortcuts()
        self._refresh_remembered_names()

        if not self.et.is_available():
            self.statusBar().showMessage(f"WARNING: ExifTool not found at {EXIFTOOL_PATH}")

    def closeEvent(self, event) -> None:
        if any(self._dirty.values()):
            ans = QMessageBox.question(
                self,
                "Unsaved Changes",
                "Some photos have unsaved face tag changes. Exit anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.et.close()
        super().closeEvent(event)

    # ---- UI Construction ----

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(10, 10, 10, 8)
        root_layout.setSpacing(8)

        # Top Batch Bar
        top_bar = QFrame()
        top_bar.setObjectName("Panel")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(10, 6, 10, 6)
        top_layout.setSpacing(8)

        self.btn_add_files = QPushButton("+ Photos")
        self.btn_add_files.setToolTip("Add one or more photos to the list")
        self.btn_add_files.clicked.connect(self.on_add_files)
        self.btn_add_folder = QPushButton("+ Folder")
        self.btn_add_folder.setToolTip("Add all supported photos from a folder")
        self.btn_add_folder.clicked.connect(self.on_add_folder)
        self.btn_clear_list = QPushButton("Clear")
        self.btn_clear_list.setToolTip("Clear all photos from the list")
        self.btn_clear_list.clicked.connect(self.on_clear_list)

        self.chk_clear_on_drop = QCheckBox("Clear on drop")
        self.chk_clear_on_drop.setToolTip("Automatically clear the existing list when dropping new photos or folders")

        top_layout.addWidget(self.btn_add_files)
        top_layout.addWidget(self.btn_add_folder)
        top_layout.addWidget(self.btn_clear_list)
        top_layout.addWidget(self.chk_clear_on_drop)
        top_layout.addStretch(1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setVisible(False)
        top_layout.addWidget(self.progress_bar)

        self.btn_batch_dates = QPushButton("Batch: Fix Dates")
        self.btn_batch_dates.setToolTip("Fix File Modify Date to the oldest valid date across loaded photos")
        self.btn_batch_dates.clicked.connect(lambda: self.run_batch_action("dates"))

        self.btn_batch_strip = QPushButton("Batch: Strip Tags")
        self.btn_batch_strip.setObjectName("DangerBtn")
        self.btn_batch_strip.setToolTip("Permanently remove all Picasa & Standard people tags from loaded photos")
        self.btn_batch_strip.clicked.connect(self.on_batch_strip)

        self.btn_batch_sync = QPushButton("Batch: Sync All + Dates")
        self.btn_batch_sync.setObjectName("PrimaryBtn")
        self.btn_batch_sync.setToolTip("Bulk convert Picasa <-> Standard/Windows tags, remove NOTAG, and fix Modify Date to oldest")
        self.btn_batch_sync.clicked.connect(lambda: self.run_batch_action("sync"))

        top_layout.addWidget(self.btn_batch_dates)
        top_layout.addWidget(self.btn_batch_strip)
        top_layout.addWidget(self.btn_batch_sync)

        root_layout.addWidget(top_bar)

        # Main 3-Pane Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        root_layout.addWidget(splitter, stretch=1)

        # ---- LEFT PANE: Queue ----
        left_panel = QFrame()
        left_panel.setObjectName("Panel")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(6)

        queue_hdr = QHBoxLayout()
        self.lbl_queue_count = QLabel("Photos (0)")
        self.lbl_queue_count.setStyleSheet("font-weight: 600; font-size: 13px;")
        queue_hdr.addWidget(self.lbl_queue_count)
        queue_hdr.addStretch(1)

        self.combo_filter = QComboBox()
        self.combo_filter.addItems([
            "All Photos",
            "Needs Sync / Mismatch",
            "Has Faces",
            "No Faces",
            "Unsaved Changes",
        ])
        self.combo_filter.currentIndexChanged.connect(self._refresh_queue_list)
        queue_hdr.addWidget(self.combo_filter)
        left_layout.addLayout(queue_hdr)

        self.queue_list = QListWidget()
        self.queue_list.currentRowChanged.connect(self._on_queue_selection_changed)
        left_layout.addWidget(self.queue_list, stretch=1)

        legend = QLabel("✓ Synced   P Picasa   W Standard   ! Mismatch   — None")
        legend.setStyleSheet("color: #7E8B9B; font-size: 11px;")
        left_layout.addWidget(legend)

        splitter.addWidget(left_panel)

        # ---- CENTER PANE: Canvas ----
        center_panel = QFrame()
        center_panel.setObjectName("Panel")
        center_layout = QVBoxLayout(center_panel)
        center_layout.setContentsMargins(8, 8, 8, 8)
        center_layout.setSpacing(6)

        nav_bar = QHBoxLayout()
        self.btn_prev = QPushButton("◀ Prev")
        self.btn_prev.clicked.connect(self.on_prev_photo)
        self.btn_next = QPushButton("Next ▶")
        self.btn_next.clicked.connect(self.on_next_photo)

        self.lbl_current_file = QLabel("Drop photos or folders anywhere to begin")
        self.lbl_current_file.setStyleSheet("font-weight: 600; font-size: 13px; color: #FFFFFF;")
        self.lbl_sync_badge = QLabel("")
        self.lbl_sync_badge.setStyleSheet("font-weight: 600; padding: 2px 8px; border-radius: 4px;")

        self.btn_fit = QPushButton("Fit")
        self.btn_fit.clicked.connect(lambda: self.canvas.fit_in_view())
        self.btn_zoom_100 = QPushButton("100%")
        self.btn_zoom_100.clicked.connect(lambda: self.canvas.zoom_100())
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setFixedWidth(28)
        self.btn_zoom_in.clicked.connect(lambda: self.canvas.zoom_step(1.25))
        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_out.setFixedWidth(28)
        self.btn_zoom_out.clicked.connect(lambda: self.canvas.zoom_step(0.8))

        self.chk_show_boxes = QCheckBox("Show Boxes")
        self.chk_show_boxes.setChecked(True)
        self.chk_show_boxes.toggled.connect(self.canvas_toggle_boxes)

        nav_bar.addWidget(self.btn_prev)
        nav_bar.addWidget(self.btn_next)
        nav_bar.addSpacing(8)
        nav_bar.addWidget(self.lbl_current_file, stretch=1)
        nav_bar.addWidget(self.lbl_sync_badge)
        nav_bar.addSpacing(8)
        nav_bar.addWidget(self.chk_show_boxes)
        nav_bar.addWidget(self.btn_fit)
        nav_bar.addWidget(self.btn_zoom_100)
        nav_bar.addWidget(self.btn_zoom_out)
        nav_bar.addWidget(self.btn_zoom_in)
        center_layout.addLayout(nav_bar)

        self.canvas = PhotoCanvas()
        self.canvas.face_selected.connect(self._on_canvas_face_selected)
        self.canvas.faces_changed.connect(self._on_canvas_faces_changed)
        self.canvas.face_drawn.connect(self._on_canvas_face_drawn)
        self.canvas.face_double_clicked.connect(self._on_canvas_face_double_clicked)
        center_layout.addWidget(self.canvas, stretch=1)

        hint_bar = QHBoxLayout()
        self.lbl_dates_info = QLabel("Tip: Left-drag on photo to draw a face box • Drag box/handles to adjust • Right/Middle-drag or Space+drag to pan • Wheel to zoom")
        self.lbl_dates_info.setStyleSheet("color: #8A96A8; font-size: 11px;")
        hint_bar.addWidget(self.lbl_dates_info)
        center_layout.addLayout(hint_bar)

        splitter.addWidget(center_panel)

        # ---- RIGHT PANE: Face Tags & Remembered Names ----
        right_panel = QFrame()
        right_panel.setObjectName("Panel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 8, 8, 8)
        right_layout.setSpacing(8)

        # Faces in photo
        faces_hdr = QHBoxLayout()
        lbl_faces = QLabel("People in This Photo")
        lbl_faces.setStyleSheet("font-weight: 600; font-size: 13px;")
        faces_hdr.addWidget(lbl_faces)
        faces_hdr.addStretch(1)
        self.btn_delete_face = QPushButton("Remove")
        self.btn_delete_face.setToolTip("Remove selected face box (Delete)")
        self.btn_delete_face.clicked.connect(self.on_delete_selected_face)
        faces_hdr.addWidget(self.btn_delete_face)
        right_layout.addLayout(faces_hdr)

        self.faces_list = QListWidget()
        self.faces_list.setMaximumHeight(190)
        self.faces_list.currentRowChanged.connect(self._on_face_list_selected)
        right_layout.addWidget(self.faces_list)

        # Conflict helper bar (hidden unless mismatch)
        self.conflict_frame = QFrame()
        self.conflict_frame.setObjectName("ConflictFrame")
        conflict_layout = QVBoxLayout(self.conflict_frame)
        conflict_layout.setContentsMargins(8, 6, 8, 6)
        conflict_layout.setSpacing(4)
        lbl_conf = QLabel("Picasa and Standard tags differ on this photo:")
        lbl_conf.setStyleSheet("color: #FF8A80; font-weight: 600; border: none;")
        conflict_layout.addWidget(lbl_conf)
        conf_btns = QHBoxLayout()
        self.btn_use_picasa = QPushButton("Load Picasa Only")
        self.btn_use_picasa.clicked.connect(lambda: self._load_source_faces("picasa"))
        self.btn_use_wlpg = QPushButton("Load Standard Only")
        self.btn_use_wlpg.clicked.connect(lambda: self._load_source_faces("wlpg"))
        conf_btns.addWidget(self.btn_use_picasa)
        conf_btns.addWidget(self.btn_use_wlpg)
        conflict_layout.addLayout(conf_btns)
        self.conflict_frame.setVisible(False)
        right_layout.addWidget(self.conflict_frame)

        # Quick Name Assignment
        lbl_assign = QLabel("Assign / Rename Selected Face")
        lbl_assign.setStyleSheet("font-weight: 600; font-size: 12px;")
        right_layout.addWidget(lbl_assign)

        name_row = QHBoxLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Type person's name and press Enter...")
        self.name_input.returnPressed.connect(self.on_apply_name_input)

        self.completer_model = QStringListModel()
        self.completer = QCompleter(self.completer_model, self)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.name_input.setCompleter(self.completer)

        self.btn_apply_name = QPushButton("Set")
        self.btn_apply_name.setObjectName("PrimaryBtn")
        self.btn_apply_name.clicked.connect(self.on_apply_name_input)
        name_row.addWidget(self.name_input, stretch=1)
        name_row.addWidget(self.btn_apply_name)
        right_layout.addLayout(name_row)

        # Remembered Names
        rem_hdr = QHBoxLayout()
        lbl_rem = QLabel("Remembered Names")
        lbl_rem.setStyleSheet("font-weight: 600; font-size: 12px;")
        lbl_rem.setToolTip("Click any remembered name to assign it to the selected face")
        rem_hdr.addWidget(lbl_rem)
        rem_hdr.addStretch(1)
        self.combo_name_sort = QComboBox()
        self.combo_name_sort.addItems(["Recent", "Frequent", "A-Z"])
        self.combo_name_sort.currentIndexChanged.connect(self._refresh_remembered_names)
        rem_hdr.addWidget(self.combo_name_sort)
        right_layout.addLayout(rem_hdr)

        rem_filter_row = QHBoxLayout()
        rem_filter_row.setSpacing(4)
        self.name_filter_input = QLineEdit()
        self.name_filter_input.setPlaceholderText("Filter remembered names...")
        self.name_filter_input.textChanged.connect(self._refresh_remembered_names)
        self.btn_add_remembered = QPushButton("+")
        self.btn_add_remembered.setFixedWidth(30)
        self.btn_add_remembered.setToolTip("Save typed name to Remembered Names")
        self.btn_add_remembered.clicked.connect(self.on_add_remembered_name)
        self.btn_del_remembered = QPushButton("−")
        self.btn_del_remembered.setFixedWidth(30)
        self.btn_del_remembered.setToolTip("Forget selected remembered name")
        self.btn_del_remembered.clicked.connect(self.on_forget_remembered_name)
        rem_filter_row.addWidget(self.name_filter_input, stretch=1)
        rem_filter_row.addWidget(self.btn_add_remembered)
        rem_filter_row.addWidget(self.btn_del_remembered)
        right_layout.addLayout(rem_filter_row)

        self.names_list = QListWidget()
        self.names_list.itemClicked.connect(self.on_remembered_name_clicked)
        right_layout.addWidget(self.names_list, stretch=1)

        # Save Options & Actions
        opts_frame = QFrame()
        opts_frame.setObjectName("OptsFrame")
        opts_layout = QVBoxLayout(opts_frame)
        opts_layout.setContentsMargins(8, 8, 8, 8)
        opts_layout.setSpacing(6)

        save_row = QHBoxLayout()
        save_row.setSpacing(6)
        self.btn_save = QPushButton("Save (Ctrl+S)")
        self.btn_save.setObjectName("SuccessBtn")
        self.btn_save.clicked.connect(lambda: self.save_current_photo(advance=False))

        self.btn_save_next = QPushButton("Save && Next")
        self.btn_save_next.setObjectName("PrimaryBtn")
        self.btn_save_next.setToolTip("Save current photo and advance to next (Ctrl+Enter)")
        self.btn_save_next.clicked.connect(lambda: self.save_current_photo(advance=True))
        save_row.addWidget(self.btn_save)
        save_row.addWidget(self.btn_save_next)
        opts_layout.addLayout(save_row)

        sub_row = QHBoxLayout()
        sub_row.setSpacing(6)
        self.btn_toggle_options = QPushButton("Options ▸")
        self.btn_toggle_options.setCheckable(True)
        self.btn_toggle_options.setChecked(False)
        self.btn_toggle_options.setToolTip("Show or hide tag writing and date options")
        self.btn_toggle_options.toggled.connect(self._on_toggle_save_options)

        self.btn_strip_photo = QPushButton("Strip Tags")
        self.btn_strip_photo.setObjectName("DangerBtn")
        self.btn_strip_photo.setToolTip("Strip all Picasa & Standard people tags from this photo")
        self.btn_strip_photo.clicked.connect(self.on_strip_current_photo)
        sub_row.addWidget(self.btn_toggle_options)
        sub_row.addWidget(self.btn_strip_photo)
        opts_layout.addLayout(sub_row)

        self.options_panel = QWidget()
        self.options_panel.setStyleSheet("background: transparent; border: none;")
        opt_grid = QGridLayout(self.options_panel)
        opt_grid.setContentsMargins(2, 4, 2, 0)
        opt_grid.setHorizontalSpacing(8)
        opt_grid.setVerticalSpacing(4)

        self.chk_write_picasa = QCheckBox("Picasa (MWG-RS)")
        self.chk_write_picasa.setChecked(True)
        self.chk_write_wlpg = QCheckBox("Standard (WLPG)")
        self.chk_write_wlpg.setChecked(True)
        self.chk_fix_date = QCheckBox("Fix Date to Oldest")
        self.chk_fix_date.setChecked(True)
        self.chk_remove_notag = QCheckBox("Remove NOTAG")
        self.chk_remove_notag.setChecked(True)

        opt_grid.addWidget(self.chk_write_picasa, 0, 0)
        opt_grid.addWidget(self.chk_write_wlpg, 0, 1)
        opt_grid.addWidget(self.chk_fix_date, 1, 0)
        opt_grid.addWidget(self.chk_remove_notag, 1, 1)
        self.options_panel.setVisible(False)
        opts_layout.addWidget(self.options_panel)

        right_layout.addWidget(opts_frame)
        splitter.addWidget(right_panel)

        splitter.setSizes([250, 780, 330])
        self.statusBar().showMessage("Ready — Drop photos or folders anywhere to start.")

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(lambda: self.save_current_photo(advance=False))
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(lambda: self.save_current_photo(advance=True))
        QShortcut(QKeySequence("Ctrl+Enter"), self).activated.connect(lambda: self.save_current_photo(advance=True))
        QShortcut(QKeySequence("Alt+Left"), self).activated.connect(self.on_prev_photo)
        QShortcut(QKeySequence("Alt+Right"), self).activated.connect(self.on_next_photo)
        QShortcut(QKeySequence("PgUp"), self).activated.connect(self.on_prev_photo)
        QShortcut(QKeySequence("PgDown"), self).activated.connect(self.on_next_photo)
        QShortcut(QKeySequence("F2"), self).activated.connect(self._focus_name_input)

    def canvas_toggle_boxes(self, checked: bool) -> None:
        self.canvas.set_show_boxes(checked)

    def _on_toggle_save_options(self, checked: bool) -> None:
        self.options_panel.setVisible(checked)
        self.btn_toggle_options.setText("Options ▾" if checked else "Options ▸")

    def _enable_global_drop(self) -> None:
        """Allow dropping files/folders anywhere on the window, including canvas and lists."""
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        for widget in self.findChildren(QWidget):
            widget.setAcceptDrops(True)

    def eventFilter(self, obj, event) -> bool:
        etype = event.type()
        if etype in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if isinstance(obj, QWidget) and obj.window() is self and event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
        elif etype == QEvent.Type.Drop:
            if isinstance(obj, QWidget) and obj.window() is self and event.mimeData().hasUrls():
                self.dropEvent(event)
                return True
        return super().eventFilter(obj, event)

    # ---- Drag & Drop ----

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        event.acceptProposedAction()
        paths = []
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if os.path.isdir(local):
                for root, _, files in os.walk(local):
                    for f in files:
                        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS:
                            paths.append(os.path.join(root, f))
            elif os.path.isfile(local) and os.path.splitext(local)[1].lower() in IMAGE_EXTENSIONS:
                paths.append(local)
        if paths and self.chk_clear_on_drop.isChecked() and self._photo_order:
            if not self._clear_list_internal():
                return
        self._enqueue_files(paths)

    def on_add_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(IMAGE_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(self, "Select Photos", "", f"Images ({exts})")
        if files:
            self._enqueue_files(files)

    def on_add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if not folder:
            return
        paths = []
        for root, _, files in os.walk(folder):
            for f in files:
                if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS:
                    paths.append(os.path.join(root, f))
        self._enqueue_files(paths)

    def _clear_list_internal(self) -> bool:
        if any(self._dirty.values()):
            ans = QMessageBox.question(
                self, "Unsaved Changes", "Clear list and discard unsaved changes?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return False
        self._photo_order.clear()
        self._metadata.clear()
        self._working_faces.clear()
        self._dirty.clear()
        self._current_path = None
        self.canvas.clear_image()
        self.faces_list.clear()
        self.lbl_current_file.setText("Drop photos or folders anywhere to begin")
        self.lbl_sync_badge.setText("")
        self.conflict_frame.setVisible(False)
        self._refresh_queue_list()
        return True

    def on_clear_list(self) -> None:
        self._clear_list_internal()

    def _enqueue_files(self, paths: List[str]) -> None:
        new_paths = []
        seen = set(self._photo_order)
        for p in paths:
            norm = os.path.normpath(p)
            if norm not in seen:
                seen.add(norm)
                self._photo_order.append(norm)
                new_paths.append(norm)

        if not new_paths:
            self.statusBar().showMessage("No new supported photos found.")
            return

        if not self.et.is_available():
            self._prompt_install_exiftool()

        if self._scan_thread and self._scan_thread.isRunning():
            self.statusBar().showMessage("Already scanning files, please wait...")
            return

        self._refresh_queue_list()
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(new_paths))
        self.progress_bar.setValue(0)

        self._scan_thread = BatchScanThread(new_paths, exiftool_path=self.et.exiftool_path)
        self._scan_thread.file_scanned.connect(self._on_file_scanned)
        self._scan_thread.progress.connect(self._on_scan_progress)
        self._scan_thread.finished_scan.connect(self._on_scan_finished)
        self._scan_thread.start()

    def _prompt_install_exiftool(self) -> None:
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setWindowTitle("ExifTool Not Found")
        msg.setText("ExifTool is required to read and write face tags, but was not found on this PC.")
        msg.setInformativeText("Would you like to install ExifTool automatically using winget, or locate exiftool.exe?")
        btn_winget = msg.addButton("Install with winget", QMessageBox.ButtonRole.AcceptRole)
        btn_browse = msg.addButton("Browse for exiftool.exe...", QMessageBox.ButtonRole.ActionRole)
        msg.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == btn_winget:
            self.statusBar().showMessage("Installing ExifTool via winget (this may take a minute)...")
            self.progress_bar.setVisible(True)
            self.progress_bar.setRange(0, 0)
            self._winget_thread = WingetInstallThread()
            self._winget_thread.finished_install.connect(self._on_winget_finished)
            self._winget_thread.start()
        elif clicked == btn_browse:
            exe_path, _ = QFileDialog.getOpenFileName(self, "Locate exiftool.exe", "", "Executables (*.exe)")
            if exe_path and os.path.isfile(exe_path):
                self.et.close()
                self.et = ExifToolManager(exiftool_path=exe_path)
                self.statusBar().showMessage(f"Using ExifTool: {exe_path}")

    def _on_winget_finished(self, ok: bool, message: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        self.et.close()
        self.et = ExifToolManager()
        if ok and self.et.is_available():
            QMessageBox.information(self, "ExifTool Installed", f"{message}\n\nFound at: {self.et.exiftool_path}")
            self.statusBar().showMessage(f"ExifTool ready: {self.et.exiftool_path}")
        else:
            QMessageBox.warning(self, "ExifTool Install", f"{message}\n\nDetected path: {self.et.exiftool_path}")
            self.statusBar().showMessage(message)

    def _on_scan_progress(self, current: int, total: int, fname: str) -> None:
        self.progress_bar.setValue(current)
        self.statusBar().showMessage(f"Scanning [{current}/{total}] {fname}...")

    def _on_file_scanned(self, meta: PhotoMetadata) -> None:
        p = os.path.normpath(meta.file_path)
        meta.file_path = p
        self._metadata[p] = meta
        self._working_faces[p] = [copy.copy(f) for f in meta.unified_faces]
        self._dirty[p] = False

        names = [f.name for f in meta.unified_faces if f.name]
        if names:
            self.name_store.learn_from_list(names)

        # If nothing is selected yet, open the first scanned photo
        if self._current_path is None:
            self._load_photo(p)
        self._refresh_queue_list()

    def _on_scan_finished(self, total: int) -> None:
        self.progress_bar.setVisible(False)
        self._refresh_remembered_names()
        self._refresh_queue_list()
        errors = [m.error for m in self._metadata.values() if m.error]
        if errors:
            self.statusBar().showMessage(f"Loaded {total} photo(s) with {len(errors)} error(s): {errors[0]}")
        else:
            self.statusBar().showMessage(f"Loaded {total} photo(s). Ready.")

    # ---- Queue & Photo Loading ----

    def _filtered_paths(self) -> List[str]:
        mode = self.combo_filter.currentText()
        res = []
        for p in self._photo_order:
            meta = self._metadata.get(p)
            if meta is None:
                if mode == "All Photos":
                    res.append(p)
                continue
            if mode == "All Photos":
                res.append(p)
            elif mode == "Needs Sync / Mismatch":
                if meta.sync_status in ("picasa_only", "wlpg_only", "mismatch"):
                    res.append(p)
            elif mode == "Has Faces":
                if self._working_faces.get(p):
                    res.append(p)
            elif mode == "No Faces":
                if not self._working_faces.get(p):
                    res.append(p)
            elif mode == "Unsaved Changes":
                if self._dirty.get(p):
                    res.append(p)
        return res

    def _refresh_queue_list(self) -> None:
        paths = self._filtered_paths()
        self.lbl_queue_count.setText(f"Photos ({len(paths)}/{len(self._photo_order)})")

        self.queue_list.blockSignals(True)
        self.queue_list.clear()
        selected_row = -1
        for i, p in enumerate(paths):
            meta = self._metadata.get(p)
            dirty = self._dirty.get(p, False)
            fname = os.path.basename(p)
            if meta is None:
                text = f"⏳ {fname}"
                color = QColor("#7E8B9B")
            elif meta.error:
                text = f"ERR  {fname}"
                color = QColor("#FF5252")
            else:
                badge, hex_c, _ = STATUS_BADGES.get(meta.sync_status, ("?", "#DCE3EA", ""))
                star = "* " if dirty else ""
                count = len(self._working_faces.get(p, []))
                count_str = f" ({count})" if count else ""
                text = f"{badge}  {star}{fname}{count_str}"
                color = QColor(hex_c)
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, p)
            item.setForeground(color)
            self.queue_list.addItem(item)
            if p == self._current_path:
                selected_row = i
        if selected_row >= 0:
            self.queue_list.setCurrentRow(selected_row)
        self.queue_list.blockSignals(False)

    def _on_queue_selection_changed(self, row: int) -> None:
        if row < 0:
            return
        item = self.queue_list.item(row)
        if not item:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        if path and path != self._current_path:
            self._load_photo(path)

    def _load_photo(self, path: str) -> None:
        self._current_path = path
        meta = self._metadata.get(path)
        w, h = self.canvas.load_image(path)
        faces = self._working_faces.get(path, [])
        self.canvas.set_faces(faces, 0 if faces else -1)

        self.lbl_current_file.setText(os.path.basename(path))
        if meta:
            if meta.error:
                hex_c = "#FF5252"
                desc = "Read Error"
                self.statusBar().showMessage(f"Error reading {os.path.basename(path)}: {meta.error}")
            else:
                _, hex_c, desc = STATUS_BADGES.get(meta.sync_status, ("?", "#DCE3EA", ""))
            self.lbl_sync_badge.setText(desc)
            self.lbl_sync_badge.setStyleSheet(
                f"font-weight: 600; padding: 2px 8px; border-radius: 4px; background-color: #12151C; color: {hex_c}; border: 1px solid {hex_c};"
            )
            self.conflict_frame.setVisible(meta.sync_status == "mismatch")

            date_note = f" → Will fix Modify Date to {meta.oldest_date} ({meta.oldest_date_type})" if meta.date_needs_update else " (Date OK)"
            self.lbl_dates_info.setText(
                f"{w}×{h}px  |  Taken: {meta.taken_date or '—'}  |  Created: {meta.create_date or '—'}  |  Modify: {meta.modify_date or '—'}{date_note}"
            )
        else:
            self.lbl_sync_badge.setText("")
            self.conflict_frame.setVisible(False)
            self.lbl_dates_info.setText(f"{w}×{h}px")

        self._refresh_faces_list()
        self._sync_name_input_to_selection()

    def on_prev_photo(self) -> None:
        row = self.queue_list.currentRow()
        if row > 0:
            self.queue_list.setCurrentRow(row - 1)

    def on_next_photo(self) -> None:
        row = self.queue_list.currentRow()
        if 0 <= row < self.queue_list.count() - 1:
            self.queue_list.setCurrentRow(row + 1)

    # ---- Face List & Canvas Sync ----

    def _refresh_faces_list(self) -> None:
        self.faces_list.blockSignals(True)
        self.faces_list.clear()
        if self._current_path:
            faces = self._working_faces.get(self._current_path, [])
            for idx, f in enumerate(faces):
                src_label = {"both": "Both", "picasa": "Picasa", "wlpg": "Standard", "edited": "Edited"}.get(f.source, f.source)
                name_str = f.name if f.name else "(Unnamed)"
                item = QListWidgetItem(f"{idx + 1}. {name_str}   [{src_label}]")
                self.faces_list.addItem(item)
            sel = self.canvas.selected_index()
            if 0 <= sel < len(faces):
                self.faces_list.setCurrentRow(sel)
        self.faces_list.blockSignals(False)

    def _on_face_list_selected(self, row: int) -> None:
        self.canvas.select_face(row)
        self._sync_name_input_to_selection()

    def _on_canvas_face_selected(self, idx: int) -> None:
        self.faces_list.blockSignals(True)
        self.faces_list.setCurrentRow(idx)
        self.faces_list.blockSignals(False)
        self._sync_name_input_to_selection()

    def _on_canvas_faces_changed(self) -> None:
        if self._current_path:
            self._dirty[self._current_path] = True
            self._refresh_faces_list()
            self._refresh_queue_list()

    def _on_canvas_face_drawn(self, idx: int) -> None:
        self._focus_name_input()

    def _on_canvas_face_double_clicked(self, idx: int) -> None:
        self._focus_name_input()

    def _sync_name_input_to_selection(self) -> None:
        if not self._current_path:
            self.name_input.clear()
            return
        faces = self._working_faces.get(self._current_path, [])
        sel = self.canvas.selected_index()
        if 0 <= sel < len(faces):
            self.name_input.setText(faces[sel].name)
        else:
            self.name_input.clear()

    def _focus_name_input(self) -> None:
        self.name_input.setFocus()
        self.name_input.selectAll()

    def on_apply_name_input(self) -> None:
        if not self._current_path:
            return
        faces = self._working_faces.get(self._current_path, [])
        sel = self.canvas.selected_index()
        if not (0 <= sel < len(faces)):
            self.statusBar().showMessage("Select or draw a face box first.")
            return
        new_name = self.name_input.text().strip()
        if not new_name:
            return
        faces[sel].name = new_name
        faces[sel].source = "edited"
        self._dirty[self._current_path] = True
        self.name_store.record_name(new_name)
        self._refresh_remembered_names()
        self._refresh_faces_list()
        self._refresh_queue_list()
        self.canvas.viewport().update()
        self.canvas.setFocus()

    def on_delete_selected_face(self) -> None:
        if not self._current_path:
            return
        faces = self._working_faces.get(self._current_path, [])
        sel = self.canvas.selected_index()
        if 0 <= sel < len(faces):
            del faces[sel]
            new_sel = min(sel, len(faces) - 1) if faces else -1
            self.canvas.set_faces(faces, new_sel)
            self._dirty[self._current_path] = True
            self._refresh_faces_list()
            self._refresh_queue_list()
            self._sync_name_input_to_selection()

    def _load_source_faces(self, source: str) -> None:
        if not self._current_path:
            return
        meta = self._metadata.get(self._current_path)
        if not meta:
            return
        src_list = meta.picasa_faces if source == "picasa" else meta.wlpg_faces
        self._working_faces[self._current_path] = [
            FaceTag(f.name, f.x, f.y, f.w, f.h, source="edited", region_type=f.region_type)
            for f in src_list
        ]
        self._dirty[self._current_path] = True
        faces = self._working_faces[self._current_path]
        self.canvas.set_faces(faces, 0 if faces else -1)
        self._refresh_faces_list()
        self._refresh_queue_list()

    # ---- Remembered Names ----

    def _refresh_remembered_names(self) -> None:
        sort_map = {0: "recent", 1: "frequent", 2: "alpha"}
        sort_by = sort_map.get(self.combo_name_sort.currentIndex(), "recent")
        all_names = self.name_store.get_all_names(sort_by=sort_by)
        self.completer_model.setStringList(all_names)

        filt = self.name_filter_input.text().strip().lower()
        self.names_list.clear()
        for name in all_names:
            if filt and filt not in name.lower():
                continue
            self.names_list.addItem(name)

    def on_remembered_name_clicked(self, item: QListWidgetItem) -> None:
        name = item.text().strip()
        if not name or not self._current_path:
            return
        faces = self._working_faces.get(self._current_path, [])
        sel = self.canvas.selected_index()
        if 0 <= sel < len(faces):
            faces[sel].name = name
            faces[sel].source = "edited"
            self.name_input.setText(name)
            self._dirty[self._current_path] = True
            self.name_store.record_name(name)
            self._refresh_remembered_names()
            self._refresh_faces_list()
            self._refresh_queue_list()
            self.canvas.viewport().update()
        else:
            self.name_input.setText(name)
            self.statusBar().showMessage(f"Selected '{name}' — draw or select a face box to assign it.")

    def on_add_remembered_name(self) -> None:
        name = self.name_input.text().strip() or self.name_filter_input.text().strip()
        if not name:
            return
        self.name_store.record_name(name, bump_count=False)
        self._refresh_remembered_names()

    def on_forget_remembered_name(self) -> None:
        item = self.names_list.currentItem()
        if not item:
            return
        self.name_store.remove_name(item.text())
        self._refresh_remembered_names()

    # ---- Save & Strip ----

    def save_current_photo(self, advance: bool = False) -> None:
        if not self._current_path:
            return
        meta = self._metadata.get(self._current_path)
        if not meta:
            return

        faces = self._working_faces.get(self._current_path, [])
        unnamed = [i + 1 for i, f in enumerate(faces) if not f.name.strip()]
        if unnamed:
            QMessageBox.warning(
                self,
                "Unnamed Face",
                f"Face #{unnamed[0]} has no name. Please name or remove it before saving.",
            )
            self.canvas.select_face(unnamed[0] - 1)
            self._focus_name_input()
            return

        img_w, img_h = self.canvas.image_size()
        try:
            self.et.save_faces(
                meta,
                faces,
                img_width=img_w,
                img_height=img_h,
                write_picasa=self.chk_write_picasa.isChecked(),
                write_wlpg=self.chk_write_wlpg.isChecked(),
                fix_date=self.chk_fix_date.isChecked(),
                remove_notag=self.chk_remove_notag.isChecked(),
            )
            for f in faces:
                self.name_store.record_name(f.name, bump_count=True)
            refreshed = self.et.read_metadata(self._current_path)
            self._metadata[self._current_path] = refreshed
            self._working_faces[self._current_path] = [copy.copy(f) for f in refreshed.unified_faces]
            self._dirty[self._current_path] = False
            self._refresh_remembered_names()
            self._load_photo(self._current_path)
            self._refresh_queue_list()
            self.statusBar().showMessage(f"Saved {os.path.basename(self._current_path)}")
            if advance:
                self.on_next_photo()
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", f"Failed to save metadata:\n{exc}")

    def on_strip_current_photo(self) -> None:
        if not self._current_path:
            return
        meta = self._metadata.get(self._current_path)
        if not meta:
            return
        ans = QMessageBox.question(
            self,
            "Strip All People Tags",
            f"Remove ALL Picasa & Standard people tags from:\n{os.path.basename(self._current_path)}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self.et.strip_all_people(meta, fix_date=self.chk_fix_date.isChecked())
            refreshed = self.et.read_metadata(self._current_path)
            self._metadata[self._current_path] = refreshed
            self._working_faces[self._current_path] = []
            self._dirty[self._current_path] = False
            self._load_photo(self._current_path)
            self._refresh_queue_list()
            self.statusBar().showMessage(f"Stripped all people tags from {os.path.basename(self._current_path)}")
        except Exception as exc:
            QMessageBox.critical(self, "Strip Error", f"Failed to strip tags:\n{exc}")

    # ---- Batch Actions ----

    def on_batch_strip(self) -> None:
        paths = self._filtered_paths()
        if not paths:
            return
        ans = QMessageBox.question(
            self,
            "Batch Strip All People Tags",
            f"WARNING: This will permanently remove ALL Picasa & Standard people tags from {len(paths)} photo(s) in the current list.\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.run_batch_action("strip")

    def run_batch_action(self, mode: str) -> None:
        if self._batch_thread and self._batch_thread.isRunning():
            self.statusBar().showMessage("A batch job is already running...")
            return
        paths = self._filtered_paths()
        metas = [self._metadata[p] for p in paths if p in self._metadata]
        if not metas:
            self.statusBar().showMessage("No scanned photos to process.")
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(metas))
        self.progress_bar.setValue(0)
        self._set_batch_buttons_enabled(False)

        self._batch_thread = BatchActionThread(
            mode=mode,
            metas=metas,
            fix_date=self.chk_fix_date.isChecked(),
            remove_notag=self.chk_remove_notag.isChecked(),
        )
        self._batch_thread.progress.connect(self._on_batch_progress)
        self._batch_thread.file_updated.connect(self._on_batch_file_updated)
        self._batch_thread.finished_action.connect(self._on_batch_finished)
        self._batch_thread.start()

    def _set_batch_buttons_enabled(self, enabled: bool) -> None:
        self.btn_batch_sync.setEnabled(enabled)
        self.btn_batch_dates.setEnabled(enabled)
        self.btn_batch_strip.setEnabled(enabled)

    def _on_batch_progress(self, current: int, total: int, fname: str, msg: str) -> None:
        self.progress_bar.setValue(current)
        self.statusBar().showMessage(f"[{current}/{total}] {fname}: {msg}")

    def _on_batch_file_updated(self, meta: PhotoMetadata) -> None:
        p = os.path.normpath(meta.file_path)
        meta.file_path = p
        self._metadata[p] = meta
        self._working_faces[p] = [copy.copy(f) for f in meta.unified_faces]
        self._dirty[p] = False
        if p == self._current_path:
            self._load_photo(p)

    def _on_batch_finished(self, summary: str) -> None:
        self.progress_bar.setVisible(False)
        self._set_batch_buttons_enabled(True)
        self._refresh_queue_list()
        self.statusBar().showMessage(summary)
        QMessageBox.information(self, "Batch Complete", summary)
