"""Length-prefixed JSON-RPC 2.0 wire protocol for Houdini 22 MCP.

Uses Python standard library only so it runs cleanly inside Houdini 22
(Python 3.13) and external Python 3.10+ processes alike.
"""

from __future__ import annotations

import json
import socket
import struct
from typing import Any

HEADER_STRUCT = struct.Struct("!I")
MAX_PAYLOAD_BYTES = 64 * 1024 * 1024  # 64 MB

# JSON-RPC 2.0 standard and Houdini 22 MCP error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
SAFETY_BLOCKED = -32001
HOUDINI_ERROR = -32002


class ProtocolError(Exception):
    """Raised when wire framing or JSON decoding fails."""


def encode_message(payload: dict[str, Any]) -> bytes:
    """Serialize a dictionary as a length-prefixed UTF-8 JSON frame."""
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    if len(body) > MAX_PAYLOAD_BYTES:
        raise ProtocolError(
            f"Payload size {len(body)} exceeds max {MAX_PAYLOAD_BYTES} bytes"
        )
    return HEADER_STRUCT.pack(len(body)) + body


def send_message(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Send a framed JSON-RPC message over a blocking socket."""
    frame = encode_message(payload)
    sock.sendall(frame)


def recv_exact(sock: socket.socket, num_bytes: int) -> bytes | None:
    """Read exactly `num_bytes` from socket; returns None on clean EOF at boundary."""
    chunks: list[bytes] = []
    received = 0
    while received < num_bytes:
        chunk = sock.recv(num_bytes - received)
        if not chunk:
            if received == 0:
                return None
            raise ProtocolError(
                f"Unexpected EOF after {received}/{num_bytes} bytes"
            )
        chunks.append(chunk)
        received += len(chunk)
    return b"".join(chunks)


def recv_message(sock: socket.socket) -> dict[str, Any] | None:
    """Receive one length-prefixed JSON-RPC message; returns None on clean EOF."""
    header = recv_exact(sock, HEADER_STRUCT.size)
    if header is None:
        return None
    (length,) = HEADER_STRUCT.unpack(header)
    if length == 0:
        raise ProtocolError("Received empty frame")
    if length > MAX_PAYLOAD_BYTES:
        raise ProtocolError(
            f"Incoming payload size {length} exceeds max {MAX_PAYLOAD_BYTES} bytes"
        )
    body = recv_exact(sock, length)
    if body is None:
        raise ProtocolError("EOF while reading payload body")
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"Invalid JSON payload: {exc}") from exc
    if not isinstance(data, dict):
        raise ProtocolError("JSON-RPC payload must be a JSON object")
    return data


def make_request(
    method: str, params: dict[str, Any] | None = None, req_id: Any = 1
) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 request object."""
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "method": method,
        "params": params if params is not None else {},
    }


def make_result(req_id: Any, result: Any) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 success response."""
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    }


def make_error(
    req_id: Any, code: int, message: str, data: Any = None
) -> dict[str, Any]:
    """Build a JSON-RPC 2.0 error response."""
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": err,
    }
