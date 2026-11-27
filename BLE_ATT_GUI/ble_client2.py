#!/usr/bin/env python3
"""BLE Connect: nRF Connect-style desktop BLE client for Linux (PySide6 + bleak).

Backends:
  * BlueZ (bleak)  - normal path; supports pairing/encryption. Use for most devices.
  * Raw ATT        - own minimal GATT client over an L2CAP socket, bypassing BlueZ's
                     GATT client. For devices that BlueZ can't discover (e.g. ones that
                     answer an MTU response with an Error Response). Configurable MTU,
                     long writes. No pairing/encryption.

Install:  pip install bleak PySide6        Run:  python ble_client.py
"""
import asyncio
import ctypes
import os
import queue
import socket
import struct
import sys
import threading
import uuid as uuidlib
from datetime import datetime

from bleak import BleakClient, BleakScanner
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

ROLE = Qt.UserRole
PROPS = {0x02: "read", 0x04: "write-without-response", 0x08: "write",
         0x10: "notify", 0x20: "indicate"}
RSP = {0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x0D, 0x0F, 0x11, 0x13, 0x17, 0x19}


def fmt(data: bytes) -> str:
    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    return f"{data.hex(' ').upper()}  |  '{asc}'  ({len(data)} B)"


def uuid_str(b):
    if len(b) == 2:
        return f"0000{int.from_bytes(b, 'little'):04x}-0000-1000-8000-00805f9b34fb"
    return str(uuidlib.UUID(bytes_le=bytes(b)))


# ----------------------------------------------------------------- raw ATT client
class Att:
    def __init__(self, sock, log, on_close, mtu_req):
        self.s, self.log, self.on_close, self.mtu_req = sock, log, on_close, mtu_req
        self.mtu = 23
        self.q = queue.Queue()
        self.lock = threading.Lock()
        self.cccd, self.props = {}, {}
        threading.Thread(target=self._rx, daemon=True).start()

    def _rx(self):
        while True:
            try:
                p = self.s.recv(1024)
            except OSError:
                p = b""
            if not p:
                self.on_close()
                return
            op = p[0]
            if op in (0x1B, 0x1D):
                h = struct.unpack_from("<H", p, 1)[0]
                self.log(f"{'NOTIFY  ' if op == 0x1B else 'INDICATE'}[{h}] {fmt(p[3:])}")
                if op == 0x1D:
                    self.s.send(b"\x1e")
            elif op == 0x02:  # device sent its own MTU request: answer it properly
                self.s.send(struct.pack("<BH", 0x03, self.mtu_req))
            elif op in RSP:
                self.q.put(p)
            elif op % 2 == 0 and op < 0x40 and op != 0x1E:
                self.s.send(bytes([1, op, 0, 0, 6]))  # Request Not Supported

    def req(self, pdu, timeout=5):
        with self.lock:
            while not self.q.empty():
                self.q.get_nowait()
            self.s.send(pdu)
            while True:
                try:
                    r = self.q.get(timeout=timeout)
                except queue.Empty:
                    raise TimeoutError("no response from device")
                if r[0] == 1 and r[1] != pdu[0]:
                    self.log("(ignored stray Error Response from device)")
                    continue
                return r

    @staticmethod
    def chk(r):
        if r[0] == 1:
            raise OSError(f"ATT error 0x{r[4]:02x}")
        return r

    def exchange_mtu(self):
        if self.mtu_req > 23:
            r = self.req(struct.pack("<BH", 0x02, self.mtu_req))
            if r[0] == 0x03:
                self.mtu = max(23, min(self.mtu_req, struct.unpack_from("<H", r, 1)[0]))

    def discover(self):
        svcs, start = [], 1
        while start <= 0xFFFF:
            r = self.req(struct.pack("<BHHH", 0x10, start, 0xFFFF, 0x2800))
            if r[0] == 1:
                break
            n = r[1]
            for i in range(2, len(r), n):
                h, e = struct.unpack_from("<HH", r, i)
                svcs.append((h, e, uuid_str(r[i + 4:i + n])))
            start = svcs[-1][1] + 1
        out = []
        for h, e, su in svcs:
            decls, start = [], h
            while start <= e:
                r = self.req(struct.pack("<BHHH", 0x08, start, e, 0x2803))
                if r[0] == 1:
                    break
                n = r[1]
                for i in range(2, len(r), n):
                    dh, pr, vh = struct.unpack_from("<HBH", r, i)
                    decls.append((dh, pr, vh, uuid_str(r[i + 5:i + n])))
                start = decls[-1][0] + 1
            chars = []
            for k, (dh, pr, vh, cu) in enumerate(decls):
                end = decls[k + 1][0] - 1 if k + 1 < len(decls) else e
                descs, s2 = [], vh + 1
                while s2 <= end:
                    r = self.req(struct.pack("<BHH", 0x04, s2, end))
                    if r[0] == 1:
                        break
                    sz = 4 if r[1] == 1 else 18
                    for i in range(2, len(r), sz):
                        d_h = struct.unpack_from("<H", r, i)[0]
                        d_u = uuid_str(r[i + 2:i + sz])
                        descs.append((d_u, d_h))
                        if d_u.startswith("00002902"):
                            self.cccd[vh] = d_h
                    s2 = descs[-1][1] + 1
                names = [v for bit, v in PROPS.items() if pr & bit]
                self.props[vh] = names
                chars.append((cu, vh, names, "", descs))
            out.append((su, "", chars))
        return out

    def read(self, h):
        r = self.chk(self.req(struct.pack("<BH", 0x0A, h)))
        data = r[1:]
        while len(r) == self.mtu:  # full PDU: there may be more, read blobs
            r = self.req(struct.pack("<BHH", 0x0C, h, len(data)))
            if r[0] == 1:
                break
            data += r[1:]
        return data

    def write(self, h, data, resp):
        if len(data) <= self.mtu - 3:
            if resp:
                self.chk(self.req(struct.pack("<BH", 0x12, h) + data))
            else:
                self.s.send(struct.pack("<BH", 0x52, h) + data)
        elif resp:  # long write: prepare/execute
            step = self.mtu - 5
            for off in range(0, len(data), step):
                self.chk(self.req(struct.pack("<BHH", 0x16, h, off) + data[off:off + step]))
            self.chk(self.req(b"\x18\x01"))
        else:
            raise ValueError(f"write-without-response is limited to {self.mtu - 3} bytes at MTU {self.mtu}; "
                             "use 'with response' for longer data or raise the MTU")

    def set_notify(self, vh, enable):
        if vh not in self.cccd:
            raise OSError("characteristic has no CCCD descriptor")
        mode = (1 if "notify" in self.props.get(vh, []) else 2) if enable else 0
        self.write(self.cccd[vh], struct.pack("<H", mode), True)


