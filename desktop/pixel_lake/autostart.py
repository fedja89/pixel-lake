import shutil

from gi.repository import GLib

from .settings import CONFIG, write_file

FILE = CONFIG / "autostart" / "pixel-lake.desktop"
GROUP, SWITCH = "Desktop Entry", "X-GNOME-Autostart-enabled"
ENTRY = f"""[{GROUP}]
Type=Application
Name=Pixel Lake
Comment=Animated wallpaper
Exec=pixel-lake
TryExec=pixel-lake
Icon=pixel-lake
OnlyShowIn=X-Cinnamon;
{SWITCH}=true
"""


def available():
    return shutil.which("pixel-lake") is not None


def enabled():
    entry = GLib.KeyFile()

    def says(key, default):
        try:
            return entry.get_boolean(GROUP, key)
        except GLib.Error:
            return default
    try:
        entry.load_from_file(str(FILE), GLib.KeyFileFlags.NONE)
        entry.get_string(GROUP, "Exec")
    except GLib.Error:
        return False
    return not says("Hidden", False) and says(SWITCH, True)


def switch(on):
    if on:
        write_file(FILE, ENTRY)
        return
    try:
        FILE.unlink(missing_ok=True)
    except OSError as problem:
        print(f"{FILE} could not be deleted: {problem}", flush=True)
