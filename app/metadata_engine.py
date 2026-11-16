"""
Metadata engine for reading, writing, syncing, and stripping Picasa (XMP-mwg-rs)
and Windows Live Photo Gallery / Standard (XMP-MP) face tags, plus oldest-date fixing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

try:
    import exiftool  # PyExifTool
except ImportError:
    exiftool = None

def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def find_exiftool() -> str:
    """Locate exiftool.exe across bundled PyInstaller dir, app dir, C:\\Exiftool, WinGet, or PATH."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "exiftool", "exiftool.exe"))
        candidates.append(os.path.join(meipass, "exiftool.exe"))
    app_d = _app_dir()
    candidates.append(os.path.join(app_d, "exiftool", "exiftool.exe"))
    candidates.append(os.path.join(app_d, "exiftool.exe"))
    candidates.append(r"C:\Exiftool\exiftool.exe")
    candidates.append(r"C:\Program Files\ExifTool\exiftool.exe")
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidates.append(os.path.join(local_app, "Microsoft", "WinGet", "Links", "exiftool.exe"))
    for c in candidates:
        if os.path.isfile(c):
            return c
    which_et = shutil.which("exiftool")
    if which_et:
        return which_et
    return r"C:\Exiftool\exiftool.exe"


def find_exiftool_config(exiftool_exe: str) -> str:
    """Locate .ExifTool_config next to exiftool.exe or in C:\\Exiftool."""
    candidates = [
        os.path.join(os.path.dirname(exiftool_exe), ".ExifTool_config"),
        r"C:\Exiftool\.ExifTool_config",
        os.path.join(_app_dir(), ".ExifTool_config"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return r"C:\Exiftool\.ExifTool_config"


EXIFTOOL_PATH = find_exiftool()
CONFIG_FILE_PATH = find_exiftool_config(EXIFTOOL_PATH)
CUSTOM_KEYWORD = "NOTAG"

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff", ".bmp", ".webp",
    ".heic", ".heif", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".rw2",
}

TAG_FILE_CONTENT = r"""
%Image::ExifTool::UserDefined = (
    'Image::ExifTool::Composite' => {
        MyRegion => {
            Require => {
                0 => 'RegionInfoMP',
                1 => 'ImageWidth',
                2 => 'ImageHeight',
            },
            ValueConv => q{
                my ($rgn, @newRgns);
                foreach $rgn (@{$val[0]{Regions}}) {
                    my @rect = split /\s*,\s*/, $$rgn{Rectangle};
                    my %newRgn = (
                        Area => {
                            X => $rect[0] + $rect[2]/2,
                            Y => $rect[1] + $rect[3]/2,
                            W => $rect[2],
                            H => $rect[3],
                            Unit => 'normalized',
                        },
                        Name => $$rgn{PersonDisplayName},
                        Type => 'Face',
                    );
                    push @newRgns, \%newRgn;
                }
                return {
                    AppliedToDimensions => { W => $val[1], H => $val[2], Unit => 'pixel' },
                    RegionList => \@newRgns,
                };
            },
        },
        MyRegionMP => {
            Require => 'RegionInfo',
            ValueConv => q{
                my ($rgn, @newRgns);
                foreach $rgn (@{$val[0]{RegionList}}) {
                    my @rect = @{$$rgn{Area}}{'X','Y','W','H'};
                    $rect[0] -= $rect[2]/2;
                    $rect[1] -= $rect[3]/2;
                    push @newRgns, {
                        PersonDisplayName => $$rgn{Name},
                        Rectangle => join(', ', @rect),
                    };
                }
                return { Regions => \@newRgns };
            },
        },
    },
);
1;  #end
"""


def ensure_exiftool_config() -> None:
    """Ensure the ExifTool config file exists if the ExifTool directory is present."""
    if not os.path.exists(CONFIG_FILE_PATH):
        try:
            parent = os.path.dirname(CONFIG_FILE_PATH)
            if os.path.isdir(parent):
                with open(CONFIG_FILE_PATH, "w", encoding="utf-8") as f:
                    f.write(TAG_FILE_CONTENT)
        except OSError:
            pass


def _fmt_coord(val: float) -> str:
    """Format a normalized coordinate cleanly up to 7 decimal places."""
    d = Decimal(str(round(val, 7)))
    s = format(d, ".7f").rstrip("0").rstrip(".")
    return s if s else "0"


def _clamp01(val: float) -> float:
    return max(0.0, min(1.0, float(val)))


def strip_timezone(val: Any) -> str:
    """Strip timezone offset (+/-HH:MM or Z) from date string."""
    if not val or not isinstance(val, str):
        return ""
    val = val.strip()
    return re.sub(r"([+\-]\d{2}:?\d{2}|Z)$", "", val).strip()


def parse_exif_date(date_str: str) -> Optional[datetime]:
    """Robustly parse date strings with colon or hyphen separators into a datetime."""
    if not date_str or not isinstance(date_str, str):
        return None
    s = date_str.strip()
    if not s or s.startswith("0000"):
        return None
    m = re.match(r"^(\d{4})[:\-](\d{2})[:\-](\d{2})(?:[ T](\d{2}):(\d{2}):(\d{2}))?", s)
    if not m:
        return None
    try:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hour = int(m.group(4)) if m.group(4) else 0
        minute = int(m.group(5)) if m.group(5) else 0
        second = int(m.group(6)) if m.group(6) else 0
        return datetime(year, month, day, hour, minute, second)
    except (ValueError, TypeError):
        return None


def analyze_dates(modify_raw: str, create_raw: str, taken_raw: str) -> Tuple[str, str, bool]:
    """
    Analyze Modify, Created, and Taken dates and identify the oldest one.
    Priority when dates are identical: Taken Date > Created Date > Modify Date.
    Returns: (new_modify_date_str, date_type, needs_update)
    """
    mod_clean = strip_timezone(modify_raw)
    cre_clean = strip_timezone(create_raw)
    tak_clean = strip_timezone(taken_raw)

    mod_dt = parse_exif_date(mod_clean)
    cre_dt = parse_exif_date(cre_clean)
    tak_dt = parse_exif_date(tak_clean)

    candidates = []
    if tak_dt:
        candidates.append((tak_dt, 1, "Taken Date", tak_clean))
    if cre_dt:
        candidates.append((cre_dt, 2, "Created Date", cre_clean))
    if mod_dt:
        candidates.append((mod_dt, 3, "Modify Date", mod_clean))

    if not candidates:
        return mod_clean, "Modify Date", False

    candidates.sort(key=lambda x: (x[0], x[1]))
    oldest_dt, _, date_type, _ = candidates[0]

    if mod_dt is None or oldest_dt < mod_dt:
        new_modify_date = oldest_dt.strftime("%Y:%m:%d %H:%M:%S")
        needs_update = True
    else:
        new_modify_date = mod_clean
        needs_update = False

    return new_modify_date, date_type, needs_update


def normalize_keywords(val: Any) -> List[str]:
    """Normalize keywords from list or comma-separated string."""
    if not val:
        return []
    res: List[str] = []
    items = val if isinstance(val, (list, tuple)) else [val]
    for x in items:
        for part in str(x).split(","):
            p = part.strip()
            if p and p not in res:
                res.append(p)
    return res


def get_tag_val(d: Dict[str, Any], tag_name: str) -> Any:
    """Extract tag value from dictionary, handling family prefixes (e.g. File:FileModifyDate)."""
    if tag_name in d:
        return d[tag_name]
    suffix = ":" + tag_name
    for k, v in d.items():
        if k.endswith(suffix):
            return v
    t_lower = tag_name.lower()
    for k, v in d.items():
        if k.split(":")[-1].lower() == t_lower:
            return v
    return None


@dataclass
class FaceTag:
    """
    Unified face representation using normalized top-left coordinates (0.0..1.0):
      x, y = top-left corner
      w, h = width, height
    source: 'both' | 'picasa' | 'wlpg' | 'edited'
    """
    name: str
    x: float
    y: float
    w: float
    h: float
    source: str = "edited"
    region_type: str = "Face"

    def clamped(self) -> "FaceTag":
        x = _clamp01(self.x)
        y = _clamp01(self.y)
        w = max(0.005, min(1.0 - x, float(self.w)))
        h = max(0.005, min(1.0 - y, float(self.h)))
        return FaceTag(
            name=self.name.strip(),
            x=x,
            y=y,
            w=w,
            h=h,
            source=self.source,
            region_type=self.region_type,
        )

    def center_coords(self) -> Tuple[float, float, float, float]:
        """Return Picasa/MWG-RS center-based (cx, cy, w, h)."""
        return (
            self.x + self.w / 2.0,
            self.y + self.h / 2.0,
            self.w,
            self.h,
        )

    def matches(self, other: "FaceTag", tol: float = 0.003) -> bool:
        """Check whether two FaceTags represent the same person and box within tolerance."""
        return (
            self.name.strip() == other.name.strip()
            and abs(self.x - other.x) <= tol
            and abs(self.y - other.y) <= tol
            and abs(self.w - other.w) <= tol
            and abs(self.h - other.h) <= tol
        )


@dataclass
class PhotoMetadata:
    file_path: str
    width: int = 0
    height: int = 0
    modify_date: str = ""
    create_date: str = ""
    taken_date: str = ""
    oldest_date: str = ""
    oldest_date_type: str = ""
    date_needs_update: bool = False
    keywords: List[str] = field(default_factory=list)
    picasa_faces: List[FaceTag] = field(default_factory=list)
    wlpg_faces: List[FaceTag] = field(default_factory=list)
    unified_faces: List[FaceTag] = field(default_factory=list)
    sync_status: str = "none"  # 'synced' | 'picasa_only' | 'wlpg_only' | 'mismatch' | 'none'
    error: str = ""


def _parse_picasa_regions(region_info: Any) -> List[FaceTag]:
    """Parse XMP-mwg-rs:RegionInfo struct into top-left FaceTag list."""
    if not isinstance(region_info, dict):
        return []
    rlist = region_info.get("RegionList") or []
    if isinstance(rlist, dict):
        rlist = [rlist]
    faces: List[FaceTag] = []
    for item in rlist:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Name") or "").strip()
        rtype = str(item.get("Type") or "Face").strip()
        area = item.get("Area") or {}
        if not isinstance(area, dict):
            continue
        try:
            cx = float(area.get("X", 0.0))
            cy = float(area.get("Y", 0.0))
            w = float(area.get("W", 0.0))
            h = float(area.get("H", 0.0))
        except (TypeError, ValueError):
            continue
        if w <= 0 or h <= 0:
            continue
        x = cx - w / 2.0
        y = cy - h / 2.0
        faces.append(FaceTag(name=name, x=x, y=y, w=w, h=h, source="picasa", region_type=rtype).clamped())
    return faces


def _parse_wlpg_regions(region_info_mp: Any) -> List[FaceTag]:
    """Parse XMP-MP:RegionInfoMP struct into top-left FaceTag list."""
    if not isinstance(region_info_mp, dict):
        return []
    rlist = region_info_mp.get("Regions") or []
    if isinstance(rlist, dict):
        rlist = [rlist]
    faces: List[FaceTag] = []
    for item in rlist:
        if not isinstance(item, dict):
            continue
        name = str(item.get("PersonDisplayName") or "").strip()
        rect_str = str(item.get("Rectangle") or "").strip()
        if not rect_str:
            continue
        parts = [p.strip() for p in rect_str.split(",") if p.strip()]
        if len(parts) < 4:
            continue
        try:
            x, y, w, h = float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])
        except (TypeError, ValueError):
            continue
        if w <= 0 or h <= 0:
            continue
        faces.append(FaceTag(name=name, x=x, y=y, w=w, h=h, source="wlpg").clamped())
    return faces


