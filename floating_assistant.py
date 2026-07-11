import json
import json
import os
import pickle
import socket
import subprocess
import sys
import threading
import ctypes
try:
    import winreg
except ImportError:  # pragma: no cover - Windows is the supported runtime.
    winreg = None
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from PIL import Image, ImageTk


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CONFIG_FILE = DATA_DIR / "main_config.dat"
FAVORITES_DAT = DATA_DIR / "favorite_files.dat"
FAVORITES_JSON = BASE_DIR / "favorite_files.json"
WIDGET_CONFIG = BASE_DIR / "widget_config.dat"
ICON_FILE = BASE_DIR / "assets" / "file_assistant_3d.png"
DESKTOP_SCRIPT = BASE_DIR / "file_assistant_desktop.py"
STARTUP_SHORTCUT = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "文件助手浮窗.lnk"
AUTOSTART_VALUE = "FileAssistantFloating"
DESKTOP_CONTROL_PORT = 18764
WIDGET_CONTROL_PORT = 18763
FONT = "Microsoft YaHei UI"


def load_pickle(path, default):
    try:
        if path.exists():
            with path.open("rb") as stream:
                return pickle.load(stream)
    except Exception:
        pass
    return default


def save_pickle(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("wb") as stream:
        pickle.dump(value, stream)
    os.replace(temp, path)


def normalize_path(path):
    return str(path or "").strip().strip('"')


def item_name(path):
    path = normalize_path(path)
    return Path(path).name or path


def path_kind(path):
    candidate = Path(path)
    if candidate.is_dir():
        return "文件夹"
    if candidate.is_file():
        return "文件"
    return "未知"


def open_path(path):
    path = normalize_path(path)
    if not path:
        return
    if Path(path).exists():
        os.startfile(path)
    else:
        messagebox.showwarning("路径失效", path)


def reveal_path(path):
    path = normalize_path(path)
    candidate = Path(path)
    if candidate.is_dir():
        os.startfile(path)
    elif candidate.exists():
        subprocess.Popen(["explorer", "/select,", str(candidate)])
    else:
        messagebox.showwarning("路径失效", path)


def pythonw_executable():
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        return str(executable)
    candidate = executable.with_name("pythonw.exe")
    return str(candidate if candidate.exists() else executable)


def autostart_command():
    return f'"{pythonw_executable()}" "{Path(__file__).resolve()}"'


def autostart_enabled():
    if winreg is not None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
            ) as key:
                value, _kind = winreg.QueryValueEx(key, AUTOSTART_VALUE)
            if str(Path(__file__).resolve()).lower() in str(value).lower():
                return True
        except OSError:
            pass
    return STARTUP_SHORTCUT.exists()


def set_autostart(enabled):
    if winreg is None:
        raise RuntimeError("当前系统不支持 Windows 开机启动设置")
    registry_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, registry_path) as key:
        if enabled:
            winreg.SetValueEx(key, AUTOSTART_VALUE, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, AUTOSTART_VALUE)
            except FileNotFoundError:
                pass

    # Migrate the older Startup-folder shortcut so Windows launches one instance only.
    if STARTUP_SHORTCUT.exists():
        STARTUP_SHORTCUT.unlink()


def notify_port(port, command):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5) as client:
            client.sendall(command.encode("ascii"))
        return True
    except OSError:
        return False


