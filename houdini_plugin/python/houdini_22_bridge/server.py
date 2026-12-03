"""Threaded TCP JSON-RPC 2.0 server running inside Houdini."""

from __future__ import annotations

import socket
import threading
from typing import Any

from .dispatcher import Dispatcher, RpcError, SafetyMode
from .protocol import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    ProtocolError,
    make_error,
    make_result,
    recv_message,
    send_message,
)


class Houdini22BridgeServer:
    """Multi-client length-prefixed TCP JSON-RPC server."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 18811,
        dispatcher: Dispatcher | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.dispatcher = dispatcher or Dispatcher(SafetyMode.FULL)
        self._sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._clients_lock = threading.Lock()
        self._client_sockets: set[socket.socket] = set()

    @property
    def is_running(self) -> bool:
        return self._sock is not None and not self._stop_event.is_set()

    @property
    def client_count(self) -> int:
        with self._clients_lock:
            return len(self._client_sockets)

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        # Update port in case port=0 (ephemeral) was passed in tests
        self.port = srv.getsockname()[1]
        srv.listen(16)
        srv.settimeout(0.5)
        self._sock = srv
        self._accept_thread = threading.Thread(
            target=self._accept_loop,
            name=f"Houdini22MCPAccept-{self.port}",
            daemon=True,
        )
        self._accept_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

        with self._clients_lock:
            clients = list(self._client_sockets)
            self._client_sockets.clear()
        for c in clients:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass

        if self._accept_thread is not None and self._accept_thread.is_alive():
            self._accept_thread.join(timeout=2.0)
        self._accept_thread = None

    def _accept_loop(self) -> None:
        while not self._stop_event.is_set() and self._sock is not None:
            try:
                client_sock, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            client_sock.settimeout(None)
            with self._clients_lock:
                self._client_sockets.add(client_sock)
            t = threading.Thread(
                target=self._handle_client,
                args=(client_sock,),
                name=f"Houdini22MCPClient-{self.port}",
                daemon=True,
            )
            t.start()

    def _handle_client(self, client_sock: socket.socket) -> None:
        try:
            while not self._stop_event.is_set():
                try:
                    msg = recv_message(client_sock)
                except ProtocolError as exc:
                    try:
                        send_message(
                            client_sock,
                            make_error(None, INVALID_REQUEST, str(exc)),
                        )
                    except OSError:
                        pass
                    break

                if msg is None:
                    break

                req_id = msg.get("id")
                method = msg.get("method")
                params = msg.get("params", {})

                if not isinstance(method, str) or not method:
                    resp = make_error(
                        req_id, INVALID_REQUEST, "Missing or invalid 'method'"
                    )
                else:
                    try:
                        result = self.dispatcher.dispatch(method, params)
                        resp = make_result(req_id, result)
                    except RpcError as exc:
                        resp = make_error(req_id, exc.code, exc.message, exc.data)
                    except Exception as exc:
                        resp = make_error(
                            req_id,
                            INTERNAL_ERROR,
                            f"Unhandled server error: {exc}",
                        )

                try:
                    send_message(client_sock, resp)
                except OSError:
                    break
        finally:
            with self._clients_lock:
                self._client_sockets.discard(client_sock)
            try:
                client_sock.close()
            except OSError:
                pass

    def status(self) -> dict[str, Any]:
        stats = self.dispatcher.get_stats()
        stats.update(
            {
                "running": self.is_running,
                "host": self.host,
                "port": self.port,
                "connected_clients": self.client_count,
            }
        )
        return stats
