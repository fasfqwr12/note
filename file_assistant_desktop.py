import ctypes
import json
import socket
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import webview

from file_assistant_server import DEFAULT_PORT, Handler


BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
DESKTOP_TITLE = "文件助手 - 桌面版"
CONTROL_PORT = 18764
DEFAULT_WIDTH = 1380
DEFAULT_HEIGHT = 840


def log(message):
    try:
        LOG_DIR.mkdir(exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with (LOG_DIR / "desktop.log").open("a", encoding="utf-8") as stream:
            stream.write(f"[{stamp}] {message}\n")
    except Exception:
        pass


def send_control(command="SHOW"):
    try:
        with socket.create_connection(("127.0.0.1", CONTROL_PORT), timeout=0.6) as client:
            client.sendall(command.encode("ascii"))
        return True
    except OSError:
        return False


def reserve_control_port():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", CONTROL_PORT))
    server.listen(5)
    server.settimeout(0.5)
    return server


def is_file_assistant_server(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=0.8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return isinstance(payload, dict) and "favorites" in payload and "notes" in payload
    except Exception:
        return False


def ensure_http_server():
    if is_file_assistant_server(DEFAULT_PORT):
        return DEFAULT_PORT, None

    for port in range(DEFAULT_PORT, DEFAULT_PORT + 50):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError:
            if is_file_assistant_server(port):
                return port, None
            continue
        thread = threading.Thread(target=server.serve_forever, name="file-assistant-http", daemon=True)
        thread.start()
        return port, server
    raise RuntimeError("没有找到可用的本地端口")


def focus_native_window():
    if not hasattr(ctypes, "windll"):
        return
    try:
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def callback(hwnd, _lparam):
            length = user32.GetWindowTextLengthW(hwnd)
            if not length:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value == DESKTOP_TITLE:
                found.append(hwnd)
                return False
            return True

        user32.EnumWindows(callback, 0)
        if found:
            user32.ShowWindow(found[0], 9)
            user32.SetForegroundWindow(found[0])
    except Exception as exc:
        log(f"native focus failed: {exc}")


def show_window(window):
    try:
        window.show()
        window.restore()
        try:
            window.evaluate_js("typeof loadState === 'function' && loadState({quiet: true})")
        except Exception:
            pass
        focus_native_window()
    except Exception as exc:
        log(f"show window failed: {exc}")


def control_loop(control_socket, window, stop_event):
    while not stop_event.is_set():
        try:
            client, _address = control_socket.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            client.settimeout(1.0)
            try:
                command = client.recv(32).decode("ascii", errors="ignore").strip().upper()
            except socket.timeout:
                command = ""
        finally:
            client.close()
        if command in {"SHOW", "OPEN", "RESTORE"}:
            show_window(window)


def main():
    if send_control("SHOW"):
        return

    try:
        control_socket = reserve_control_port()
    except OSError:
        send_control("SHOW")
        return

    http_server = None
    stop_event = threading.Event()
    try:
        port, http_server = ensure_http_server()
        window = webview.create_window(
            DESKTOP_TITLE,
            f"http://127.0.0.1:{port}/",
            width=DEFAULT_WIDTH,
            height=DEFAULT_HEIGHT,
            min_size=(980, 640),
            resizable=True,
            background_color="#f4f6f8",
            text_select=True,
            zoomable=False,
        )
        threading.Thread(
            target=control_loop,
            args=(control_socket, window, stop_event),
            name="file-assistant-control",
            daemon=True,
        ).start()
        webview.start(
            debug=False,
            private_mode=False,
            storage_path=str(BASE_DIR / "data" / "webview"),
        )
    except Exception as exc:
        log(f"desktop failed: {exc!r}")
        raise
    finally:
        stop_event.set()
        try:
            control_socket.close()
        except OSError:
            pass
        if http_server is not None:
            http_server.shutdown()
            http_server.server_close()


if __name__ == "__main__":
    main()