class WidgetData:
    def __init__(self):
        self.favorites = []
        self.notes = []
        self.reload()

    def reload(self):
        self.favorites = self._load_favorites()
        config = load_pickle(CONFIG_FILE, {})
        notes = config.get("folder_notes", {}) if isinstance(config, dict) else {}
        self.notes = [
            {
                "name": item_name(path),
                "path": normalize_path(path),
                "type": path_kind(normalize_path(path)),
                "note": str(note or ""),
                "exists": Path(normalize_path(path)).exists(),
            }
            for path, note in notes.items()
            if normalize_path(path)
        ]

    def _load_favorites(self):
        rows = []
        seen = set()

        def add(row):
            if not isinstance(row, dict):
                return
            path = normalize_path(row.get("path"))
            key = path.lower()
            if not path or key in seen:
                return
            seen.add(key)
            rows.append(
                {
                    "name": row.get("name") or item_name(path),
                    "path": path,
                    "type": row.get("type") or path_kind(path),
                    "note": row.get("note") or "",
                    "added_time": row.get("added_time") or "",
                    "source": row.get("source") or "",
                    "exists": Path(path).exists(),
                }
            )

        for row in load_pickle(FAVORITES_DAT, []):
            add(row)
        try:
            if FAVORITES_JSON.exists():
                for row in json.loads(FAVORITES_JSON.read_text(encoding="utf-8")):
                    add(row)
        except Exception:
            pass
        return rows

    def save_favorites(self):
        save_pickle(FAVORITES_DAT, self.favorites)
        FAVORITES_JSON.write_text(json.dumps(self.favorites, ensure_ascii=False, indent=2), encoding="utf-8")

    def add_favorite(self, path):
        path = normalize_path(path)
        if not path or any(row["path"].lower() == path.lower() for row in self.favorites):
            return False
        self.favorites.insert(
            0,
            {
                "name": item_name(path),
                "path": path,
                "type": path_kind(path),
                "added_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "source": "floating_widget",
                "exists": Path(path).exists(),
            },
        )
        self.save_favorites()
        return True

    def remove_favorite(self, path):
        key = normalize_path(path).lower()
        self.favorites = [row for row in self.favorites if row["path"].lower() != key]
        self.save_favorites()

    def rename_favorite(self, path, name):
        key = normalize_path(path).lower()
        for row in self.favorites:
            if row["path"].lower() == key:
                row["name"] = str(name or "").strip() or item_name(path)
        self.save_favorites()

    def save_note(self, path, note):
        path = normalize_path(path)
        note = str(note or "").strip()
        config = load_pickle(CONFIG_FILE, {})
        if not isinstance(config, dict):
            config = {}
        config.setdefault("folder_notes", {})
        config.setdefault("notes_history", {})
        previous = str(config["folder_notes"].get(path, ""))
        if note:
            config["folder_notes"][path] = note
        else:
            config["folder_notes"].pop(path, None)
        if previous != note:
            config["notes_history"].setdefault(path, []).append(
                {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "type": "edit", "note": note}
            )
        save_pickle(CONFIG_FILE, config)


