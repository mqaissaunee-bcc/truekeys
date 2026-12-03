#!/usr/bin/env python3
"""TrueKeys - show your keystrokes on screen, exactly as typed.

Lowercase stays lowercase, uppercase stays uppercase. Runs on Windows and macOS.
Settings live in truekeys_settings.json (created on first run, reloaded on save).

    pip install pynput
    python truekeys.py

Right-click the overlay for the menu and Settings. Drag it to move it.
"""
import json
import os
import queue
import subprocess
import sys
import time

APP = "TrueKeys"
__version__ = "0.4.0"
if __name__ == "__main__" and "--version" in sys.argv:
    print("%s %s" % (APP, __version__))
    sys.exit(0)

from pynput import keyboard
from pynput.keyboard import Key

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")
FADE_HIDE = IS_MAC or IS_WIN      # hide the overlay by making it invisible, not by moving it away
SETTINGS_NAME = "truekeys_settings.json"

DEFAULTS = {
    "font_family": "",               # "" = Consolas (Windows) / Menlo (Mac)
    "font_size": 40,
    "bold": True,
    "text_color": "#FFFFFF",
    "background_color": "#1E1E1E",
    "opacity": 0.88,                 # 0.2 - 1.0
    "padding": 18,
    "position": "bottom-center",     # top/bottom + left/center/right, or "custom" (set by dragging)
    "margin": 80,                    # distance from the screen edge, in pixels
    "custom_x": None,
    "custom_y": None,
    "custom_anchor": "top",          # "bottom": custom_y is the bottom edge, so lines grow upward
    "clear_after_seconds": 3.0,      # 0 = never clear
    "max_characters": 40,
    "space_symbol": "␣",        # what a typed space looks like; use " " for a plain gap
    "clear_on_enter": True,          # start a fresh line after Enter
    "show_special_keys": True,       # Enter, Backspace, Tab, arrows, F-keys...
    "show_modifier_combos": True,    # Ctrl+C, Cmd+Tab...
    "combo_uppercase": True,         # Ctrl+C (true) or Ctrl+c (false)
    "modifier_style": "auto",        # "auto", "words" (Ctrl+C) or "symbols" (mac-style)
    "pause_hotkey": "ctrl+alt+p",    # hides typing (passwords!); set it in the settings window
    "settings_version": 3,
    "history_lines": 0,              # finished command lines kept above the current one (0 = off)
    "history_seconds": 15.0,         # how long history stays after the last key
    "backspace_erases": True,        # Backspace removes the last character shown, like on the real line
    "auto_hide_passwords": True,     # hide typing after sudo/su/ssh... until Enter
    "menu_bar_icon": True,           # Mac menu bar / Windows tray icon
    "theme": "Dark",                 # one of THEMES below, or "Custom"
    "key_labels": {},                # override any label, e.g. {"enter": "Enter", "backspace": "Bksp"}
}

KEY_LABELS = {
    "enter": "⏎", "backspace": "⌫", "tab": "⇥", "esc": "Esc",
    "delete": "Del", "up": "↑", "down": "↓", "left": "←", "right": "→",
    "page_up": "PgUp", "page_down": "PgDn", "home": "Home", "end": "End",
    "caps_lock": "Caps", "insert": "Ins", "print_screen": "PrtSc", "space": "Space",
    "menu": "Menu", "num_lock": "NumLk", "scroll_lock": "ScrLk", "pause": "Pause",
}
if IS_WIN:
    KEY_LABELS["enter"] = "\u21b5"      # the default Windows fonts have no glyph for U+23CE
MOD_ORDER = ("ctrl", "alt", "shift", "cmd")
MOD_WORDS = {"ctrl": "Ctrl", "alt": "Option" if IS_MAC else "Alt", "shift": "Shift",
             "cmd": "Cmd" if IS_MAC else ("Win" if IS_WIN else "Super")}
MOD_SYMBOLS = {"ctrl": "⌃", "alt": "⌥", "shift": "⇧", "cmd": "⌘"}

