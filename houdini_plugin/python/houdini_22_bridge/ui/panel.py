"""Qt Control Panel widget for Houdini 22 MCP."""

from __future__ import annotations

import datetime
from typing import Any

from .qt_compat import QtCore, QtGui, QtWidgets
from .. import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    SafetyMode,
    get_dispatcher,
    get_server_status,
    restart_server,
    start_server,
    stop_server,
)


class Houdini22MCPPanel(QtWidgets.QWidget):
    """Docked/floating Qt panel inside Houdini to control the Houdini 22 MCP bridge."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Houdini 22 MCP")
        self._last_log_count = -1
        self._build_ui()
        self._refresh()

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh)
        self._timer.start()

    def _build_ui(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Header & status row
        header_row = QtWidgets.QHBoxLayout()
        self._status_dot = QtWidgets.QLabel("●")
        self._status_dot.setFixedWidth(18)
        self._status_label = QtWidgets.QLabel("Stopped")
        self._status_label.setStyleSheet("font-weight: bold;")
        self._stats_label = QtWidgets.QLabel("")
        header_row.addWidget(self._status_dot)
        header_row.addWidget(self._status_label)
        header_row.addStretch(1)
        header_row.addWidget(self._stats_label)
        root.addLayout(header_row)

        # Controls row
        ctrl_row = QtWidgets.QHBoxLayout()
        ctrl_row.addWidget(QtWidgets.QLabel("Port:"))
        self._port_spin = QtWidgets.QSpinBox()
        self._port_spin.setRange(1024, 65535)
        self._port_spin.setValue(DEFAULT_PORT)
        ctrl_row.addWidget(self._port_spin)

        ctrl_row.addWidget(QtWidgets.QLabel("Safety:"))
        self._safety_combo = QtWidgets.QComboBox()
        self._safety_combo.addItem("Full Control (FULL)", SafetyMode.FULL.value)
        self._safety_combo.addItem("Safe Mode (SAFE)", SafetyMode.SAFE.value)
        self._safety_combo.addItem("Read Only (READ_ONLY)", SafetyMode.READ_ONLY.value)
        self._safety_combo.currentIndexChanged.connect(self._on_safety_changed)
        ctrl_row.addWidget(self._safety_combo)
        ctrl_row.addStretch(1)

        self._start_btn = QtWidgets.QPushButton("Start")
        self._stop_btn = QtWidgets.QPushButton("Stop")
        self._restart_btn = QtWidgets.QPushButton("Restart")
        self._start_btn.clicked.connect(self._on_start)
        self._stop_btn.clicked.connect(self._on_stop)
        self._restart_btn.clicked.connect(self._on_restart)
        ctrl_row.addWidget(self._start_btn)
        ctrl_row.addWidget(self._stop_btn)
        ctrl_row.addWidget(self._restart_btn)
        root.addLayout(ctrl_row)

        # Action bar
        action_row = QtWidgets.QHBoxLayout()
        action_row.addWidget(QtWidgets.QLabel("Live RPC Command Log"))
        action_row.addStretch(1)
        self._undo_btn = QtWidgets.QPushButton("Undo Last")
        self._clear_btn = QtWidgets.QPushButton("Clear Log")
        self._undo_btn.clicked.connect(self._on_undo_last)
        self._clear_btn.clicked.connect(self._on_clear_logs)
        action_row.addWidget(self._undo_btn)
        action_row.addWidget(self._clear_btn)
        root.addLayout(action_row)

        # Command log table
        self._table = QtWidgets.QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["Time", "Method", "Status", "ms", "Details"]
        )
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        root.addWidget(self._table, 1)

    def _on_start(self) -> None:
        start_server(host=DEFAULT_HOST, port=int(self._port_spin.value()))
        self._refresh()

    def _on_stop(self) -> None:
        stop_server()
        self._refresh()

    def _on_restart(self) -> None:
        restart_server(host=DEFAULT_HOST, port=int(self._port_spin.value()))
        self._refresh()

    def _on_safety_changed(self, _index: int) -> None:
        mode = self._safety_combo.currentData()
        if mode:
            get_dispatcher().safety_mode = mode
        self._refresh()

    def _on_clear_logs(self) -> None:
        get_dispatcher().clear_logs()
        self._last_log_count = -1
        self._refresh()

    def _on_undo_last(self) -> None:
        try:
            import hou  # type: ignore

            hou.undos.performUndo()
        except Exception:
            pass

    def _refresh(self) -> None:
        st = get_server_status()
        running = bool(st.get("running"))
        if running:
            self._status_dot.setStyleSheet("color: #2ecc71; font-size: 14px;")
            self._status_label.setText(
                f"Listening on {st.get('host')}:{st.get('port')}"
            )
        else:
            self._status_dot.setStyleSheet("color: #e74c3c; font-size: 14px;")
            self._status_label.setText("Stopped")

        self._start_btn.setEnabled(not running)
        self._stop_btn.setEnabled(running)

        self._stats_label.setText(
            f"Clients: {st.get('connected_clients', 0)} | "
            f"Calls: {st.get('total_calls', 0)} | "
            f"Errors: {st.get('error_calls', 0)} | "
            f"Methods: {st.get('registered_methods', 0)}"
        )

        # Sync safety combo without re-triggering signal
        cur_mode = st.get("safety_mode", SafetyMode.FULL.value)
        idx = self._safety_combo.findData(cur_mode)
        if idx >= 0 and idx != self._safety_combo.currentIndex():
            self._safety_combo.blockSignals(True)
            self._safety_combo.setCurrentIndex(idx)
            self._safety_combo.blockSignals(False)

        logs = get_dispatcher().get_logs(limit=100)
        total_seen = st.get("total_calls", 0)
        if total_seen == self._last_log_count and len(logs) == self._table.rowCount():
            return
        self._last_log_count = total_seen

        self._table.setRowCount(len(logs))
        for row_idx, entry in enumerate(reversed(logs)):
            ts = datetime.datetime.fromtimestamp(entry["timestamp"]).strftime("%H:%M:%S")
            status = entry["status"]
            detail = entry["error"] if entry["error"] else entry["summary"]
            cells = [
                ts,
                entry["method"],
                status.upper(),
                f"{entry['duration_ms']:.1f}",
                detail,
            ]
            for col, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(str(text))
                if col == 2:
                    if status == "ok":
                        item.setForeground(QtGui.QColor("#2ecc71"))
                    elif status == "blocked":
                        item.setForeground(QtGui.QColor("#f39c12"))
                    else:
                        item.setForeground(QtGui.QColor("#e74c3c"))
                self._table.setItem(row_idx, col, item)


def create_panel() -> Houdini22MCPPanel:
    """Entry point invoked by Houdini's .pypanel interface."""
    return Houdini22MCPPanel()
