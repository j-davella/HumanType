"""HumanType - paste text in, click where you want it, press Ctrl+Alt+B.

It types the text like a person would: uneven rhythm, pauses at punctuation
and line breaks, the odd "thinking" pause, and (optionally) typos that get
noticed and backspaced. Press Esc (or the hotkey again) to stop.

Stdlib only (tkinter + ctypes). Windows only.
"""
import ctypes
import os
import queue
import sys
import random
import threading
import time
import tkinter as tk
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ─── Win32 input plumbing ────────────────────────────────────────────────────
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_BACK, VK_TAB, VK_RETURN, VK_SHIFT = 0x08, 0x09, 0x0D, 0x10
VK_CONTROL, VK_MENU, VK_ESCAPE = 0x11, 0x12, 0x1B
VK_LWIN, VK_RWIN = 0x5B, 0x5C

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
HOTKEY_VK = ord("B")
HOTKEY_LABEL = "Ctrl+Alt+B"

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.GetAsyncKeyState.restype = ctypes.c_short


def _send(*events):
    arr = (INPUT * len(events))()
    for i, (vk, scan, flags) in enumerate(events):
        arr[i].type = INPUT_KEYBOARD
        arr[i].u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def tap_vk(vk):
    _send((vk, 0, 0), (vk, 0, KEYEVENTF_KEYUP))


def shift_enter():
    _send((VK_SHIFT, 0, 0), (VK_RETURN, 0, 0),
          (VK_RETURN, 0, KEYEVENTF_KEYUP), (VK_SHIFT, 0, KEYEVENTF_KEYUP))


def type_char(ch):
    data = ch.encode("utf-16-le")
    for i in range(0, len(data), 2):  # surrogate pairs -> two code units
        unit = int.from_bytes(data[i:i + 2], "little")
        _send((0, unit, KEYEVENTF_UNICODE),
              (0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


# ─── "Human" model ───────────────────────────────────────────────────────────
_ROWS = ["`1234567890-=", "qwertyuiop[]\\", "asdfghjkl;'", "zxcvbnm,./"]
_POS = {c: (r, i) for r, row in enumerate(_ROWS) for i, c in enumerate(row)}


def neighbor_key(ch):
    """A key physically next to ch on a QWERTY board (case preserved)."""
    low = ch.lower()
    if low not in _POS:
        return None
    r, c = _POS[low]
    options = []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if (dr or dc) and 0 <= r + dr < len(_ROWS):
                row = _ROWS[r + dr]
                cc = c + dc
                if 0 <= cc < len(row) and row[cc].isalpha() == low.isalpha():
                    options.append(row[cc])
    if not options:
        return None
    pick = random.choice(options)
    return pick.upper() if ch.isupper() else pick


class Stopped(Exception):
    pass


class Typist:
    def __init__(self, text, wpm, typo_pct, shift_enter_newlines, on_progress):
        self.text = text.replace("\r\n", "\n").replace("\r", "\n")
        self.wpm = wpm
        self.typo = typo_pct / 100.0
        self.shift_enter = shift_enter_newlines
        self.on_progress = on_progress
        self.stop_flag = threading.Event()
        # Each run gets its own "mood": a personal speed and rhythm.
        self.mood = random.uniform(0.9, 1.1)

    def sleep(self, secs):
        end = time.perf_counter() + max(0.0, secs)
        while True:
            if self.stop_flag.is_set() or key_down(VK_ESCAPE):
                raise Stopped
            left = end - time.perf_counter()
            if left <= 0:
                return
            time.sleep(min(left, 0.015))

    def base(self):
        # 5 chars per "word" is the WPM convention.
        return 60.0 / (self.wpm * 5) * self.mood

    def gap(self, prev, ch, nxt):
        """Delay before typing ch."""
        d = self.base() * random.lognormvariate(0, 0.35)
        if prev == " ":
            d *= random.uniform(1.0, 1.4)        # new word
        if prev and prev in ".!?":
            d += self.base() * random.uniform(3, 8)   # end of sentence
        elif prev and prev in ",;:":
            d += self.base() * random.uniform(1, 3)
        elif prev == "\n":
            d += self.base() * random.uniform(4, 12)  # new line / paragraph
        if ch.isupper() or (not ch.isalnum() and ch not in " \n"):
            d *= random.uniform(1.1, 1.5)        # reaching for shift/symbols
        if prev == ch:
            d *= 0.8                             # double letters roll quickly
        if prev == " " and random.random() < 0.03:
            d += random.uniform(0.4, 1.6)        # occasional "thinking" pause
        return min(d, 4.0)

    def emit(self, ch):
        if ch == "\n":
            shift_enter() if self.shift_enter else tap_vk(VK_RETURN)
        elif ch == "\t":
            tap_vk(VK_TAB)
        else:
            type_char(ch)

    def run(self):
        # Wait for the hotkey's modifier keys to be released, or they'd turn
        # our letters into shortcuts.
        t0 = time.perf_counter()
        while any(key_down(k) for k in (VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN)):
            if time.perf_counter() - t0 > 5:
                break
            self.sleep(0.02)
        self.sleep(0.35)

        text, n = self.text, len(self.text)
        i = 0
        while i < n:
            ch = text[i]
            prev = text[i - 1] if i else ""
            self.sleep(self.gap(prev, ch, text[i + 1] if i + 1 < n else ""))

            wrong = neighbor_key(ch) if (ch.isalpha() and random.random() < self.typo) else None
            if wrong:
                # Type the wrong key, maybe a couple more correct ones before
                # noticing, then backspace and fix.
                self.emit(wrong)
                extra = 0
                while extra < random.choice((0, 0, 1, 1, 2)) and i + 1 + extra < n \
                        and text[i + 1 + extra] not in "\n\t":
                    self.sleep(self.base() * random.lognormvariate(0, 0.3))
                    self.emit(text[i + 1 + extra])
                    extra += 1
                self.sleep(random.uniform(0.2, 0.6))
                for _ in range(extra + 1):
                    tap_vk(VK_BACK)
                    self.sleep(random.uniform(0.05, 0.12))
                self.sleep(random.uniform(0.05, 0.2))

            self.emit(ch)
            i += 1
            if i % 5 == 0 or i == n:
                self.on_progress(i, n)


# ─── Global hotkey thread ────────────────────────────────────────────────────
class HotkeyThread(threading.Thread):
    def __init__(self, events):
        super().__init__(daemon=True)
        self.events = events
        self.tid = None
        self.ok = threading.Event()
        self.failed = False

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, HOTKEY_VK):
            self.failed = True
            self.ok.set()
            return
        self.ok.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.events.put("hotkey")
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)


