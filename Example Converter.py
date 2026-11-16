import sys
import os
import re
from decimal import Decimal
from datetime import datetime

# Enable ANSI virtual terminal processing on Windows consoles
if sys.platform == "win32":
    os.system("")

# ANSI escape codes for colors (matching original styling)
ansi_grey = "\033[90m"
ansi_white = "\033[97m"
ansi_navy = "\033[94m"
ansi_light_blue = "\033[96m"
ansi_green = "\033[92m"
ansi_red = "\033[91m"
ansi_reset = "\033[0m"

# Path to exiftool
exiftool_path = r"C:\Exiftool\exiftool.exe"

# Path to config
config_file_path = r"C:\Exiftool\.ExifTool_config"

# Tag file content for composite Picasa <-> WLPG conversions
tag_file_content = r"""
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

# Check if exiftool exists
if not os.path.exists(exiftool_path):
    print(f"{ansi_red}Exiftool not found at {exiftool_path}. Please make sure the path is correct.{ansi_reset}")
    sys.exit(1)

# Ensure config file exists
if not os.path.exists(config_file_path):
    try:
        os.makedirs(os.path.dirname(config_file_path), exist_ok=True)
        with open(config_file_path, "w", encoding="utf-8") as f:
            f.write(tag_file_content)
    except Exception as e:
        print(f"{ansi_red}Warning: Could not write config file at {config_file_path}: {e}{ansi_reset}")

# Check PyQt6 or PyQt5
try:
    from PyQt6.QtWidgets import (
        QApplication, QWidget, QLabel, QVBoxLayout, QProgressBar
    )
    from PyQt6.QtCore import Qt, QThread, pyqtSignal
    ALIGN_CENTER = Qt.AlignmentFlag.AlignCenter
    IS_PYQT6 = True
except ImportError:
    try:
        from PyQt5.QtWidgets import (
            QApplication, QWidget, QLabel, QVBoxLayout, QProgressBar
        )
        from PyQt5.QtCore import Qt, QThread, pyqtSignal
        ALIGN_CENTER = Qt.AlignCenter
        IS_PYQT6 = False
    except ImportError:
        print("PyQt is not installed.")
        response = input("Do you want to install PyQt6? (y/n): ")
        if response.lower() == 'y':
            try:
                import subprocess
                subprocess.run([sys.executable, "-m", "pip", "install", "PyQt6"])
                from PyQt6.QtWidgets import (
                    QApplication, QWidget, QLabel, QVBoxLayout, QProgressBar
                )
                from PyQt6.QtCore import Qt, QThread, pyqtSignal
                ALIGN_CENTER = Qt.AlignmentFlag.AlignCenter
                IS_PYQT6 = True
            except Exception as e:
                print(f"Error installing PyQt6: {e}")
                sys.exit(1)
        else:
            print("PyQt is required to run this script. Please install PyQt6 and try again.")
            sys.exit(1)

# Check PyExifTool for ultra-fast persistent stay_open execution
try:
    import exiftool
except ImportError:
    print("Installing PyExifTool for high-speed batch processing...")
    try:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "PyExifTool"], check=True)
        import exiftool
    except Exception as e:
        print(f"Warning: Could not install PyExifTool: {e}")
        exiftool = None

# Custom keyword to be removed when faces exist
CUSTOM_KEYWORD = "NOTAG"

# Supported image extensions for drag-and-drop expansion
IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".png", ".tif", ".tiff", ".bmp", ".webp",
    ".heic", ".heif", ".dng", ".cr2", ".cr3", ".nef", ".arw", ".rw2"
}

def strip_timezone(val):
    """Strip timezone offset (+/-HH:MM or Z) from date string."""
    if not val or not isinstance(val, str):
        return ""
    val = val.strip()
    return re.sub(r'([+\-]\d{2}:?\d{2}|Z)$', '', val).strip()

def parse_exif_date(date_str):
    """Robustly parse date strings with colon or hyphen separators into a datetime."""
    if not date_str or not isinstance(date_str, str):
        return None
    s = date_str.strip()
    if not s or s.startswith("0000"):
        return None
    m = re.match(r'^(\d{4})[:\-](\d{2})[:\-](\d{2})(?:[ T](\d{2}):(\d{2}):(\d{2}))?', s)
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

def analyze_dates(modify_raw, create_raw, taken_raw):
    """
    Analyze Modify, Created, and Taken dates and identify the oldest one.
    Returns: (new_modify_date_str, date_type, needs_update)
    """
    mod_clean = strip_timezone(modify_raw)
    cre_clean = strip_timezone(create_raw)
    tak_clean = strip_timezone(taken_raw)

    mod_dt = parse_exif_date(mod_clean)
    cre_dt = parse_exif_date(cre_clean)
    tak_dt = parse_exif_date(tak_clean)

    candidates = []
    # Priority when dates are identical: Taken Date > Created Date > Modify Date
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

    # Needs update if modify date is missing, invalid, or newer than oldest
    if mod_dt is None or oldest_dt < mod_dt:
        new_modify_date = oldest_dt.strftime("%Y:%m:%d %H:%M:%S")
        needs_update = True
    else:
        new_modify_date = mod_clean
        needs_update = False

    return new_modify_date, date_type, needs_update

def parse_coordinate_list(val):
    """Safely parse coordinates from int, float, Decimal, str, or lists into Decimal list."""
    if val is None:
        return []
    if isinstance(val, (int, float)):
        return [Decimal(str(val))]
    if isinstance(val, Decimal):
        return [val]
    if isinstance(val, (list, tuple)):
        res = []
        for item in val:
            res.extend(parse_coordinate_list(item))
        return res
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return []
        items = val.split(',')
        res = []
        for x in items:
            x_clean = x.strip()
            if x_clean:
                try:
                    res.append(Decimal(x_clean))
                except Exception:
                    pass
        return res
    return []

def calculate_rectangles(region_x, region_y, region_width, region_height):
    """Convert Picasa normalized center (X, Y, W, H) to WLPG top-left (X, Y, W, H)."""
    combined_rectangle_region = []
    count = min(len(region_x), len(region_y), len(region_width), len(region_height))
    for i in range(count):
        rx_new = region_x[i] - region_width[i] / Decimal(2)
        ry_new = region_y[i] - region_height[i] / Decimal(2)

        rx_new_str = format(rx_new, '.7f').rstrip('0').rstrip('.')
        ry_new_str = format(ry_new, '.7f').rstrip('0').rstrip('.')
        w_str = format(region_width[i], '.7f').rstrip('0').rstrip('.')
        h_str = format(region_height[i], '.7f').rstrip('0').rstrip('.')

        rectangle_region = f"{rx_new_str}, {ry_new_str}, {w_str}, {h_str}"
        combined_rectangle_region.append(rectangle_region)

    return ", ".join(combined_rectangle_region)

def normalize_rectangles_str(val):
    """Normalize WLPG RegionRectangle string for accurate numeric comparison."""
    if not val:
        return ""
    if isinstance(val, (list, tuple)):
        val = ", ".join(str(x) for x in val)
    coords = parse_coordinate_list(val)
    if not coords:
        return ""
    rects = []
    for i in range(0, len(coords) - 3, 4):
        x = format(coords[i], '.7f').rstrip('0').rstrip('.')
        y = format(coords[i+1], '.7f').rstrip('0').rstrip('.')
        w = format(coords[i+2], '.7f').rstrip('0').rstrip('.')
        h = format(coords[i+3], '.7f').rstrip('0').rstrip('.')
        rects.append(f"{x}, {y}, {w}, {h}")
    return ", ".join(rects)

def normalize_names(val):
    """Normalize region names from list or comma-separated string."""
    if not val:
        return ""
    if isinstance(val, (list, tuple)):
        names = [str(x).strip() for x in val if str(x).strip()]
        return ", ".join(names)
    if isinstance(val, str):
        return val.strip()
    return str(val).strip()

def normalize_keywords(val):
    """Normalize keywords from list or comma-separated string."""
    if not val:
        return []
    if isinstance(val, (list, tuple)):
        res = []
        for x in val:
            if isinstance(x, str):
                for part in x.split(","):
                    p = part.strip()
                    if p and p not in res:
                        res.append(p)
            else:
                s = str(x).strip()
                if s and s not in res:
                    res.append(s)
        return res
    if isinstance(val, str):
        res = []
        for part in val.split(","):
            p = part.strip()
            if p and p not in res:
                res.append(p)
        return res
    return []

def get_tag_val(d, tag_name):
    """Extract tag value from dictionary, handling family prefixes (e.g. File:FileModifyDate)."""
    if tag_name in d:
        return d[tag_name]
    suffix = ":" + tag_name
    for k, v in d.items():
        if k.endswith(suffix):
            return v
    t_lower = tag_name.lower()
    for k, v in d.items():
        k_tail = k.split(":")[-1]
        if k_tail.lower() == t_lower:
            return v
    return None

class BatchProcessorThread(QThread):
    progress_signal = pyqtSignal(int, int, str, str)  # (current, total, file_name, status)
    batch_complete_signal = pyqtSignal(int)          # total_processed

    def __init__(self, file_paths):
        super().__init__()
        self.file_paths = file_paths

    def run(self):
        total = len(self.file_paths)
        if total == 0:
            self.batch_complete_signal.emit(0)
            return

        # Use PyExifTool helper if available
        if exiftool:
            try:
                with exiftool.ExifToolHelper(executable=exiftool_path, config_file=config_file_path) as et:
                    for count, file_path in enumerate(self.file_paths, start=1):
                        self.process_single_file_et(et, file_path, count, total)
            except Exception as e:
                print(f"{ansi_red}Error in ExifTool batch: {e}{ansi_reset}")
        else:
            # Fallback to direct subprocess with config
            import subprocess
            for count, file_path in enumerate(self.file_paths, start=1):
                self.process_single_file_subprocess(file_path, count, total)

        print(" ")
        print("Batch Complete")
        print(ansi_white + "Processed", total, "files." + ansi_reset)
        self.batch_complete_signal.emit(total)

    def process_single_file_et(self, et, file_path, count, total):
        file_name = os.path.basename(file_path)
        self.progress_signal.emit(count, total, file_name, "Reading metadata...")

        try:
            meta_list = et.execute_json(
                "-S", "-m",
                "-filemodifydate", "-FileCreateDate", "-DateTimeOriginal",
                "-XMP-mwg-rs:RegionName", "-XMP-MP:RegionPersonDisplayName",
                "-XMP-mwg-rs:RegionAreaX", "-XMP-mwg-rs:RegionAreaY",
                "-XMP-mwg-rs:RegionAreaW", "-XMP-mwg-rs:RegionAreaH",
                "-XMP-MP:RegionRectangle", "-keywords",
                file_path
            )
            d = meta_list[0] if meta_list else {}
        except Exception as e:
            print(f"{ansi_red}Error reading {file_path}: {e}{ansi_reset}")
            return

        # Extract values
        modify_raw = str(get_tag_val(d, "FileModifyDate") or "")
        create_raw = str(get_tag_val(d, "FileCreateDate") or "")
        taken_raw = str(get_tag_val(d, "DateTimeOriginal") or "")

        modify_date = strip_timezone(modify_raw)
        created_date = strip_timezone(create_raw)
        taken_date = strip_timezone(taken_raw)

        region_name = normalize_names(get_tag_val(d, "RegionName"))
        region_display_name = normalize_names(get_tag_val(d, "RegionPersonDisplayName"))

        region_x = parse_coordinate_list(get_tag_val(d, "RegionAreaX"))
        region_y = parse_coordinate_list(get_tag_val(d, "RegionAreaY"))
        region_width = parse_coordinate_list(get_tag_val(d, "RegionAreaW"))
        region_height = parse_coordinate_list(get_tag_val(d, "RegionAreaH"))

        combined_rectangle_region_str = calculate_rectangles(region_x, region_y, region_width, region_height)

        raw_rect = get_tag_val(d, "RegionRectangle")
        current_rectangle_region = normalize_rectangles_str(raw_rect)

        keywords = normalize_keywords(get_tag_val(d, "Keywords"))

        # Analyze dates: identify the oldest valid date
        new_modify_date, date_type, date_needs_update = analyze_dates(modify_raw, create_raw, taken_raw)

        # Keyword update logic: remove CUSTOM_KEYWORD if face tags exist
        keywords_without_custom = [kw for kw in keywords if kw != CUSTOM_KEYWORD]
        sorted_keywords = sorted(keywords_without_custom)
        new_keyword_str = ", ".join(sorted_keywords)
        keyword_needs_update = (CUSTOM_KEYWORD in keywords) and bool(region_display_name or region_name)

        # Console debug output (matching original styling)
        print(ansi_grey + "------------------------------------------------------------ #" + ansi_white + str(count) + ansi_reset)
        print("File:", ansi_grey + file_path + ansi_reset)
        print(" ")
        print("Modif Date:", ansi_navy + modify_date + ansi_reset)
        print("Creat Date:", ansi_navy + created_date + ansi_reset)
        print("Taken Date:", ansi_navy + taken_date + ansi_reset)
        print(" ")
        print("Picasa Name:", ansi_light_blue + region_name + ansi_reset)
        print("WLiveP Name:", ansi_light_blue + region_display_name + ansi_reset)
        print(" ")
        print("OLD Tags:", ansi_light_blue + ", ".join(keywords) + ansi_reset)
        print("New Tags:", ansi_light_blue + new_keyword_str + ansi_reset)
        print(" ")
        print("OLD Region:", ansi_light_blue + current_rectangle_region + ansi_reset)
        print("NEW Region:", ansi_light_blue + combined_rectangle_region_str + ansi_reset)
        print(" ")

        # Check matching condition (no changes needed)
        faces_match = (region_name == region_display_name and combined_rectangle_region_str == current_rectangle_region)
        if faces_match and not date_needs_update and not keyword_needs_update:
            print(ansi_green + "MATCHING" + ansi_reset)
            print(" ")
            self.progress_signal.emit(count, total, file_name, "Matching (no changes needed)")
            return

        cmd_args = ["-overwrite_original"]
        status_descriptions = []
        sync_picasa_to_wlpg = False
        sync_wlpg_to_picasa = False

        # If Picasa empty but WLPG not -> copy WLPG to Picasa
        if not region_name and not combined_rectangle_region_str and region_display_name and current_rectangle_region:
            print(ansi_red + "UPDATED NAME, RECTANGLE from WLPG" + ansi_reset)
            print(" ")
            cmd_args.append("-regioninfo<myregion")
            status_descriptions.append("Updated WLPG to Picasa")
            sync_wlpg_to_picasa = True

        # If Picasa exists and doesn't match WLPG -> copy Picasa to WLPG
        elif (region_name and region_name != region_display_name) or (combined_rectangle_region_str and combined_rectangle_region_str != current_rectangle_region):
            print(ansi_red + "UPDATED NAME, RECTANGLE" + ansi_reset)
            print(" ")
            cmd_args.append("-regioninfomp<myregionmp")
            status_descriptions.append("Updated Picasa to WLPG")
            sync_picasa_to_wlpg = True

        # If date needs update
        if date_needs_update:
            print(ansi_red + "UPDATED DATE" + ansi_reset)
            print(" ")
            print("Date Used:", ansi_navy + date_type + ansi_reset)
            print("New Modify Date:", ansi_navy + new_modify_date + ansi_reset)
            print(" ")
            cmd_args.append(f"-filemodifydate={new_modify_date}")
            status_descriptions.append(f"Date -> {date_type}")
        elif sync_picasa_to_wlpg or sync_wlpg_to_picasa:
            # Preserve existing file modification date if only face tags were converted
            cmd_args.append("-P")

        # If keywords need update
        if keyword_needs_update:
            print(ansi_red + "REMOVED TAG" + ansi_reset)
            print(" ")
            if new_keyword_str:
                cmd_args.extend(["-sep", ", ", f"-keywords={new_keyword_str}"])
            else:
                cmd_args.append("-keywords=")
            status_descriptions.append("Removed NOTAG")

        # Add target file
        cmd_args.append(file_path)

        # Execute update via persistent ExifTool process
        status_text = ", ".join(status_descriptions) if status_descriptions else "Updated"
        self.progress_signal.emit(count, total, file_name, status_text)
        try:
            et.execute(*cmd_args)
        except Exception as e:
            print(f"{ansi_red}Error updating {file_path}: {e}{ansi_reset}")

    def process_single_file_subprocess(self, file_path, count, total):
        """Fallback processing using direct subprocess calls if PyExifTool is unavailable."""
        import subprocess
        file_name = os.path.basename(file_path)
        self.progress_signal.emit(count, total, file_name, "Processing...")

        cmd = [
            exiftool_path, "-config", config_file_path, "-S", "-m",
            "-filemodifydate", "-FileCreateDate", "-DateTimeOriginal",
            "-XMP-mwg-rs:RegionName", "-XMP-MP:RegionPersonDisplayName",
            "-XMP-mwg-rs:RegionAreaX", "-XMP-mwg-rs:RegionAreaY",
            "-XMP-mwg-rs:RegionAreaW", "-XMP-mwg-rs:RegionAreaH",
            "-XMP-MP:RegionRectangle", "-keywords", file_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        lines = result.stdout.splitlines()

        modify_raw = ""
        create_raw = ""
        taken_raw = ""
        keywords = []
        region_name = ""
        region_display_name = ""
        region_x = []
        region_y = []
        region_width = []
        region_height = []
        raw_rect = ""

        for line in lines:
            parts = line.split(":", 1)
            if len(parts) == 2:
                key, value = parts[0].strip(), parts[1].strip()
                if key == "FileModifyDate":
                    modify_raw = value
                elif key == "FileCreateDate":
                    create_raw = value
                elif key == "DateTimeOriginal":
                    taken_raw = value
                elif key == "Keywords":
                    keywords = normalize_keywords(value)
                elif key == "RegionName":
                    region_name = normalize_names(value)
                elif key == "RegionPersonDisplayName":
                    region_display_name = normalize_names(value)
                elif key == "RegionAreaX":
                    region_x = parse_coordinate_list(value)
                elif key == "RegionAreaY":
                    region_y = parse_coordinate_list(value)
                elif key == "RegionAreaW":
                    region_width = parse_coordinate_list(value)
                elif key == "RegionAreaH":
                    region_height = parse_coordinate_list(value)
                elif key == "RegionRectangle":
                    raw_rect = value

        modify_date = strip_timezone(modify_raw)
        created_date = strip_timezone(create_raw)
        taken_date = strip_timezone(taken_raw)

        combined_rectangle_region_str = calculate_rectangles(region_x, region_y, region_width, region_height)
        current_rectangle_region = normalize_rectangles_str(raw_rect)

        new_modify_date, date_type, date_needs_update = analyze_dates(modify_raw, create_raw, taken_raw)

        keywords_without_custom = [kw for kw in keywords if kw != CUSTOM_KEYWORD]
        sorted_keywords = sorted(keywords_without_custom)
        new_keyword_str = ", ".join(sorted_keywords)
        keyword_needs_update = (CUSTOM_KEYWORD in keywords) and bool(region_display_name or region_name)

        print(ansi_grey + "------------------------------------------------------------ #" + ansi_white + str(count) + ansi_reset)
        print("File:", ansi_grey + file_path + ansi_reset)
        print(" ")
        print("Modif Date:", ansi_navy + modify_date + ansi_reset)
        print("Creat Date:", ansi_navy + created_date + ansi_reset)
        print("Taken Date:", ansi_navy + taken_date + ansi_reset)
        print(" ")
        print("Picasa Name:", ansi_light_blue + region_name + ansi_reset)
        print("WLiveP Name:", ansi_light_blue + region_display_name + ansi_reset)
        print(" ")
        print("OLD Tags:", ansi_light_blue + ", ".join(keywords) + ansi_reset)
        print("New Tags:", ansi_light_blue + new_keyword_str + ansi_reset)
        print(" ")
        print("OLD Region:", ansi_light_blue + current_rectangle_region + ansi_reset)
        print("NEW Region:", ansi_light_blue + combined_rectangle_region_str + ansi_reset)
        print(" ")

        faces_match = (region_name == region_display_name and combined_rectangle_region_str == current_rectangle_region)
        if faces_match and not date_needs_update and not keyword_needs_update:
            print(ansi_green + "MATCHING" + ansi_reset)
            print(" ")
            self.progress_signal.emit(count, total, file_name, "Matching (no changes needed)")
            return

        cmd_update = [exiftool_path, "-config", config_file_path, "-overwrite_original"]
        sync_picasa_to_wlpg = False
        sync_wlpg_to_picasa = False

        if not region_name and not combined_rectangle_region_str and region_display_name and current_rectangle_region:
            print(ansi_red + "UPDATED NAME, RECTANGLE from WLPG" + ansi_reset)
            print(" ")
            cmd_update.append("-regioninfo<myregion")
            sync_wlpg_to_picasa = True
        elif (region_name and region_name != region_display_name) or (combined_rectangle_region_str and combined_rectangle_region_str != current_rectangle_region):
            print(ansi_red + "UPDATED NAME, RECTANGLE" + ansi_reset)
            print(" ")
            cmd_update.append("-regioninfomp<myregionmp")
            sync_picasa_to_wlpg = True

        if date_needs_update:
            print(ansi_red + "UPDATED DATE" + ansi_reset)
            print(" ")
            print("Date Used:", ansi_navy + date_type + ansi_reset)
            print("New Modify Date:", ansi_navy + new_modify_date + ansi_reset)
            print(" ")
            cmd_update.append(f"-filemodifydate={new_modify_date}")
        elif sync_picasa_to_wlpg or sync_wlpg_to_picasa:
            cmd_update.append("-P")

        if keyword_needs_update:
            print(ansi_red + "REMOVED TAG" + ansi_reset)
            print(" ")
            if new_keyword_str:
                cmd_update.extend(["-sep", ", ", f"-keywords={new_keyword_str}"])
            else:
                cmd_update.append("-keywords=")

        cmd_update.append(file_path)
        subprocess.run(cmd_update)


class FileDropWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Face Tag & Date Converter")
        self.setGeometry(150, 150, 480, 320)
        self.setMinimumSize(420, 260)

        # Main Layout
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Drop Box Frame/Label
        self.drop_label = QLabel("Drop photos or folders here\n\nPicasa ➔ Windows Gallery Face Tags\nOldest Date (Taken / Created / Modify)", self)
        self.drop_label.setAlignment(ALIGN_CENTER)
        self.drop_label.setStyleSheet("""
            QLabel {
                border: 2px dashed #4A90E2;
                border-radius: 12px;
                background-color: #1E222B;
                color: #DCE3EA;
                font-size: 14px;
                font-weight: 500;
                padding: 20px;
            }
        """)
        layout.addWidget(self.drop_label, stretch=1)

        # Progress Bar (hidden until processing)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #333946;
                border-radius: 6px;
                background-color: #14171E;
                text-align: center;
                color: #FFFFFF;
                font-weight: bold;
                height: 18px;
            }
            QProgressBar::chunk {
                background-color: #4A90E2;
                border-radius: 5px;
            }
        """)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Status Label
        self.status_label = QLabel("Ready for files", self)
        self.status_label.setAlignment(ALIGN_CENTER)
        self.status_label.setStyleSheet("color: #7E8B9B; font-size: 12px;")
        layout.addWidget(self.status_label)

        self.setLayout(layout)
        self.setStyleSheet("background-color: #14171E;")
        self.setAcceptDrops(True)

        self.worker_thread = None

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            if IS_PYQT6:
                event.acceptProposedAction()
            else:
                event.accept()
            self.drop_label.setStyleSheet("""
                QLabel {
                    border: 2px dashed #00E676;
                    border-radius: 12px;
                    background-color: #1F2E28;
                    color: #00E676;
                    font-size: 15px;
                    font-weight: bold;
                    padding: 20px;
                }
            """)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.reset_drop_style()

    def dropEvent(self, event):
        self.reset_drop_style()
        if not event.mimeData().hasUrls():
            event.ignore()
            return

        if IS_PYQT6:
            event.acceptProposedAction()
        else:
            event.accept()

        # Check if already running
        if self.worker_thread and self.worker_thread.isRunning():
            self.status_label.setText("Already processing previous batch, please wait...")
            return

        # Collect dropped files and expand any directories
        file_paths = []
        for url in event.mimeData().urls():
            local_path = url.toLocalFile()
            if os.path.isdir(local_path):
                for root, _, files in os.walk(local_path):
                    for f in files:
                        ext = os.path.splitext(f)[1].lower()
                        if ext in IMAGE_EXTENSIONS:
                            file_paths.append(os.path.join(root, f))
            elif os.path.isfile(local_path):
                file_paths.append(local_path)

        if not file_paths:
            self.status_label.setText("No supported files found.")
            return

        # Prepare UI for processing
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(file_paths))
        self.progress_bar.setValue(0)
        self.status_label.setText(f"Found {len(file_paths)} files. Starting conversion...")

        # Start background worker thread
        self.worker_thread = BatchProcessorThread(file_paths)
        self.worker_thread.progress_signal.connect(self.on_file_progress)
        self.worker_thread.batch_complete_signal.connect(self.on_batch_complete)
        self.worker_thread.start()

    def on_file_progress(self, current, total, file_name, status):
        self.progress_bar.setValue(current)
        self.status_label.setText(f"[{current}/{total}] {file_name}: {status}")

    def on_batch_complete(self, total):
        self.progress_bar.setValue(total)
        self.status_label.setText(f"✓ Complete! Processed {total} files.")
        self.drop_label.setText("Drop photos or folders here\n\nPicasa ➔ Windows Gallery Face Tags\nOldest Date (Taken / Created / Modify)")

    def reset_drop_style(self):
        self.drop_label.setStyleSheet("""
            QLabel {
                border: 2px dashed #4A90E2;
                border-radius: 12px;
                background-color: #1E222B;
                color: #DCE3EA;
                font-size: 14px;
                font-weight: 500;
                padding: 20px;
            }
        """)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = FileDropWindow()
    window.show()
    if IS_PYQT6:
        sys.exit(app.exec())
    else:
        sys.exit(app.exec_())
