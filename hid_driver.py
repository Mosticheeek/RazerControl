"""USB HID protocol driver and background worker thread for Razer DeathAdder V3 Pro.

Protocol overview (compatible with OpenRazer 90-byte Razer HID feature reports):
  * Transport: USB HID Feature Report, Report ID 0x00 + 90-byte packet (91 bytes total).
  * Packet layout:
      byte 0      : status (0x00 request, 0x01 busy, 0x02 success, 0x03 failure, 0x04 timeout, 0x05 unsupported)
      byte 1      : transaction ID (0x1F or 0x3F depending on dongle / wired interface)
      bytes 2..4  : remaining packets / protocol type (0x00)
      byte 5      : data_size (number of argument bytes)
      byte 6      : command_class
      byte 7      : command_id
      bytes 8..87 : arguments (up to 80 bytes, zero-padded)
      byte 88     : CRC = XOR of bytes[2:88]
      byte 89     : reserved (0x00)
  * Implemented commands (read/write runtime settings only; no firmware commands):
      0x00 / 0xC0 : Get polling rate v2 (125..8000 Hz)
      0x00 / 0x40 : Set polling rate v2 (125..8000 Hz)
      0x00 / 0x85 : Get legacy polling rate (125/500/1000 Hz)
      0x00 / 0x05 : Set legacy polling rate (125/500/1000 Hz)
      0x04 / 0x86 : Get DPI stages (up to 5 stages, 100..30000 DPI)
      0x04 / 0x06 : Set DPI stages table and active stage index
      0x04 / 0x05 : Set active XY DPI directly
      0x07 / 0x80 : Get battery level (0..255 mapped to 0..100%)
      0x07 / 0x84 : Get charging state (0x01 = charging)
  * Device safety: connect() strictly filters enumerated USB devices against KNOWN_PIDS
    so unrelated Razer peripherals (keyboards, headsets, docks) are never opened or probed.
"""

from __future__ import annotations

import ctypes
import logging
import queue
import sys
import time
from typing import Any

import hid
from PySide6.QtCore import QObject, QThread, Signal