# ─── UI ──────────────────────────────────────────────────────────────────────
BG, PANEL, FG, DIM, ACCENT = "#1e1f24", "#2a2c33", "#e8e8ea", "#9a9ca5", "#6ea8fe"


class App:
    def __init__(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:  # own taskbar identity (not "Python")
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HumanType.App")
        except Exception:
            pass
        self.root = root = tk.Tk()
        root.title("HumanType")
        try:
            root.iconbitmap(default=resource("humantype.ico"))
        except Exception:
            pass
        root.configure(bg=BG)
        root.attributes("-topmost", True)
        root.geometry("380x420")
        root.minsize(300, 300)

        self.events = queue.Queue()
        self.typist = None

        tk.Label(root, text=f"Paste text, click your target, press {HOTKEY_LABEL}",
                 bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w", padx=10, pady=(8, 4))

        frame = tk.Frame(root, bg=PANEL)
        frame.pack(fill="both", expand=True, padx=10)
        self.text = tk.Text(frame, wrap="word", bg=PANEL, fg=FG, insertbackground=FG,
                            relief="flat", font=("Segoe UI", 10), undo=True,
                            padx=6, pady=6)
        sb = tk.Scrollbar(frame, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        ctl = tk.Frame(root, bg=BG)
        ctl.pack(fill="x", padx=10, pady=6)
        self.wpm = tk.IntVar(value=70)
        self.typo = tk.DoubleVar(value=2.0)
        self._slider(ctl, "Speed (WPM)", self.wpm, 15, 160, 1, 0)
        self._slider(ctl, "Typos (%)", self.typo, 0, 10, 0.5, 1)
        ctl.columnconfigure(1, weight=1)

        opts = tk.Frame(root, bg=BG)
        opts.pack(fill="x", padx=10)
        self.shift_enter = tk.BooleanVar(value=False)
        tk.Checkbutton(opts, text="Shift+Enter for new lines (chat apps)",
                       variable=self.shift_enter, bg=BG, fg=FG, selectcolor=PANEL,
                       activebackground=BG, activeforeground=FG,
                       font=("Segoe UI", 9)).pack(side="left")

        btns = tk.Frame(root, bg=BG)
        btns.pack(fill="x", padx=10, pady=6)
        for label, cmd in (("Paste", self.paste), ("Clear", self.clear)):
            tk.Button(btns, text=label, command=cmd, bg=PANEL, fg=FG, relief="flat",
                      activebackground="#3a3d46", activeforeground=FG,
                      font=("Segoe UI", 9), padx=10).pack(side="left", padx=(0, 6))
        self.pin = tk.BooleanVar(value=True)
        tk.Checkbutton(btns, text="On top", variable=self.pin, command=self._pin,
                       bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG,
                       activeforeground=FG, font=("Segoe UI", 9)).pack(side="right")

        self.status = tk.Label(root, text="Ready.", bg=BG, fg=ACCENT, anchor="w",
                               font=("Segoe UI", 9))
        self.status.pack(fill="x", padx=10, pady=(0, 8))

        self.hk = HotkeyThread(self.events)
        self.hk.start()
        self.hk.ok.wait(2)
        if self.hk.failed:
            self.set_status(f"{HOTKEY_LABEL} is taken by another app — close it and restart.", "#ff7b72")

        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.after(40, self.poll)

    def _slider(self, parent, label, var, lo, hi, res, row):
        tk.Label(parent, text=label, bg=BG, fg=DIM, font=("Segoe UI", 9)).grid(row=row, column=0, sticky="w")
        tk.Scale(parent, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
                 bg=BG, fg=FG, troughcolor=PANEL, highlightthickness=0, relief="flat",
                 showvalue=True, font=("Segoe UI", 8)).grid(row=row, column=1, sticky="ew", padx=(8, 0))

    def _pin(self):
        self.root.attributes("-topmost", self.pin.get())

    def paste(self):
        try:
            self.text.insert("insert", self.root.clipboard_get())
        except tk.TclError:
            pass

    def clear(self):
        self.text.delete("1.0", "end")

    def set_status(self, msg, color=ACCENT):
        self.status.configure(text=msg, fg=color)

    def poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                if ev == "hotkey":
                    self.toggle()
                elif isinstance(ev, tuple) and ev[0] == "progress":
                    _, i, n = ev
                    self.set_status(f"Typing… {i}/{n}  (Esc to stop)")
                elif isinstance(ev, tuple) and ev[0] == "done":
                    self.typist = None
                    self.set_status(ev[1], ACCENT if ev[1].startswith("Done") else "#e3b341")
        except queue.Empty:
            pass
        self.root.after(40, self.poll)

    def toggle(self):
        if self.typist:
            self.typist.stop_flag.set()
            return
        text = self.text.get("1.0", "end-1c")
        if not text.strip():
            self.set_status("Nothing to type — paste some text first.", "#e3b341")
            return
        t = Typist(text, self.wpm.get(), self.typo.get(), self.shift_enter.get(),
                   lambda i, n: self.events.put(("progress", i, n)))
        self.typist = t

        def work():
            try:
                t.run()
                self.events.put(("done", "Done."))
            except Stopped:
                self.events.put(("done", "Stopped."))
            except Exception as e:  # pragma: no cover
                self.events.put(("done", f"Error: {e}"))

        self.set_status("Release the keys…")
        threading.Thread(target=work, daemon=True).start()

    def quit(self):
        if self.typist:
            self.typist.stop_flag.set()
        self.hk.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def resource(name):
    """Path to a bundled file, whether running as script or PyInstaller exe."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def already_running():
    """If another HumanType is open, bring it forward and return True."""
    kernel32.CreateMutexW(None, False, "HumanType.SingleInstance")
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return False
    hwnd = user32.FindWindowW(None, "HumanType")
    if hwnd:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    return True


if __name__ == "__main__":
    if not already_running():
        App().run()
