"""Main-thread dispatcher, safety gate, undo grouping, and command log."""

from __future__ import annotations

import threading
import time
import traceback
from collections import deque
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any, Callable

from .protocol import (
    HOUDINI_ERROR,
    INTERNAL_ERROR,
    INVALID_PARAMS,
    METHOD_NOT_FOUND,
    SAFETY_BLOCKED,
)


class SafetyMode(str, Enum):
    """Controls which RPC operations are permitted inside Houdini."""

    FULL = "full"
    SAFE = "safe"
    READ_ONLY = "read_only"


class RpcError(Exception):
    """Structured RPC error raised by dispatcher or handlers."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


@dataclass
class HandlerSpec:
    """Metadata and callable for one registered RPC method."""

    method: str
    fn: Callable[..., Any]
    mutating: bool = False
    destructive: bool = False
    destructive_predicate: Callable[[dict[str, Any]], bool] | None = None
    domain: str = "general"
    description: str = ""


@dataclass
class CommandLogEntry:
    """Execution telemetry recorded for the Qt Control Panel."""

    timestamp: float
    method: str
    domain: str
    duration_ms: float
    status: str  # "ok" | "error" | "blocked"
    error: str = ""
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_HANDLERS: dict[str, HandlerSpec] = {}


def register_handler(
    method: str,
    *,
    mutating: bool = False,
    destructive: bool = False,
    destructive_predicate: Callable[[dict[str, Any]], bool] | None = None,
    domain: str = "general",
    description: str = "",
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator to register an RPC handler function."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        _HANDLERS[method] = HandlerSpec(
            method=method,
            fn=fn,
            mutating=mutating,
            destructive=destructive,
            destructive_predicate=destructive_predicate,
            domain=domain,
            description=description,
        )
        return fn

    return decorator


def get_registered_handlers() -> dict[str, HandlerSpec]:
    """Return a shallow copy of the registered RPC handler map."""
    return dict(_HANDLERS)


def get_registered_methods() -> list[str]:
    """Return sorted list of all registered RPC method names."""
    return sorted(_HANDLERS.keys())


def _get_hou() -> Any:
    import hou  # type: ignore

    return hou


def _run_on_main_thread(fn: Callable[[], Any]) -> Any:
    """Execute `fn` on Houdini's main UI thread when UI is active."""
    try:
        hou = _get_hou()
        ui_available = bool(getattr(hou, "isUIAvailable", lambda: False)())
    except ImportError:
        ui_available = False

    if ui_available:
        try:
            import hdefereval  # type: ignore

            return hdefereval.executeInMainThreadWithResult(fn)
        except ImportError:
            pass
    return fn()


def _summarize_params(params: dict[str, Any]) -> str:
    if not params:
        return ""
    parts: list[str] = []
    for k, v in list(params.items())[:4]:
        s = repr(v)
        if len(s) > 48:
            s = s[:45] + "..."
        parts.append(f"{k}={s}")
    if len(params) > 4:
        parts.append(f"+{len(params) - 4} more")
    return ", ".join(parts)


