import ctypes
import json
import math
import os
import queue
import random
import sys
import threading
import time
import tkinter

import customtkinter as ctk
from pynput import keyboard
from pynput.keyboard import Controller, Key, KeyCode

if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def resource_path(filename):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


APP_NAME = "AutoTyper"
FONT = "Segoe UI"
MONO = "Consolas"
NOTICE_MIN = 0.12
BACKSPACE_MIN = 0.025
PREVIEW_CHARS = 700
DESIGN_W = 640
DESIGN_H = 860
MIN_W = 500
MIN_H_FLOOR = 480
SCALE_MIN = 0.6
SCALE_MAX = 1.5

ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]

SPECIAL_KEY_MAP = {
    Key.esc: "Esc",
    Key.space: "Space",
    Key.enter: "Enter",
    Key.tab: "Tab",
    Key.backspace: "Backspace",
    Key.delete: "Delete",
    Key.insert: "Insert",
    Key.home: "Home",
    Key.end: "End",
    Key.page_up: "PageUp",
    Key.page_down: "PageDown",
    Key.up: "Up",
    Key.down: "Down",
    Key.left: "Left",
    Key.right: "Right",
    Key.caps_lock: "CapsLock",
    Key.num_lock: "NumLock",
    Key.scroll_lock: "ScrollLock",
    Key.print_screen: "PrintScreen",
    Key.pause: "Pause",
    Key.f1: "F1",
    Key.f2: "F2",
    Key.f3: "F3",
    Key.f4: "F4",
    Key.f5: "F5",
    Key.f6: "F6",
    Key.f7: "F7",
    Key.f8: "F8",
    Key.f9: "F9",
    Key.f10: "F10",
    Key.f11: "F11",
    Key.f12: "F12",
}

CTRL_KEYS = {Key.ctrl, Key.ctrl_l, Key.ctrl_r}
SHIFT_KEYS = {Key.shift, Key.shift_l, Key.shift_r}
ALT_KEYS = {Key.alt, Key.alt_l, Key.alt_r, Key.alt_gr}
WIN_KEYS = {Key.cmd, Key.cmd_l, Key.cmd_r}


def _modifier_for_key(key):
    if key in CTRL_KEYS:
        return "Ctrl"
    if key in SHIFT_KEYS:
        return "Shift"
    if key in ALT_KEYS:
        return "Alt"
    if key in WIN_KEYS:
        return "Win"
    return None


def _token_for_key(key):
    if key in SPECIAL_KEY_MAP:
        return SPECIAL_KEY_MAP[key]
    if isinstance(key, KeyCode):
        if key.char and key.char.isprintable() and not key.char.isspace():
            return key.char.upper()
        if key.vk is not None:
            if 65 <= key.vk <= 90:
                return chr(key.vk)
            if 48 <= key.vk <= 57:
                return chr(key.vk)
            if 96 <= key.vk <= 105:
                return f"Num{key.vk - 96}"
    return None


def format_combo(modifiers, main_token):
    order = ["Ctrl", "Shift", "Alt", "Win"]
    mods = [m for m in order if m in modifiers]
    parts = mods + ([main_token] if main_token else [])
    return "+".join(parts)


def parse_hotkey(hotkey_str):
    if not hotkey_str or not isinstance(hotkey_str, str):
        return set(), None
    raw_parts = [p.strip() for p in hotkey_str.split("+") if p.strip()]
    mods = set()
    main = None
    for part in raw_parts:
        low = part.lower()
        if low in ("ctrl", "control"):
            mods.add("Ctrl")
        elif low == "shift":
            mods.add("Shift")
        elif low in ("alt", "altgr"):
            mods.add("Alt")
        elif low in ("win", "windows", "cmd", "super"):
            mods.add("Win")
        else:
            main = part.upper() if len(part) == 1 else part.capitalize()
            if low.startswith("f") and low[1:].isdigit():
                main = low.upper()
            elif low in ("esc", "escape"):
                main = "Esc"
            elif low == "pageup":
                main = "PageUp"
            elif low == "pagedown":
                main = "PageDown"
            elif low == "capslock":
                main = "CapsLock"
            elif low == "numlock":
                main = "NumLock"
            elif low == "scrolllock":
                main = "ScrollLock"
            elif low == "printscreen":
                main = "PrintScreen"
    return mods, main


def _build_neighbors():
    nb = {}
    for r, row in enumerate(ROWS):
        for c, ch in enumerate(row):
            near = set()
            for dc in (-1, 1):
                if 0 <= c + dc < len(row):
                    near.add(row[c + dc])
            if r > 0:
                for cc in (c, c + 1):
                    if 0 <= cc < len(ROWS[r - 1]):
                        near.add(ROWS[r - 1][cc])
            if r < len(ROWS) - 1:
                for cc in (c - 1, c):
                    if 0 <= cc < len(ROWS[r + 1]):
                        near.add(ROWS[r + 1][cc])
            nb[ch] = "".join(sorted(near))
    return nb


NEIGHBORS = _build_neighbors()


class Control:
    def __init__(self):
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()

    def alive(self):
        while self.pause_event.is_set() and not self.stop_event.is_set():
            time.sleep(0.05)
        return not self.stop_event.is_set()

    def wait(self, seconds):
        end = time.monotonic() + max(seconds, 0)
        while True:
            if not self.alive():
                return False
            remaining = end - time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(remaining, 0.05))


class KeyOps:
    def __init__(self):
        self.kb = Controller()

    def _tap(self, key):
        self.kb.press(key)
        self.kb.release(key)

    def type(self, ch):
        if ch == "\n":
            self._tap(Key.enter)
        elif ch == "\t":
            self._tap(Key.tab)
        else:
            try:
                self.kb.type(ch)
            except Exception:
                pass

    def backspace(self):
        self._tap(Key.backspace)


class PreviewOps:
    def __init__(self, ops, q):
        self.ops = ops
        self.q = q

    def type(self, ch):
        self.ops.type(ch)
        self.q.put(("char", ch))

    def backspace(self):
        self.ops.backspace()
        self.q.put(("back", 1))


def make_typo(text, i, late_fix):
    n = len(text)
    ch = text[i]
    low = ch.lower()

    kinds = ["skip"] * 2 + ["double"] * 2
    if low in NEIGHBORS:
        kinds += ["neighbor"] * 5
    if i + 1 < n and text[i + 1].isalpha() and text[i + 1].lower() != low:
        kinds += ["swap"] * 2
    kind = random.choice(kinds)

    consumed = 1
    if kind == "neighbor":
        w = random.choice(NEIGHBORS[low])
        wrong = w.upper() if ch.isupper() else w
    elif kind == "double":
        wrong = ch + ch
    elif kind == "swap":
        wrong = text[i + 1] + ch
        consumed = 2
    else:
        wrong = ""

    k = random.choices([0, 1, 2, 3], [45, 30, 18, 7])[0] if late_fix else 0
    if kind == "skip" and k == 0:
        k = 1
    extras = ""
    j = i + consumed
    while len(extras) < k and j < n and text[j] not in "\n\t":
        extras += text[j]
        j += 1
    if kind == "skip" and not extras:
        return None
    return wrong, consumed, extras