# ----------------------------------------------------------------- worker
class Worker(QObject):
    """Runs BLE work off the GUI thread; reports back via signals."""
    log = Signal(str)
    device = Signal(str, str, int)
    scan_done = Signal()
    connected = Signal(bool)
    services = Signal(object)

    def __init__(self):
        super().__init__()
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.client = None
        self.att = None

    def run(self, coro):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def done(f):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                self.log.emit(f"ERROR: {e!r}")
                self.scan_done.emit()
                if not (self.client or self.att):
                    self.connected.emit(False)
        fut.add_done_callback(done)

    async def scan(self, secs=5.0):
        self.log.emit(f"Scanning for {secs:.0f}s...")

        def cb(dev, adv):
            self.device.emit(adv.local_name or dev.name or "N/A", dev.address, adv.rssi)

        async with BleakScanner(cb):
            await asyncio.sleep(secs)
        self.log.emit("Scan finished")
        self.scan_done.emit()

    async def connect(self, addr, raw, mtu):
        if raw:
            await asyncio.to_thread(self._connect_raw, addr, mtu)
        else:
            await self._connect_bleak(addr)

    async def _connect_bleak(self, addr):
        self.log.emit(f"Connecting to {addr} via BlueZ...")

        def on_disc(_c):
            self.log.emit("Disconnected")
            self.client = None
            self.connected.emit(False)

        self.client = BleakClient(addr, disconnected_callback=on_disc)
        await self.client.connect()
        self.log.emit(f"Connected, ATT MTU = {getattr(self.client, 'mtu_size', '?')} (negotiated by BlueZ)")
        data = []
        for s in self.client.services:
            chars = [(c.uuid, c.handle, list(c.properties), c.description,
                      [(d.uuid, d.handle) for d in c.descriptors]) for c in s.characteristics]
            data.append((s.uuid, s.description, chars))
        self.services.emit(data)
        self.connected.emit(True)

    def _connect_raw(self, addr, mtu):
        raw = bytes(int(x, 16) for x in addr.split(":"))[::-1]
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        for atype in (1, 2):  # 1 = LE public, 2 = LE random
            s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
            # The kernel needs the ATT fixed channel (CID 4) bound before connect.
            src = struct.pack("<HH6sHBx", socket.AF_BLUETOOTH, 0, bytes(6), 4, 1)
            dst = struct.pack("<HH6sHBx", socket.AF_BLUETOOTH, 0, raw, 4, atype)
            self.log.emit(f"Raw ATT connect to {addr} ({'public' if atype == 1 else 'random'} address)...")
            if libc.bind(s.fileno(), src, len(src)) != 0:
                self.log.emit(f"  bind failed: {os.strerror(ctypes.get_errno())}")
                s.close()
                continue
            if libc.connect(s.fileno(), dst, len(dst)) == 0:
                break
            self.log.emit(f"  connect failed: {os.strerror(ctypes.get_errno())}")
            s.close()
        else:
            raise OSError("could not connect")
        self.att = Att(s, self.log.emit, self._raw_closed, mtu)
        try:
            self.att.exchange_mtu()
            self.log.emit(f"Connected (raw ATT), MTU = {self.att.mtu}, "
                          f"max single write = {self.att.mtu - 3} B. Discovering services...")
            self.services.emit(self.att.discover())
        except Exception:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            raise
        self.connected.emit(True)

    def _raw_closed(self):
        try:
            self.att.s.close()
        except Exception:  # noqa: BLE001
            pass
        self.log.emit("Disconnected")
        self.att = None
        self.connected.emit(False)

    async def disconnect(self):
        if self.att:
            try:
                self.att.s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        elif self.client:
            await self.client.disconnect()

    async def read(self, h):
        if self.att:
            data = await asyncio.to_thread(self.att.read, h)
        else:
            data = bytes(await self.client.read_gatt_char(h))
        self.log.emit(f"READ  [{h}] {fmt(data)}")

    async def write(self, h, data, response):
        if self.att:
            await asyncio.to_thread(self.att.write, h, data, response)
        else:
            await self.client.write_gatt_char(h, data, response=response)
        self.log.emit(f"WRITE [{h}] {fmt(data)} ({'with' if response else 'no'} response)")

    async def notify(self, h, enable):
        if self.att:
            await asyncio.to_thread(self.att.set_notify, h, enable)
        elif enable:
            await self.client.start_notify(h, lambda _s, d: self.log.emit(f"NOTIFY[{h}] {fmt(bytes(d))}"))
        else:
            await self.client.stop_notify(h)
        self.log.emit(f"{'Subscribed to' if enable else 'Unsubscribed from'} [{h}]")


