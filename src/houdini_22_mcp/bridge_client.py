"""Async TCP JSON-RPC 2.0 client connecting to the Houdini 22 MCP bridge."""

from __future__ import annotations

import asyncio
import json
import struct
from typing import Any

HEADER_STRUCT = struct.Struct("!I")
MAX_PAYLOAD_BYTES = 64 * 1024 * 1024


class BridgeError(Exception):
    """Raised when the Houdini bridge returns a JSON-RPC error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class BridgeConnectionError(BridgeError):
    """Raised when unable to connect to or communicate with Houdini."""

    def __init__(self, message: str) -> None:
        super().__init__(-32000, message)


class BridgeClient:
    """Async length-prefixed JSON-RPC 2.0 client with auto-reconnect."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 18811,
        timeout: float = 120.0,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self._next_id = 1

    @property
    def is_connected(self) -> bool:
        return (
            self._writer is not None
            and not self._writer.is_closing()
            and self._reader is not None
        )

    async def connect(self) -> None:
        if self.is_connected:
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=min(self.timeout, 10.0),
            )
        except OSError as exc:
            raise BridgeConnectionError(
                f"Cannot connect to Houdini 22 MCP bridge at {self.host}:{self.port} ({exc}). "
                "Open Houdini 22 and start the 'Houdini 22 MCP' panel or shelf button."
            ) from exc
        except asyncio.TimeoutError as exc:
            raise BridgeConnectionError(
                f"Timed out connecting to Houdini 22 MCP bridge at {self.host}:{self.port}."
            ) from exc

    async def close(self) -> None:
        writer = self._writer
        self._reader = None
        self._writer = None
        if writer is not None:
            try:
                writer.close()
                await writer.wait_closed()
            except OSError:
                pass

    async def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Send one JSON-RPC request and return its result (with 1 auto-reconnect retry)."""
        async with self._lock:
            last_err: Exception | None = None
            for attempt in range(2):
                try:
                    await self.connect()
                    assert self._reader is not None and self._writer is not None
                    req_id = self._next_id
                    self._next_id += 1
                    payload = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "method": method,
                        "params": params if params is not None else {},
                    }
                    body = json.dumps(
                        payload, ensure_ascii=False, default=str
                    ).encode("utf-8")
                    if len(body) > MAX_PAYLOAD_BYTES:
                        raise BridgeError(-32600, "Outgoing payload too large")
                    self._writer.write(HEADER_STRUCT.pack(len(body)) + body)
                    await self._writer.drain()

                    header = await asyncio.wait_for(
                        self._reader.readexactly(HEADER_STRUCT.size),
                        timeout=self.timeout,
                    )
                    (resp_len,) = HEADER_STRUCT.unpack(header)
                    if resp_len == 0 or resp_len > MAX_PAYLOAD_BYTES:
                        raise BridgeConnectionError(
                            f"Invalid response frame length: {resp_len}"
                        )
                    resp_body = await asyncio.wait_for(
                        self._reader.readexactly(resp_len),
                        timeout=self.timeout,
                    )
                    resp = json.loads(resp_body.decode("utf-8"))
                    if "error" in resp and resp["error"] is not None:
                        err = resp["error"]
                        raise BridgeError(
                            int(err.get("code", -32000)),
                            str(err.get("message", "Unknown Houdini RPC error")),
                            err.get("data"),
                        )
                    return resp.get("result")
                except (
                    OSError,
                    asyncio.IncompleteReadError,
                    asyncio.TimeoutError,
                    BridgeConnectionError,
                ) as exc:
                    last_err = exc
                    await self.close()
                    if attempt == 0:
                        continue
            if isinstance(last_err, BridgeError):
                raise last_err
            raise BridgeConnectionError(
                f"Lost connection to Houdini 22 MCP bridge at {self.host}:{self.port}: {last_err}"
            )
