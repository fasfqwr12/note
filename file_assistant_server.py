import json
import mimetypes
import os
import pickle
import subprocess
import sys
import socket
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web_app"
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
CONFIG_FILE = DATA_DIR / "main_config.dat"
FAVORITES_DAT = DATA_DIR / "favorite_files.dat"
FAVORITES_JSON = BASE_DIR / "favorite_files.json"
DEFAULT_PORT = 18765


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize_path(value):
    return str(value or "").strip().strip('"')


def item_name(path):
    path = normalize_path(path)
    return Path(path).name or path


def path_kind(path):
    p = Path(path)
    if p.is_dir():
        return "文件夹"
    if p.is_file():
        return "文件"
    return "未知"


def load_pickle(path, default):
    try:
        if path.exists():
            with path.open("rb") as f:
                return pickle.load(f)
    except Exception:
        return default
    return default


def save_pickle(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as f:
        pickle.dump(value, f)
    os.replace(tmp, path)


class Store:
    def __init__(self):
        self.lock = threading.RLock()

    def config(self):
        cfg = load_pickle(CONFIG_FILE, {})
        if not isinstance(cfg, dict):
            cfg = {}
        cfg.setdefault("folder_notes", {})
        cfg.setdefault("notes_history", {})
        return cfg

    def save_config(self, cfg):
        save_pickle(CONFIG_FILE, cfg)

    def notes(self):
        cfg = self.config()
        rows = []
        for path, note in cfg.get("folder_notes", {}).items():
            path = normalize_path(path)
            if not path:
                continue
            rows.append(
                {
                    "name": item_name(path),
                    "path": path,
                    "note": str(note or ""),
                    "type": path_kind(path),
                    "exists": Path(path).exists(),
                    "updated": self._last_history_time(cfg, path),
                }
            )
        rows.sort(key=lambda r: r["name"].lower())
        return rows

    def _last_history_time(self, cfg, path):
        history = cfg.get("notes_history", {}).get(path, [])
        if history:
            last = history[-1]
            if isinstance(last, dict):
                return last.get("time", "")
        return ""

    def save_note(self, path, note):
        path = normalize_path(path)
        note = str(note or "").strip()
        with self.lock:
            cfg = self.config()
            old = str(cfg["folder_notes"].get(path, ""))
            if note:
                cfg["folder_notes"][path] = note
            else:
                cfg["folder_notes"].pop(path, None)
            if old != note:
                cfg.setdefault("notes_history", {}).setdefault(path, []).append(
                    {"time": now_text(), "type": "edit", "note": note}
                )
            self.save_config(cfg)

    def favorites(self):
        merged = []
        seen = set()

        def add(row):
            if not isinstance(row, dict):
                return
            path = normalize_path(row.get("path", ""))
            key = path.lower()
            if not path or key in seen:
                return
            seen.add(key)
            merged.append(
                {
                    "name": row.get("name") or item_name(path),
                    "path": path,
                    "type": row.get("type") or path_kind(path),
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
        return merged

    def save_favorites(self, rows):
        with self.lock:
            save_pickle(FAVORITES_DAT, rows)
            FAVORITES_JSON.write_text(
                json.dumps(rows, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    def add_favorite(self, path):
        path = normalize_path(path)
        rows = self.favorites()
        if not path:
            return rows
        if not any(r["path"].lower() == path.lower() for r in rows):
            rows.insert(
                0,
                {
                    "name": item_name(path),
                    "path": path,
                    "type": path_kind(path),
                    "added_time": now_text(),
                    "source": "web",
                    "exists": Path(path).exists(),
                },
            )
            self.save_favorites(rows)
        return rows

    def remove_favorite(self, path):
        key = normalize_path(path).lower()
        rows = [r for r in self.favorites() if r["path"].lower() != key]
        self.save_favorites(rows)
        return rows

    def rename_favorite(self, path, name):
        key = normalize_path(path).lower()
        rows = self.favorites()
        for row in rows:
            if row["path"].lower() == key:
                row["name"] = str(name or "").strip() or item_name(path)
        self.save_favorites(rows)
        return rows

    def changes(self):
        dates = []
        data = {}
        for file in sorted(LOG_DIR.glob("changes_*.dat"), reverse=True):
            date_key = file.stem.replace("changes_", "")
            rows = load_pickle(file, {})
            if isinstance(rows, dict):
                rows = rows.get("changes", [])
            out = []
            for row in rows or []:
                out.append(self._change_dict(row))
            data[date_key] = out
            dates.append(date_key)
        return {"dates": dates, "items": data}

    def _change_dict(self, row):
        if isinstance(row, dict):
            data = row
        else:
            data = {
                "timestamp": getattr(row, "timestamp", ""),
                "event_type": getattr(row, "event_type", ""),
                "file_path": getattr(row, "file_path", ""),
                "file_size": getattr(row, "file_size", 0),
                "old_path": getattr(row, "old_path", ""),
            }
        path = normalize_path(data.get("file_path", ""))
        size = data.get("file_size") or 0
        try:
            kb = round(int(size) / 1024, 1)
        except Exception:
            kb = ""
        return {
            "timestamp": data.get("timestamp", ""),
            "event_type": data.get("event_type", ""),
            "name": item_name(path),
            "path": path,
            "size_kb": kb,
            "exists": Path(path).exists(),
        }


store = Store()


def json_response(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_body(handler):
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if not length:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def open_path(path):
    path = normalize_path(path)
    p = Path(path)
    if not p.exists():
        return False, "路径不存在"
    os.startfile(path)
    return True, "已打开"


def reveal_path(path):
    path = normalize_path(path)
    p = Path(path)
    if p.is_dir():
        os.startfile(path)
        return True, "已打开文件夹"
    if p.exists():
        subprocess.Popen(["explorer", "/select,", str(p)])
        return True, "已定位"
    return False, "路径不存在"


def terminal_path(path):
    path = normalize_path(path)
    p = Path(path)
    folder = p if p.is_dir() else p.parent
    if not folder.exists():
        return False, "路径不存在"
    subprocess.Popen(["powershell.exe", "-NoExit"], cwd=str(folder))
    return True, "已打开终端"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/state":
            json_response(
                self,
                200,
                {
                    "notes": store.notes(),
                    "favorites": store.favorites(),
                    "changes": store.changes(),
                    "meta": {
                        "base_dir": str(BASE_DIR),
                        "config_file": str(CONFIG_FILE),
                        "favorites_dat": str(FAVORITES_DAT),
                        "favorites_json": str(FAVORITES_JSON),
                        "log_dir": str(LOG_DIR),
                    },
                },
            )
            return
        if url.path == "/api/pick":
            params = parse_qs(url.query)
            kind = (params.get("kind", ["file"])[0] or "file").lower()
            path = ""
            try:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                if kind == "folder":
                    path = filedialog.askdirectory(title="选择文件夹")
                else:
                    path = filedialog.askopenfilename(title="选择文件")
                root.destroy()
            except Exception:
                path = ""
            json_response(self, 200, {"path": path})
            return
        self.serve_static(url.path)

    def do_POST(self):
        url = urlparse(self.path)
        try:
            data = read_body(self)
            path = normalize_path(data.get("path", ""))
            if url.path == "/api/note":
                store.save_note(path, data.get("note", ""))
                json_response(self, 200, {"ok": True, "notes": store.notes()})
                return
            if url.path == "/api/favorite/add":
                json_response(self, 200, {"ok": True, "favorites": store.add_favorite(path)})
                return
            if url.path == "/api/favorite/remove":
                json_response(self, 200, {"ok": True, "favorites": store.remove_favorite(path)})
                return
            if url.path == "/api/favorite/rename":
                json_response(
                    self,
                    200,
                    {"ok": True, "favorites": store.rename_favorite(path, data.get("name", ""))},
                )
                return
            if url.path == "/api/open":
                ok, msg = open_path(path)
                json_response(self, 200, {"ok": ok, "message": msg})
                return
            if url.path == "/api/reveal":
                ok, msg = reveal_path(path)
                json_response(self, 200, {"ok": ok, "message": msg})
                return
            if url.path == "/api/terminal":
                ok, msg = terminal_path(path)
                json_response(self, 200, {"ok": ok, "message": msg})
                return
            json_response(self, 404, {"ok": False, "message": "未知接口"})
        except Exception as exc:
            json_response(self, 500, {"ok": False, "message": str(exc)})

    def serve_static(self, path):
        path = unquote(path)
        if path == "/":
            path = "/index.html"
        target = (WEB_DIR / path.lstrip("/")).resolve()
        if not str(target).startswith(str(WEB_DIR.resolve())) or not target.exists():
            self.send_error(404)
            return
        content = target.read_bytes()
        mime = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def main():
    port = pick_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"文件助手 Web 版已启动: {url}")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def pick_port():
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("没有找到可用端口")


if __name__ == "__main__":
    main()