def run_typing(
    text,
    cps,
    typo_pct,
    variation_pct,
    natural,
    late_fix,
    ops,
    ctl,
    progress=None,
    on_fix=None,
):
    base = 1.0 / max(cps, 0.2)
    var = max(0.0, min(variation_pct, 100.0)) / 100.0
    n = len(text)
    bs_delay = max(BACKSPACE_MIN, min(0.07, base * 0.5)) if BACKSPACE_MIN else 0.0

    def delay():
        return base * random.uniform(1 - 0.6 * var, 1 + 0.9 * var)

    def tap(c):
        ops.type(c)
        return ctl.wait(delay())

    def extra_pause(c):
        if not natural:
            return 0.0
        if c in ".!?\n":
            return base * random.uniform(3, 9)
        if c in ",;:":
            return base * random.uniform(1.5, 4)
        if c == " " and random.random() < 0.06:
            return base * random.uniform(3, 8)
        return 0.0

    i = 0
    last_reported = 0
    while i < n:
        if not ctl.alive():
            return False
        ch = text[i]

        if ch.isalpha() and typo_pct > 0 and random.random() * 100 < typo_pct:
            plan = make_typo(text, i, late_fix)
            if plan:
                wrong, consumed, extras = plan
                for c in wrong + extras:
                    if not tap(c):
                        return False
                notice = (
                    max(NOTICE_MIN, min(0.7, base * random.uniform(2, 5)))
                    if NOTICE_MIN
                    else 0.0
                )
                if not ctl.wait(notice):
                    return False
                for _ in range(len(wrong) + len(extras)):
                    ops.backspace()
                    if not ctl.wait(bs_delay):
                        return False
                if on_fix:
                    on_fix()
                if not ctl.wait(bs_delay * 2):
                    return False
                for c in text[i : i + consumed] + extras:
                    if not tap(c):
                        return False
                i += consumed + len(extras)
                if progress and (i - last_reported >= 3 or i >= n):
                    progress(i, n)
                    last_reported = i
                continue

        if not tap(ch):
            return False
        if not ctl.wait(extra_pause(ch)):
            return False
        i += 1
        if progress and (i - last_reported >= 3 or i >= n):
            progress(i, n)
            last_reported = i

    if progress:
        progress(n, n)
    return True


THEMES = {
    "Midnight": dict(
        mode="dark",
        bg="#0f1115",
        panel="#181b22",
        input="#11131a",
        border="#2a2f3a",
        text="#e8eaf0",
        muted="#8b93a7",
        accent="#5b8cff",
        accent_hover="#4a77e6",
        accent_text="#ffffff",
        danger="#e5484d",
        danger_hover="#c93b40",
    ),
    "Daylight": dict(
        mode="light",
        bg="#f3f5f9",
        panel="#ffffff",
        input="#f0f2f7",
        border="#d6dbe6",
        text="#1b2130",
        muted="#6a7387",
        accent="#3b6cf6",
        accent_hover="#2f58d1",
        accent_text="#ffffff",
        danger="#e5484d",
        danger_hover="#c93b40",
    ),
    "Neon": dict(
        mode="dark",
        bg="#0a0014",
        panel="#150024",
        input="#0e001a",
        border="#3a0a66",
        text="#f4e9ff",
        muted="#a77fd6",
        accent="#ff2bd6",
        accent_hover="#d41db1",
        accent_text="#ffffff",
        danger="#ff4d4d",
        danger_hover="#d63a3a",
    ),
    "Ocean": dict(
        mode="dark",
        bg="#06141f",
        panel="#0c2233",
        input="#08192a",
        border="#17405c",
        text="#e3f4ff",
        muted="#7fb0cc",
        accent="#00b4d8",
        accent_hover="#0096b5",
        accent_text="#00131c",
        danger="#ff5d5d",
        danger_hover="#d94a4a",
    ),
    "Sunset": dict(
        mode="dark",
        bg="#1c1017",
        panel="#2a1822",
        input="#20111a",
        border="#4d2a3a",
        text="#fff1e8",
        muted="#d19a8a",
        accent="#ff7a45",
        accent_hover="#e8612c",
        accent_text="#1c0f08",
        danger="#e5484d",
        danger_hover="#c93b40",
    ),
    "Forest": dict(
        mode="dark",
        bg="#0e1a14",
        panel="#15271e",
        input="#0f1f17",
        border="#25422f",
        text="#e6f5ea",
        muted="#8fb89c",
        accent="#3ddc84",
        accent_hover="#2cc272",
        accent_text="#07140d",
        danger="#e5484d",
        danger_hover="#c93b40",
    ),
    "Candy": dict(
        mode="light",
        bg="#fff0f7",
        panel="#ffffff",
        input="#ffe6f1",
        border="#ffc2dd",
        text="#3a1530",
        muted="#a8688f",
        accent="#ff4f9a",
        accent_hover="#e63d86",
        accent_text="#ffffff",
        danger="#d6336c",
        danger_hover="#b52a5a",
    ),
    "Dracula": dict(
        mode="dark",
        bg="#282a36",
        panel="#343746",
        input="#21222c",
        border="#44475a",
        text="#f8f8f2",
        muted="#9aa0b8",
        accent="#bd93f9",
        accent_hover="#a57be6",
        accent_text="#1b1b24",
        danger="#ff5555",
        danger_hover="#d94444",
    ),
    "Hacker": dict(
        mode="dark",
        bg="#000000",
        panel="#0a0f0a",
        input="#000000",
        border="#134d13",
        text="#33ff33",
        muted="#1fa31f",
        accent="#33ff33",
        accent_hover="#22cc22",
        accent_text="#000000",
        danger="#ff3333",
        danger_hover="#cc2222",
    ),
    "Cyber": dict(
        mode="dark",
        bg="#0b0b10",
        panel="#15151d",
        input="#0e0e14",
        border="#2d2d3a",
        text="#f5f5ff",
        muted="#8f8fa8",
        accent="#fcee0a",
        accent_hover="#d9cc08",
        accent_text="#000000",
        danger="#ff2e63",
        danger_hover="#d62552",
    ),
    "Lava": dict(
        mode="dark",
        bg="#150808",
        panel="#241010",
        input="#1a0a0a",
        border="#4a1c1c",
        text="#ffeceb",
        muted="#d08a85",
        accent="#ff3b30",
        accent_hover="#d92d24",
        accent_text="#ffffff",
        danger="#ffb020",
        danger_hover="#d99318",
    ),
    "Aurora": dict(
        mode="dark",
        bg="#0a1020",
        panel="#121a30",
        input="#0c1326",
        border="#26345c",
        text="#e8f0ff",
        muted="#8aa0d0",
        accent="#7cf7c3",
        accent_hover="#5fdcab",
        accent_text="#04140e",
        danger="#ff6b9a",
        danger_hover="#d9557f",
    ),
}

PRESETS = [
    ("Careful", 6, 2, 25),
    ("Casual", 10, 4, 35),
    ("Fast", 18, 6, 45),
    ("Chaos", 28, 15, 70),
]

DEFAULTS = dict(
    theme="Midnight",
    speed=10.0,
    typo=4.0,
    variation=35.0,
    delay=3,
    natural=True,
    late_fix=True,
    topmost=False,
    opacity=100,
    scale=100,
    start_hotkey="F8",
    pause_hotkey="F9",
    stop_hotkey="Esc",
)

LIMITS = dict(
    speed=(0.5, 200),
    typo=(0, 100),
    variation=(0, 100),
    delay=(0, 60),
    opacity=(40, 100),
    scale=(60, 150),
)


def sanitize_settings(raw):
    out = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return out
    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        val = raw[key]
        if key in LIMITS:
            try:
                num = float(val)
            except (TypeError, ValueError, OverflowError):
                continue
            if num != num:
                continue
            lo, hi = LIMITS[key]
            num = min(max(num, lo), hi)
            out[key] = int(round(num)) if isinstance(default, int) else num
        elif isinstance(default, bool):
            if isinstance(val, bool):
                out[key] = val
        elif isinstance(default, str):
            if isinstance(val, str):
                out[key] = val
    return out


def settings_path():
    base = os.getenv("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    folder = os.path.join(base, APP_NAME)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "settings.json")


def load_settings():
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(data):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def fmt_time(seconds):
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    m, s = divmod(seconds, 60)
    if m < 60:
        return f"{m}m {s:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", ctypes.c_ulong),
    ]


def work_area(widget=None):
    if sys.platform == "win32":
        try:
            user32 = ctypes.windll.user32
            user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            user32.MonitorFromWindow.restype = ctypes.c_void_p
            user32.MonitorFromPoint.argtypes = [_POINT, ctypes.c_ulong]
            user32.MonitorFromPoint.restype = ctypes.c_void_p
            user32.GetMonitorInfoW.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_MONITORINFO),
            ]
            user32.GetMonitorInfoW.restype = ctypes.c_int
            hmon = None
            if widget is not None:
                hwnd = user32.GetParent(widget.winfo_id()) or widget.winfo_id()
                hmon = user32.MonitorFromWindow(hwnd, 2)
            if not hmon:
                hmon = user32.MonitorFromPoint(_POINT(0, 0), 1)
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(_MONITORINFO)
            if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                r = info.rcWork
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    if widget is not None:
        return (
            0,
            0,
            int(widget.winfo_screenwidth()),
            max(300, int(widget.winfo_screenheight()) - 48),
        )
    return None


