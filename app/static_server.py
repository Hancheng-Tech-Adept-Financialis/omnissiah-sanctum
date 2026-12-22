"""Tiny loopback static server for the packaged frontend.

Why this exists
---------------
The frontend (``web/index.html``) references shared art and audio as
``../assets/...``.  pywebview 6.2.1 serves a local file URL through its own
HTTP server with the *directory of index.html* as the web root, so requests
for ``/assets/...`` resolve to ``web/assets/...`` and return 404 (and a
``file://`` URL behaves no better).  Serving the project root ourselves --
restricted to ``web/`` and ``assets/`` -- keeps the relative asset paths
working without touching the frontend or duplicating 15+ MB of media.

The server binds only to 127.0.0.1 on a random free port, is a daemon thread,
and supports single HTTP Range requests so ``<audio>``/``<video>`` seeking
behaves.  It never lists directories and refuses anything outside the two
allowed folders.
"""

from __future__ import annotations

import functools
import logging
import os
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

logger = logging.getLogger("sanctum.static")

#: Registry-safe MIME overrides (Windows' mimetypes database can map .js to
#: text/plain, which makes Chromium refuse module/classic scripts).
_MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
}

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_CHUNK = 64 * 1024


class _SanctumStaticHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "OmnissiahSanctum/1.0"
    sys_version = ""

    # Silence the default per-request stderr logging; keep debug logs available.
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        logger.debug("static %s - " + fmt, self.address_string(), *args)

    def log_error(self, fmt: str, *args: Any) -> None:  # noqa: A003
        logger.debug("static error %s - " + fmt, self.address_string(), *args)

    def _allowed_file(self) -> Path | None:
        roots = getattr(self.server, "allowed_roots", ())
        try:
            translated = self.translate_path(self.path)
            candidate = Path(translated).resolve()
        except (OSError, ValueError):
            return None
        for root in roots:
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            if candidate.is_file():
                return candidate
            return None
        return None

    def _content_type(self, path: Path) -> str:
        override = _MIME_OVERRIDES.get(path.suffix.lower())
        if override:
            return override
        guessed, _encoding = self.guess_type(str(path))
        return guessed or "application/octet-stream"

    @staticmethod
    def _parse_range(header: str, size: int) -> tuple[int, int] | None:
        """Return inclusive (start, end) or None for unsatisfiable/multi-range."""

        value = header.strip()
        if "," in value:
            return None  # multi-range: fall back to a normal 200 full response
        match = _RANGE_RE.match(value)
        if not match:
            return None
        first, second = match.group(1), match.group(2)
        if not first and not second:
            return None
        try:
            if first:
                start = int(first)
                end = int(second) if second else size - 1
            else:
                length = int(second)
                if length <= 0:
                    return None
                start = max(0, size - length)
                end = size - 1
        except ValueError:
            return None
        if start >= size or end < start:
            return None
        return start, min(end, size - 1)

    def send_head(self):  # type: ignore[override]
        self._range_len: int | None = None
        path = self._allowed_file()
        if path is None:
            self.send_error(404, "Not Found")
            return None
        try:
            handle = open(path, "rb")
            stat = os.fstat(handle.fileno())
            size = stat.st_size
        except OSError:
            self.send_error(404, "Not Found")
            return None

        content_type = self._content_type(path)
        range_header = self.headers.get("Range")
        start, end = 0, size - 1
        status = 200
        if range_header:
            parsed = self._parse_range(range_header, size)
            if parsed is None and "," not in range_header and range_header.strip().startswith("bytes="):
                # Explicitly unsatisfiable single range -> 416.
                try:
                    handle.close()
                except OSError:
                    pass
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                return None
            if parsed is not None:
                start, end = parsed
                status = 206
                self._range_len = end - start + 1

        try:
            if status == 206:
                handle.seek(start)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Last-Modified", self.date_time_string(stat.st_mtime))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
        except OSError:
            handle.close()
            self._range_len = None
            return None
        return handle

    def copyfile(self, source, outputfile):  # type: ignore[override]
        remaining = getattr(self, "_range_len", None)
        try:
            if remaining is None:
                super().copyfile(source, outputfile)
                return
            while remaining > 0:
                chunk = source.read(min(_CHUNK, remaining))
                if not chunk:
                    break
                outputfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Chromium routinely aborts range/media streams; not an error.
            logger.debug("static client aborted download")
        finally:
            self._range_len = None


class _SanctumHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32


class SanctumStaticServer:
    """Loopback-only static file server rooted at the project directory."""

    def __init__(
        self,
        project_root: str | os.PathLike[str],
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        allowed: tuple[str, ...] = ("web", "assets"),
    ) -> None:
        self.project_root = Path(project_root).resolve()
        self.host = host
        self.port = int(port)
        self.allowed_roots = tuple((self.project_root / name).resolve() for name in allowed)
        self._httpd: _SanctumHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._httpd is not None and self._thread is not None and self._thread.is_alive()

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def page_url(self, relative: str = "web/index.html") -> str:
        return self.base_url + relative.lstrip("/").replace("\\", "/")

    def start(self) -> str:
        """Start serving in a daemon thread and return the base URL."""

        if self._httpd is not None:
            return self.base_url
        handler = functools.partial(_SanctumStaticHandler, directory=str(self.project_root))
        httpd = _SanctumHTTPServer((self.host, self.port), handler)
        httpd.allowed_roots = self.allowed_roots  # type: ignore[attr-defined]
        self._httpd = httpd
        self.port = int(httpd.server_address[1])
        thread = threading.Thread(
            target=httpd.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="SanctumStaticServer",
            daemon=True,
        )
        self._thread = thread
        thread.start()
        logger.info(
            "本地静态资源服务已启动：%s（仅 %s，根目录受限）",
            self.base_url,
            ", ".join(str(p.name) for p in self.allowed_roots),
        )
        return self.base_url

    def stop(self) -> None:
        httpd, thread = self._httpd, self._thread
        self._httpd = None
        self._thread = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                logger.debug("关闭静态服务器失败", exc_info=True)
            try:
                httpd.server_close()
            except Exception:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        if httpd is not None:
            logger.info("本地静态资源服务已停止")

    def __enter__(self) -> "SanctumStaticServer":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()