def _merge_faces(picasa: List[FaceTag], wlpg: List[FaceTag]) -> Tuple[List[FaceTag], str]:
    """
    Merge Picasa and WLPG face lists into a unified view and determine sync_status.
    """
    if not picasa and not wlpg:
        return [], "none"
    if picasa and not wlpg:
        return [FaceTag(f.name, f.x, f.y, f.w, f.h, source="picasa", region_type=f.region_type) for f in picasa], "picasa_only"
    if wlpg and not picasa:
        return [FaceTag(f.name, f.x, f.y, f.w, f.h, source="wlpg") for f in wlpg], "wlpg_only"

    unified: List[FaceTag] = []
    used_wlpg = set()
    all_matched = True

    for pf in picasa:
        match_idx = None
        for idx, wf in enumerate(wlpg):
            if idx not in used_wlpg and pf.matches(wf):
                match_idx = idx
                break
        if match_idx is not None:
            used_wlpg.add(match_idx)
            unified.append(FaceTag(pf.name, pf.x, pf.y, pf.w, pf.h, source="both", region_type=pf.region_type))
        else:
            all_matched = False
            unified.append(FaceTag(pf.name, pf.x, pf.y, pf.w, pf.h, source="picasa", region_type=pf.region_type))

    for idx, wf in enumerate(wlpg):
        if idx not in used_wlpg:
            all_matched = False
            unified.append(FaceTag(wf.name, wf.x, wf.y, wf.w, wf.h, source="wlpg"))

    status = "synced" if all_matched else "mismatch"
    return unified, status