def get_idle_seconds() -> float:
    """Return seconds elapsed since the last user keyboard/mouse input on Windows."""
    if sys.platform != "win32":
        return 0.0

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    lii = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        return ((ctypes.windll.kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0
    return 0.0


class RazerMouseHID:
    """Low-level USB HID driver restricted to Razer DeathAdder V3 Pro and HyperPolling Dongle PIDs."""

    VID: int = 0x1532
    KNOWN_PIDS: dict[int, str] = {
        0x00B3: "HyperPolling Dongle",
        0x00C3: "DeathAdder V3 Pro (HyperPolling)",
        0x00B7: "DeathAdder V3 Pro (Wireless)",
        0x00B6: "DeathAdder V3 Pro (Wired)",
        0x00C2: "DeathAdder V3 Pro (Wired v2)",
    }
    PID_PRIORITY: tuple[int, ...] = (0x00B3, 0x00C3, 0x00B7, 0x00B6, 0x00C2)

    # Polling rate v2 (cmd 0x00/0x40 and 0x00/0xC0) value mapping
    POLL2_TO_BYTE: dict[int, int] = {
        8000: 0x01,
        4000: 0x02,
        2000: 0x04,
        1000: 0x08,
        500: 0x10,
        250: 0x20,
        125: 0x40,
    }
    BYTE_TO_POLL2: dict[int, int] = {v: k for k, v in POLL2_TO_BYTE.items()}

    # Legacy polling rate (cmd 0x00/0x05 and 0x00/0x85) fallback mapping
    LEGACY_POLL: dict[int, int] = {1000: 0x01, 500: 0x02, 125: 0x08}
    BYTE_TO_LEGACY: dict[int, int] = {v: k for k, v in LEGACY_POLL.items()}

    def __init__(self) -> None:
        self.device: Any = None
        self.device_name: str = "Не подключено"
        self.connected: bool = False
        self.tx_id: int = 0x1F
        self.use_poll2: bool = True

    def close(self) -> None:
        """Close the active HID handle and reset connection state."""
        if self.device:
            try:
                self.device.close()
            except Exception as exc:
                logging.debug("HID close failed: %s", exc)
        self.device = None
        self.connected = False
        self.device_name = "Не подключено"

    def enumerate_supported_devices(self) -> list[dict[str, Any]]:
        """Enumerate only whitelisted DeathAdder V3 Pro / HyperPolling Dongle interfaces."""
        devices = hid.enumerate(self.VID)
        filtered = [d for d in devices if d.get("product_id") in self.KNOWN_PIDS]
        filtered.sort(
            key=lambda d: (
                self.PID_PRIORITY.index(d["product_id"]),
                d.get("interface_number", 99),
            )
        )
        return filtered

    def connect(self) -> bool:
        """Connect to the highest-priority supported DeathAdder V3 Pro HID interface."""
        self.close()
        try:
            devices = self.enumerate_supported_devices()
        except Exception as exc:
            logging.error("HID enumerate failed: %s", exc)
            return False
        if not devices:
            return False

        for info in devices:
            pid = info["product_id"]
            dev = hid.device()
            try:
                dev.open_path(info["path"])
                self.device = dev
                for tx in (0x1F, 0x3F):
                    self.tx_id = tx
                    # Probe polling v2 first (8K dongle / modern firmware)
                    if self._send_cmd(0x00, 0xC0, bytes([0x00, 0x00]), 0x02, 2) is not None:
                        self.use_poll2 = True
                        self.device_name = self.KNOWN_PIDS[pid]
                        self.connected = True
                        return True
                    # Fallback probe: legacy polling or battery read
                    r = self._send_cmd(0x00, 0x85, bytes([0x00]), 0x01, 2) or self._send_cmd(
                        0x07, 0x80, bytes([0x00, 0x00]), 0x02, 2
                    )
                    if r is not None:
                        self.use_poll2 = pid in (0x00B3, 0x00C3, 0x00B6, 0x00C2)
                        self.device_name = self.KNOWN_PIDS[pid]
                        self.connected = True
                        return True
            except Exception as exc:
                logging.debug("HID probe failed for PID 0x%04X: %s", pid, exc)
            try:
                dev.close()
            except Exception as exc:
                logging.debug("HID handle cleanup failed for PID 0x%04X: %s", pid, exc)
            self.device = None
        return False

    def _send_cmd(
        self,
        cmd_cls: int,
        cmd_id: int,
        args: bytes = b"",
        data_size: int | None = None,
        retries: int = 3,
    ) -> bytes | None:
        """Send a 90-byte Razer HID feature report and return the 90-byte response on status 0x02."""
        if not self.device:
            return None
        pkt = bytearray(90)
        pkt[1] = self.tx_id
        pkt[5] = len(args) if data_size is None else data_size
        pkt[6] = cmd_cls
        pkt[7] = cmd_id
        pkt[8 : 8 + len(args)] = args
        crc = 0
        for b in pkt[2:88]:
            crc ^= b
        pkt[88] = crc
        # Prepend HID Report ID 0x00 required by hidapi on Windows
        payload = b"\x00" + bytes(pkt)
        for _ in range(retries):
            try:
                if self.device.send_feature_report(payload) < 0:
                    return None
                time.sleep(0.016)
                raw = self.device.get_feature_report(0x00, 91)
                if not raw:
                    continue
                resp = bytes(raw[1:91]) if len(raw) >= 91 else bytes(raw)
                if len(resp) >= 90 and resp[0] == 0x02 and resp[6] == cmd_cls and resp[7] == cmd_id:
                    return resp
                if len(resp) >= 1 and resp[0] == 0x01:
                    # 0x01 = device busy, wait briefly before retrying
                    time.sleep(0.028)
            except Exception as exc:
                logging.debug("HID command 0x%02X/0x%02X failed: %s", cmd_cls, cmd_id, exc)
                return None
        return None

    def get_battery(self) -> tuple[int | None, bool]:
        """Read battery percentage (0..100) and charging flag."""
        if not self.connected:
            return None, False
        rl = self._send_cmd(0x07, 0x80, bytes([0x00, 0x00]), 0x02)
        rc = self._send_cmd(0x07, 0x84, bytes([0x00, 0x00]), 0x02)
        level = min(100, max(0, round(rl[9] * 100 / 255))) if rl else None
        charging = bool(rc and rc[9] == 0x01)
        return level, charging

    def get_polling_rate(self) -> int | None:
        """Read current USB polling rate in Hz."""
        if not self.connected:
            return None
        if self.use_poll2:
            r = self._send_cmd(0x00, 0xC0, bytes([0x00, 0x00]), 0x02)
            if r:
                v = self.BYTE_TO_POLL2.get(r[9]) or self.BYTE_TO_POLL2.get(r[8])
                if v:
                    return v
        r = self._send_cmd(0x00, 0x85, bytes([0x00]), 0x01)
        return self.BYTE_TO_LEGACY.get(r[8]) if r else None

    def set_polling_rate(self, hz: int) -> bool:
        """Write USB polling rate in Hz (125..8000)."""
        if not self.connected:
            return False
        ok = False
        if hz in self.POLL2_TO_BYTE:
            rb = self.POLL2_TO_BYTE[hz]
            ok = bool(
                self._send_cmd(0x00, 0x40, bytes([0x00, rb]), 0x02)
                or self._send_cmd(0x00, 0x40, bytes([0x01, rb]), 0x02)
            )
        if not ok and hz in self.LEGACY_POLL:
            ok = self._send_cmd(0x00, 0x05, bytes([self.LEGACY_POLL[hz]]), 0x01) is not None
        return ok

    def get_dpi_stages(self) -> tuple[list[int], int] | None:
        """Read the 5-stage DPI table and active zero-based stage index."""
        if not self.connected:
            return None
        r = self._send_cmd(0x04, 0x86, bytes([0x01]), 0x26, 2)
        if not r:
            return None
        active_idx = max(0, min(4, r[9] - 1))
        cnt = max(1, min(5, r[10]))
        stages = [max(100, min(30000, (r[11 + i * 7 + 1] << 8) | r[11 + i * 7 + 2])) for i in range(cnt)]
        while len(stages) < 5:
            stages.append(6400)
        return stages[:5], active_idx

    def set_dpi_stages(self, stages: list[int], active_idx: int) -> bool:
        """Write all 5 DPI stages and immediately apply the active XY DPI."""
        if not self.connected:
            return False
        args = bytearray(0x26)
        args[0] = 0x01  # varstore
        args[1] = max(1, min(5, active_idx + 1))
        args[2] = min(5, len(stages))
        for i, d in enumerate(stages[:5]):
            d = max(100, min(30000, int(d)))
            o = 3 + i * 7
            args[o] = i
            args[o + 1] = (d >> 8) & 0xFF
            args[o + 2] = d & 0xFF
            args[o + 3] = (d >> 8) & 0xFF
            args[o + 4] = d & 0xFF
        ok1 = self._send_cmd(0x04, 0x06, bytes(args), 0x26) is not None
        ad = max(100, min(30000, int(stages[active_idx])))
        ok2 = (
            self._send_cmd(
                0x04,
                0x05,
                bytes([0x01, (ad >> 8) & 0xFF, ad & 0xFF, (ad >> 8) & 0xFF, ad & 0xFF, 0, 0]),
                0x07,
            )
            is not None
        )
        return ok1 or ok2


class MouseWorkerThread(QThread):
    """Dedicated background HID I/O thread with command coalescing and Sleep Guard."""

    connected_state = Signal(bool, str, object, object, object, object, bool)
    dpi_changed = Signal(list, int)
    status_updated = Signal(object, object, bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.driver = RazerMouseHID()
        self._cmd_q: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._running: bool = True
        self._suppress_until: float = 0.0
        self._last_stages: list[int] | None = None
        self._last_idx: int | None = None
        self._last_fast: float = 0.0
        self._last_slow: float = 0.0
        self._last_auto_reconn: float = 0.0
        self._fail_count: int = 0
        self.sleep_guard_sec: int = 45

    def post_reconnect(self) -> None:
        self._cmd_q.put(("reconnect", None))

    def post_polling_rate(self, hz: int) -> None:
        self._cmd_q.put(("poll", hz))

    def post_dpi_stages(self, stages: list[int], active_idx: int) -> None:
        self._cmd_q.put(("dpi", (list(stages), active_idx)))

    def post_preset(self, hz: int, stages: list[int], active_idx: int) -> None:
        self._cmd_q.put(("preset", (hz, list(stages), active_idx)))

    def stop(self) -> None:
        self._running = False
        self._cmd_q.put(("stop", None))
        self.wait(1800)

    def _drain_and_coalesce(self, first_item: tuple[str, Any]) -> dict[str, Any]:
        batch: dict[str, Any] = {}
        items = [first_item]
        while True:
            try:
                items.append(self._cmd_q.get_nowait())
            except queue.Empty:
                break
        for kind, payload in items:
            if kind == "stop":
                return {"stop": True}
            if kind == "preset":
                hz, st, idx = payload
                batch["poll"] = hz
                batch["dpi"] = (st, idx)
            else:
                batch[kind] = payload
        return batch

    def _do_connect(self) -> None:
        ok = self.driver.connect()
        self._fail_count = 0
        self._last_auto_reconn = time.monotonic()
        if ok:
            rate = self.driver.get_polling_rate()
            dd = self.driver.get_dpi_stages()
            bat, chg = self.driver.get_battery()
            st, idx = dd if dd else (None, None)
            if st is not None:
                self._last_stages, self._last_idx = list(st), idx
            self._suppress_until = time.monotonic() + 1.0
            self._last_slow = time.monotonic()
            self.connected_state.emit(True, self.driver.device_name, rate, st, idx, bat, chg)
        else:
            self.connected_state.emit(False, "Не подключено", None, None, None, None, False)

    def run(self) -> None:
        while self._running:
            try:
                item = self._cmd_q.get(timeout=0.45)
                batch = self._drain_and_coalesce(item)
                if batch.get("stop"):
                    break
                if "reconnect" in batch:
                    self._do_connect()
                if "poll" in batch and self.driver.connected:
                    self.driver.set_polling_rate(batch["poll"])
                    self._suppress_until = time.monotonic() + 1.0
                if "dpi" in batch and self.driver.connected:
                    st, idx = batch["dpi"]
                    self._last_stages, self._last_idx = list(st), idx
                    self._suppress_until = time.monotonic() + 1.2
                    self.driver.set_dpi_stages(st, idx)
                continue
            except queue.Empty:
                pass

            if self.sleep_guard_sec > 0 and get_idle_seconds() > self.sleep_guard_sec:
                continue

            now = time.monotonic()
            if not self.driver.connected:
                if (now - self._last_auto_reconn) >= 5.0:
                    self._last_auto_reconn = now
                    try:
                        if self.driver.enumerate_supported_devices():
                            self._do_connect()
                    except Exception as exc:
                        logging.debug("Auto-reconnect enumerate failed: %s", exc)
                continue

            if now >= self._suppress_until and (now - self._last_fast) >= 0.45:
                self._last_fast = now
                data = self.driver.get_dpi_stages()
                if data is not None:
                    self._fail_count = 0
                    stages, idx = data
                    if self._last_idx is not None and (idx != self._last_idx or stages != self._last_stages):
                        self._last_stages, self._last_idx = list(stages), idx
                        self.dpi_changed.emit(stages, idx)
                    elif self._last_idx is None:
                        self._last_stages, self._last_idx = list(stages), idx
                else:
                    self._fail_count += 1
                    if self._fail_count >= 8:
                        self._fail_count = 0
                        self.driver.close()
                        self.connected_state.emit(False, "Не подключено", None, None, None, None, False)
                        continue

            if (now - self._last_slow) >= 45.0:
                self._last_slow = now
                self.status_updated.emit(self.driver.get_polling_rate(), *self.driver.get_battery())

        self.driver.close()