class Dispatcher:
    """Routes JSON-RPC calls with safety checks, undo groups, and logging."""

    def __init__(
        self,
        safety_mode: SafetyMode = SafetyMode.FULL,
        max_logs: int = 500,
    ) -> None:
        self._lock = threading.RLock()
        self._safety_mode = safety_mode
        self._logs: deque[CommandLogEntry] = deque(maxlen=max_logs)
        self._total_calls = 0
        self._error_calls = 0

    @property
    def safety_mode(self) -> SafetyMode:
        with self._lock:
            return self._safety_mode

    @safety_mode.setter
    def safety_mode(self, mode: SafetyMode | str) -> None:
        new_mode = SafetyMode(mode) if not isinstance(mode, SafetyMode) else mode
        with self._lock:
            self._safety_mode = new_mode

    def get_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            entries = list(self._logs)[-limit:]
        return [e.to_dict() for e in entries]

    def clear_logs(self) -> None:
        with self._lock:
            self._logs.clear()

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "safety_mode": self._safety_mode.value,
                "total_calls": self._total_calls,
                "error_calls": self._error_calls,
                "log_count": len(self._logs),
                "registered_methods": len(_HANDLERS),
            }

    def _record_log(self, entry: CommandLogEntry) -> None:
        with self._lock:
            self._logs.append(entry)
            self._total_calls += 1
            if entry.status != "ok":
                self._error_calls += 1

    def dispatch(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Validate, enforce safety mode, run on main thread, and log."""
        t0 = time.perf_counter()
        args = params if params is not None else {}
        if not isinstance(args, dict):
            raise RpcError(INVALID_PARAMS, "JSON-RPC params must be an object")

        spec = _HANDLERS.get(method)
        if spec is None:
            raise RpcError(METHOD_NOT_FOUND, f"Unknown method: {method}")

        mode = self.safety_mode
        if mode == SafetyMode.READ_ONLY and spec.mutating:
            self._record_log(
                CommandLogEntry(
                    timestamp=time.time(),
                    method=method,
                    domain=spec.domain,
                    duration_ms=0.0,
                    status="blocked",
                    error="Blocked by READ_ONLY safety mode",
                    summary=_summarize_params(args),
                )
            )
            raise RpcError(
                SAFETY_BLOCKED,
                f"Method '{method}' is blocked because Houdini 22 MCP is in READ_ONLY mode.",
            )

        is_destructive = spec.destructive or (
            spec.destructive_predicate is not None and bool(spec.destructive_predicate(args))
        )
        if mode == SafetyMode.SAFE and is_destructive:
            self._record_log(
                CommandLogEntry(
                    timestamp=time.time(),
                    method=method,
                    domain=spec.domain,
                    duration_ms=0.0,
                    status="blocked",
                    error="Blocked by SAFE safety mode",
                    summary=_summarize_params(args),
                )
            )
            raise RpcError(
                SAFETY_BLOCKED,
                f"Method '{method}' is destructive and blocked in SAFE mode. Switch to FULL mode in the Houdini 22 MCP panel if intended.",
            )

        def _execute() -> Any:
            if spec.mutating:
                try:
                    hou = _get_hou()
                    undos = getattr(hou, "undos", None)
                except ImportError:
                    undos = None
                if undos is not None and hasattr(undos, "group"):
                    with undos.group(f"Houdini 22 MCP: {method}"):
                        return spec.fn(**args)
            return spec.fn(**args)

        try:
            result = _run_on_main_thread(_execute)
            elapsed = (time.perf_counter() - t0) * 1000.0
            self._record_log(
                CommandLogEntry(
                    timestamp=time.time(),
                    method=method,
                    domain=spec.domain,
                    duration_ms=round(elapsed, 2),
                    status="ok",
                    summary=_summarize_params(args),
                )
            )
            return result
        except RpcError as exc:
            elapsed = (time.perf_counter() - t0) * 1000.0
            self._record_log(
                CommandLogEntry(
                    timestamp=time.time(),
                    method=method,
                    domain=spec.domain,
                    duration_ms=round(elapsed, 2),
                    status="error",
                    error=exc.message,
                    summary=_summarize_params(args),
                )
            )
            raise
        except TypeError as exc:
            elapsed = (time.perf_counter() - t0) * 1000.0
            self._record_log(
                CommandLogEntry(
                    timestamp=time.time(),
                    method=method,
                    domain=spec.domain,
                    duration_ms=round(elapsed, 2),
                    status="error",
                    error=str(exc),
                    summary=_summarize_params(args),
                )
            )
            raise RpcError(
                INVALID_PARAMS, f"Invalid parameters for '{method}': {exc}"
            ) from exc
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000.0
            tb = traceback.format_exc()
            self._record_log(
                CommandLogEntry(
                    timestamp=time.time(),
                    method=method,
                    domain=spec.domain,
                    duration_ms=round(elapsed, 2),
                    status="error",
                    error=str(exc),
                    summary=_summarize_params(args),
                )
            )
            # Distinguish hou.Error if present
            code = INTERNAL_ERROR
            try:
                hou = _get_hou()
                hou_err = getattr(hou, "Error", None)
                if hou_err is not None and isinstance(exc, hou_err):
                    code = HOUDINI_ERROR
            except ImportError:
                pass
            raise RpcError(
                code,
                f"{type(exc).__name__}: {exc}",
                data={"traceback": tb},
            ) from exc
