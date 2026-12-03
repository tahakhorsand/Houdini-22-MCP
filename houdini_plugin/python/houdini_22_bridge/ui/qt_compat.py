"""PySide6-first, PySide2-fallback compatibility layer for Houdini 20.5/21/22."""

from __future__ import annotations

try:
    from PySide6 import QtCore, QtGui, QtWidgets  # type: ignore

    QT_BINDING = "PySide6"
except ImportError:  # pragma: no cover
    from PySide2 import QtCore, QtGui, QtWidgets  # type: ignore

    QT_BINDING = "PySide2"

__all__ = ["QT_BINDING", "QtCore", "QtGui", "QtWidgets"]