def fit_geometry(area, scale, want_w, want_h, title_px, margin):
    left, top, right, bottom = area
    avail_w = max(300, right - left - 2 * margin)
    avail_h = max(300, bottom - top - 2 * margin - title_px)
    w_phys = min(want_w * scale, avail_w)
    h_phys = min(want_h * scale, avail_h)
    x = left + int((right - left - w_phys) // 2)
    y = top + max(margin, int((bottom - top - h_phys - title_px) // 2))
    return int(w_phys / scale), int(h_phys / scale), x, y


def clamp_position(area, x, y, outer_w, outer_h):
    left, top, right, bottom = area
    x = min(max(x, left), max(left, right - outer_w))
    y = min(max(y, top), max(top, bottom - outer_h))
    return int(x), int(y)


def fit_factor(factor, need_w, need_h, dpi, usable_w, usable_h, floor=SCALE_MIN):
    limit = min(usable_w / (need_w * dpi), usable_h / (need_h * dpi)) * 0.98
    return max(floor, min(factor, limit))


class LinkedControl:
    def __init__(
        self,
        app,
        parent,
        label,
        lo,
        hi,
        default,
        decimals,
        unit,
        hard_min=None,
        hard_max=None,
        on_change=None,
        on_done=None,
        pady=3,
    ):
        self.lo, self.hi = lo, hi
        self.hard_lo = lo if hard_min is None else hard_min
        self.hard_hi = hi if hard_max is None else hard_max
        self.decimals = decimals
        self.on_change = on_change
        self.on_done = on_done
        self.app = app
        self.value = float(default)

        self.row = ctk.CTkFrame(parent, fg_color="transparent")
        self.row.pack(fill="x", padx=14, pady=pady)
        row = self.row
        row.grid_columnconfigure(1, weight=1)

        self.label = app.reg(
            ctk.CTkLabel(row, text=label, width=120, anchor="w"), text_color="text"
        )
        self.label.grid(row=0, column=0, sticky="w")

        self.slider = app.reg(
            ctk.CTkSlider(row, from_=lo, to=hi, command=self._slide),
            fg_color="border",
            progress_color="accent",
            button_color="accent",
            button_hover_color="accent_hover",
        )
        self.slider.grid(row=0, column=1, sticky="ew", padx=10)
        if on_done:
            try:
                self.slider.bind("<ButtonRelease-1>", lambda e: self.on_done(), add="+")
            except Exception:
                pass

        self.entry = app.reg(
            ctk.CTkEntry(row, width=62, justify="center"),
            fg_color="input",
            border_color="border",
            text_color="text",
        )
        self.entry.grid(row=0, column=2)
        self.entry.bind("<Return>", self._commit)
        self.entry.bind("<FocusOut>", self._commit)

        self.unit = app.reg(
            ctk.CTkLabel(row, text=unit, width=32, anchor="w"), text_color="muted"
        )
        self.unit.grid(row=0, column=3, padx=(6, 0))

        self.slider.set(min(max(self.value, lo), hi))
        self._show()

    def _show(self):
        self.entry.delete(0, "end")
        self.entry.insert(0, f"{self.value:.{self.decimals}f}")

    def _slide(self, v):
        self.value = round(float(v), self.decimals)
        self._show()
        self.app.schedule_save()
        if self.on_change:
            self.on_change()

    def _commit(self, _event=None):
        try:
            v = float(self.entry.get().strip().replace(",", "."))
        except ValueError:
            self._show()
            return
        self.set(v)
        if self.on_done:
            self.on_done()

    def set_silent(self, v):
        v = min(max(float(v), self.hard_lo), self.hard_hi)
        self.value = round(v, self.decimals)
        self.slider.set(min(max(self.value, self.lo), self.hi))
        self._show()

    def set(self, v):
        self.set_silent(v)
        self.app.schedule_save()
        if self.on_change:
            self.on_change()


class App(ctk.CTk):
    def __init__(self):
        self.settings = sanitize_settings(load_settings())
        try:
            factor = max(
                SCALE_MIN, min(SCALE_MAX, float(self.settings["scale"]) / 100.0)
            )
        except Exception:
            factor = 1.0
        self.factor = factor
        ctk.set_widget_scaling(factor)
        ctk.set_window_scaling(factor)
        super().__init__()
        self._revealed = False
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass
        ctk.set_appearance_mode("dark")
        self._mode = "dark"
        self.scale_job = None
        self.save_job = None
        self.last_saved = None
        self.reset_armed = False
        self.reset_job = None
        self.compact = False
        self._hicon_sm = None
        self._hicon_bg = None
        if self.settings["theme"] not in THEMES:
            self.settings["theme"] = "Midnight"
        self.theme = self.settings["theme"]

        self.hotkeys = {
            "start": self._clean_hotkey_default("start_hotkey", "F8"),
            "pause": self._clean_hotkey_default("pause_hotkey", "F9"),
            "stop": self._clean_hotkey_default("stop_hotkey", "Esc"),
        }
        self.recording_action = None
        self.held_modifiers = set()
        self.recorded_main = None
        self.hotkey_badges = {}
        self.hotkey_set_btns = {}

        self.themed = []
        self.q = queue.Queue()
        self.ctl = None
        self.running = False
        self.listener = None
        self.chip_state = "READY"
        self.pulse = False
        self.preview_ops = []
        self.preview_len = 0
        self.progress_target = 0.0
        self.progress_shown = 0.0
        self.stats_at = 0.0
        self.t_start = None
        self.paused_total = 0.0
        self.pause_started = None
        self.fixes = 0
        self.typed_i = 0
        self.typed_n = 0
        self.current_tab = "Typer"
        self.current_sub = "Appearance"

        self.title(APP_NAME)
        self.resizable(True, True)
        self.reg(self, fg_color="bg")

        try:
            self._build()
            self._refresh_hotkey_labels()
            self.apply_theme(self.theme)
            self._apply_topmost()
            self._refresh_info()
            self._layout_window(initial=True)
            self._install_icon()
            self.protocol("WM_DELETE_WINDOW", self._on_close)
            self._start_hotkeys()
            self.after(33, self._poll)
            self.after(500, self._pulse_loop)
            self.after(350, self._post_layout)
        except Exception:
            self._reveal()
            raise

    def _clean_hotkey_default(self, key_name, fallback):
        val = self.settings.get(key_name, fallback)
        mods, main = parse_hotkey(val)
        formatted = format_combo(mods, main)
        return formatted if main else fallback

    def _set_factor(self, factor):
        self.factor = factor
        ctk.set_widget_scaling(factor)
        ctk.set_window_scaling(factor)

    def _window_scale(self):
        try:
            return max(0.5, float(self._get_window_scaling()))
        except Exception:
            return 1.0

    def _measure(self):
        self.update_idletasks()
        s = self._window_scale()
        need_w = self.root_frame.winfo_reqwidth() + int(32 * s)
        need_h = self.root_frame.winfo_reqheight() + int(24 * s)
        return max(need_w, int(MIN_W * s)), max(need_h, int(MIN_H_FLOOR * s)), s

    def _move_to(self, x, y):
        try:
            tkinter.Wm.wm_geometry(self, f"+{int(x)}+{int(y)}")
        except Exception:
            pass

    def _set_compact(self, flag):
        if flag == self.compact:
            return
        self.compact = flag
        if flag:
            self.subtitle.pack_forget()
            self.presets_row.pack_forget()
            self.wpm_lbl.pack_forget()
        else:
            self.subtitle.pack(anchor="w")
            self.presets_row.pack(
                fill="x", padx=14, pady=(10, 2), before=self.speed.row
            )
            self.wpm_lbl.pack(fill="x", padx=14, pady=(0, 8))

    def _layout_window(self, initial):
        area = work_area(self)
        if not area:
            return
        s = self._window_scale()
        dpi = s / self.factor
        title_px = int(40 * dpi)
        margin = int(12 * dpi)
        usable_w = area[2] - area[0] - 2 * margin
        usable_h = area[3] - area[1] - 2 * margin - title_px

        self._set_compact(False)
        need_w, need_h, s = self._measure()
        if need_h > usable_h:
            self._set_compact(True)
            need_w, need_h, s = self._measure()
        if need_h > usable_h or need_w > usable_w:
            fitted = fit_factor(
                self.factor, need_w / s, need_h / s, dpi, usable_w, usable_h
            )
            if fitted < self.factor - 0.004:
                self._set_factor(fitted)
                self.scale.set_silent(round(fitted * 100))
                need_w, need_h, s = self._measure()

        min_w = max(1, min(int(math.ceil(need_w / s)), int(usable_w / s)))
        min_h = max(1, min(int(math.ceil(need_h / s)), int(usable_h / s)))
        self.minsize(min_w, min_h)

        if initial:
            w, h, x, y = fit_geometry(
                area, s, max(DESIGN_W, min_w), max(DESIGN_H, min_h), title_px, margin
            )
            self.geometry(f"{w}x{h}")
            self._move_to(x, y)
        else:
            self.after(1200, self._ensure_on_screen)

    def _ensure_on_screen(self):
        try:
            self.update_idletasks()
            area = work_area(self)
            if not area:
                return
            s = self._window_scale()
            side = max(0, self.winfo_rootx() - self.winfo_x())
            top = max(0, self.winfo_rooty() - self.winfo_y())
            avail_w = area[2] - area[0]
            avail_h = area[3] - area[1]
            outer_w = self.winfo_width() + 2 * side
            outer_h = self.winfo_height() + top + side
            if outer_w > avail_w or outer_h > avail_h:
                w = min(self.winfo_width(), avail_w - 2 * side)
                h = min(self.winfo_height(), avail_h - top - side)
                self.geometry(f"{int(w / s)}x{int(h / s)}")
                self.update_idletasks()
                outer_w = self.winfo_width() + 2 * side
                outer_h = self.winfo_height() + top + side
            x, y = clamp_position(
                area, self.winfo_x(), self.winfo_y(), outer_w, outer_h
            )
            if (x, y) != (self.winfo_x(), self.winfo_y()):
                self._move_to(x, y)
        except Exception:
            pass

    def _post_layout(self):
        self._ensure_on_screen()
        self._reveal()

    def _reveal(self):
        self._revealed = True
        try:
            self._apply_opacity()
        except Exception:
            try:
                self.attributes("-alpha", 1.0)
            except Exception:
                pass

    def _install_icon(self):
        icon_ico = resource_path("icon.ico")
        if sys.platform != "win32" or not os.path.exists(icon_ico):
            return

        def apply():
            try:
                user32 = ctypes.windll.user32
                self.update_idletasks()
                hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
                sm_w = user32.GetSystemMetrics(49)
                sm_h = user32.GetSystemMetrics(50)
                bg_w = user32.GetSystemMetrics(11)
                bg_h = user32.GetSystemMetrics(12)
                hicon_sm = user32.LoadImageW(None, icon_ico, 1, sm_w, sm_h, 0x10)
                hicon_bg = user32.LoadImageW(None, icon_ico, 1, bg_w, bg_h, 0x10)
                if hicon_sm:
                    user32.SendMessageW(hwnd, 0x0080, 0, hicon_sm)
                    if self._hicon_sm:
                        user32.DestroyIcon(self._hicon_sm)
                    self._hicon_sm = hicon_sm
                if hicon_bg:
                    user32.SendMessageW(hwnd, 0x0080, 1, hicon_bg)
                    if self._hicon_bg:
                        user32.DestroyIcon(self._hicon_bg)
                    self._hicon_bg = hicon_bg
            except Exception:
                try:
                    self.iconbitmap(icon_ico)
                except Exception:
                    pass

        apply()
        self.after(300, apply)

    def reg(self, widget, **opts):
        self.themed.append((widget, opts))
        return widget

    def card(self, parent):
        return self.reg(ctk.CTkFrame(parent, corner_radius=14), fg_color="panel")

    def apply_theme(self, name):
        t = THEMES[name]
        if t["mode"] != self._mode:
            self._mode = t["mode"]
            ctk.set_appearance_mode(t["mode"])
        for widget, opts in self.themed:
            for option, key in opts.items():
                try:
                    widget.configure(**{option: t[key]})
                except Exception:
                    pass
        self._style_tabs()
        self._style_subtabs()
        self._style_theme_buttons()
        self._style_hotkey_buttons()
        self._update_chip()

    def set_theme(self, name):
        self.theme = name
        self.apply_theme(name)
        self.save()

    def _stack_frame(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="both", expand=True)
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        return frame

    def _stacked_page(self, stack):
        page = ctk.CTkFrame(stack, fg_color="transparent")
        page.grid(row=0, column=0, sticky="nsew")
        return page

    def _build(self):
        root = ctk.CTkFrame(self, fg_color="transparent")
        root.pack(fill="both", expand=True, padx=16, pady=12)
        self.root_frame = root

        head = ctk.CTkFrame(root, fg_color="transparent")
        head.pack(fill="x")
        left = ctk.CTkFrame(head, fg_color="transparent")
        left.pack(side="left")
        self.reg(
            ctk.CTkLabel(
                left,
                text="AutoTyper",
                font=ctk.CTkFont(family=FONT, size=26, weight="bold"),
            ),
            text_color="text",
        ).pack(anchor="w")
        self.subtitle = self.reg(
            ctk.CTkLabel(
                left, text="Paste. Click any text box. Watch it type like a human."
            ),
            text_color="muted",
        )
        self.subtitle.pack(anchor="w")
        self.chip = self.reg(
            ctk.CTkLabel(
                head,
                text="●  READY",
                corner_radius=14,
                width=112,
                height=30,
                font=ctk.CTkFont(family=FONT, size=12, weight="bold"),
            ),
            fg_color="panel",
        )
        self.chip.pack(side="right", anchor="n")

        self.reg(ctk.CTkFrame(root, height=3, corner_radius=2), fg_color="accent").pack(
            fill="x", pady=(8, 8)
        )

        tabbar = ctk.CTkFrame(root, fg_color="transparent")
        tabbar.pack(fill="x", pady=(0, 8))
        self.tab_btns = {}
        for name in ("Typer", "Settings", "Credits"):
            b = ctk.CTkButton(
                tabbar,
                text=name,
                width=104,
                height=32,
                corner_radius=10,
                font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
                command=lambda n=name: self.show_tab(n),
            )
            b.pack(side="left", padx=(0, 8))
            self.tab_btns[name] = b

        stack = self._stack_frame(root)
        self.pages = {name: self._stacked_page(stack) for name in ("Typer", "Settings", "Credits")}
        self._build_typer(self.pages["Typer"])
        self._build_settings(self.pages["Settings"])
        self._build_credits(self.pages["Credits"])
        self.pages["Typer"].tkraise()

    def _build_typer(self, p):
        s = self.settings

        bottom = ctk.CTkFrame(p, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", pady=(6, 0))
        body = ctk.CTkFrame(p, fg_color="transparent")
        body.pack(side="top", fill="both", expand=True)

        ctrl = self.card(body)
        ctrl.pack(side="bottom", fill="x")
        card = self.card(body)
        card.pack(side="top", fill="both", expand=True, pady=(0, 8))

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(10, 4))
        self.card_title = self.reg(
            ctk.CTkLabel(
                top,
                text="Text to type",
                font=ctk.CTkFont(family=FONT, size=15, weight="bold"),
            ),
            text_color="text",
        )
        self.card_title.pack(side="left")
        for label, cmd in (("Clear", self.clear_text), ("Paste", self.paste_text)):
            self.reg(
                ctk.CTkButton(
                    top, text=label, width=62, height=24, corner_radius=8, command=cmd
                ),
                fg_color="border",
                hover_color="input",
                text_color="text",
            ).pack(side="right", padx=(6, 0))
        self.count_lbl = self.reg(ctk.CTkLabel(top, text=""), text_color="muted")
        self.count_lbl.pack(side="right", padx=10)

        holder = ctk.CTkFrame(card, fg_color="transparent")
        holder.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        holder.grid_rowconfigure(0, weight=1)
        holder.grid_columnconfigure(0, weight=1)

        self.textbox = self.reg(
            ctk.CTkTextbox(
                holder,
                height=130,
                corner_radius=12,
                border_width=1,
                wrap="word",
                font=ctk.CTkFont(family=FONT, size=13),
            ),
            fg_color="input",
            text_color="text",
            border_color="border",
            scrollbar_button_color="border",
            scrollbar_button_hover_color="muted",
        )
        self.textbox.grid(row=0, column=0, sticky="nsew")
        self.textbox.bind("<KeyRelease>", lambda e: self._refresh_info())
        self.textbox.bind("<Control-a>", self._select_all)

        self.preview = self.reg(
            ctk.CTkTextbox(
                holder,
                height=130,
                corner_radius=12,
                border_width=2,
                wrap="word",
                font=ctk.CTkFont(family=MONO, size=14),
                state="disabled",
            ),
            fg_color="input",
            text_color="accent",
            border_color="accent",
            scrollbar_button_color="border",
            scrollbar_button_hover_color="muted",
        )
        self.preview.grid(row=0, column=0, sticky="nsew")
        self.textbox.tkraise()

        self.presets_row = ctk.CTkFrame(ctrl, fg_color="transparent")
        self.presets_row.pack(fill="x", padx=14, pady=(10, 2))
        self.reg(
            ctk.CTkLabel(self.presets_row, text="Presets", width=120, anchor="w"),
            text_color="muted",
        ).pack(side="left")
        for name, cps, typo, var in PRESETS:
            self.reg(
                ctk.CTkButton(
                    self.presets_row,
                    text=name,
                    width=74,
                    height=26,
                    corner_radius=13,
                    command=lambda a=cps, b=typo, c=var: self.apply_preset(a, b, c),
                ),
                fg_color="border",
                hover_color="input",
                text_color="text",
            ).pack(side="left", padx=(0, 6))

        self.speed = LinkedControl(
            self,
            ctrl,
            "Typing speed",
            1,
            40,
            s["speed"],
            1,
            "cps",
            hard_min=0.5,
            hard_max=200,
            on_change=self._refresh_info,
        )
        self.typo = LinkedControl(
            self,
            ctrl,
            "Typo chance",
            0,
            40,
            s["typo"],
            1,
            "%",
            hard_min=0,
            hard_max=100,
        )
        self.var = LinkedControl(
            self, ctrl, "Speed variation", 0, 100, s["variation"], 0, "%"
        )
        self.wpm_lbl = self.reg(
            ctk.CTkLabel(ctrl, text="", anchor="w"), text_color="muted"
        )
        self.wpm_lbl.pack(fill="x", padx=14, pady=(0, 8))
        self.controls = [self.speed, self.typo, self.var]

        self.progress = self.reg(
            ctk.CTkProgressBar(bottom, height=9, corner_radius=5),
            fg_color="border",
            progress_color="accent",
        )
        self.progress.set(0)
        self.progress.pack(fill="x", pady=(0, 4))
        self.status = self.reg(
            ctk.CTkLabel(bottom, text="", anchor="w"), text_color="text"
        )
        self.status.pack(fill="x")
        self.stats_lbl = self.reg(
            ctk.CTkLabel(bottom, text="", anchor="w"), text_color="muted"
        )
        self.stats_lbl.pack(fill="x", pady=(0, 4))

        row = ctk.CTkFrame(bottom, fg_color="transparent")
        row.pack(fill="x")
        row.grid_columnconfigure(0, weight=3)
        row.grid_columnconfigure(1, weight=1)
        row.grid_columnconfigure(2, weight=1)
        bold = ctk.CTkFont(family=FONT, size=14, weight="bold")
        self.start_btn = self.reg(
            ctk.CTkButton(
                row,
                text="▶  Start",
                height=42,
                corner_radius=12,
                font=bold,
                command=self.start,
            ),
            fg_color="accent",
            hover_color="accent_hover",
            text_color="accent_text",
            text_color_disabled="muted",
        )
        self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.pause_btn = self.reg(
            ctk.CTkButton(
                row,
                text="Pause",
                height=42,
                corner_radius=12,
                font=bold,
                state="disabled",
                command=self.toggle_pause,
            ),
            fg_color="border",
            hover_color="input",
            text_color="text",
            text_color_disabled="muted",
        )
        self.pause_btn.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.stop_btn = self.reg(
            ctk.CTkButton(
                row,
                text="■  Stop",
                height=42,
                corner_radius=12,
                font=bold,
                state="disabled",
                command=self.stop,
            ),
            fg_color="danger",
            hover_color="danger_hover",
            text_color="#ffffff",
            text_color_disabled="muted",
        )
        self.stop_btn.grid(row=0, column=2, sticky="ew")

    def _build_settings(self, page):
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        self.sub_btns = {}
        for name in ("Appearance", "Behavior", "Keybinds"):
            b = ctk.CTkButton(
                bar,
                text=name,
                width=100,
                height=28,
                corner_radius=14,
                font=ctk.CTkFont(family=FONT, size=12, weight="bold"),
                command=lambda n=name: self.show_subtab(n),
            )
            b.pack(side="left", padx=(0, 6))
            self.sub_btns[name] = b

        stack = self._stack_frame(page)
        self.subpages = {
            name: self._stacked_page(stack)
            for name in ("Appearance", "Behavior", "Keybinds")
        }
        self._build_appearance(self.subpages["Appearance"])
        self._build_behavior(self.subpages["Behavior"])
        self._build_keybinds(self.subpages["Keybinds"])
        self.subpages["Appearance"].tkraise()

    def _section_title(self, parent, text):
        self.reg(
            ctk.CTkLabel(
                parent,
                text=text,
                font=ctk.CTkFont(family=FONT, size=16, weight="bold"),
            ),
            text_color="text",
        ).pack(anchor="w", padx=16, pady=(12, 6))

    def _switch(self, parent, text, var, cmd):
        sw = ctk.CTkSwitch(parent, text=text, variable=var, command=cmd)
        self.reg(
            sw,
            text_color="text",
            fg_color="border",
            progress_color="accent",
            button_color="text",
            button_hover_color="muted",
        )
        sw.pack(anchor="w", padx=16, pady=6)
        return sw

    def _build_appearance(self, p):
        s = self.settings

        tcard = self.card(p)
        tcard.pack(fill="x", pady=(0, 10))
        self._section_title(tcard, "Theme")
        grid = ctk.CTkFrame(tcard, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=(0, 12))
        for c in range(4):
            grid.grid_columnconfigure(c, weight=1, uniform="theme")
        self.theme_btns = {}
        for idx, name in enumerate(THEMES):
            b = ctk.CTkButton(
                grid,
                text=name,
                height=38,
                corner_radius=12,
                border_width=2,
                font=ctk.CTkFont(family=FONT, size=12, weight="bold"),
                command=lambda n=name: self.set_theme(n),
            )
            b.grid(row=idx // 4, column=idx % 4, sticky="ew", padx=4, pady=4)
            self.theme_btns[name] = b

        icard = self.card(p)
        icard.pack(fill="x")
        self._section_title(icard, "Window")
        self.scale = LinkedControl(
            self,
            icard,
            "UI size",
            70,
            140,
            s["scale"],
            0,
            "%",
            hard_min=60,
            hard_max=150,
            on_done=self._scale_changed,
        )
        self.opacity = LinkedControl(
            self,
            icard,
            "Window opacity",
            40,
            100,
            s["opacity"],
            0,
            "%",
            on_change=self._apply_opacity,
        )
        self.v_top = ctk.BooleanVar(value=bool(s["topmost"]))
        self._switch(icard, "Keep this window on top", self.v_top, self._topmost_changed)
        ctk.CTkFrame(icard, height=6, fg_color="transparent").pack()

    def _build_behavior(self, p):
        s = self.settings

        bcard = self.card(p)
        bcard.pack(fill="x")
        self._section_title(bcard, "Typing behavior")
        self.delay = LinkedControl(
            self,
            bcard,
            "Start delay",
            0,
            15,
            s["delay"],
            0,
            "sec",
            hard_min=0,
            hard_max=60,
        )
        self.v_natural = ctk.BooleanVar(value=bool(s["natural"]))
        self.v_late = ctk.BooleanVar(value=bool(s["late_fix"]))
        self._switch(
            bcard,
            "Natural pauses (punctuation, random thinking breaks)",
            self.v_natural,
            self.save,
        )
        self._switch(
            bcard,
            "Notice typos late (types a few more letters first)",
            self.v_late,
            self.save,
        )
        ctk.CTkFrame(bcard, height=6, fg_color="transparent").pack()

        rcard = self.card(p)
        rcard.pack(fill="x", pady=(10, 0))
        self._section_title(rcard, "Reset")
        self.reg(
            ctk.CTkLabel(
                rcard,
                text="Restores every setting to its default. Your text stays.",
                anchor="w",
            ),
            text_color="muted",
        ).pack(fill="x", padx=16, pady=(0, 8))
        self.reset_btn = self.reg(
            ctk.CTkButton(
                rcard,
                text="Reset all settings",
                height=34,
                corner_radius=10,
                font=ctk.CTkFont(family=FONT, size=13, weight="bold"),
                command=self.reset_all_clicked,
            ),
            fg_color="danger",
            hover_color="danger_hover",
            text_color="#ffffff",
        )
        self.reset_btn.pack(anchor="w", padx=16, pady=(0, 6))
        self.reset_hint = self.reg(
            ctk.CTkLabel(rcard, text="", anchor="w"), text_color="muted"
        )
        self.reset_hint.pack(fill="x", padx=16, pady=(0, 10))

    def _build_keybinds(self, p):
        kcard = self.card(p)
        kcard.pack(fill="x", pady=(0, 10))
        khead = ctk.CTkFrame(kcard, fg_color="transparent")
        khead.pack(fill="x", padx=16, pady=(12, 4))
        self.reg(
            ctk.CTkLabel(
                khead,
                text="Keybinds",
                font=ctk.CTkFont(family=FONT, size=16, weight="bold"),
            ),
            text_color="text",
        ).pack(side="left")
        self.reg(
            ctk.CTkButton(
                khead,
                text="Reset keys",
                width=110,
                height=26,
                corner_radius=10,
                command=self.reset_hotkeys,
            ),
            fg_color="border",
            hover_color="input",
            text_color="text",
        ).pack(side="right")

        self.reg(
            ctk.CTkLabel(
                kcard,
                text="Click Set Key, then press a key or hold modifiers (like Ctrl+Alt+T) and press a key.",
                anchor="w",
            ),
            text_color="muted",
        ).pack(fill="x", padx=16, pady=(0, 6))

        bind_rows = [
            ("start", "Start typing"),
            ("pause", "Pause / resume"),
            ("stop", "Stop typing"),
        ]
        for action, title in bind_rows:
            r = ctk.CTkFrame(kcard, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=4)
            r.grid_columnconfigure(1, weight=1)
            self.reg(
                ctk.CTkLabel(r, text=title, width=130, anchor="w"),
                text_color="text",
            ).grid(row=0, column=0, sticky="w")

            badge = self.reg(
                ctk.CTkLabel(
                    r,
                    text=self.hotkeys[action],
                    corner_radius=10,
                    height=30,
                    font=ctk.CTkFont(family=MONO, size=13, weight="bold"),
                ),
                fg_color="input",
                text_color="accent",
            )
            badge.grid(row=0, column=1, sticky="ew", padx=10)
            self.hotkey_badges[action] = badge

            btn = ctk.CTkButton(
                r,
                text="Set Key",
                width=88,
                height=30,
                corner_radius=10,
                font=ctk.CTkFont(family=FONT, size=12, weight="bold"),
                command=lambda act=action: self.start_recording_hotkey(act),
            )
            btn.grid(row=0, column=2)
            self.hotkey_set_btns[action] = btn

        self.hotkey_hint_lbl = self.reg(
            ctk.CTkLabel(kcard, text="", anchor="w"), text_color="muted"
        )
        self.hotkey_hint_lbl.pack(fill="x", padx=16, pady=(6, 12))

        icard = self.card(p)
        icard.pack(fill="x")
        self._section_title(icard, "Active hotkeys (work in any window)")
        self.hotkey_summary_lbl = self.reg(
            ctk.CTkLabel(icard, justify="left", anchor="w", text=""),
            text_color="muted",
        )
        self.hotkey_summary_lbl.pack(anchor="w", padx=16, pady=(0, 14))

    def _build_credits(self, p):
        card = self.card(p)
        card.pack(fill="x", pady=(0, 10))
        self.reg(
            ctk.CTkLabel(
                card,
                text="AutoTyper",
                font=ctk.CTkFont(family=FONT, size=30, weight="bold"),
            ),
            text_color="text",
        ).pack(pady=(32, 4))
        self.reg(
            ctk.CTkFrame(card, height=4, width=70, corner_radius=2), fg_color="accent"
        ).pack(pady=(4, 18))
        self.reg(
            ctk.CTkLabel(
                card,
                text="Made by ra4o",
                font=ctk.CTkFont(family=FONT, size=22, weight="bold"),
            ),
            text_color="accent",
        ).pack()
        self.reg(
            ctk.CTkLabel(card, text="Thanks for using AutoTyper."), text_color="muted"
        ).pack(pady=(10, 32))

    def _style_hotkey_buttons(self):
        t = THEMES[self.theme]
        for action, btn in self.hotkey_set_btns.items():
            active = self.recording_action == action
            btn.configure(
                text="Cancel" if active else "Set Key",
                fg_color=t["danger"] if active else t["border"],
                hover_color=t["danger_hover"] if active else t["input"],
                text_color="#ffffff" if active else t["text"],
            )

    def _refresh_hotkey_labels(self):
        start_k = self.hotkeys["start"]
        pause_k = self.hotkeys["pause"]
        stop_k = self.hotkeys["stop"]

        if not self.running:
            self.start_btn.configure(text=f"▶  Start  ({start_k})")
        for act, lbl in self.hotkey_badges.items():
            if self.recording_action == act:
                lbl.configure(
                    text=format_combo(self.held_modifiers, self.recorded_main)
                    or "Press key or combo..."
                )
            else:
                lbl.configure(text=self.hotkeys[act])
        self.hotkey_summary_lbl.configure(
            text=f"{start_k:<14}start typing\n{pause_k:<14}pause / resume\n{stop_k:<14}stop immediately"
        )
        if not self.running:
            current = self.status.cget("text")
            if not current or str(current).startswith("Ready."):
                self.status.configure(
                    text=f"Ready. Press Start (or {start_k}), then click your text box."
                )

    def start_recording_hotkey(self, action):
        if self.recording_action == action:
            self.recording_action = None
            self.held_modifiers.clear()
            self.recorded_main = None
            self.hotkey_hint_lbl.configure(text="Keybind edit cancelled.")
            self._style_hotkey_buttons()
            self._refresh_hotkey_labels()
            return

        self.recording_action = action
        self.held_modifiers.clear()
        self.recorded_main = None
        self.hotkey_hint_lbl.configure(
            text="Recording... press a key or hold modifiers + press a key."
        )
        self._style_hotkey_buttons()
        self._refresh_hotkey_labels()

    def reset_all_clicked(self):
        if self.running:
            self.reset_hint.configure(text="Stop typing first.")
            return
        if not self.reset_armed:
            self.reset_armed = True
            self.reset_btn.configure(text="Click again to confirm")
            self.reset_hint.configure(text="")
            self.reset_job = self.after(4000, self._disarm_reset)
            return
        self._disarm_reset()
        self.reset_all_settings()

    def _disarm_reset(self):
        if self.reset_job:
            try:
                self.after_cancel(self.reset_job)
            except Exception:
                pass
            self.reset_job = None
        self.reset_armed = False
        self.reset_btn.configure(text="Reset all settings")

    def reset_all_settings(self):
        d = DEFAULTS
        self.speed.set_silent(d["speed"])
        self.typo.set_silent(d["typo"])
        self.var.set_silent(d["variation"])
        self.delay.set_silent(d["delay"])
        self.opacity.set_silent(d["opacity"])
        self.scale.set_silent(d["scale"])
        self.v_natural.set(d["natural"])
        self.v_late.set(d["late_fix"])
        self.v_top.set(d["topmost"])
        self.recording_action = None
        self.held_modifiers.clear()
        self.recorded_main = None
        self.hotkeys = {
            "start": d["start_hotkey"],
            "pause": d["pause_hotkey"],
            "stop": d["stop_hotkey"],
        }
        self.theme = d["theme"]
        self.apply_theme(self.theme)
        self._apply_topmost()
        self._apply_opacity()
        self._refresh_info()
        self._refresh_hotkey_labels()
        self.hotkey_hint_lbl.configure(text="")
        self._apply_scale()
        self.save()
        self.reset_hint.configure(text="Done. All settings are back to their defaults.")

    def reset_hotkeys(self):
        self.recording_action = None
        self.held_modifiers.clear()
        self.recorded_main = None
        self.hotkeys = {
            "start": "F8",
            "pause": "F9",
            "stop": "Esc",
        }
        self.hotkey_hint_lbl.configure(text="Reset keybinds to defaults (F8, F9, Esc).")
        self._style_hotkey_buttons()
        self._refresh_hotkey_labels()
        self.save()

    def _handle_hotkey_recording_press(self, key):
        mod = _modifier_for_key(key)
        if mod:
            self.held_modifiers.add(mod)
            self.q.put(("hotkey_record_preview", None))
            return

        token = _token_for_key(key)
        if not token:
            return

        combo = format_combo(self.held_modifiers, token)
        if not combo:
            return
        self.q.put(("hotkey_record_commit", combo))

    def _handle_hotkey_recording_release(self, key):
        mod = _modifier_for_key(key)
        if mod and mod in self.held_modifiers:
            self.held_modifiers.discard(mod)
            self.q.put(("hotkey_record_preview", None))

    def _hotkey_matches(self, hotkey_str):
        req_mods, req_main = parse_hotkey(hotkey_str)
        if not req_main:
            return False
        return self.held_modifiers == req_mods and self.recorded_main == req_main

    def show_tab(self, name):
        if name == self.current_tab:
            return
        self.pages[name].tkraise()
        self.current_tab = name
        self._style_tabs()

    def show_subtab(self, name):
        if name == self.current_sub:
            return
        self.subpages[name].tkraise()
        self.current_sub = name
        self._style_subtabs()

    def _style_tabs(self):
        t = THEMES[self.theme]
        for name, b in self.tab_btns.items():
            active = name == self.current_tab
            b.configure(
                fg_color=t["accent"] if active else t["panel"],
                hover_color=t["accent_hover"] if active else t["border"],
                text_color=t["accent_text"] if active else t["muted"],
            )

    def _style_subtabs(self):
        t = THEMES[self.theme]
        for name, b in self.sub_btns.items():
            active = name == self.current_sub
            b.configure(
                fg_color=t["accent"] if active else t["panel"],
                hover_color=t["accent_hover"] if active else t["border"],
                text_color=t["accent_text"] if active else t["muted"],
            )

    def _style_theme_buttons(self):
        for name, b in self.theme_btns.items():
            tt = THEMES[name]
            selected = name == self.theme
            b.configure(
                text=("✓  " if selected else "") + name,
                fg_color=tt["bg"],
                hover_color=tt["panel"],
                text_color=tt["text"],
                border_color=tt["accent"],
                border_width=4 if selected else 2,
            )

    def _set_state(self, state):
        self.chip_state = state
        self._update_chip()

    def _update_chip(self):
        t = THEMES[self.theme]
        state = self.chip_state
        if state in ("TYPING", "COUNTDOWN"):
            color = t["accent"] if self.pulse else t["muted"]
        elif state == "DONE":
            color = t["accent"]
        elif state in ("PAUSED", "ERROR"):
            color = t["danger"]
        else:
            color = t["muted"]
        self.chip.configure(text=f"●  {state}", text_color=color)

    def _pulse_loop(self):
        self.pulse = not self.pulse
        if self.chip_state in ("TYPING", "COUNTDOWN"):
            self._update_chip()
        self.after(500, self._pulse_loop)

    def _refresh_info(self):
        n = len(self.textbox.get("1.0", "end-1c"))
        cps = max(self.speed.value, 0.5)
        self.count_lbl.configure(text=f"{n:,} chars  ·  ~{fmt_time(n / cps)}")
        self.wpm_lbl.configure(text=f"≈ {cps * 12:.0f} words per minute")

    def apply_preset(self, cps, typo, var):
        self.speed.set(cps)
        self.typo.set(typo)
        self.var.set(var)

    def _select_all(self, _event=None):
        try:
            self.textbox.tag_add("sel", "1.0", "end-1c")
        except Exception:
            pass
        return "break"

    def paste_text(self):
        if self.running:
            return
        try:
            txt = self.clipboard_get()
        except Exception:
            return
        self.textbox.delete("1.0", "end")
        self.textbox.insert("1.0", txt)
        self._refresh_info()

    def clear_text(self):
        if self.running:
            return
        self.textbox.delete("1.0", "end")
        self._refresh_info()

    def _show_preview(self, show):
        if show:
            self.preview.tkraise()
            self.card_title.configure(text="Live preview")
        else:
            self.textbox.tkraise()
            self.card_title.configure(text="Text to type")

    def _preview_reset(self):
        self.preview_ops = []
        self.preview_len = 0
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", "▌")
        self.preview.configure(state="disabled")

    def _flush_preview(self):
        ops = self.preview_ops
        if not ops:
            return
        self.preview_ops = []
        self.preview.configure(state="normal")
        run = ""
        for op in ops:
            if op is None:
                if run:
                    self.preview.insert("end-2c", run)
                    self.preview_len += len(run)
                    run = ""
                if self.preview_len > 0:
                    self.preview.delete("end-3c", "end-2c")
                    self.preview_len -= 1
            else:
                run += op
        if run:
            self.preview.insert("end-2c", run)
            self.preview_len += len(run)
        if self.preview_len > PREVIEW_CHARS * 2:
            cut = self.preview_len - PREVIEW_CHARS
            self.preview.delete("1.0", f"1.0+{cut}c")
            self.preview_len -= cut
        self.preview.see("end")
        self.preview.configure(state="disabled")

    def _update_stats(self):
        if not self.t_start or not self.typed_i:
            return
        now = time.monotonic()
        paused = self.paused_total + (
            now - self.pause_started if self.pause_started else 0.0
        )
        elapsed = now - self.t_start - paused
        if elapsed <= 0:
            return
        rate = self.typed_i / elapsed
        eta = (self.typed_n - self.typed_i) / rate if rate > 0 else 0
        self.stats_lbl.configure(
            text=f"Typed {self.typed_i:,}/{self.typed_n:,}   ·   {rate * 12:.0f} WPM   ·   "
            f"{self.fixes} typos fixed   ·   ETA {fmt_time(eta)}"
        )

    def _animate_progress(self):
        diff = self.progress_target - self.progress_shown
        if abs(diff) < 0.002:
            if self.progress_shown != self.progress_target:
                self.progress_shown = self.progress_target
                self.progress.set(self.progress_shown)
            return
        self.progress_shown += diff * 0.35
        self.progress.set(self.progress_shown)

    def _apply_topmost(self):
        try:
            self.attributes("-topmost", bool(self.v_top.get()))
        except Exception:
            pass

    def _apply_opacity(self):
        if not self._revealed:
            return
        try:
            self.attributes("-alpha", max(0.4, min(1.0, self.opacity.value / 100.0)))
        except Exception:
            pass

    def _scale_changed(self):
        if self.scale_job:
            try:
                self.after_cancel(self.scale_job)
            except Exception:
                pass
        self.scale_job = self.after(150, self._apply_scale)

    def _apply_scale(self):
        self.scale_job = None
        factor = max(SCALE_MIN, min(SCALE_MAX, self.scale.value / 100.0))
        if abs(factor - self.factor) < 0.005:
            return
        self._set_factor(factor)
        self.update_idletasks()
        self._layout_window(initial=False)
        self.save()

    def _topmost_changed(self):
        self._apply_topmost()
        self.save()

    def schedule_save(self):
        if self.save_job:
            try:
                self.after_cancel(self.save_job)
            except Exception:
                pass
        self.save_job = self.after(500, self._flush_save)

    def _flush_save(self):
        self.save_job = None
        self.save()

    def save(self):
        data = (
            dict(
                theme=self.theme,
                speed=self.speed.value,
                typo=self.typo.value,
                variation=self.var.value,
                delay=int(self.delay.value),
                natural=bool(self.v_natural.get()),
                late_fix=bool(self.v_late.get()),
                topmost=bool(self.v_top.get()),
                opacity=int(self.opacity.value),
                scale=int(self.scale.value),
                start_hotkey=self.hotkeys["start"],
                pause_hotkey=self.hotkeys["pause"],
                stop_hotkey=self.hotkeys["stop"],
            )
        )
        if data == self.last_saved:
            return
        self.last_saved = data
        save_settings(data)

    def _set_running(self, running):
        self.running = running
        self.start_btn.configure(
            text=f"▶  Start  ({self.hotkeys['start']})",
            state="disabled" if running else "normal",
        )
        self.pause_btn.configure(
            state="normal" if running else "disabled", text="Pause"
        )
        self.stop_btn.configure(state="normal" if running else "disabled")

    def start(self):
        if self.running:
            return
        text = (
            self.textbox.get("1.0", "end-1c").replace("\r\n", "\n").replace("\r", "\n")
        )
        if not text.strip():
            self.status.configure(text="Paste some text first.")
            return
        for c in self.controls + [self.delay]:
            c._commit()
        self.save()
        cfg = dict(
            cps=self.speed.value,
            typo=self.typo.value,
            variation=self.var.value,
            natural=bool(self.v_natural.get()),
            late=bool(self.v_late.get()),
            delay=int(self.delay.value),
        )
        self.ctl = Control()
        self.progress_target = 0.0
        self.progress_shown = 0.0
        self.progress.set(0)
        self.fixes = 0
        self.typed_i = 0
        self.typed_n = len(text)
        self.t_start = None
        self.paused_total = 0.0
        self.pause_started = None
        self.stats_lbl.configure(text="")
        self._preview_reset()
        self.textbox.configure(state="disabled")
        self._set_running(True)
        self._show_preview(True)
        self._set_state("COUNTDOWN")
        threading.Thread(
            target=self._worker, args=(text, cfg, self.ctl), daemon=True
        ).start()

    def _worker(self, text, cfg, ctl):
        try:
            ok = True
            for s in range(cfg["delay"], 0, -1):
                self.q.put(
                    (
                        "status",
                        f"Starting in {s}…  click the text box where it should type",
                    )
                )
                if not ctl.wait(1):
                    ok = False
                    break
            if ok:
                self.q.put(
                    (
                        "status",
                        f"Typing…   ({self.hotkeys['stop']} = stop, {self.hotkeys['pause']} = pause)",
                    )
                )
                self.q.put(("typing", None))
                ok = run_typing(
                    text,
                    cfg["cps"],
                    cfg["typo"],
                    cfg["variation"],
                    cfg["natural"],
                    cfg["late"],
                    PreviewOps(KeyOps(), self.q),
                    ctl,
                    progress=lambda i, n: self.q.put(("progress", (i, n))),
                    on_fix=lambda: self.q.put(("fix", 1)),
                )
            self.q.put(("done", "Done ✓" if ok else "Stopped."))
        except Exception as e:
            self.q.put(("done", f"Error: {e}"))

    def toggle_pause(self):
        if not self.running or not self.ctl:
            return
        if self.ctl.pause_event.is_set():
            self.ctl.pause_event.clear()
            if self.pause_started:
                self.paused_total += time.monotonic() - self.pause_started
                self.pause_started = None
            self.pause_btn.configure(text="Pause")
            self.status.configure(
                text=f"Typing…   ({self.hotkeys['stop']} = stop, {self.hotkeys['pause']} = pause)"
            )
            self._set_state("TYPING" if self.t_start else "COUNTDOWN")
        else:
            self.ctl.pause_event.set()
            self.pause_started = time.monotonic()
            self.pause_btn.configure(text="Resume")
            self.status.configure(
                text=f"Paused.  Press {self.hotkeys['pause']} or Resume to continue."
            )
            self._set_state("PAUSED")

    def stop(self):
        if self.ctl:
            self.ctl.stop_event.set()

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "status":
                    self.status.configure(text=val)
                elif kind == "typing":
                    self.t_start = time.monotonic()
                    self._set_state("TYPING")
                elif kind == "char":
                    self.preview_ops.append(val)
                elif kind == "back":
                    self.preview_ops.append(None)
                elif kind == "fix":
                    self.fixes += 1
                elif kind == "progress":
                    self.typed_i, self.typed_n = val
                    self.progress_target = val[0] / max(val[1], 1)
                elif kind == "done":
                    self._flush_preview()
                    self._set_running(False)
                    self._show_preview(False)
                    self.textbox.configure(state="normal")
                    self.status.configure(text=val)
                    if val.startswith("Done"):
                        self.progress_target = 1.0
                        self._set_state("DONE")
                    elif val.startswith("Error"):
                        self._set_state("ERROR")
                    else:
                        self._set_state("STOPPED")
                elif kind == "hotkey":
                    if val == "start":
                        self.start()
                    elif val == "stop":
                        self.stop()
                    elif val == "pause":
                        self.toggle_pause()
                elif kind == "hotkey_record_preview":
                    self._refresh_hotkey_labels()
                elif kind == "hotkey_record_commit":
                    action = self.recording_action
                    if action:
                        clash = next(
                            (
                                a
                                for a, k in self.hotkeys.items()
                                if a != action and k == val
                            ),
                            None,
                        )
                        if clash:
                            self.hotkey_hint_lbl.configure(
                                text=f"{val} is already used for {clash}. Press a different key."
                            )
                        else:
                            self.hotkeys[action] = val
                            self.recording_action = None
                            self.held_modifiers.clear()
                            self.recorded_main = None
                            self.hotkey_hint_lbl.configure(
                                text=f"Saved {action} keybind: {val}"
                            )
                            self._style_hotkey_buttons()
                            self._refresh_hotkey_labels()
                            self.save()
        except queue.Empty:
            pass
        if self.running:
            self._flush_preview()
            now = time.monotonic()
            if now - self.stats_at >= 0.25:
                self.stats_at = now
                self._update_stats()
        self._animate_progress()
        self.after(33, self._poll)

    def _start_hotkeys(self):
        def handle_press(key):
            if self.recording_action:
                self._handle_hotkey_recording_press(key)
                return

            mod = _modifier_for_key(key)
            if mod:
                self.held_modifiers.add(mod)
                return

            token = _token_for_key(key)
            if not token:
                return

            self.recorded_main = token
            if not self.running and self._hotkey_matches(self.hotkeys["start"]):
                self.q.put(("hotkey", "start"))
            elif self.running and self._hotkey_matches(self.hotkeys["stop"]):
                self.q.put(("hotkey", "stop"))
            elif self.running and self._hotkey_matches(self.hotkeys["pause"]):
                self.q.put(("hotkey", "pause"))

        def handle_release(key):
            if self.recording_action:
                self._handle_hotkey_recording_release(key)
                return

            mod = _modifier_for_key(key)
            if mod and mod in self.held_modifiers:
                self.held_modifiers.discard(mod)

            token = _token_for_key(key)
            if token and self.recorded_main == token:
                self.recorded_main = None

        def on_press(key, *extra):
            if extra and extra[0]:
                return
            try:
                handle_press(key)
            except Exception:
                pass

        def on_release(key, *extra):
            if extra and extra[0]:
                return
            try:
                handle_release(key)
            except Exception:
                pass

        try:
            self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
            self.listener.daemon = True
            self.listener.start()
        except Exception:
            self.listener = None

    def _on_close(self):
        self.save()
        self.stop()
        try:
            if self.listener:
                self.listener.stop()
        except Exception:
            pass
        try:
            if sys.platform == "win32":
                if self._hicon_sm:
                    ctypes.windll.user32.DestroyIcon(self._hicon_sm)
                if self._hicon_bg:
                    ctypes.windll.user32.DestroyIcon(self._hicon_bg)
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