class FloatingAssistant:
    def __init__(self, control_socket):
        self.control_socket = control_socket
        self.data = WidgetData()
        self.root = tk.Tk()
        self.root.title("文件助手 - 浮窗")
        self.root.configure(bg="#ff00ff")
        self.root.wm_attributes("-transparentcolor", "#ff00ff")
        self.root.overrideredirect(True)
        self.collapsed_w = 48
        self.collapsed_h = 48
        self.expanded_w = 370
        self.expanded_h = 500
        self.is_collapsed = True
        self.drag = None
        self.moved = False
        self.always_on_top = True
        self.start_expanded = False
        self.settings_window = None
        self.query = tk.StringVar()
        self.trace_id = None
        self.colors = {
            "mask": "#ff00ff",
            "bg": "#f4f6f8",
            "surface": "#ffffff",
            "surface_soft": "#f7f9fb",
            "hover": "#eef3f1",
            "line": "#d9e1e5",
            "text": "#172126",
            "muted": "#738087",
            "green": "#15835d",
            "green_soft": "#e8f5ef",
            "blue": "#246bfd",
            "red": "#c23b3b",
            "red_soft": "#fff0f0",
            "amber": "#b06c09",
        }
        self.load_visual_assets()
        self.load_position()
        self.root.attributes("-topmost", self.always_on_top)
        self.build_collapsed()
        self.build_menu()
        self.root.bind_all("<Button-3>", self.route_context_menu, add="+")
        self.root.bind_all("<MouseWheel>", self.on_mousewheel, add="+")
        self.root.bind_all("<Button-4>", self.on_mousewheel, add="+")
        self.root.bind_all("<Button-5>", self.on_mousewheel, add="+")
        self.start_control_listener()
        if self.start_expanded:
            self.root.after_idle(self.expand)

    def start_control_listener(self):
        def listen():
            self.control_socket.settimeout(0.5)
            while True:
                try:
                    client, _address = self.control_socket.accept()
                except socket.timeout:
                    if not self.root.winfo_exists():
                        return
                    continue
                except OSError:
                    return
                try:
                    client.settimeout(1.0)
                    try:
                        command = client.recv(32).decode("ascii", errors="ignore").strip().upper()
                    except socket.timeout:
                        command = ""
                finally:
                    client.close()
                if command in {"SHOW", "OPEN", "TOGGLE"}:
                    self.root.after(0, self.show_panel)

        threading.Thread(target=listen, name="floating-assistant-control", daemon=True).start()

    def load_position(self):
        config = load_pickle(WIDGET_CONFIG, {})
        self.widget_config = config if isinstance(config, dict) else {}
        self.always_on_top = bool(self.widget_config.get("always_on_top", True))
        self.start_expanded = bool(self.widget_config.get("start_expanded", False))
        try:
            configured_size = int(self.widget_config.get("collapsed_size", self.collapsed_w))
            if configured_size in (48, 60, 72):
                self.collapsed_w = self.collapsed_h = configured_size
        except (TypeError, ValueError):
            pass
        geometry = config.get("window_geometry", "48x48+188+142") if isinstance(config, dict) else "48x48+188+142"
        parts = geometry.split("+")
        try:
            self.x = int(parts[1]) if len(parts) >= 3 else 188
            self.y = int(parts[2]) if len(parts) >= 3 else 142
        except ValueError:
            self.x, self.y = 188, 142

    def save_position(self):
        config = self.widget_config if isinstance(self.widget_config, dict) else {}
        config.update(
            {
                "window_geometry": f"{self.collapsed_w}x{self.collapsed_h}+{self.root.winfo_x()}+{self.root.winfo_y()}",
                "collapsed_size": self.collapsed_w,
                "always_on_top": bool(self.always_on_top),
                "start_expanded": bool(self.start_expanded),
            }
        )
        self.widget_config = config
        save_pickle(WIDGET_CONFIG, config)

    def load_visual_assets(self):
        self.toolbar_icon = None
        self.header_icon = None
        try:
            source = Image.open(ICON_FILE).convert("RGBA")
            self.toolbar_icon = ImageTk.PhotoImage(source.resize((44, 44), Image.Resampling.LANCZOS))
            self.header_icon = ImageTk.PhotoImage(source.resize((34, 34), Image.Resampling.LANCZOS))
        except Exception:
            pass

    def apply_round_corners(self):
        try:
            self.root.update_idletasks()
            hwnd = self.root.winfo_id()
            parent = ctypes.windll.user32.GetParent(hwnd)
            if parent:
                hwnd = parent
            preference = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                33,
                ctypes.byref(preference),
                ctypes.sizeof(preference),
            )
        except Exception:
            pass

    def clear(self):
        if self.trace_id:
            try:
                self.query.trace_remove("write", self.trace_id)
            except tk.TclError:
                pass
            self.trace_id = None
        for child in self.root.winfo_children():
            if child is self.settings_window:
                continue
            child.destroy()

    def build_collapsed(self):
        self.clear()
        self.is_collapsed = True
        self.root.geometry(f"{self.collapsed_w}x{self.collapsed_h}+{self.x}+{self.y}")
        self.root.configure(bg=self.colors["surface"])
        canvas = tk.Canvas(
            self.root,
            width=self.collapsed_w,
            height=self.collapsed_h,
            bg=self.colors["surface"],
            highlightthickness=1,
            highlightbackground="#c8d1d6",
            cursor="hand2",
        )
        canvas.pack(fill="both", expand=True)
        self.toolbar_canvas = canvas
        self.toolbar_hover = -1
        self.draw_toolbar()
        canvas.bind("<Button-1>", self.on_press)
        canvas.bind("<B1-Motion>", self.on_drag)
        canvas.bind("<ButtonRelease-1>", self.on_release)
        canvas.bind("<Button-3>", self.show_menu)
        canvas.bind("<Motion>", self.on_toolbar_motion)
        canvas.bind("<Leave>", self.on_toolbar_leave)
        self.root.after_idle(self.apply_round_corners)

    def draw_toolbar(self):
        canvas = self.toolbar_canvas
        canvas.delete("all")
        if self.toolbar_hover == 0:
            canvas.create_rectangle(1, 1, 46, 46, fill="#edf6f2", outline="")

        if self.toolbar_icon:
            canvas.create_image(24, 24, image=self.toolbar_icon)
        else:
            canvas.create_rectangle(8, 15, 40, 36, fill=self.colors["green"], outline="")

        count = len(self.data.favorites)
        if count:
            label = "99+" if count > 99 else str(count)
            canvas.create_oval(32, 2, 47, 17, fill=self.colors["green"], outline="#ffffff", width=1)
            canvas.create_text(39.5, 9.5, text=label, fill="#ffffff", font=(FONT, 6, "bold"))

    def on_toolbar_motion(self, event):
        if self.toolbar_hover != 0:
            self.toolbar_hover = 0
            self.draw_toolbar()

    def on_toolbar_leave(self, _event):
        if self.toolbar_hover != -1:
            self.toolbar_hover = -1
            self.draw_toolbar()

    def show_panel(self):
        if self.is_collapsed:
            self.expand()
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", self.always_on_top)

    def expand(self):
        # Keep the compact icon anchor separate from the expanded panel's clamped position.
        self.collapsed_anchor = (self.x, self.y)
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(8, min(self.x, screen_w - self.expanded_w - 8))
        y = max(8, min(self.y, screen_h - self.expanded_h - 48))
        self.expanded_origin = (x, y)
        self.clear()
        self.is_collapsed = False
        self.data.reload()
        self.root.geometry(f"{self.expanded_w}x{self.expanded_h}+{x}+{y}")
        self.root.configure(bg=self.colors["surface"])

        outer = tk.Frame(self.root, bg=self.colors["surface"], highlightthickness=1, highlightbackground=self.colors["line"])
        outer.pack(fill="both", expand=True)

        header = tk.Frame(outer, bg=self.colors["surface"], height=54)
        header.pack(fill="x")
        header.pack_propagate(False)
        header.bind("<Button-1>", self.on_press)
        header.bind("<B1-Motion>", self.on_drag)
        header.bind("<ButtonRelease-1>", self.on_release)

        if self.header_icon:
            tk.Label(header, image=self.header_icon, bg=self.colors["surface"]).pack(side="left", padx=(11, 6))
        else:
            mark = tk.Canvas(header, width=30, height=30, bg=self.colors["surface"], highlightthickness=0)
            mark.pack(side="left", padx=(13, 8))
            mark.create_rectangle(4, 10, 26, 24, fill=self.colors["green"], outline="")
        title = tk.Frame(header, bg=self.colors["surface"])
        title.pack(side="left", fill="y", pady=9)
        tk.Label(title, text="快捷文件", bg=self.colors["surface"], fg=self.colors["text"], anchor="w", font=(FONT, 11, "bold")).pack(anchor="w")
        tk.Label(title, text=f"{len(self.data.favorites)} 常用 · {len(self.data.notes)} 备注", bg=self.colors["surface"], fg=self.colors["muted"], anchor="w", font=(FONT, 8)).pack(anchor="w")
        self.header_button(header, "×", self.collapse).pack(side="right", padx=(2, 8), pady=10)
        self.header_button(header, "⋯", self.show_menu_at_button).pack(side="right", padx=2, pady=10)

        separator = tk.Frame(outer, bg=self.colors["line"], height=1)
        separator.pack(fill="x")

        search_wrap = tk.Frame(outer, bg=self.colors["surface"])
        search_wrap.pack(fill="x", padx=12, pady=(11, 8))
        tk.Label(search_wrap, text="⌕", bg=self.colors["surface_soft"], fg=self.colors["muted"], font=("Segoe UI Symbol", 15), padx=8).pack(side="left", fill="y")
        self.search_entry = tk.Entry(
            search_wrap,
            textvariable=self.query,
            bg=self.colors["surface_soft"],
            fg=self.colors["text"],
            insertbackground=self.colors["text"],
            relief="flat",
            bd=0,
            font=(FONT, 10),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=8)
        search_wrap.configure(highlightthickness=1, highlightbackground=self.colors["line"])
        self.search_entry.bind("<Return>", lambda _event: self.open_first_match())
        self.search_entry.bind("<Escape>", lambda _event: self.collapse())
        self.trace_id = self.query.trace_add("write", lambda *_args: self.render_list())

        list_shell = tk.Frame(outer, bg=self.colors["surface"])
        list_shell.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.list_canvas = tk.Canvas(
            list_shell,
            bg=self.colors["surface"],
            highlightthickness=0,
            bd=0,
        )
        scrollbar = tk.Scrollbar(
            list_shell,
            orient="vertical",
            command=self.list_canvas.yview,
            width=9,
            relief="flat",
            bd=0,
        )
        self.list_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.list_canvas.pack(side="left", fill="both", expand=True)
        self.files_card = tk.Frame(self.list_canvas, bg=self.colors["surface"])
        list_window = self.list_canvas.create_window((0, 0), window=self.files_card, anchor="nw")
        self.files_card.bind(
            "<Configure>",
            lambda _event: self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all")),
        )
        self.list_canvas.bind(
            "<Configure>",
            lambda event: self.list_canvas.itemconfigure(list_window, width=event.width),
        )
        self.render_list()

        footer = tk.Frame(outer, bg=self.colors["surface"], height=46)
        footer.pack(fill="x", padx=12, pady=(0, 11))
        footer.pack_propagate(False)
        self.action_button(footer, "+ 文件", self.add_file).pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.action_button(footer, "+ 文件夹", self.add_folder).pack(side="left", fill="both", expand=True, padx=4)
        self.action_button(footer, "主界面", self.open_main, primary=True).pack(side="left", fill="both", expand=True, padx=(4, 0))

        self.root.after(60, self.search_entry.focus_set)
        self.root.after_idle(self.apply_round_corners)

    def header_button(self, parent, text, command):
        return tk.Button(
            parent,
            text=text,
            command=command,
            width=3,
            bd=0,
            bg=self.colors["surface"],
            fg=self.colors["muted"],
            activebackground=self.colors["hover"],
            activeforeground=self.colors["text"],
            cursor="hand2",
            font=(FONT, 11),
        )

    def action_button(self, parent, text, command, primary=False):
        bg = self.colors["blue"] if primary else self.colors["surface_soft"]
        fg = "#ffffff" if primary else self.colors["text"]
        return tk.Button(
            parent,
            text=text,
            command=command,
            bd=0,
            relief="flat",
            bg=bg,
            fg=fg,
            activebackground="#1458df" if primary else self.colors["hover"],
            activeforeground=fg,
            cursor="hand2",
            font=(FONT, 9),
        )

    def render_list(self):
        if not hasattr(self, "files_card") or not self.files_card.winfo_exists():
            return
        for child in self.files_card.winfo_children():
            child.destroy()
        keyword = self.query.get().strip().lower()
        rows = self.search_all(keyword) if keyword else self.data.favorites

        heading = tk.Frame(self.files_card, bg=self.colors["surface"])
        heading.pack(fill="x", pady=(1, 5))
        tk.Label(heading, text="搜索结果" if keyword else "常用文件", bg=self.colors["surface"], fg=self.colors["text"], font=(FONT, 9, "bold")).pack(side="left")
        tk.Label(heading, text=f"{len(rows)} 项", bg=self.colors["surface"], fg=self.colors["muted"], font=(FONT, 8)).pack(side="right")

        if not rows:
            tk.Label(self.files_card, text="没有匹配内容", bg=self.colors["surface"], fg=self.colors["muted"], font=(FONT, 10)).pack(expand=True)
            return
        for row in rows[:50]:
            self.file_row(row, keyword=bool(keyword))

    def on_mousewheel(self, event):
        if self.is_collapsed or not hasattr(self, "list_canvas"):
            return

        widget = event.widget
        inside_list = False
        while widget is not None:
            if widget is self.list_canvas or widget is self.files_card:
                inside_list = True
                break
            widget = getattr(widget, "master", None)
        if not inside_list:
            return

        button = getattr(event, "num", None)
        if button == 4:
            steps = -3
        elif button == 5:
            steps = 3
        else:
            delta = int(getattr(event, "delta", 0) or 0)
            if not delta:
                return
            steps = -int(delta / 120)
            if steps == 0:
                steps = -1 if delta > 0 else 1
            steps = max(-6, min(6, steps))
        self.list_canvas.yview_scroll(steps, "units")
        return "break"

    def search_all(self, keyword):
        rows = []
        seen = set()
        for row in self.data.favorites + self.data.notes:
            key = row["path"].lower()
            if key in seen:
                continue
            seen.add(key)
            haystack = f"{row['name']} {row['path']} {row.get('note', '')} {row.get('type', '')}".lower()
            if keyword in haystack:
                rows.append(row)
        return rows[:50]

    def file_row(self, row, keyword=False):
        background = self.colors["surface"]
        frame = tk.Frame(self.files_card, bg=background, height=50)
        frame.pack(fill="x")
        frame.pack_propagate(False)

        icon_bg = self.colors["green_soft"] if row["exists"] else self.colors["red_soft"]
        icon_fg = self.colors["green"] if row["exists"] else self.colors["red"]
        tk.Label(frame, text="▰" if row.get("type") == "文件夹" else "▤", width=3, bg=icon_bg, fg=icon_fg, font=("Segoe UI Symbol", 10)).pack(side="left", padx=(0, 8), pady=9)

        copy = tk.Frame(frame, bg=background)
        copy.pack(side="left", fill="both", expand=True, pady=6)
        name = tk.Button(
            copy,
            text=row["name"],
            command=lambda path=row["path"]: open_path(path),
            bg=background,
            fg=self.colors["text"],
            activebackground=self.colors["hover"],
            activeforeground=self.colors["text"],
            bd=0,
            anchor="w",
            padx=0,
            pady=0,
            cursor="hand2",
            font=(FONT, 9, "bold"),
        )
        name.pack(fill="x")
        frame._file_context = (row, keyword)
        hint = row.get("note") if keyword and row.get("note") else row.get("path", "")
        tk.Label(copy, text=hint, bg=background, fg=self.colors["muted"], anchor="w", font=(FONT, 7)).pack(fill="x")
        tk.Label(frame, text="●", bg=background, fg=icon_fg, font=(FONT, 7)).pack(side="right", padx=(5, 2))
        tk.Frame(self.files_card, bg="#edf0f2", height=1).pack(fill="x")

    def menu_shell(self):
        return tk.Menu(
            self.root,
            tearoff=0,
            bg="#ffffff",
            fg=self.colors["text"],
            activebackground=self.colors["green_soft"],
            activeforeground=self.colors["green"],
            bd=1,
            relief="solid",
            font=(FONT, 9),
        )

    def close_settings(self, window=None):
        target = window or self.settings_window
        if target is None:
            return
        try:
            if target.winfo_exists():
                target.destroy()
        except tk.TclError:
            pass
        if target is self.settings_window:
            self.settings_window = None

    def open_settings(self):
        if self.settings_window is not None:
            try:
                if self.settings_window.winfo_exists():
                    self.settings_window.deiconify()
                    self.settings_window.lift()
                    self.settings_window.focus_force()
                    return
            except tk.TclError:
                self.settings_window = None

        window = tk.Toplevel(self.root)
        self.settings_window = window
        window.title("文件助手设置")
        window.configure(bg=self.colors["bg"])
        window.resizable(False, False)
        window.transient(self.root)
        window.attributes("-topmost", True)
        window.protocol("WM_DELETE_WINDOW", lambda: self.close_settings(window))

        outer = tk.Frame(window, bg=self.colors["bg"], padx=22, pady=18)
        outer.pack(fill="both", expand=True)
        tk.Label(
            outer,
            text="文件助手设置",
            bg=self.colors["bg"],
            fg=self.colors["text"],
            font=(FONT, 14, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            outer,
            text="调整浮窗行为和常用入口",
            bg=self.colors["bg"],
            fg=self.colors["muted"],
            font=(FONT, 9),
            anchor="w",
        ).pack(fill="x", pady=(3, 15))

        panel = tk.Frame(outer, bg=self.colors["surface"], highlightthickness=1, highlightbackground=self.colors["line"])
        panel.pack(fill="x")

        autostart_var = tk.BooleanVar(value=autostart_enabled())
        topmost_var = tk.BooleanVar(value=self.always_on_top)
        expanded_var = tk.BooleanVar(value=self.start_expanded)
        size_var = tk.StringVar(value=str(self.collapsed_w))

        def add_check(text, variable):
            tk.Checkbutton(
                panel,
                text=text,
                variable=variable,
                anchor="w",
                padx=13,
                pady=8,
                bg=self.colors["surface"],
                fg=self.colors["text"],
                activebackground=self.colors["surface"],
                activeforeground=self.colors["text"],
                selectcolor=self.colors["green_soft"],
                font=(FONT, 10),
            ).pack(fill="x")

        add_check("开机自动启动小浮窗", autostart_var)
        add_check("始终置顶", topmost_var)
        add_check("启动时直接展开快捷面板", expanded_var)

        size_row = tk.Frame(outer, bg=self.colors["bg"])
        size_row.pack(fill="x", pady=(16, 0))
        tk.Label(
            size_row,
            text="折叠浮窗大小",
            bg=self.colors["bg"],
            fg=self.colors["text"],
            font=(FONT, 10),
        ).pack(side="left")
        size_group = tk.Frame(size_row, bg=self.colors["bg"])
        size_group.pack(side="right")
        for value, label in (("48", "小"), ("60", "标准"), ("72", "大")):
            tk.Radiobutton(
                size_group,
                text=f"{label} {value}",
                value=value,
                variable=size_var,
                indicatoron=False,
                width=6,
                bd=0,
                padx=2,
                pady=5,
                bg=self.colors["surface"],
                fg=self.colors["text"],
                selectcolor=self.colors["green_soft"],
                activebackground=self.colors["hover"],
                font=(FONT, 8),
            ).pack(side="left", padx=(4, 0))

        buttons = tk.Frame(outer, bg=self.colors["bg"])
        buttons.pack(fill="x", pady=(22, 0))

        def commit():
            try:
                set_autostart(bool(autostart_var.get()))
            except Exception as exc:
                messagebox.showerror("设置失败", str(exc), parent=window)
                return
            self.always_on_top = bool(topmost_var.get())
            self.start_expanded = bool(expanded_var.get())
            self.collapsed_w = self.collapsed_h = int(size_var.get())
            self.close_settings(window)
            self.root.attributes("-topmost", self.always_on_top)
            if self.is_collapsed:
                self.build_collapsed()
            self.save_position()

        tk.Button(
            buttons,
            text="取消",
            command=lambda: self.close_settings(window),
            bd=0,
            relief="flat",
            bg=self.colors["surface_soft"],
            fg=self.colors["text"],
            activebackground=self.colors["hover"],
            font=(FONT, 9),
            padx=15,
            pady=7,
        ).pack(side="right", padx=(8, 0))
        tk.Button(
            buttons,
            text="保存",
            command=commit,
            bd=0,
            relief="flat",
            bg=self.colors["blue"],
            fg="#ffffff",
            activebackground="#1458df",
            font=(FONT, 9),
            padx=17,
            pady=7,
        ).pack(side="right")

        window.update_idletasks()
        width, height = 410, 330
        x = max(10, self.root.winfo_x() + (self.root.winfo_width() - width) // 2)
        y = max(10, self.root.winfo_y() + (self.root.winfo_height() - height) // 2)
        window.geometry(f"{width}x{height}+{x}+{y}")
        window.focus_force()

    def build_menu(self):
        self.menu = self.menu_shell()

    def popup_menu(self, menu, x, y):
        try:
            menu.tk_popup(x, y)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def global_menu(self):
        menu = self.menu_shell()
        if self.is_collapsed:
            menu.add_command(label="展开快捷面板", command=self.show_panel)
        else:
            menu.add_command(label="收起快捷面板", command=self.collapse)
        menu.add_command(label="搜索文件和备注", command=self.open_search)
        menu.add_command(label="打开桌面主界面", command=self.open_main)
        menu.add_command(label="设置", command=self.open_settings)
        menu.add_separator()
        menu.add_command(label="添加文件到常用", command=self.add_file)
        menu.add_command(label="添加文件夹到常用", command=self.add_folder)
        menu.add_command(label="刷新常用列表", command=self.refresh_data)
        menu.add_separator()
        menu.add_command(label="打开程序终端", command=self.open_terminal)
        menu.add_command(label="打开程序目录", command=lambda: os.startfile(str(BASE_DIR)))
        menu.add_separator()
        menu.add_command(label="退出浮窗", command=self.exit)
        return menu

    def route_context_menu(self, event):
        widget = event.widget
        context = None
        while widget is not None:
            context = getattr(widget, "_file_context", None)
            if context:
                break
            widget = getattr(widget, "master", None)
        if context:
            row, keyword = context
            self.file_menu(event, row, keyword)
        else:
            self.popup_menu(self.global_menu(), event.x_root, event.y_root)
        return "break"

    def show_menu(self, event):
        self.popup_menu(self.global_menu(), event.x_root, event.y_root)
        return "break"

    def show_menu_at_button(self):
        self.popup_menu(
            self.global_menu(),
            self.root.winfo_x() + self.expanded_w - 190,
            self.root.winfo_y() + 45,
        )

    def file_menu(self, event, row, keyword):
        menu = self.menu_shell()
        menu.add_command(label="打开", command=lambda: open_path(row["path"]))
        menu.add_command(label="在资源管理器中显示", command=lambda: reveal_path(row["path"]))
        menu.add_command(label="复制路径", command=lambda: self.copy_path(row["path"]))
        menu.add_command(label="在此打开终端", command=lambda: self.open_path_terminal(row["path"]))
        menu.add_command(label="编辑备注", command=lambda: self.edit_note(row))
        menu.add_separator()
        if self.is_favorite(row["path"]):
            menu.add_command(label="重命名常用项", command=lambda: self.rename_favorite(row))
            menu.add_command(label="从常用中移除", command=lambda: self.remove_favorite(row["path"]))
        else:
            menu.add_command(label="加入常用", command=lambda: self.add_existing_favorite(row["path"]))
        self.popup_menu(menu, event.x_root, event.y_root)

    def on_press(self, event):
        self.drag = (event.x_root, event.y_root, self.root.winfo_x(), self.root.winfo_y())
        self.drag_start_window = (self.root.winfo_x(), self.root.winfo_y())
        self.drag_start_anchor = (self.x, self.y)
        self.moved = False

    def on_drag(self, event):
        if not self.drag:
            return
        x0, y0, window_x, window_y = self.drag
        dx, dy = event.x_root - x0, event.y_root - y0
        if abs(dx) > 3 or abs(dy) > 3:
            self.moved = True
        self.root.geometry(f"+{window_x + dx}+{window_y + dy}")

    def on_release(self, _event):
        was_moved = self.moved
        current_x, current_y = self.root.winfo_x(), self.root.winfo_y()
        self.drag = None
        if self.is_collapsed:
            self.x, self.y = current_x, current_y
            self.save_position()
            if not was_moved:
                self.expand()
        elif was_moved:
            start_x, start_y = self.drag_start_window
            anchor_x, anchor_y = self.drag_start_anchor
            dx, dy = current_x - start_x, current_y - start_y
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
            self.x = max(0, min(anchor_x + dx, screen_w - self.collapsed_w))
            self.y = max(0, min(anchor_y + dy, screen_h - self.collapsed_h))
            self.save_position()

    def collapse(self):
        self.build_collapsed()
        self.save_position()

    def add_file(self):
        path = filedialog.askopenfilename(title="选择常用文件")
        if path and self.data.add_favorite(path):
            self.data.reload()
            self.render_list()

    def add_folder(self):
        path = filedialog.askdirectory(title="选择常用文件夹")
        if path and self.data.add_favorite(path):
            self.data.reload()
            self.render_list()

    def add_existing_favorite(self, path):
        if self.data.add_favorite(path):
            self.refresh_data()

    def is_favorite(self, path):
        key = normalize_path(path).lower()
        return any(row["path"].lower() == key for row in self.data.favorites)

    def rename_favorite(self, row):
        name = simpledialog.askstring(
            "重命名常用项",
            "显示名称：",
            initialvalue=row.get("name") or item_name(row.get("path", "")),
            parent=self.root,
        )
        if name is not None:
            self.data.rename_favorite(row["path"], name)
            self.refresh_data()

    def edit_note(self, row):
        current = next(
            (note["note"] for note in self.data.notes if note["path"].lower() == row["path"].lower()),
            "",
        )
        note = simpledialog.askstring(
            "编辑备注",
            f"{row.get('name') or item_name(row['path'])}：",
            initialvalue=current,
            parent=self.root,
        )
        if note is not None:
            self.data.save_note(row["path"], note)
            self.refresh_data()

    def refresh_data(self):
        self.data.reload()
        if not self.is_collapsed:
            self.render_list()

    def remove_favorite(self, path):
        self.data.remove_favorite(path)
        self.refresh_data()

    def open_first_match(self):
        keyword = self.query.get().strip().lower()
        rows = self.search_all(keyword) if keyword else self.data.favorites
        if rows:
            open_path(rows[0]["path"])

    def open_search(self):
        self.show_panel()
        self.root.after(50, self.search_entry.focus_set)

    def open_main(self):
        if not notify_port(DESKTOP_CONTROL_PORT, "SHOW"):
            subprocess.Popen(
                [pythonw_executable(), str(DESKTOP_SCRIPT)],
                cwd=str(BASE_DIR),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

    def open_terminal(self):
        subprocess.Popen(["powershell.exe", "-NoExit"], cwd=str(BASE_DIR))

    def open_path_terminal(self, path):
        candidate = Path(normalize_path(path))
        folder = candidate if candidate.is_dir() else candidate.parent
        if not folder.exists():
            messagebox.showwarning("路径失效", str(folder))
            return
        subprocess.Popen(["powershell.exe", "-NoExit"], cwd=str(folder))

    def copy_path(self, path):
        self.root.clipboard_clear()
        self.root.clipboard_append(path)

    def exit(self):
        self.save_position()
        try:
            self.control_socket.close()
        except OSError:
            pass
        self.root.destroy()

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self.collapse)
        self.root.mainloop()


def reserve_widget_instance():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind(("127.0.0.1", WIDGET_CONTROL_PORT))
        server.listen(3)
        return server
    except OSError:
        server.close()
        notify_port(WIDGET_CONTROL_PORT, "SHOW")
        return None


if __name__ == "__main__":
    instance_socket = reserve_widget_instance()
    if instance_socket is not None:
        FloatingAssistant(instance_socket).run()