# ----------------------------------------------------------------- GUI
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BLE Connect")
        self.resize(1100, 700)
        self.w = Worker()
        self.rows = {}
        self.is_connected = False

        self.scan_btn = QPushButton("Start scan")
        self.devs = QTreeWidget()
        self.devs.setHeaderLabels(["Name", "Address", "RSSI"])
        self.devs.setColumnWidth(0, 160)
        self.backend = QComboBox()
        self.backend.addItems(["Backend: BlueZ (bleak)", "Backend: Raw ATT (bypass BlueZ GATT)"])
        self.mtu = QSpinBox()
        self.mtu.setRange(23, 517)
        self.mtu.setValue(247)
        self.mtu.setPrefix("MTU request: ")
        self.mtu.setEnabled(False)
        self.backend.currentIndexChanged.connect(lambda i: self.mtu.setEnabled(i == 1))
        self.conn_btn = QPushButton("Connect")
        self.conn_btn.setEnabled(False)
        left = QWidget()
        lv = QVBoxLayout(left)
        for x in (self.scan_btn, self.devs, self.backend, self.mtu, self.conn_btn):
            lv.addWidget(x)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Attribute", "UUID", "Handle", "Properties"])
        self.tree.setColumnWidth(0, 200)
        self.tree.setColumnWidth(1, 290)
        self.read_btn = QPushButton("Read")
        self.notify_btn = QPushButton("Notify")
        self.notify_btn.setCheckable(True)
        self.mode = QComboBox()
        self.mode.addItems(["Hex", "Text (UTF-8)"])
        self.input = QLineEdit()
        self.input.setPlaceholderText("Value to write, e.g. 01 FF 0A")
        self.resp = QComboBox()
        self.resp.addItems(["Write (with response)", "Write (no response)"])
        self.write_btn = QPushButton("Send")
        ctl = QHBoxLayout()
        for x in (self.read_btn, self.notify_btn, self.mode, self.input, self.resp, self.write_btn):
            ctl.addWidget(x)
        ctl.setStretchFactor(self.input, 1)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.addWidget(QLabel("Services & characteristics"))
        rv.addWidget(self.tree)
        rv.addLayout(ctl)

        top = QSplitter(Qt.Horizontal)
        top.addWidget(left)
        top.addWidget(right)
        top.setSizes([380, 720])

        self.logw = QPlainTextEdit()
        self.logw.setReadOnly(True)
        self.logw.setMaximumBlockCount(5000)
        clear = QPushButton("Clear log")
        clear.clicked.connect(self.logw.clear)
        logbox = QWidget()
        bv = QVBoxLayout(logbox)
        bv.addWidget(clear, alignment=Qt.AlignRight)
        bv.addWidget(self.logw)

        split = QSplitter(Qt.Vertical)
        split.addWidget(top)
        split.addWidget(logbox)
        split.setSizes([480, 220])
        self.setCentralWidget(split)

        self.w.log.connect(self.add_log)
        self.w.device.connect(self.on_device)
        self.w.scan_done.connect(lambda: self.scan_btn.setEnabled(True))
        self.w.connected.connect(self.on_connected)
        self.w.services.connect(self.on_services)
        self.scan_btn.clicked.connect(self.start_scan)
        self.conn_btn.clicked.connect(self.toggle_connect)
        self.devs.itemSelectionChanged.connect(self.update_buttons)
        self.tree.itemSelectionChanged.connect(self.update_buttons)
        self.read_btn.clicked.connect(self.do_read)
        self.write_btn.clicked.connect(self.do_write)
        self.notify_btn.clicked.connect(self.do_notify)
        self.update_buttons()

    def add_log(self, msg):
        self.logw.appendPlainText(f"[{datetime.now():%H:%M:%S.%f}"[:-3] + f"] {msg}")

    def current_char(self):
        it = self.tree.currentItem()
        return it.data(0, ROLE) if it else None

    def update_buttons(self):
        self.conn_btn.setEnabled(self.is_connected or bool(self.devs.selectedItems()))
        self.backend.setEnabled(not self.is_connected)
        ch = self.current_char() if self.is_connected else None
        props = ch[1] if ch else []
        self.read_btn.setEnabled("read" in props)
        self.notify_btn.setEnabled("notify" in props or "indicate" in props)
        can_write = "write" in props or "write-without-response" in props
        self.write_btn.setEnabled(can_write)
        self.input.setEnabled(can_write)

    def start_scan(self):
        self.devs.clear()
        self.rows.clear()
        self.scan_btn.setEnabled(False)
        self.w.run(self.w.scan())

    def on_device(self, name, addr, rssi):
        it = self.rows.get(addr)
        if it is None:
            it = QTreeWidgetItem([name, addr, str(rssi)])
            it.setData(1, ROLE, addr)
            self.devs.addTopLevelItem(it)
            self.rows[addr] = it
        else:
            if name != "N/A":
                it.setText(0, name)
            it.setText(2, str(rssi))

    def toggle_connect(self):
        if self.is_connected:
            self.w.run(self.w.disconnect())
            return
        sel = self.devs.selectedItems()
        if sel:
            self.conn_btn.setEnabled(False)
            self.w.run(self.w.connect(sel[0].data(1, ROLE), self.backend.currentIndex() == 1,
                                      self.mtu.value()))

    def on_connected(self, ok):
        self.is_connected = ok
        self.conn_btn.setText("Disconnect" if ok else "Connect")
        if not ok:
            self.tree.clear()
            self.notify_btn.setChecked(False)
        self.update_buttons()

    def on_services(self, data):
        self.tree.clear()
        for s_uuid, s_desc, chars in data:
            s_it = QTreeWidgetItem([s_desc or "Service", s_uuid, "", ""])
            self.tree.addTopLevelItem(s_it)
            for c_uuid, handle, props, c_desc, descs in chars:
                c_it = QTreeWidgetItem([c_desc or "Characteristic", c_uuid, str(handle), ", ".join(props)])
                c_it.setData(0, ROLE, (handle, props))
                s_it.addChild(c_it)
                for d_uuid, d_handle in descs:
                    c_it.addChild(QTreeWidgetItem(["Descriptor", d_uuid, str(d_handle), ""]))
            s_it.setExpanded(True)

    def do_read(self):
        ch = self.current_char()
        if ch:
            self.w.run(self.w.read(ch[0]))

    def do_notify(self):
        ch = self.current_char()
        if ch:
            self.w.run(self.w.notify(ch[0], self.notify_btn.isChecked()))

    def do_write(self):
        ch = self.current_char()
        if not ch:
            return
        txt = self.input.text()
        try:
            data = (bytes.fromhex(txt.replace("0x", "").replace(",", " "))
                    if self.mode.currentIndex() == 0 else txt.encode("utf-8"))
        except ValueError:
            self.add_log("ERROR: invalid hex input")
            return
        self.w.run(self.w.write(ch[0], data, self.resp.currentIndex() == 0))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = Main()
    win.show()
    sys.exit(app.exec())