# Physical key positions on a Mac (ANSI layout). Needed because holding Option
# changes the character a key produces (Option+P types "π").
MAC_VK = {0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v",
          11: "b", 12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t", 31: "o", 32: "u",
          34: "i", 35: "p", 37: "l", 38: "j", 40: "k", 45: "n", 46: "m",
          18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7", 28: "8", 25: "9", 29: "0"}

# ------------------------------------------------------------------ themes
# Each theme sets text colour, background, opacity and weight. All of them rely on a
# strong light/dark difference rather than on hue, so they stay readable with any form
# of colour-vision deficiency, and all exceed the WCAG "enhanced" 7:1 contrast ratio.
THEMES = [
    {"name": "Dark", "text_color": "#FFFFFF", "background_color": "#1E1E1E", "opacity": 0.88, "bold": True,
     "why": "The usual look for demos: light text on a dark bar stands out over any window."},
    {"name": "Light", "text_color": "#111111", "background_color": "#FFFFFF", "opacity": 0.95, "bold": True,
     "why": "Best for bright rooms and projectors. Reading studies consistently find dark text on a "
            "light background slightly more legible."},
    {"name": "Soft dark", "text_color": "#E6E6E6", "background_color": "#2B2B2B", "opacity": 0.92, "bold": True,
     "why": "Avoids pure white on pure black, which can look fuzzy to viewers with astigmatism."},
    {"name": "Paper", "text_color": "#1A1A1A", "background_color": "#FFF8E7", "opacity": 0.95, "bold": True,
     "why": "Dark text on warm off-white: the legibility of a light theme with less glare."},
    {"name": "High contrast", "text_color": "#FFFF00", "background_color": "#000000", "opacity": 1.0, "bold": True,
     "why": "Maximum contrast and a solid background, for low vision or a washed-out projector."},
    {"name": "Amber", "text_color": "#E69F00", "background_color": "#000000", "opacity": 0.95, "bold": True,
     "why": "Orange from the Okabe-Ito colour-blind-safe palette on black; easy to tell apart "
            "from white terminal text."},
]
THEME_NAMES = [t["name"] for t in THEMES]


def _luminance(color):
    """WCAG relative luminance of a "#RRGGBB" colour."""
    c = color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        v = int(c[i:i + 2], 16) / 255
        out.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def contrast_ratio(fg, bg):
    """WCAG contrast ratio between two "#RRGGBB" colours (1.0 to 21.0); None if not hex."""
    try:
        a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
        return (a + 0.05) / (b + 0.05)
    except (ValueError, IndexError, AttributeError):
        return None


def matching_theme(cfg):
    """Name of the theme whose colours the settings currently use, else "Custom"."""
    fg, bg = str(cfg.get("text_color", "")).upper(), str(cfg.get("background_color", "")).upper()
    for t in THEMES:
        if (t["text_color"], t["background_color"]) == (fg, bg):
            return t["name"]
    return "Custom"


MODIFIER_KEYS = {}
for _name, _mod in (("ctrl", "ctrl"), ("ctrl_l", "ctrl"), ("ctrl_r", "ctrl"),
                    ("alt", "alt"), ("alt_l", "alt"), ("alt_r", "alt"), ("alt_gr", "altgr"),
                    ("shift", "shift"), ("shift_l", "shift"), ("shift_r", "shift"),
                    ("cmd", "cmd"), ("cmd_l", "cmd"), ("cmd_r", "cmd")):
    _k = getattr(Key, _name, None)
    if _k is not None:
        MODIFIER_KEYS.setdefault(_k, _mod)
if IS_MAC:  # on a Mac, right Option is just Option
    MODIFIER_KEYS[Key.alt_r] = "alt"
    if getattr(Key, "alt_gr", None) is not None:
        MODIFIER_KEYS[Key.alt_gr] = "alt"


# ----------------------------------------------------------------- settings
def legacy_settings_paths():
    """Where earlier versions kept settings: beside the app, or in the home folder."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        if IS_MAC and ".app/Contents/MacOS" in base:
            base = os.path.abspath(os.path.join(base, "..", "..", ".."))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return [os.path.join(base, SETTINGS_NAME), os.path.join(os.path.expanduser("~"), SETTINGS_NAME)]


def settings_path():
    """Beside the app if a settings file is kept there (portable: USB drive, or a PC that
    is wiped on restart); otherwise one fixed place per user, so settings survive
    replacing the app with a new build."""
    portable = legacy_settings_paths()[0]
    if os.path.exists(portable):
        return portable
    home = os.path.expanduser("~")
    if IS_MAC:
        folder = os.path.join(home, "Library", "Application Support", APP)
    elif IS_WIN:
        folder = os.path.join(os.environ.get("APPDATA") or home, APP)
    else:
        folder = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), APP.lower())
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        return os.path.join(home, SETTINGS_NAME)
    path = os.path.join(folder, "settings.json")
    if not os.path.exists(path):                     # first run of this version: carry settings over
        for old in legacy_settings_paths()[1:]:
            try:
                if os.path.exists(old):
                    with open(old, "r", encoding="utf-8") as src, open(path, "w", encoding="utf-8") as dst:
                        dst.write(src.read())
                    break
            except OSError:
                pass
    return path


POSITIONS = ["bottom-center", "bottom-left", "bottom-right",
             "top-center", "top-left", "top-right", "custom"]
# key: (kind, lowest, highest). Values outside the range are pulled back into it.
NUMBER_RULES = {
    "font_size": (int, 6, 300), "padding": (int, 0, 200), "margin": (int, 0, 5000),
    "max_characters": (int, 5, 500), "history_lines": (int, 0, 5),
    "opacity": (float, 0.2, 1.0), "clear_after_seconds": (float, 0, 3600),
    "history_seconds": (float, 1, 3600),
}
CHOICE_RULES = {"position": POSITIONS, "custom_anchor": ["top", "bottom"],
                "modifier_style": ["auto", "words", "symbols"]}


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")


def clean_settings(cfg):
    """Make every setting the right kind of value. A settings file can be edited by hand
    (or damaged), and one wrong value must not stop the overlay. Anything unusable goes
    back to its default. Returns the names of the settings that were reset."""
    reset = []
    for key, default in DEFAULTS.items():
        v = cfg.get(key, default)
        ok = True
        if key in NUMBER_RULES:
            kind, low, high = NUMBER_RULES[key]
            if _is_number(v):
                v = min(high, max(low, kind(v)))
            else:
                ok = False
        elif key in CHOICE_RULES:
            ok = v in CHOICE_RULES[key]
        elif key in ("custom_x", "custom_y"):
            if v is not None:
                ok = _is_number(v) and abs(v) < 100000
                v = int(v) if ok else v
        elif key == "key_labels":
            ok = isinstance(v, dict) and all(isinstance(a, str) and isinstance(b, str) and len(b) <= 20
                                             for a, b in v.items())
        elif isinstance(default, bool):
            ok = isinstance(v, bool)
        elif isinstance(default, str):
            ok = isinstance(v, str) and len(v) <= 100
        elif isinstance(default, int):                # settings_version
            ok = _is_number(v)
        if ok:
            cfg[key] = v
        else:
            cfg[key] = dict(default) if isinstance(default, dict) else default
            reset.append(key)
    return reset


def load_settings(path):
    """Returns (settings, error_message_or_None)."""
    cfg = dict(DEFAULTS)
    if not os.path.exists(path):
        save_settings(path, cfg)
        return cfg, None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("settings must be a JSON object")
        cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
        reset = clean_settings(cfg)
        version = data.get("settings_version", 1)
        version = int(version) if _is_number(version) else 1
        if version < 2:
            if cfg.get("pause_hotkey") == "f9":      # old default; F-keys are media keys on a Mac
                cfg["pause_hotkey"] = DEFAULTS["pause_hotkey"]
        if version < 3:
            cfg["history_lines"] = 0                 # history is now off unless switched on
        cfg["settings_version"] = DEFAULTS["settings_version"]
        if "theme" not in data:
            cfg["theme"] = matching_theme(cfg)
        if reset:
            return cfg, "reset to default: " + ", ".join(reset)
        return cfg, None
    except Exception as e:  # bad JSON: keep running on defaults
        return dict(DEFAULTS), "can't read the file, using defaults (%s)" % e


def save_settings(path, cfg):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


# -------------------------------------------------------------- key logic
class Interpreter:
    """Turns raw key events into the text shown on screen. No GUI code here."""

    STALE_SECONDS = 2.5

    def __init__(self, cfg):
        self.cfg = cfg
        self.mods = {}        # modifier name -> time last seen pressed
        self.tokens = []      # [kind, text, count]; kind is "char" or "key"
        self.fresh_line = False
        self.history = []     # finished lines, oldest first
        self.line = ""        # the real characters typed on the current line
        self.masked = False   # True while typing is hidden (password prompt)

    # --- modifiers
    def mod_down(self, mod):
        self.mods[mod] = time.time()

    def mod_up(self, mod):
        self.mods.pop(mod, None)

    def held(self):
        if IS_WIN:
            # Windows repeats held modifiers, so one that has gone quiet is a missed
            # key-up (e.g. after Win+L). Drop it rather than show phantom combos.
            now = time.time()
            for m in [m for m, t in self.mods.items() if now - t > self.STALE_SECONDS]:
                del self.mods[m]
        return set(self.mods)

    # --- helpers
    def _mod_text(self, mods, label):
        style = self.cfg.get("modifier_style", "auto")
        # The Mac modifier symbols are missing from the default Windows fonts.
        symbols = IS_MAC and style in ("symbols", "auto") or (style == "symbols" and not IS_WIN)
        names = [m for m in MOD_ORDER if m in mods]
        if symbols:
            return "".join(MOD_SYMBOLS[m] for m in names) + label
        return "+".join([MOD_WORDS[m] for m in names] + [label])

    @staticmethod
    def _char_of(key, in_combo, alt=False):
        ch = getattr(key, "char", None)
        vk = getattr(key, "vk", None)
        if IS_MAC and in_combo and alt and vk in MAC_VK:
            return MAC_VK[vk]
        if IS_WIN and vk is not None:
            if in_combo and 65 <= vk <= 90:
                return chr(vk).lower()
            if in_combo and 48 <= vk <= 57:
                return chr(vk)
            if ch is None and 96 <= vk <= 105:      # number pad
                return str(vk - 96)
        if not ch:
            return None
        if len(ch) == 1 and ord(ch) < 32:           # Ctrl+letter arrives as a control code
            ch = chr(ord(ch) + 96)
        return ch

    @staticmethod
    def key_name(key, alt=False):
        """Lowercase name used for hotkey matching."""
        if isinstance(key, Key):
            return key.name
        ch = Interpreter._char_of(key, True, alt)
        return ch.lower() if ch and ch.strip() else None

    def hotkey_spec(self, key):
        """The shortcut being pressed right now, e.g. "ctrl+alt+p" (None if not usable)."""
        held = self.held()
        name = self.key_name(key, "alt" in held)
        if not name:
            return None
        return "+".join([m for m in MOD_ORDER if m in held] + [name])

    def pretty_hotkey(self, spec=None):
        spec = str(self.cfg.get("pause_hotkey") or "") if spec is None else spec
        if not spec:
            return "none"
        parts = spec.split("+")
        name = parts[-1]
        label = name.upper() if len(name) == 1 else name.replace("_", " ").title()
        return self._mod_text(set(parts[:-1]), label)

    def is_hotkey(self, key):
        spec = str(self.cfg.get("pause_hotkey") or "").lower().replace(" ", "")
        if not spec:
            return False
        parts = spec.split("+")
        alias = {"control": "ctrl", "option": "alt", "command": "cmd", "win": "cmd", "super": "cmd"}
        want = {alias.get(p, p) for p in parts[:-1]}
        have = {m for m in self.held() if m in MOD_ORDER}
        return self.key_name(key, "alt" in have) == parts[-1] and want == have

    def _add(self, kind, text):
        if kind == "key" and self.tokens and self.tokens[-1][0] == "key" and self.tokens[-1][1] == text:
            self.tokens[-1][2] += 1
        else:
            self.tokens.append([kind, text, 1])
        limit = max(5, int(self.cfg.get("max_characters", 40)))
        while len(self.tokens) > 1 and len(self.render()) > limit:
            self.tokens.pop(0)

    # --- password hiding
    HIDE_FIRST = {"sudo", "su", "ssh", "scp", "sftp", "passwd"}

    @classmethod
    def wants_hiding(cls, line):
        """True if this command line is likely to be followed by a password prompt."""
        words = line.split()
        return bool(words) and (words[0] in cls.HIDE_FIRST or "sudo" in words)

    def _roll_line(self):
        """The current line is finished: move it to history and start a new one."""
        keep = int(self.cfg.get("history_lines", 0) or 0)
        if keep > 0 and self.tokens:
            self.history.append(self.render())
            self.history = self.history[-keep:]
        elif keep <= 0:
            self.history = []
        self.tokens = []
        self.fresh_line = False

    # --- main entry: a non-modifier key went down. Returns True if the display changed.
    def feed(self, key):
        cfg = self.cfg
        held = self.held()
        combo = set() if "altgr" in held else {m for m in ("ctrl", "alt", "cmd") if m in held}
        is_special = isinstance(key, Key)
        if IS_MAC and combo == {"alt"} and not is_special:
            combo = set()                 # Option+key types a real character on a Mac
        shift = {"shift"} if "shift" in held else set()
        name = key.name if is_special else None
        is_enter = name == "enter" and not combo

        raw = None                        # the real character this key types, if any
        if not is_special:
            raw = self._char_of(key, bool(combo), "alt" in combo)
            if raw is None:
                return False
        elif name == "space" and not combo:
            raw = " "

        # While hidden (password prompt) show nothing until Enter, Esc or a shortcut.
        if self.masked:
            if not (is_enter or name == "esc" or combo):
                return True
            self.masked = False
            self.line = ""
            if not combo:
                return True

        # Keep track of the real text of the line, to spot sudo/ssh on Enter.
        finished = None
        if combo:
            self.line = ""
        elif is_enter:
            finished, self.line = self.line, ""
        elif name == "backspace":
            self.line = self.line[:-1]
        elif raw is not None:
            self.line += raw

        # A corrected typo: take the character back off the overlay instead of adding a symbol.
        if (name == "backspace" and not combo and not shift and cfg.get("backspace_erases", True)
                and not self.fresh_line and self.tokens and self.tokens[-1][0] == "char"):
            self.tokens.pop()
            return True

        visible = True
        if raw is not None and not combo:
            kind, text = "char", raw      # exactly as typed: case comes from the OS
            if raw == " ":
                text = str(cfg.get("space_symbol", " ")) or " "
        elif is_special:
            if combo and not cfg.get("show_modifier_combos", True):
                visible = False
            if not combo and not cfg.get("show_special_keys", True):
                visible = False
            labels = dict(KEY_LABELS)
            labels.update(cfg.get("key_labels") or {})
            label = labels.get(name, name.replace("_", " ").title())
            mods = combo | shift
            kind, text = "key", (self._mod_text(mods, label) if mods else label)
        else:
            visible = bool(cfg.get("show_modifier_combos", True))
            ch = raw.upper() if cfg.get("combo_uppercase", True) and len(raw) == 1 else raw
            kind, text = "key", self._mod_text(combo | shift, ch)

        if visible:
            if self.fresh_line:
                self._roll_line()
            self._add(kind, text)
        if is_enter:
            if cfg.get("clear_on_enter", True):
                self.fresh_line = True
            if cfg.get("auto_hide_passwords", True) and self.wants_hiding(finished or ""):
                self.masked = True
        return visible or is_enter

    def clear_line(self):
        """Idle timeout: the current line leaves the screen (a finished one goes to history)."""
        if self.fresh_line:
            self._roll_line()
        self.tokens = []
        self.fresh_line = False

    def clear(self):
        self.tokens = []
        self.history = []
        self.line = ""
        self.masked = False
        self.fresh_line = False

    def render(self):
        out = ""
        for kind, text, count in self.tokens:
            if kind == "key":
                if out and not out.endswith(" "):
                    out += " "
                out += text + ("×%d" % count if count > 1 else "") + " "
            else:
                out += text
        return out.rstrip(" ") if self.tokens and self.tokens[-1][0] == "key" else out


# ------------------------------------------------------------ key listener
def make_listener(on_press, on_release):
    """Create the global key listener. Must be called from the main thread."""
    if IS_MAC:
        try:
            # Read the keyboard layout on the main thread; recent macOS versions
            # crash if a background thread does it (pynput's default behaviour).
            from pynput._util import darwin as _darwin
            from pynput._util.darwin import ListenerMixin
            with _darwin.keycode_context() as ctx:
                layout = ctx

            class MacListener(keyboard.Listener):
                def _run(self):
                    self._context = layout
                    try:
                        ListenerMixin._run(self)
                    finally:
                        self._context = None

            return MacListener(on_press=on_press, on_release=on_release)
        except Exception:
            pass
    return keyboard.Listener(on_press=on_press, on_release=on_release)


# ------------------------------------------------------- menu bar / tray icon
HIDE_LABEL = "Hide typing after sudo, ssh"
MENU_ITEMS = (("Settings…", "settings"), ("Pause", "pause"), (HIDE_LABEL, "toggle_hide"),
              ("Keyboard permission…", "permission"), ("Quit " + APP, "quit"))
INPUT_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"


def mac_keyboard_access(request=False):
    """True/False: may this app see key presses (macOS Input Monitoring)? None if unknown."""
    try:
        import Quartz
        if request:
            Quartz.CGRequestListenEventAccess()      # shows the system prompt the first time
        return bool(Quartz.CGPreflightListenEventAccess())
    except Exception:
        return None


class MacStatusItem:
    """An icon in the Mac menu bar with Settings / Pause / Quit."""

    _target_class = None

    def __init__(self, on_command):
        from AppKit import NSMenu, NSMenuItem, NSStatusBar, NSVariableStatusItemLength
        from Foundation import NSObject
        if MacStatusItem._target_class is None:
            class TrueKeysMenuTarget(NSObject):
                def fire_(self, sender):
                    try:
                        self.callback(str(sender.representedObject()))
                    except Exception:
                        pass
            MacStatusItem._target_class = TrueKeysMenuTarget
        self.target = MacStatusItem._target_class.alloc().init()
        self.target.callback = on_command
        self.item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        self.menu = NSMenu.alloc().init()
        self.entries = {}
        # No action, so macOS shows it greyed out: it is only there to state the version.
        self.menu.addItem_(NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "%s %s" % (APP, __version__), None, ""))
        self.menu.addItem_(NSMenuItem.separatorItem())
        for title, cmd in MENU_ITEMS:
            mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, b"fire:", "")
            mi.setTarget_(self.target)
            mi.setRepresentedObject_(cmd)
            self.menu.addItem_(mi)
            self.entries[cmd] = mi
            if cmd == "toggle_hide":                 # Theme submenu sits under the toggles
                parent = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Theme", None, "")
                sub = NSMenu.alloc().init()
                for name in THEME_NAMES:
                    ti = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(name, b"fire:", "")
                    ti.setTarget_(self.target)
                    ti.setRepresentedObject_("theme:" + name)
                    sub.addItem_(ti)
                    self.entries["theme:" + name] = ti
                parent.setSubmenu_(sub)
                self.menu.addItem_(parent)
        self.item.setMenu_(self.menu)
        self.set_paused(False)

    def set_theme(self, current):
        for name in THEME_NAMES:
            self.entries["theme:" + name].setState_(1 if name == current else 0)

    def set_hide(self, on):
        self.entries["toggle_hide"].setState_(1 if on else 0)

    def set_paused(self, paused):
        self.item.button().setTitle_("⏸ Keys" if paused else "⌨ Keys")
        self.entries["pause"].setTitle_("Resume" if paused else "Pause")

    def click(self, cmd):
        """Trigger a menu entry the way a click would (used by the self-test)."""
        self.target.fire_(self.entries[cmd])

    def remove(self):
        from AppKit import NSStatusBar
        NSStatusBar.systemStatusBar().removeStatusItem_(self.item)


class WinTrayIcon:
    """An icon in the Windows notification area with Settings / Pause / Quit."""

    def __init__(self, on_command):
        import pystray
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 12, 62, 52), radius=8, fill="#1E1E1E", outline="#FFFFFF", width=3)
        for x in (12, 26, 40):
            d.rectangle((x, 22, x + 10, 30), fill="#FFFFFF")
        d.rectangle((16, 38, 48, 44), fill="#FFFFFF")
        self.paused = False
        self.theme = None
        self.hide = True
        self.on_command = on_command

        def theme_item(name):
            return pystray.MenuItem(name, lambda *_: on_command("theme:" + name),
                                    checked=lambda _item: self.theme == name, radio=True)
        items = [pystray.MenuItem("%s %s" % (APP, __version__), None, enabled=False),
                 pystray.Menu.SEPARATOR,
                 pystray.MenuItem("Settings…", lambda *_: on_command("settings"), default=True),
                 pystray.MenuItem(lambda *_: "Resume" if self.paused else "Pause",
                                  lambda *_: on_command("pause")),
                 pystray.MenuItem(HIDE_LABEL, lambda *_: on_command("toggle_hide"),
                                  checked=lambda _item: self.hide),
                 pystray.MenuItem("Theme", pystray.Menu(*[theme_item(n) for n in THEME_NAMES])),
                 pystray.MenuItem("Quit " + APP, lambda *_: on_command("quit"))]
        self.icon = pystray.Icon(APP, img, "%s %s" % (APP, __version__), pystray.Menu(*items))
        self.icon.run_detached()

    def set_paused(self, paused):
        self.paused = paused
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def set_theme(self, current):
        self.theme = current
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def set_hide(self, on):
        self.hide = bool(on)
        try:
            self.icon.update_menu()
        except Exception:
            pass

    def click(self, cmd):
        self.on_command(cmd)

    def remove(self):
        self.icon.stop()


# --------------------------------------------------------------------- GUI
class App:
    OFFSCREEN = "+-20000+-20000"

    def __init__(self):
        import tkinter as tk
        from tkinter import font as tkfont
        self.tk, self.tkfont = tk, tkfont

        self.path = os.environ.get("TRUEKEYS_SETTINGS") or settings_path()
        self.cfg, err = load_settings(self.path)
        self.status = None
        self.status_error = None
        self.mtime = self._mtime()
        self.interp = Interpreter(self.cfg)
        self.events = queue.Queue()
        self.paused = False
        self.last_key = 0.0
        self.notice, self.notice_until = "", 0.0
        self.dragging = None
        self.shown_text = None
        self.next_reload_check = 0.0
        self.settings_win = None
        self.vars = {}
        self._loading = False
        self.recording = False
        self.hotkey_label = None
        self.record_button = None
        self.theme_note = None

        self.root = tk.Tk()
        self.root.title(APP)
        self.visible = False
        self.target_xy = None
        self.forced_moves = 0
        self.root.geometry("1x1+0+60" if FADE_HIDE else self.OFFSCREEN)
        self.root.update_idletasks()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        if FADE_HIDE:
            self.root.attributes("-alpha", 0.0)
        self.hist_label = tk.Label(self.root, text="", anchor="w", justify="left")
        self.label = tk.Label(self.root, text="", anchor="w", justify="left")
        self.apply_style()

        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="%s %s" % (APP, __version__), state="disabled")
        self.menu.add_separator()
        self.menu.add_command(label="Pause / resume", command=self.toggle_pause)
        self.menu.add_command(label="Settings\u2026", command=self.open_settings_window)
        self.theme_var = tk.StringVar(value=self.cfg.get("theme", "Custom"))
        theme_menu = tk.Menu(self.menu, tearoff=0)
        for name in THEME_NAMES:
            theme_menu.add_radiobutton(label=name, value=name, variable=self.theme_var,
                                       command=lambda n=name: self.apply_theme(n))
        self.hide_var = tk.BooleanVar(value=bool(self.cfg.get("auto_hide_passwords", True)))
        self.menu.add_checkbutton(label=HIDE_LABEL, variable=self.hide_var,
                                  command=lambda: self.set_auto_hide(self.hide_var.get()))
        self.menu.add_cascade(label="Theme", menu=theme_menu)
        self.menu.add_command(label="Reset position", command=self.reset_position)
        self.menu.add_separator()
        self.menu.add_command(label="Quit " + APP, command=self.quit)
        for widget in (self.root, self.label, self.hist_label):
            widget.bind("<ButtonPress-1>", self.drag_start)
            widget.bind("<B1-Motion>", self.drag_move)
            widget.bind("<ButtonRelease-1>", self.drag_end)
            for seq in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
                widget.bind(seq, self.show_menu)

        self.quitting = False
        self.tick_errors = 0
        self.permission_checked = False
        self.permission_state = None
        self.start_listener()
        if self.cfg.get("menu_bar_icon", True):
            try:
                command = lambda cmd: self.events.put(("cmd", cmd))   # noqa: E731
                self.status = MacStatusItem(command) if IS_MAC else WinTrayIcon(command) if IS_WIN else None
            except Exception as e:
                self.status_error = repr(e)
        self.theme_changed()

        hot = self.interp.pretty_hotkey() if self.cfg.get("pause_hotkey") else ""
        self.say("Settings: " + err[:90] if err else
                 "%s %s ready · menu: right-click here%s%s" % (
                     APP, __version__, " or the menu bar icon" if self.status and IS_MAC else
                     " or the tray icon" if self.status else "", " · %s pauses" % hot if hot else ""), 5)
        if IS_MAC:
            self.root.after(1200, self.check_mac_permission)
            for cmd in ("tk::mac::ReopenApplication", "tk::mac::ShowPreferences"):
                try:   # clicking the Dock icon, or TrueKeys > Settings, opens the settings window
                    self.root.createcommand(cmd, self.open_settings_window)
                except Exception:
                    pass
            try:
                self.root.createcommand("tk::mac::Quit", self.quit)
            except Exception:
                pass
        self.root.after(20, self.tick)

    # --- settings
    def _mtime(self):
        try:
            return os.path.getmtime(self.path)
        except OSError:
            return 0

    def opacity(self):
        try:
            return min(1.0, max(0.2, float(self.cfg.get("opacity", 0.88))))
        except (TypeError, ValueError):
            return 0.88

    def hide_overlay(self):
        if FADE_HIDE:
            # A window parked off every screen comes back blank on macOS and can fail to
            # come back at all on Windows. So stay on screen, invisible and one pixel big.
            self.root.attributes("-alpha", 0.0)
            self.root.geometry("1x1")
        else:
            self.root.geometry(self.OFFSCREEN)   # nothing left to click on by accident
        self.visible = False

    def apply_style(self):
        c = self.cfg
        family = c.get("font_family") or ("Menlo" if IS_MAC else "Consolas" if IS_WIN else "DejaVu Sans Mono")
        try:
            font = self.tkfont.Font(family=family, size=int(c.get("font_size", 40)),
                                    weight="bold" if c.get("bold", True) else "normal")
            self.font = font     # keep a reference, or Tk discards the font
            small = self.tkfont.Font(family=family, size=max(8, int(int(c.get("font_size", 40)) * 0.6)))
            self.hist_font = small
            fg, bg = c.get("text_color", "#FFFFFF"), c.get("background_color", "#1E1E1E")
            mix = [int(0.6 * a + 0.4 * b) // 256 for a, b in zip(self.root.winfo_rgb(fg), self.root.winfo_rgb(bg))]
            self.hist_label.configure(font=small, fg="#%02x%02x%02x" % tuple(mix), bg=bg,
                                      padx=int(c.get("padding", 18)), pady=int(c.get("padding", 18)) // 4)
            pad = int(c.get("padding", 18))
            self.label.configure(font=font, fg=c.get("text_color", "#FFFFFF"),
                                 bg=c.get("background_color", "#1E1E1E"), padx=pad, pady=pad // 2)
            self.root.configure(bg=c.get("background_color", "#1E1E1E"))
            if self.visible or not FADE_HIDE:
                self.root.attributes("-alpha", self.opacity())
        except Exception:
            self.say("A setting has a bad value - check colors and sizes", 6)
        self.shown_text = None

    def reload_if_changed(self):
        m = self._mtime()
        if m != self.mtime:
            self.mtime = m
            self.cfg, err = load_settings(self.path)
            self.interp.cfg = self.cfg
            self.apply_style()
            self.sync_vars()
            self.theme_changed()
            if err:
                self.say("Settings: " + err[:90], 4)

    def open_settings(self):
        try:
            if IS_WIN:
                os.startfile(self.path)  # noqa
            elif IS_MAC:
                subprocess.Popen(["open", "-t", self.path])
            else:
                subprocess.Popen(["xdg-open", self.path])
        except Exception:
            self.say("Settings are at " + self.path, 8)

    def reset_position(self):
        self.cfg.update(position="bottom-center", custom_x=None, custom_y=None, custom_anchor="top")
        save_settings(self.path, self.cfg)
        self.mtime = self._mtime()
        self.shown_text = None
        self.sync_vars()


    # --- settings window
    def is_portable(self):
        return os.path.abspath(self.path) == os.path.abspath(legacy_settings_paths()[0])

    def set_portable(self, on):
        """Keep the settings file beside the app (on) or in the per-user folder (off)."""
        beside = legacy_settings_paths()[0]
        if on:
            try:
                with open(beside, "w", encoding="utf-8") as f:
                    json.dump(self.cfg, f, indent=2, ensure_ascii=False)
                self.path = beside
            except OSError:
                self.say("Can't write beside the app here, so settings stay where they were", 4)
        else:
            try:
                if os.path.exists(beside):
                    os.remove(beside)
            except OSError:
                pass
            self.path = settings_path()
            save_settings(self.path, self.cfg)
        self.mtime = self._mtime()
        self.sync_vars()

    BOOL_KEYS = ("bold", "clear_on_enter", "show_special_keys", "show_modifier_combos",
                 "combo_uppercase", "auto_hide_passwords", "backspace_erases")
    POSITIONS = POSITIONS
    SPACE_CHOICES = {"␣  (open box)": "␣", "·  (dot)": "·", "blank gap": " "}
    STYLE_CHOICES = {"Automatic": "auto", "Words (Ctrl+C)": "words", "Symbols (⌘C)": "symbols"}

    def preview_text(self):
        i = Interpreter(self.cfg)
        sample = "Hello" + str(self.cfg.get("space_symbol", " ")) + "World"
        return sample + " " + i._mod_text({"ctrl"}, "C" if self.cfg.get("combo_uppercase", True) else "c")

    def preview_history(self):
        n = int(self.cfg.get("history_lines", 0) or 0)
        sp = str(self.cfg.get("space_symbol", " "))
        enter = KEY_LABELS["enter"]
        return "\n".join(["cd%s/var/log %s" % (sp, enter), "ls%s-La %s" % (sp, enter)][-n:]) if n > 0 else ""

    def open_settings_window(self, *_):
        tk = self.tk
        from tkinter import ttk, colorchooser
        if self.settings_win is not None:
            self.bring_forward(self.settings_win)
            return
        win = tk.Toplevel(self.root)
        self.settings_win = win
        win.title(APP + " Settings")
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.close_settings_window)
        outer = ttk.Frame(win, padding=16)
        outer.grid(sticky="nsew")
        left = ttk.Frame(outer)                # two columns, so it fits small screens
        right = ttk.Frame(outer)
        left.grid(row=0, column=0, sticky="n", padx=(0, 28))
        right.grid(row=0, column=1, sticky="n")
        frm = left
        v = self.vars = {}
        row = [0]

        def add(label, widget_factory):
            ttk.Label(frm, text=label).grid(row=row[0], column=0, sticky="w", padx=(0, 12), pady=4)
            w = widget_factory()
            w.grid(row=row[0], column=1, sticky="w", pady=4)
            row[0] += 1
            return w

        head_font = self.tkfont.nametofont("TkDefaultFont").copy()
        head_font.configure(weight="bold")
        win._head_font = head_font          # keep a reference so Tk doesn't drop it

        def heading(text):
            ttk.Label(frm, text=text, font=head_font).grid(
                row=row[0], column=0, columnspan=2, sticky="w", pady=(12 if row[0] else 0, 2))
            row[0] += 1

        def color_button(key):
            def pick():
                chosen = colorchooser.askcolor(color=v[key].get(), parent=win, title="Choose color")[1]
                if chosen:
                    v[key].set(chosen.upper())
            f = ttk.Frame(frm)
            sw = tk.Label(f, width=3, relief="solid", borderwidth=1)
            sw.pack(side="left", padx=(0, 8))
            ttk.Button(f, text="Choose…", command=pick).pack(side="left")
            v[key + "_swatch"] = sw
            return f

        def check(key, text):
            ttk.Checkbutton(frm, text=text, variable=v[key]).grid(
                row=row[0], column=0, columnspan=2, sticky="w", pady=2)
            row[0] += 1

        v["theme"] = tk.StringVar()
        v["portable"] = tk.BooleanVar()
        v["font_family"] = tk.StringVar()
        v["font_size"] = tk.StringVar()
        v["text_color"] = tk.StringVar()
        v["background_color"] = tk.StringVar()
        v["opacity"] = tk.DoubleVar()
        v["position"] = tk.StringVar()
        v["margin"] = tk.StringVar()
        v["clear_after_seconds"] = tk.StringVar()
        v["max_characters"] = tk.StringVar()
        v["space_symbol"] = tk.StringVar()
        v["modifier_style"] = tk.StringVar()
        v["pause_hotkey"] = tk.StringVar()
        v["history_lines"] = tk.StringVar()
        v["history_seconds"] = tk.StringVar()
        for k in self.BOOL_KEYS:
            v[k] = tk.BooleanVar()

        def hotkey_row():
            f = ttk.Frame(frm)
            self.hotkey_label = ttk.Label(f, width=14)
            self.hotkey_label.pack(side="left", padx=(0, 8))
            self.record_button = ttk.Button(f, text="Change…", command=self.start_recording)
            self.record_button.pack(side="left")
            return f

        heading("Appearance")
        add("Theme", lambda: ttk.Combobox(frm, textvariable=v["theme"], values=THEME_NAMES + ["Custom"],
                                          state="readonly", width=16))
        self.theme_note = ttk.Label(frm, foreground="gray", wraplength=330, justify="left")
        self.theme_note.grid(row=row[0], column=0, columnspan=2, sticky="w", pady=(0, 6))
        row[0] += 1
        families = sorted({f for f in self.tkfont.families() if not f.startswith("@")}, key=str.lower)
        add("Font", lambda: ttk.Combobox(frm, textvariable=v["font_family"], values=families, width=26))
        add("Size", lambda: ttk.Spinbox(frm, textvariable=v["font_size"], from_=10, to=200, width=6))
        check("bold", "Bold")
        add("Text color", lambda: color_button("text_color"))
        add("Background", lambda: color_button("background_color"))
        add("Opacity", lambda: ttk.Scale(frm, variable=v["opacity"], from_=0.2, to=1.0, length=180))

        heading("Placement")
        add("Position", lambda: ttk.Combobox(frm, textvariable=v["position"], values=self.POSITIONS,
                                             state="readonly", width=16))
        add("Distance from edge", lambda: ttk.Spinbox(frm, textvariable=v["margin"], from_=0, to=1000,
                                                      increment=10, width=6))
        ttk.Label(frm, text="You can also drag the overlay itself.", foreground="gray").grid(
            row=row[0], column=0, columnspan=2, sticky="w")
        row[0] += 1

        heading("Privacy")
        add("Pause shortcut", hotkey_row)
        check("auto_hide_passwords", "Hide typing after sudo, su, ssh, passwd (until Enter)")

        frm = right
        row[0] = 0
        heading("Behavior")
        add("Clear after (seconds, 0 = never)", lambda: ttk.Spinbox(
            frm, textvariable=v["clear_after_seconds"], from_=0, to=60, increment=0.5, width=6))
        add("Characters kept on screen", lambda: ttk.Spinbox(
            frm, textvariable=v["max_characters"], from_=5, to=200, width=6))
        add("Show a typed space as", lambda: ttk.Combobox(
            frm, textvariable=v["space_symbol"], values=list(self.SPACE_CHOICES), state="readonly", width=16))
        add("Shortcut style", lambda: ttk.Combobox(
            frm, textvariable=v["modifier_style"], values=list(self.STYLE_CHOICES), state="readonly", width=16))
        add("Earlier lines kept on screen (0 = off)", lambda: ttk.Spinbox(
            frm, textvariable=v["history_lines"], from_=0, to=5, width=6))
        add("Keep earlier lines for (seconds)", lambda: ttk.Spinbox(
            frm, textvariable=v["history_seconds"], from_=1, to=600, increment=5, width=6))
        check("clear_on_enter", "Start a fresh line after Enter")
        check("backspace_erases", "Backspace erases the last character shown (no \u232b symbol)")
        check("show_special_keys", "Show special keys (Enter, Backspace, Tab, arrows)")
        check("show_modifier_combos", "Show shortcuts (Ctrl+C, ⌘Tab)")
        check("combo_uppercase", "Capitalize the letter in shortcuts (Ctrl+C, not Ctrl+c)")
        check("portable", "Keep settings beside the app (USB drive, or a PC that resets)")

        ttk.Label(outer, text="%s %s" % (APP, __version__), foreground="gray").grid(
            row=1, column=0, sticky="w", pady=(16, 0))
        btns = ttk.Frame(outer)
        btns.grid(row=1, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(btns, text="Reset to defaults", command=self.reset_defaults).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text="Done", command=self.close_settings_window).pack(side="left")

        self.sync_vars()
        for key, var in v.items():
            if not key.endswith("_swatch"):
                var.trace_add("write", self.on_setting_changed)
        self.shown_text = None
        win.update_idletasks()                 # centre it on the screen and bring it forward
        x = max(0, (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2)
        y = max(0, (win.winfo_screenheight() - win.winfo_reqheight()) // 3)
        win.geometry("+%d+%d" % (x, y))
        self.bring_forward(win)

    def bring_forward(self, win):
        win.deiconify()
        win.lift()
        if IS_MAC:
            try:   # opened from the menu bar, the app may not be the active one
                from AppKit import NSApplication
                NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            except Exception:
                pass
        try:
            win.focus_force()
        except Exception:
            pass

    def start_recording(self):
        """Next key press (with any modifiers held) becomes the pause shortcut."""
        self.recording = True
        if self.record_button is not None:
            self.record_button.configure(text="Press the shortcut… (Esc cancels)")

    def finish_recording(self, key):
        if key == Key.esc:
            spec = None
        else:
            spec = self.interp.hotkey_spec(key)
            if spec is None:
                return                      # not a usable key; keep waiting
        self.recording = False
        if self.record_button is not None:
            self.record_button.configure(text="Change…")
        if spec and "pause_hotkey" in self.vars:
            self.vars["pause_hotkey"].set(spec)

    def close_settings_window(self):
        self.recording = False
        self.hotkey_label = self.record_button = self.theme_note = None
        if self.settings_win is not None:
            self.settings_win.destroy()
        self.settings_win, self.vars = None, {}
        self.shown_text = None

    def sync_vars(self):
        """Copy the current settings into the settings window, if it is open."""
        v, c = self.vars, self.cfg
        if not v:
            return
        self._loading = True
        try:
            v["theme"].set(c.get("theme") if c.get("theme") in THEME_NAMES else "Custom")
            v["portable"].set(self.is_portable())
            self.update_theme_note()
            shown_font = c.get("font_family") or ("Menlo" if IS_MAC else "Consolas" if IS_WIN else "DejaVu Sans Mono")
            v["font_family"].set(shown_font)
            for k in ("font_size", "margin", "clear_after_seconds", "max_characters", "pause_hotkey",
                      "history_lines", "history_seconds"):
                v[k].set(str(c.get(k, DEFAULTS[k]) if c.get(k) is not None else ""))
            if self.hotkey_label is not None:
                self.hotkey_label.configure(text=self.interp.pretty_hotkey())
            for k in self.BOOL_KEYS:
                v[k].set(bool(c.get(k, DEFAULTS[k])))
            for k in ("text_color", "background_color"):
                v[k].set(str(c.get(k, DEFAULTS[k])))
                try:
                    v[k + "_swatch"].configure(bg=v[k].get())
                except Exception:
                    pass
            try:
                v["opacity"].set(float(c.get("opacity", 0.88)))
            except (TypeError, ValueError):
                v["opacity"].set(0.88)
            pos = c.get("position", "bottom-center")
            v["position"].set(pos if pos in self.POSITIONS else "bottom-center")
            space = {val: name for name, val in self.SPACE_CHOICES.items()}
            v["space_symbol"].set(space.get(c.get("space_symbol"), list(self.SPACE_CHOICES)[0]))
            style = {val: name for name, val in self.STYLE_CHOICES.items()}
            v["modifier_style"].set(style.get(c.get("modifier_style"), "Automatic"))
        finally:
            self._loading = False

    def on_setting_changed(self, *_):
        """A control in the settings window changed: apply it live and save."""
        if self._loading or not self.vars:
            return
        v, c = self.vars, self.cfg
        try:
            if bool(v["portable"].get()) != self.is_portable():
                self.set_portable(bool(v["portable"].get()))
                return
        except Exception:
            pass
        picked = v["theme"].get()
        if picked in THEME_NAMES and picked != c.get("theme"):
            self.apply_theme(picked)                 # choosing a theme sets the colours below
            return

        def number(key, cast, low, high):
            try:
                val = cast(v[key].get())
            except Exception:
                return                      # half-typed number: keep the old value
            c[key] = min(high, max(low, val))

        number("font_size", int, 6, 300)
        number("margin", int, 0, 5000)
        number("max_characters", int, 5, 500)
        number("clear_after_seconds", float, 0, 3600)
        number("history_lines", int, 0, 5)
        number("history_seconds", float, 1, 3600)
        try:
            c["opacity"] = round(min(1.0, max(0.2, float(v["opacity"].get()))), 2)
        except Exception:
            pass
        if v["font_family"].get().strip():
            c["font_family"] = v["font_family"].get().strip()
        for k in self.BOOL_KEYS:
            try:
                c[k] = bool(v[k].get())
            except Exception:
                pass
        for k in ("text_color", "background_color"):
            val = v[k].get().strip()
            try:
                self.root.winfo_rgb(val)    # only accept a colour Tk understands
                c[k] = val
                v[k + "_swatch"].configure(bg=val)
            except Exception:
                pass
        pos = v["position"].get()
        if pos != "custom" or c.get("custom_x") is not None:
            c["position"] = pos
        c["space_symbol"] = self.SPACE_CHOICES.get(v["space_symbol"].get(), c.get("space_symbol", " "))
        c["modifier_style"] = self.STYLE_CHOICES.get(v["modifier_style"].get(), "auto")
        c["theme"] = matching_theme(c)               # hand-picked colours show as "Custom"
        if v["theme"].get() != c["theme"]:
            self._loading = True
            v["theme"].set(c["theme"])
            self._loading = False
        self.theme_changed()
        c["pause_hotkey"] = v["pause_hotkey"].get().strip().lower()
        if self.hotkey_label is not None:
            self.hotkey_label.configure(text=self.interp.pretty_hotkey())
        save_settings(self.path, c)
        self.mtime = self._mtime()
        self.apply_style()

    def apply_theme(self, name):
        theme = next((t for t in THEMES if t["name"] == name), None)
        if theme is None:
            return
        self.cfg.update({k: theme[k] for k in ("text_color", "background_color", "opacity", "bold")})
        self.cfg["theme"] = name
        save_settings(self.path, self.cfg)
        self.mtime = self._mtime()
        self.sync_vars()
        self.apply_style()
        self.theme_changed()
        if self.settings_win is None:                # show what it looks like for a moment
            self.say("Theme: " + name, 1.5)

    def set_auto_hide(self, on):
        self.cfg["auto_hide_passwords"] = bool(on)
        save_settings(self.path, self.cfg)
        self.mtime = self._mtime()
        self.sync_vars()
        self.theme_changed()
        self.shown_text = None
        if self.settings_win is None:
            self.say("Typing after sudo and ssh is hidden until Enter" if on
                     else "Showing everything, including what follows sudo", 2.5)

    def theme_changed(self):
        """Keep the menus' check marks and the note in Settings in step with the theme."""
        current = self.cfg.get("theme", "Custom")
        hide = bool(self.cfg.get("auto_hide_passwords", True))
        if not hide:
            self.interp.masked = False
        try:
            self.theme_var.set(current)
            self.hide_var.set(hide)
            if self.status is not None:
                self.status.set_theme(current)
                self.status.set_hide(hide)
        except Exception:
            pass
        self.update_theme_note()

    def update_theme_note(self):
        if self.theme_note is None:
            return
        c = self.cfg
        theme = next((t for t in THEMES if t["name"] == c.get("theme")), None)
        ratio = contrast_ratio(str(c.get("text_color", "")), str(c.get("background_color", "")))
        level = "" if ratio is None else "Contrast %.1f:1 (%s). " % (
            ratio, "excellent" if ratio >= 7 else "adequate for large text" if ratio >= 4.5 else "too low")
        self.theme_note.configure(text=level + (theme["why"] if theme else "Your own colours."))

    def reset_defaults(self):
        self.cfg = dict(DEFAULTS)
        self.interp.cfg = self.cfg
        save_settings(self.path, self.cfg)
        self.mtime = self._mtime()
        self.sync_vars()
        self.apply_style()
        self.theme_changed()

    # --- display
    def say(self, text, seconds):
        self.notice, self.notice_until = text, time.time() + seconds
        self.shown_text = None

    def refresh(self):
        now = time.time()
        hist = ""
        if self.notice and now < self.notice_until:
            text = self.notice
        elif self.paused:
            text = ""                # nothing on screen while paused; the menu bar icon shows it
        else:
            text = self.interp.render()
            hist = "\n".join(self.interp.history)
            if self.interp.masked:
                text = (text + "  " if text else "") + "[hidden until Enter]"
            if not text and not hist and self.settings_win is not None:
                text, hist = self.preview_text(), self.preview_history()
        state = (text, hist)
        if state == self.shown_text or self.dragging:
            return
        self.shown_text = state
        if not text and not hist:
            self.hide_overlay()
            return
        self.hist_label.pack_forget()
        self.label.pack_forget()
        if hist:
            self.hist_label.configure(text=hist)
            self.hist_label.pack(fill="x")
        if text:
            self.label.configure(text=text)
            self.label.pack(fill="x")
        if FADE_HIDE:
            self.root.geometry("")               # back to its natural size
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        c = self.cfg
        m = int(c.get("margin", 80))
        if c.get("position") == "custom" and c.get("custom_x") is not None:
            cx, y = int(c["custom_x"]), int(c.get("custom_y") or 0)
            if c.get("custom_anchor") == "bottom":
                y -= h                            # dragged to the lower half: grow upward
            cx = max(w // 2, min(cx, sw - w // 2))    # and never slide off the screen
            y = max(0, min(y, sh - h))
        else:
            vert, _, horiz = str(c.get("position", "bottom-center")).partition("-")
            cx = m + w // 2 if horiz == "left" else sw - m - w // 2 if horiz == "right" else sw // 2
            y = m if vert == "top" else sh - m - h
        # Raise first, then move, then apply at once. On Windows, raising a window after
        # asking Tk to move it can cancel the move, leaving the overlay where it was.
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.update_idletasks()
        x = cx - w // 2
        self.root.geometry("+%d+%d" % (x, y))
        self.root.update_idletasks()
        self.target_xy = (x, y)
        if IS_WIN and self.window_xy() != (x, y):
            self.force_move(x, y)
        if FADE_HIDE and not self.visible:
            self.root.attributes("-alpha", self.opacity())
        self.visible = True

    def window_xy(self):
        """Where Tk says the overlay is on screen."""
        return self.root.winfo_x(), self.root.winfo_y()

    def force_move(self, x, y):
        """Windows only: move the overlay with the system call when Tk did not."""
        try:
            import ctypes
            SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0004, 0x0010
            ctypes.windll.user32.SetWindowPos(int(self.root.wm_frame(), 16), 0, int(x), int(y), 0, 0,
                                              SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
            self.forced_moves += 1
        except Exception:
            pass

    # --- mouse
    def drag_start(self, e):
        self.dragging = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def drag_move(self, e):
        if self.dragging:
            self.root.geometry("+%d+%d" % (e.x_root - self.dragging[0], e.y_root - self.dragging[1]))

    def drag_end(self, _e):
        if not self.dragging:
            return
        self.dragging = None
        top, height = self.root.winfo_y(), self.root.winfo_height()
        low = top + height / 2 > self.root.winfo_screenheight() / 2
        self.cfg.update(position="custom",
                        custom_x=self.root.winfo_x() + self.root.winfo_width() // 2,
                        custom_y=top + height if low else top,
                        custom_anchor="bottom" if low else "top")
        save_settings(self.path, self.cfg)
        self.mtime = self._mtime()
        self.sync_vars()

    def show_menu(self, e):
        self.dragging = None
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    # --- behaviour
    def toggle_pause(self):
        self.paused = not self.paused
        self.interp.clear()
        self.shown_text = None
        if self.paused:              # a short confirmation, then the overlay gets out of the way
            self.say("⏸ paused · %s resumes" % self.interp.pretty_hotkey(), 2.5)
        else:
            self.say("▶ showing keys again", 1.5)
        if self.status is not None:
            try:
                self.status.set_paused(self.paused)
            except Exception:
                pass

    def run_command(self, cmd):
        if cmd == "settings":
            self.open_settings_window()
        elif cmd == "pause":
            self.toggle_pause()
        elif cmd == "toggle_hide":
            self.set_auto_hide(not self.cfg.get("auto_hide_passwords", True))
        elif cmd.startswith("theme:"):
            self.apply_theme(cmd[6:])
        elif cmd == "permission":
            try:
                subprocess.Popen(["open", INPUT_PANE])
            except Exception:
                pass
        elif cmd == "quit":
            self.quit()
            return True
        return False

    def check_mac_permission(self):
        """Until the first key arrives, keep checking that macOS lets us see the keyboard.
        A new build of the app counts as a new app to macOS: the old entry in Input
        Monitoring stays switched on but no longer applies, and nothing asks again."""
        if self.last_key or self.quitting:
            return
        first = not self.permission_checked
        self.permission_checked = True
        allowed = mac_keyboard_access(request=first)
        self.permission_state = allowed
        if allowed is False and first:
            self.say("TrueKeys can't see the keyboard yet.\n"
                     "System Settings \u203a Privacy & Security \u203a Input Monitoring:\n"
                     "remove TrueKeys with the \u2212 button, add it again, switch it on.", 25)
        if allowed and not self.listener.is_alive():
            self.start_listener()                    # permission arrived: no restart needed
            self.say("Keyboard access granted \u00b7 start typing", 4)
        self.root.after(2000, self.check_mac_permission)

    def start_listener(self):
        self.listener = make_listener(
            lambda k, *a: self.events.put(("down", k)),
            lambda k, *a: self.events.put(("up", k)))
        self.listener.start()

    def tick(self):
        """Runs every 20 ms. Whatever goes wrong inside one pass, the next pass still runs."""
        try:
            if self._tick():
                return                               # quit was chosen
        except Exception:
            self.tick_errors += 1
        if not self.quitting:
            self.root.after(20, self.tick)

    def _tick(self):
        try:
            while True:
                kind, key = self.events.get_nowait()
                if kind == "cmd":
                    if self.run_command(key):
                        return True
                    continue
                if key is None:
                    continue
                mod = MODIFIER_KEYS.get(key)
                if mod:
                    (self.interp.mod_down if kind == "down" else self.interp.mod_up)(mod)
                elif kind == "down":
                    if self.recording:
                        self.finish_recording(key)
                    elif self.interp.is_hotkey(key):
                        self.toggle_pause()
                    elif not self.paused and self.interp.feed(key):
                        self.last_key = time.time()
                        self.notice = ""
        except queue.Empty:
            pass
        now = time.time()
        idle = float(self.cfg.get("clear_after_seconds", 3) or 0)
        if idle > 0 and self.interp.tokens and now - self.last_key > idle:
            self.interp.clear_line()
        if self.interp.history and now - self.last_key > float(self.cfg.get("history_seconds", 15) or 15):
            self.interp.history = []
        if self.notice and now >= self.notice_until:
            self.notice = ""
            self.shown_text = None
        if now >= self.next_reload_check:
            self.next_reload_check = now + 1.0
            self.reload_if_changed()
        self.refresh()
        return False

    def quit(self, *_):
        self.quitting = True
        for stop in (self.listener.stop, getattr(self.status, "remove", None)):
            try:
                if stop:
                    stop()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def selftest(out_dir):
    """Drive the real app with made-up key presses and report what happened.
    Used by the build so every release is exercised on a real Mac and Windows machine."""
    from pynput.keyboard import KeyCode
    os.makedirs(out_dir, exist_ok=True)
    os.environ["TRUEKEYS_SETTINGS"] = os.path.join(out_dir, "selftest_settings.json")
    if os.path.exists(os.environ["TRUEKEYS_SETTINGS"]):
        os.remove(os.environ["TRUEKEYS_SETTINGS"])
    log, failures = [], []

    def note(name, ok, detail=""):
        log.append("%s %s %s" % ("PASS" if ok else "FAIL", name, detail))
        if not ok:
            failures.append(name)

    def finish():
        with open(os.path.join(out_dir, "selftest.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(log + ["SELFTEST " + ("FAILED: " + ", ".join(failures) if failures else "OK")]) + "\n")

    def shot(name):
        path = os.path.join(out_dir, name + ".png")
        try:
            app.root.update()
            if IS_MAC:
                subprocess.run(["screencapture", "-x", path], timeout=20)
            elif IS_WIN:
                from PIL import ImageGrab
                ImageGrab.grab(include_layered_windows=True).save(path)
        except Exception as e:
            log.append("NOTE screenshot %s failed: %r" % (name, e))

    try:
        app = App()
    except Exception:
        import traceback
        log.append(traceback.format_exc())
        failures.append("startup")
        finish()
        return 1
    put = app.events.put

    def typed(text):
        for ch in text:
            put(("down", Key.space if ch == " " else Key.enter if ch == "\n" else KeyCode.from_char(ch)))

    steps = []

    def step(ms, fn):
        steps.append((ms, fn))

    sp = DEFAULTS["space_symbol"]
    step(10, lambda: app.cfg.update(history_lines=2))
    step(300, lambda: note("tk", True, "%s %s, Tk %s, Python %s" % (
        APP, __version__, app.root.tk.eval("info patchlevel"), sys.version.split()[0])))
    step(10, lambda: note("status icon", app.status is not None or not (IS_MAC or IS_WIN), app.status_error or ""))
    if IS_MAC:
        step(1500, lambda: log.append("NOTE keyboard access reported by macOS: %r, listener alive: %r"
                                      % (app.permission_state, app.listener.is_alive())))
    step(10, lambda: typed("ls -La"))
    step(300, lambda: note("true case", app.interp.render() == "ls%s-La" % sp, repr(app.interp.render())))
    step(10, lambda: note("overlay on screen", app.visible and app.root.winfo_width() > 50 and app.root.winfo_x() > -1000,
                          app.root.geometry()))
    step(10, lambda: typed("\nPing Host\n"))
    step(300, lambda: note("history", app.interp.history == ["ls%s-La %s" % (sp, KEY_LABELS["enter"])], repr(app.interp.history)))
    step(300, lambda: shot("1_overlay"))
    step(10, lambda: typed("sudo dnf update\nSecret"))
    step(300, lambda: note("password hidden", app.interp.masked and "Secret" not in repr(app.shown_text), repr(app.shown_text)))
    step(10, lambda: typed("\nok"))
    step(300, lambda: note("unhidden after Enter", not app.interp.masked and app.interp.render() == "ok", repr(app.interp.render())))
    def click(cmd):
        if app.status is not None:
            app.status.click(cmd)
        else:
            put(("cmd", cmd))
    step(10, lambda: click("toggle_hide"))
    step(300, lambda: typed("\nsudo ls\nVisible"))
    step(300, lambda: note("hiding can be switched off", app.cfg["auto_hide_passwords"] is False
                           and not app.interp.masked and app.interp.render() == "Visible", repr(app.shown_text)))
    step(10, lambda: click("toggle_hide"))
    step(300, lambda: note("hiding switched back on", app.cfg["auto_hide_passwords"] is True))
    step(10, lambda: setattr(app, "notice", ""))
    step(10, lambda: put(("cmd", "settings")))
    step(600, lambda: note("settings window", app.settings_win is not None and bool(app.settings_win.winfo_viewable()),
                           "%s state=%s screen=%dx%d" % (app.settings_win.geometry(), app.settings_win.state(),
                                                         app.root.winfo_screenwidth(), app.root.winfo_screenheight())))
    step(10, lambda: note("settings fits screen", app.settings_win.winfo_reqheight() < app.root.winfo_screenheight() - 60,
                          "%dx%d" % (app.settings_win.winfo_reqwidth(), app.settings_win.winfo_reqheight())))
    step(10, lambda: app.vars["font_size"].set("28"))
    step(10, lambda: app.vars["text_color"].set("#FFD400"))
    step(300, lambda: note("settings apply", app.cfg["font_size"] == 28 and app.cfg["text_color"] == "#FFD400"))
    step(10, app.interp.clear)
    step(600, lambda: note("preview shown", bool(app.shown_text and app.shown_text[0].startswith("Hello")), repr(app.shown_text)))
    step(600, lambda: shot("2_settings"))
    step(10, app.close_settings_window)
    step(10, lambda: typed("after"))
    step(500, lambda: placed("placed correctly after settings close"))
    step(10, lambda: shot("3_after_settings"))
    step(10, app.interp.clear)
    step(700, lambda: note("hidden when idle", not app.visible, app.root.geometry()))
    step(10, lambda: typed("Back Again"))
    def placed(name):
        """The overlay must really be where the settings say (bottom-centre by default)."""
        app.root.update_idletasks()
        w, h = app.root.winfo_width(), app.root.winfo_height()
        want = ((app.root.winfo_screenwidth() - w) // 2,
                app.root.winfo_screenheight() - int(app.cfg["margin"]) - h)
        got = app.window_xy()
        note(name, app.visible and w > 50 and abs(got[0] - want[0]) <= 2 and abs(got[1] - want[1]) <= 2,
             "at %r, expected %r, size %dx%d, forced moves %d" % (got, want, w, h, app.forced_moves))
    step(500, lambda: placed("shown again in the right place"))
    step(10, lambda: shot("5_back_from_hidden"))
    if IS_MAC or IS_WIN:
        step(10, lambda: app.status and app.status.click("pause"))
        step(400, lambda: note("menu pause", app.paused or app.status is None))
        step(400, lambda: shot("4_paused"))
        step(2600, lambda: note("pause message goes away", app.paused and not app.visible, repr(app.shown_text)))
        step(10, lambda: app.status and app.status.click("pause"))
        step(400, lambda: note("menu resume", not app.paused))
    def try_theme(name):
        theme = next(t for t in THEMES if t["name"] == name)
        slug = name.lower().replace(" ", "_")

        def switch():
            if app.status is not None:
                app.status.click("theme:" + name)
            else:
                put(("cmd", "theme:" + name))
        step(10, app.interp.clear)
        step(100, switch)
        step(400, lambda: note("theme " + name, app.cfg["theme"] == name
                               and app.cfg["text_color"] == theme["text_color"]
                               and app.label.cget("fg").upper() == theme["text_color"],
                               "contrast %.1f:1" % contrast_ratio(theme["text_color"], theme["background_color"])))
        step(10, lambda: typed("ssh Lab-PC -p 2222"))
        step(400, lambda: shot("theme_" + slug))
    for _name in THEME_NAMES:
        try_theme(_name)
    step(100, lambda: placed("placed correctly after theme switches"))

    def glyphs():                 # every symbol the overlay really uses on this platform
        app.interp.clear()
        i = Interpreter(dict(app.cfg, modifier_style="symbols"))
        keys = " ".join(KEY_LABELS[k] for k in ("enter", "backspace", "tab", "left", "up", "right", "down"))
        app.say("%s %s \u00d73 \u23f8 \u25b6 %s" % (keys, DEFAULTS["space_symbol"],
                                                    i._mod_text({"ctrl", "alt", "shift", "cmd"}, "K")), 3)
    step(10, lambda: app.apply_theme("Dark"))
    step(1700, glyphs)
    step(500, lambda: shot("7_glyphs"))

    def low_custom():
        sh = app.root.winfo_screenheight()
        app.cfg.update(position="custom", custom_x=app.root.winfo_screenwidth() // 2,
                       custom_y=sh - 20, custom_anchor="bottom")
        app.shown_text = None
        typed("one\ntwo\nthree")
    step(10, app.interp.clear)
    step(300, low_custom)
    step(600, lambda: note("custom position stays on screen",
                           app.root.winfo_y() + app.root.winfo_height() <= app.root.winfo_screenheight()
                           and app.root.winfo_height() > 60, app.root.geometry()))
    step(10, lambda: shot("6_custom_low"))
    def bad_settings():           # a hand-edited file with wrong values must not stop the overlay
        with open(app.path, "w", encoding="utf-8") as f:
            f.write('{"max_characters": "abc", "font_size": -5, "opacity": "x", "margin": NaN,'
                    ' "key_labels": [1], "bold": "yes", "position": 7, "settings_version": 3}')
        app.mtime = -1
        app.interp.clear()
    step(10, bad_settings)
    step(1300, lambda: typed("still here"))
    step(400, lambda: note("bad settings are reset, overlay keeps running",
                           app.tick_errors == 0 and app.cfg["max_characters"] == DEFAULTS["max_characters"]
                           and app.cfg["font_size"] == 6 and "still" in app.interp.render(),
                           "errors %d, %r" % (app.tick_errors, app.interp.render())))
    step(10, lambda: note("no errors in the update loop", app.tick_errors == 0, str(app.tick_errors)))
    step(10, lambda: put(("cmd", "quit")))

    def run(i=0):
        if i < len(steps):
            ms, fn = steps[i]

            def go():
                try:
                    fn()
                except Exception as e:
                    note("step %d" % i, False, repr(e))
                run(i + 1)
            app.root.after(ms, go)
    run()
    app.root.after(60000, lambda: (note("timeout", False), app.quit()))
    app.run()
    finish()
    return 1 if failures else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest_out"))
    App().run()
