#!/usr/bin/env python3
import socket
import struct
import time

IP = "192.168.0.10"
PORT = 50000

def xor_checksum(buf: bytes) -> int:
    c = 0
    for b in buf:
        c ^= b
    return c & 0xFF

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3.0)

# 1. Send UDP Command 0x64 (0x1064) -> Calls 0x18004e10:
#    Computes license from MAC (0x2000077e) and writes 32 bytes to 0x07D000 and 0x0FD000!
pkt_64 = bytes.fromhex("99996410d40400000000000000000000e2b817c965216372")
print("[1/3] Sending cmd 0x64 (Factory License Provisioning -> writes 0x07D000 & 0x0FD000)...")
s.sendto(pkt_64, (IP, PORT))
resp, _ = s.recvfrom(1024)
print(f"      Reply: {resp.hex()}")
time.sleep(1.0)

# 2. Send UDP Command 0x61 (0x1061 = CMD_SET_BOARD_INFO) -> Calls 0x18004fcc:
#    Sets "factory":false, "has_ble":true, "mac":"08176887b624" and saves syscfg to 0x0FE000/0x0FF000!
json_payload = b'{"factory":false,"has_ble":true,"mac":"08176887b624","cam_brightness":-1}\x00'
chk = xor_checksum(json_payload[:-1])  # 0x18013c34 XORs strlen() bytes

hdr_61 = bytearray.fromhex("99996110d40400000000000000000000e2b817c965216372")
struct.pack_into("<I", hdr_61, 8, chk)                   # r14 + 0x30 (offset 8): XOR checksum
struct.pack_into("<I", hdr_61, 12, len(json_payload)-1)  # r14 + 0x34 (offset 12): JSON length

print(f"[2/3] Sending cmd 0x61 (CMD_SET_BOARD_INFO: factory=false, len={len(json_payload)-1}, xor=0x{chk:02x})...")
s.sendto(hdr_61 + json_payload, (IP, PORT))
resp, _ = s.recvfrom(1024)
status_61 = struct.unpack_from("<I", resp, 8)[0]
print(f"      Reply: {resp.hex()} (status={status_61}, expect 1)")
time.sleep(1.0)

# 3. Query cmd 0x60 (CMD_GET_BOARD_INFO) to verify "factory":false is saved
pkt_60 = bytes.fromhex("99996010d40400000000000000000000e2b817c965216372")
print("[3/3] Querying cmd 0x60 (Board Info JSON)...")
s.sendto(pkt_60, (IP, PORT))
resp, _ = s.recvfrom(2048)
print("      Current syscfg JSON:", resp[24:].decode("ascii", errors="ignore"))
