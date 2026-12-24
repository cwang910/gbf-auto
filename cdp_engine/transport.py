"""CDP transport adapted from ianchan213-netizen/gbf-cdp@87d7af8 (cdp.py).

Used only for a verified loopback page endpoint from our own Chrome profile.
"""

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import time
from contextlib import suppress

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class CDPError(RuntimeError):
    def __init__(self, method, error):
        self.method = method
        self.error = error
        super().__init__(f"{method} failed: {json.dumps(error)[:400]}")


# ============================ WebSocket (RFC 6455) ============================


class WebSocket:
    def __init__(self, url, timeout=30.0):
        if not url.startswith("ws://"):
            raise ValueError(f"only ws:// is supported: {url!r}")
        rest = url[5:]
        hostport, _, path = rest.partition("/")
        host, _, port = hostport.partition(":")
        if (
            host != "127.0.0.1"
            or not port.isdecimal()
            or not path.startswith("devtools/page/")
        ):
            raise ValueError("Expected a local Chrome page")
        self.path = "/" + path
        self._send_lock = threading.Lock()
        self._buf = b""
        self.sock = socket.create_connection((host, int(port or 80)), timeout=timeout)
        try:
            self._handshake(host, port)
        except (OSError, ValueError):
            self.close()
            raise

    def _handshake(self, host, port):
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {self.path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self.sock.sendall(request.encode("ascii"))
        header = self._read_until(b"\r\n\r\n")
        status = header.split(b"\r\n", 1)[0].decode("latin-1", "replace")
        if " 101" not in status:
            raise ConnectionError(f"websocket handshake failed: {status}")
        expected = base64.b64encode(
            hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        if ("sec-websocket-accept: " + expected.lower()).encode(
            "ascii"
        ) not in header.lower():
            raise ConnectionError("websocket handshake: bad Sec-WebSocket-Accept")

    # ---- raw socket helpers ----
    def _read_until(self, marker):
        while marker not in self._buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("websocket closed during handshake")
            self._buf += chunk
            if len(self._buf) > 65536 and marker not in self._buf:
                raise ConnectionError("WebSocket handshake too large")
        end = self._buf.index(marker) + len(marker)
        out, self._buf = self._buf[:end], self._buf[end:]
        return out

    def _read_exact(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("websocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _read_frame(self):
        head = self._read_exact(2)
        fin = bool(head[0] & 0x80)
        opcode = head[0] & 0x0F
        masked = bool(head[1] & 0x80)
        length = head[1] & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._read_exact(8))[0]
        if length > 32 * 1024 * 1024:
            raise ConnectionError("CDP frame too large")
        mask = self._read_exact(4) if masked else None
        payload = self._read_exact(length) if length else b""
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return fin, opcode, payload

    def _send_frame(self, opcode, payload):
        header = bytes([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header += bytes([0x80 | length])
        elif length < 65536:
            header += bytes([0x80 | 126]) + struct.pack(">H", length)
        else:
            header += bytes([0x80 | 127]) + struct.pack(">Q", length)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self._send_lock:
            self.sock.sendall(header + mask + masked)

    # ---- public ----
    def send_text(self, text):
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_message(self):
        """回傳一條完整文字訊息；收到 close 就回傳 None。"""
        chunks = []
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == 0x8:
                with suppress(OSError):
                    self._send_frame(0x8, b"")
                return None
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode in (0x1, 0x2):
                chunks = [payload]
            elif opcode == 0x0:
                chunks.append(payload)
            else:
                raise ConnectionError(f"unexpected websocket opcode {opcode}")
            if fin:
                return b"".join(chunks).decode("utf-8", "replace")

    def close(self):
        with suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        with suppress(OSError):
            self.sock.close()


# ================================ CDP session ================================


class CDP:
    def __init__(self, ws_url, timeout=30.0):
        self.ws = WebSocket(ws_url, timeout=timeout)
        # The reader can be idle throughout a multi-minute wait. Only individual
        # requests time out. Closing the socket wakes the reader.
        self.ws.sock.settimeout(None)
        self.timeout = timeout
        self._cv = threading.Condition()
        self._pending = {}

        self._next_id = 1
        self._closed = False
        self._error = None
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    @property
    def closed(self):
        with self._cv:
            return self._closed

    def _read_loop(self):
        try:
            while True:
                raw = self.ws.recv_message()
                if raw is None:
                    break
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                mid = msg.get("id")
                with self._cv:
                    if mid is not None and mid in self._pending:
                        self._pending[mid] = msg
                        self._cv.notify_all()
        except Exception as e:  # noqa: BLE001 - 連線斷了要通知所有等待者
            with self._cv:
                self._error = e
        finally:
            self.ws.close()
            with self._cv:
                self._closed = True
                self._cv.notify_all()

    def send(self, method, params=None, timeout=None):
        with self._cv:
            if self._closed:
                raise ConnectionError(f"CDP 連線已斷：{self._error!r}")
            mid = self._next_id
            self._next_id += 1
            self._pending[mid] = None
        payload = json.dumps({"id": mid, "method": method, "params": params or {}})
        try:
            self.ws.send_text(payload)
        except OSError:
            with self._cv:
                self._pending.pop(mid, None)
            raise
        deadline = time.monotonic() + (timeout or self.timeout)
        with self._cv:
            while self._pending.get(mid) is None:
                if self._closed:
                    self._pending.pop(mid, None)
                    raise ConnectionError(f"CDP 連線斷了（{method}）：{self._error!r}")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._pending.pop(mid, None)
                    raise TimeoutError(
                        f"CDP {method} 等 {timeout or self.timeout:.0f}s 都沒有回應"
                    )
                self._cv.wait(min(0.2, remaining))
            msg = self._pending.pop(mid)
        if "error" in msg:
            raise CDPError(method, msg["error"])
        return msg.get("result", {})

    def evaluate(self, expression, timeout=None):
        result = self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": False,
                "userGesture": False,
            },
            timeout,
        )
        details = result.get("exceptionDetails")
        if details:
            raise RuntimeError(f"JS 執行出錯：{json.dumps(details)[:300]}")
        value = (result.get("result") or {}).get("value")
        return value

    def close(self):
        self.ws.close()
