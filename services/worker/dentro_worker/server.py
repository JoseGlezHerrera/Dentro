"""Serves the page and the scenes to this computer only. A phone reaches it over USB."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Empty, Queue
from typing import ClassVar
from urllib.parse import unquote, urlencode, urlsplit

from .errors import StepError
from .settings import MEASUREMENTS, SCENES, VIEWER
from .state import write_json

TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
    ".json": "application/json", ".spz": "application/octet-stream", ".sog": "application/octet-stream",
}  # fmt: skip
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,120}")
MAX_BODY = 20_000


def list_scenes(scenes: Path) -> list[dict]:
    found = []
    for file in sorted(scenes.glob("*/publish/scene.json")):
        scene = json.loads(file.read_text())
        found.append({"name": scene["name"], "title": scene["title"]})
    return found


def locate(path: str, scenes: Path, viewer: Path) -> Path | None:
    """The file behind a URL, or None. Only published files and the page itself are reachable."""
    parts = [part for part in unquote(path).split("/") if part]
    if not parts:
        return viewer / "index.html"
    if parts[0] == "scenes" and len(parts) == 3 and NAME.fullmatch(parts[1]) and FILE.fullmatch(parts[2]):
        file = scenes / parts[1] / "publish" / parts[2]
    elif len(parts) == 2 and parts[0] == "assets" and FILE.fullmatch(parts[1]):
        file = viewer / "assets" / parts[1]
    else:
        return None
    return file if file.suffix in TYPES and file.is_file() else None


class Handler(BaseHTTPRequestHandler):
    scenes, viewer, measurements = SCENES, VIEWER, MEASUREMENTS
    playlist: ClassVar[deque[str]] = deque()  # what the page should measure next
    arrived: Queue[dict] | None = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: object) -> None:
        pass

    def reply(self, status: HTTPStatus, body: bytes = b"", kind: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/scenes/index.json":
            return self.reply(HTTPStatus.OK, json.dumps(list_scenes(self.scenes)).encode())
        file = locate(path, self.scenes, self.viewer)
        if not file:
            return self.reply(HTTPStatus.NOT_FOUND)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", TYPES[file.suffix])
        self.send_header("Content-Length", str(file.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            with file.open("rb") as source:
                shutil.copyfileobj(source, self.wfile)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if self.path != "/api/measurements" or not 0 < length <= MAX_BODY:
            self.close_connection = True
            return self.reply(HTTPStatus.BAD_REQUEST)
        try:
            data = json.loads(self.rfile.read(length))
            scene, file = str(data["scene"]), str(data["file"])
            device = re.sub(r"[^A-Za-z0-9-]+", "-", str(data["device"]))[:40]
        except (ValueError, KeyError, TypeError):
            return self.reply(HTTPStatus.BAD_REQUEST)
        if not NAME.fullmatch(scene) or not FILE.fullmatch(file):
            return self.reply(HTTPStatus.BAD_REQUEST)
        data["measured"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        write_json(self.measurements / f"{scene}__{file}__{device}.json", data)
        following = self.playlist.popleft() if self.playlist else None
        if self.arrived is not None:
            self.arrived.put(data)
        self.reply(HTTPStatus.CREATED, json.dumps({"next": following}).encode())


def make_server(port: int, handler: type[Handler] = Handler) -> ThreadingHTTPServer:
    try:
        return ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as error:
        raise StepError(f"Port {port} is taken. Try another one with --port.") from error


def adb(*arguments: str) -> str:
    try:
        done = subprocess.run(["adb", *arguments], capture_output=True, text=True, timeout=20)
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        raise StepError("adb is not answering. Is the phone plugged in with USB debugging on?") from error
    if done.returncode:
        problem = done.stderr.strip() or done.stdout.strip()
        if "no devices" in problem or "unauthorized" in problem:
            raise StepError(
                "No phone ready. Plug it in by USB, turn on USB debugging and accept the notice on its screen."
            )
        raise StepError(f"adb: {problem}")
    return done.stdout.strip()


class Phone:
    """An Android phone on the USB cable. Nothing is opened on the home network."""

    def __init__(self, port: int) -> None:
        self.port = port
        adb("reverse", f"tcp:{port}", f"tcp:{port}")
        self.model = adb("shell", "getprop", "ro.product.model")

    def open(self, query: str) -> None:
        url = f"http://localhost:{self.port}/?{query}"
        adb("shell", f"am start -a android.intent.action.VIEW -d '{url}'")


def serve(port: int, phone: bool, scene: str | None) -> None:
    with make_server(port) as server:
        address = f"http://localhost:{port}/" + (f"?scene={scene}" if scene else "")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"Open {address} on this computer. Ctrl+C stops it.")
        if phone:
            device = Phone(port)
            device.open(urlencode({"scene": scene} if scene else {}))
            print(f"Opened on the phone ({device.model}). Once it has loaded, the cable can go.")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print()


def measure(
    port: int,
    only: str | None,
    seconds: int,
    *,
    open_page: Callable[[str], None] | None = None,
    handler: type[Handler] = Handler,
    patience: float = 90,
) -> int:
    """Measure every published variant, one after another in a single tab.

    The page asks for the next variant when it finishes one. Piling up tabs would
    fill the phone's memory and spoil the later results.
    """
    playlist: deque[str] = deque()
    arrived: Queue[dict] = Queue()
    tracked = type("MeasuringHandler", (handler,), {"playlist": playlist, "arrived": arrived})
    with make_server(port, tracked) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        device = "unknown"
        if open_page is None:
            phone = Phone(port)
            open_page, device = phone.open, phone.model
        for item in list_scenes(handler.scenes):
            if only and item["name"] != only:
                continue
            scene = json.loads((handler.scenes / item["name"] / "publish" / "scene.json").read_text())
            for variant in scene["variants"]:
                wanted = {"scene": item["name"], "format": variant["format"], "splats": variant["splats"]}
                playlist.append(urlencode(wanted | {"measure": seconds, "device": device}))
        done, left = 0, len(playlist)
        while left:
            if arrived.empty() and left == len(playlist):  # first one, or the page stopped answering
                open_page(playlist.popleft())
            try:
                result = arrived.get(timeout=seconds + patience)
                done += 1
                print(f"  {result['scene']} {result['file']}: {result['fps']} fps ({result['fpsSlowest']} slowest)")
            except Empty:
                print("  one variant gave no answer; going on with the next")
            left -= 1
        server.shutdown()
    return done