class ExifToolManager:
    """Manages persistent ExifTool calls (via PyExifTool when available, subprocess fallback otherwise)."""

    def __init__(self, exiftool_path: Optional[str] = None, config_path: Optional[str] = None):
        self.exiftool_path = exiftool_path or find_exiftool()
        self.config_path = config_path or find_exiftool_config(self.exiftool_path)
        self._et = None
        self._use_subprocess_only = False
        ensure_exiftool_config()

    def is_available(self) -> bool:
        return os.path.isfile(self.exiftool_path)

    def _get_helper(self):
        if exiftool is None or self._use_subprocess_only:
            return None
        if self._et is None:
            try:
                cfg = self.config_path if os.path.exists(self.config_path) else None
                self._et = exiftool.ExifToolHelper(
                    executable=self.exiftool_path,
                    config_file=cfg,
                    encoding="utf-8",
                )
            except Exception:
                self._use_subprocess_only = True
                return None
        return self._et

    def close(self) -> None:
        if self._et is not None:
            try:
                self._et.terminate()
            except Exception:
                pass
            self._et = None

    def _run_json(self, args: List[str]) -> List[Dict[str, Any]]:
        et = self._get_helper()
        if et is not None:
            try:
                return et.execute_json(*args)
            except Exception:
                self._use_subprocess_only = True
                self.close()
        cmd = [self.exiftool_path]
        if os.path.exists(self.config_path):
            cmd.extend(["-config", self.config_path])
        cmd.extend(["-j"] + args)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=creationflags, timeout=30
        )
        if res.returncode != 0 and not res.stdout.strip():
            raise RuntimeError(res.stderr.strip() or f"ExifTool failed with code {res.returncode}")
        return json.loads(res.stdout) if res.stdout.strip() else []

    def _run_execute(self, args: List[str]) -> str:
        et = self._get_helper()
        if et is not None:
            try:
                return et.execute(*args)
            except Exception:
                self._use_subprocess_only = True
                self.close()
        cmd = [self.exiftool_path]
        if os.path.exists(self.config_path):
            cmd.extend(["-config", self.config_path])
        cmd.extend(args)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=creationflags, timeout=30
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or res.stdout.strip() or f"ExifTool failed with code {res.returncode}")
        return res.stdout

    def read_metadata(self, file_path: str) -> PhotoMetadata:
        meta = PhotoMetadata(file_path=file_path)
        if not self.is_available():
            meta.error = f"ExifTool not found at {self.exiftool_path}"
            return meta
        try:
            rows = self._run_json([
                "-struct", "-m",
                "-FileModifyDate", "-FileCreateDate", "-DateTimeOriginal",
                "-ImageWidth", "-ImageHeight",
                "-XMP-mwg-rs:RegionInfo", "-XMP-MP:RegionInfoMP",
                "-Keywords",
                file_path,
            ])
            d = rows[0] if rows else {}
        except Exception as exc:
            meta.error = str(exc)
            return meta

        modify_raw = str(get_tag_val(d, "FileModifyDate") or "")
        create_raw = str(get_tag_val(d, "FileCreateDate") or "")
        taken_raw = str(get_tag_val(d, "DateTimeOriginal") or "")

        meta.modify_date = strip_timezone(modify_raw)
        meta.create_date = strip_timezone(create_raw)
        meta.taken_date = strip_timezone(taken_raw)
        meta.oldest_date, meta.oldest_date_type, meta.date_needs_update = analyze_dates(
            modify_raw, create_raw, taken_raw
        )

        try:
            meta.width = int(get_tag_val(d, "ImageWidth") or 0)
            meta.height = int(get_tag_val(d, "ImageHeight") or 0)
        except (TypeError, ValueError):
            meta.width, meta.height = 0, 0

        meta.keywords = normalize_keywords(get_tag_val(d, "Keywords"))
        meta.picasa_faces = _parse_picasa_regions(get_tag_val(d, "RegionInfo"))
        meta.wlpg_faces = _parse_wlpg_regions(get_tag_val(d, "RegionInfoMP"))
        meta.unified_faces, meta.sync_status = _merge_faces(meta.picasa_faces, meta.wlpg_faces)
        return meta

    def save_faces(
        self,
        meta: PhotoMetadata,
        faces: List[FaceTag],
        img_width: int = 0,
        img_height: int = 0,
        write_picasa: bool = True,
        write_wlpg: bool = True,
        fix_date: bool = True,
        remove_notag: bool = True,
    ) -> str:
        """
        Write the given face list to the photo in Picasa and/or Standard/WLPG format,
        optionally fixing the file modified date to the oldest date and removing NOTAG.
        """
        if not self.is_available():
            raise RuntimeError(f"ExifTool not found at {self.exiftool_path}")

        clean_faces = [f.clamped() for f in faces if f.name.strip()]
        w = img_width or meta.width or 1000
        h = img_height or meta.height or 1000

        json_payload: Dict[str, Any] = {"SourceFile": meta.file_path}
        clear_args: List[str] = []

        if write_picasa:
            if clean_faces:
                region_list = []
                for f in clean_faces:
                    cx, cy, fw, fh = f.center_coords()
                    region_list.append({
                        "Area": {
                            "X": float(_fmt_coord(cx)),
                            "Y": float(_fmt_coord(cy)),
                            "W": float(_fmt_coord(fw)),
                            "H": float(_fmt_coord(fh)),
                            "Unit": "normalized",
                        },
                        "Name": f.name,
                        "Type": f.region_type or "Face",
                    })
                json_payload["XMP-mwg-rs:RegionInfo"] = {
                    "AppliedToDimensions": {"W": int(w), "H": int(h), "Unit": "pixel"},
                    "RegionList": region_list,
                }
            else:
                clear_args.append("-XMP-mwg-rs:RegionInfo=")

        if write_wlpg:
            if clean_faces:
                regions_mp = []
                for f in clean_faces:
                    rect_str = f"{_fmt_coord(f.x)}, {_fmt_coord(f.y)}, {_fmt_coord(f.w)}, {_fmt_coord(f.h)}"
                    regions_mp.append({
                        "PersonDisplayName": f.name,
                        "Rectangle": rect_str,
                    })
                json_payload["XMP-MP:RegionInfoMP"] = {"Regions": regions_mp}
            else:
                clear_args.append("-XMP-MP:RegionInfoMP=")

        # Date handling
        date_args: List[str] = []
        if fix_date and meta.date_needs_update and meta.oldest_date:
            date_args.append(f"-FileModifyDate={meta.oldest_date}")
        else:
            date_args.append("-P")

        # Keyword NOTAG cleanup
        kw_args: List[str] = []
        if remove_notag and clean_faces and CUSTOM_KEYWORD in meta.keywords:
            remaining = sorted(kw for kw in meta.keywords if kw != CUSTOM_KEYWORD)
            if remaining:
                kw_args.extend(["-sep", ", ", f"-Keywords={', '.join(remaining)}"])
            else:
                kw_args.append("-Keywords=")

        # Execute clear_args first if any, then JSON import if any, or combine when no conflict
        temp_json_path: Optional[str] = None
        try:
            has_json_tags = len(json_payload) > 1
            if clear_args and not has_json_tags:
                args = ["-overwrite_original"] + clear_args + date_args + kw_args + [meta.file_path]
                self._run_execute(args)
            elif has_json_tags:
                if clear_args:
                    self._run_execute(["-overwrite_original", "-P"] + clear_args + [meta.file_path])
                fd, temp_json_path = tempfile.mkstemp(suffix=".json", prefix="facefixer_")
                with os.fdopen(fd, "w", encoding="utf-8") as fp:
                    json.dump([json_payload], fp, ensure_ascii=False)
                args = ["-overwrite_original", f"-j={temp_json_path}"] + date_args + kw_args + [meta.file_path]
                self._run_execute(args)
            else:
                # Only date or keyword update
                if (fix_date and meta.date_needs_update and meta.oldest_date) or kw_args:
                    args = ["-overwrite_original"] + date_args + kw_args + [meta.file_path]
                    self._run_execute(args)
        finally:
            if temp_json_path and os.path.exists(temp_json_path):
                try:
                    os.remove(temp_json_path)
                except OSError:
                    pass

        return "Saved"

    def strip_all_people(self, meta: PhotoMetadata, fix_date: bool = True) -> str:
        """Strip all Picasa (XMP-mwg-rs), Standard (XMP-MP), and IPTC PersonInImage tags."""
        if not self.is_available():
            raise RuntimeError(f"ExifTool not found at {self.exiftool_path}")

        args = [
            "-overwrite_original",
            "-XMP-mwg-rs:RegionInfo=",
            "-XMP-MP:RegionInfoMP=",
            "-XMP-iptcExt:PersonInImage=",
        ]
        if fix_date and meta.date_needs_update and meta.oldest_date:
            args.append(f"-FileModifyDate={meta.oldest_date}")
        else:
            args.append("-P")
        args.append(meta.file_path)
        self._run_execute(args)
        return "Stripped all people tags"

    def quick_sync_file(self, meta: PhotoMetadata, fix_date: bool = True, remove_notag: bool = True) -> str:
        """
        Batch-converter behavior (like Example Converter.py):
        - If Picasa faces exist and don't match WLPG -> copy Picasa to both (or sync Picasa -> WLPG).
        - If Picasa is empty and WLPG exists -> copy WLPG to Picasa.
        - Fix oldest date & remove NOTAG if applicable.
        """
        if meta.sync_status == "synced" and not (fix_date and meta.date_needs_update) and not (
            remove_notag and CUSTOM_KEYWORD in meta.keywords and meta.unified_faces
        ):
            return "Matching (no changes needed)"

        if meta.picasa_faces:
            faces_to_write = meta.picasa_faces
            action = "Synced Picasa → Standard"
        elif meta.wlpg_faces:
            faces_to_write = meta.wlpg_faces
            action = "Synced Standard → Picasa"
        else:
            faces_to_write = []
            action = "Checked"

        if not faces_to_write and not (fix_date and meta.date_needs_update):
            return "No faces & date OK"

        if faces_to_write:
            self.save_faces(
                meta,
                faces_to_write,
                img_width=meta.width,
                img_height=meta.height,
                write_picasa=True,
                write_wlpg=True,
                fix_date=fix_date,
                remove_notag=remove_notag,
            )
        else:
            # Date fix only
            args = ["-overwrite_original", f"-FileModifyDate={meta.oldest_date}", meta.file_path]
            self._run_execute(args)
            action = f"Date -> {meta.oldest_date_type}"

        return action
