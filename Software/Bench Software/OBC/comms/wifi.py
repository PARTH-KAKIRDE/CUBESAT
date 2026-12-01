"""Read-only telemetry over Wi-Fi: every OBC tick record, as one JSON line, to every
laptop connected on TCP (ground/live_view.py wifi). Commands still go over the
ground link; nothing a client sends is acted on. [wifi] in obc.toml."""
from __future__ import annotations

import json
import logging
import socket
import threading

log = logging.getLogger("wifi")


class TelemetryServer:
    def __init__(self, port: int, max_clients: int = 4):
        self.max_clients = max_clients
        self.clients: list = []
        self.lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", port))
        self.sock.listen(max_clients)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()
        log.info("Wi-Fi telemetry on TCP port %d", self.port)

    def _accept(self) -> None:
        while True:
            try:
                conn, addr = self.sock.accept()
            except OSError:
                return
            with self.lock:
                if len(self.clients) >= self.max_clients:
                    conn.close()
                    continue
                conn.settimeout(1.0)          # a stalled laptop must never hold up the OBC tick
                self.clients.append(conn)
            log.info("Wi-Fi telemetry: laptop connected from %s", addr[0])

    def broadcast(self, rec: dict) -> None:
        data = (json.dumps({"type": "tlm", **rec}, default=str) + "\n").encode()
        with self.lock:
            for c in list(self.clients):
                try:
                    c.sendall(data)
                except OSError:
                    self.clients.remove(c)
                    c.close()

    def close(self) -> None:
        self.sock.close()
        with self.lock:
            for c in self.clients:
                c.close()
            self.clients.clear()
