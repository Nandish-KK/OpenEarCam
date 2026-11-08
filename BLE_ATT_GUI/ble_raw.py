#!/usr/bin/env python3
"""Launcher that swaps the GUI's BlueZ/bleak connection layer for a minimal
raw ATT client over an L2CAP socket. It tolerates devices that answer an MTU
response with an Error Response (which makes BlueZ abort service discovery).

Scanning still uses bleak. Put this file next to the GUI file and run:
    python ble_raw.py
"""
import asyncio
import ctypes
import importlib
import os
import queue
import socket
import struct
import sys
import threading
import uuid as uuidlib

GUI_MODULE = "ble_connect"  # change to "nrf_connect" if you renamed the GUI file
gui = importlib.import_module(GUI_MODULE)

PROPS = {0x02: "read", 0x04: "write-without-response", 0x08: "write",
         0x10: "notify", 0x20: "indicate"}
RSP = {0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x0D, 0x0F, 0x11, 0x13}


def uuid_str(b):
    if len(b) == 2:
        return f"0000{int.from_bytes(b, 'little'):04x}-0000-1000-8000-00805f9b34fb"
    return str(uuidlib.UUID(bytes_le=bytes(b)))


class Att:
    def __init__(self, sock, log, on_close):
        self.s, self.log, self.on_close = sock, log, on_close
        self.q = queue.Queue()
        self.lock = threading.Lock()
        self.mtu = 23
        self.cccd, self.props = {}, {}
        threading.Thread(target=self._rx, daemon=True).start()

    def _rx(self):
        while True:
            try:
                p = self.s.recv(512)
            except OSError:
                p = b""
            if not p:
                self.on_close()
                return
            op = p[0]
            if op in (0x1B, 0x1D):
                h = struct.unpack_from("<H", p, 1)[0]
                kind = "NOTIFY  " if op == 0x1B else "INDICATE"
                self.log(f"{kind}[{h}] {gui.fmt(p[3:])}")
                if op == 0x1D:
                    self.s.send(b"\x1e")
            elif op == 0x02:                      # device's MTU request: answer properly
                self.s.send(b"\x03\x17\x00")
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
        while len(r) == self.mtu:                 # possibly longer: read blobs
            r = self.req(struct.pack("<BHH", 0x0C, h, len(data)))
            if r[0] == 1:
                break
            data += r[1:]
        return data

    def write(self, h, data, resp):
        if len(data) > self.mtu - 3:
            raise ValueError(f"max {self.mtu - 3} bytes per write at MTU {self.mtu}")
        if resp:
            self.chk(self.req(struct.pack("<BH", 0x12, h) + data))
        else:
            self.s.send(struct.pack("<BH", 0x52, h) + data)

    def set_notify(self, vh, enable):
        if vh not in self.cccd:
            raise OSError("characteristic has no CCCD descriptor")
        mode = 0
        if enable:
            mode = 1 if "notify" in self.props.get(vh, []) else 2
        self.write(self.cccd[vh], struct.pack("<H", mode), True)


class RawWorker(gui.Worker):
    att = None

    async def connect(self, addr):
        await asyncio.to_thread(self._connect, addr)

    def _connect(self, addr):
        raw = bytes(int(x, 16) for x in addr.split(":"))[::-1]
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        for atype in (1, 2):  # 1 = LE public, 2 = LE random
            s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
            # The kernel only accepts the ATT fixed channel (CID 4) if the socket is
            # bound to it first: bind(any adapter, CID 4, LE public), then connect.
            src = struct.pack("<HH6sHBx", socket.AF_BLUETOOTH, 0, bytes(6), 4, 1)
            sa = struct.pack("<HH6sHBx", socket.AF_BLUETOOTH, 0, raw, 4, atype)
            self.log.emit(f"Raw ATT connect to {addr} ({'public' if atype == 1 else 'random'} address)...")
            if libc.bind(s.fileno(), src, len(src)) != 0:
                self.log.emit(f"  bind failed: {os.strerror(ctypes.get_errno())}")
                s.close()
                continue
            if libc.connect(s.fileno(), sa, len(sa)) == 0:
                break
            self.log.emit(f"  connect failed: {os.strerror(ctypes.get_errno())}")
            s.close()
        else:
            raise OSError("could not connect")
        self.att = Att(s, self.log.emit, self._closed)
        self.log.emit("Connected (BlueZ GATT client bypassed), discovering services...")
        try:
            self.services.emit(self.att.discover())
        except Exception:
            s.shutdown(socket.SHUT_RDWR)
            raise
        self.connected.emit(True)

    def _closed(self):
        self.log.emit("Disconnected")
        self.att = None
        self.connected.emit(False)

    async def disconnect(self):
        if self.att:
            try:
                self.att.s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    async def read(self, h):
        d = await asyncio.to_thread(self.att.read, h)
        self.log.emit(f"READ  [{h}] {gui.fmt(d)}")

    async def write(self, h, data, response):
        await asyncio.to_thread(self.att.write, h, data, response)
        self.log.emit(f"WRITE [{h}] {gui.fmt(data)} ({'with' if response else 'no'} response)")

    async def notify(self, h, enable):
        await asyncio.to_thread(self.att.set_notify, h, enable)
        self.log.emit(f"{'Subscribed to' if enable else 'Unsubscribed from'} [{h}]")


gui.Worker = RawWorker

if __name__ == "__main__":
    app = gui.QApplication(sys.argv)
    win = gui.Main()
    win.setWindowTitle("BLE Connect (raw ATT)")
    win.show()
    sys.exit(app.exec())
