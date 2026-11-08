#!/usr/bin/env python3
"""Simple nRF Connect-style BLE client for desktop (PySide6 + bleak).

Install:  pip install bleak PySide6
Run:      python ble_connect.py
"""
import asyncio
import sys
import threading
from datetime import datetime

from bleak import BleakClient, BleakScanner
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPlainTextEdit, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

ROLE = Qt.UserRole


def fmt(data: bytes) -> str:
    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
    return f"{data.hex(' ').upper()}  |  '{asc}'  ({len(data)} B)"


class Worker(QObject):
    """Runs bleak on its own asyncio loop thread; reports back via signals."""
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

    def run(self, coro):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def done(f):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                self.log.emit(f"ERROR: {e!r}")
                self.scan_done.emit()
        fut.add_done_callback(done)

    async def scan(self, secs=5.0):
        self.log.emit(f"Scanning for {secs:.0f}s...")

        def cb(dev, adv):
            self.device.emit(adv.local_name or dev.name or "N/A", dev.address, adv.rssi)

        async with BleakScanner(cb):
            await asyncio.sleep(secs)
        self.log.emit("Scan finished")
        self.scan_done.emit()

    async def connect(self, addr):
        self.log.emit(f"Connecting to {addr}...")

        def on_disc(_c):
            self.log.emit("Disconnected")
            self.connected.emit(False)

        self.client = BleakClient(addr, disconnected_callback=on_disc)
        await self.client.connect()
        self.log.emit("Connected")
        data = []
        for s in self.client.services:
            chars = []
            for c in s.characteristics:
                descs = [(d.uuid, d.handle) for d in c.descriptors]
                chars.append((c.uuid, c.handle, list(c.properties), c.description, descs))
            data.append((s.uuid, s.description, chars))
        self.services.emit(data)
        self.connected.emit(True)

    async def disconnect(self):
        if self.client:
            await self.client.disconnect()

    async def read(self, handle):
        data = bytes(await self.client.read_gatt_char(handle))
        self.log.emit(f"READ  [{handle}] {fmt(data)}")

    async def write(self, handle, data, response):
        await self.client.write_gatt_char(handle, data, response=response)
        self.log.emit(f"WRITE [{handle}] {fmt(data)} ({'with' if response else 'no'} response)")

    async def notify(self, handle, enable):
        if enable:
            def cb(_s, data):
                self.log.emit(f"NOTIFY[{handle}] {fmt(bytes(data))}")
            await self.client.start_notify(handle, cb)
            self.log.emit(f"Subscribed to [{handle}]")
        else:
            await self.client.stop_notify(handle)
            self.log.emit(f"Unsubscribed from [{handle}]")


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BLE Connect")
        self.resize(1100, 700)
        self.w = Worker()
        self.rows = {}
        self.is_connected = False

        # --- left: scanner
        self.scan_btn = QPushButton("Start scan")
        self.devs = QTreeWidget()
        self.devs.setHeaderLabels(["Name", "Address", "RSSI"])
        self.devs.setColumnWidth(0, 160)
        self.conn_btn = QPushButton("Connect")
        self.conn_btn.setEnabled(False)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.addWidget(self.scan_btn)
        lv.addWidget(self.devs)
        lv.addWidget(self.conn_btn)

        # --- right: services + char controls
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Attribute", "UUID", "Handle", "Properties"])
        self.tree.setColumnWidth(0, 220)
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

        # --- bottom: log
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

        # --- wiring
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

    # ---- helpers
    def add_log(self, msg):
        self.logw.appendPlainText(f"[{datetime.now():%H:%M:%S.%f}"[:-3] + f"] {msg}")

    def current_char(self):
        it = self.tree.currentItem()
        return it.data(0, ROLE) if it else None  # (handle, props) or None

    def update_buttons(self):
        self.conn_btn.setEnabled(self.is_connected or bool(self.devs.selectedItems()))
        ch = self.current_char() if self.is_connected else None
        props = ch[1] if ch else []
        self.read_btn.setEnabled("read" in props)
        self.notify_btn.setEnabled("notify" in props or "indicate" in props)
        can_write = "write" in props or "write-without-response" in props
        self.write_btn.setEnabled(can_write)
        self.input.setEnabled(can_write)

    # ---- scan / connect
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
        else:
            sel = self.devs.selectedItems()
            if sel:
                self.conn_btn.setEnabled(False)
                self.w.run(self.w.connect(sel[0].data(1, ROLE)))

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

    # ---- characteristic actions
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
            if self.mode.currentIndex() == 0:
                data = bytes.fromhex(txt.replace("0x", "").replace(",", " "))
            else:
                data = txt.encode("utf-8")
        except ValueError:
            self.add_log("ERROR: invalid hex input")
            return
        self.w.run(self.w.write(ch[0], data, self.resp.currentIndex() == 0))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = Main()
    win.show()
    sys.exit(app.exec())
