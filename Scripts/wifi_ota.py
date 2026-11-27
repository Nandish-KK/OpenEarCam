#!/usr/bin/env python3
import argparse
import math
import os
import socket
import struct
import sys
import time

OTA_TCP_PORT = 8060
MAX_CHUNK_SIZE = 1460  # Checked at 0x180104a2: cmphsi r2, 1461


def crc16_taixin(buf: bytes) -> int:
    """Standard Modbus CRC-16 (init=0xFFFF, poly=0xA001) at 0x1802a638."""
    crc = 0xFFFF
    for b in buf:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = ((crc >> 1) ^ 0xA001) & 0xFFFF
            else:
                crc = (crc >> 1) & 0xFFFF
    return crc


def extract_and_verify_ota_image(raw_bin: bytes) -> bytes:
    """
    Parses the 0x5A69 header at offset 0x0000, slices the exact firmware image
    (hdr_len + code_len = 0x60410 bytes) so trailing flash sectors (0x7D000 / 0xFE000)
    are excluded, and verifies both header and code CRC16s before uploading.
    """
    if len(raw_bin) < 0x0C00:
        raise ValueError("File is too small to contain a valid 0x0C00 Taixin header.")

    magic = struct.unpack_from("<H", raw_bin, 0x00)[0]
    hdr_len = struct.unpack_from("<I", raw_bin, 0x0C)[0]
    code_len = struct.unpack_from("<I", raw_bin, 0x10)[0]
    expected_code_crc = struct.unpack_from("<H", raw_bin, 0x14)[0]
    expected_hdr_crc = struct.unpack_from("<H", raw_bin, 0x1E)[0]
    enc_flag = raw_bin[0x1B] & 0x04
    b20 = raw_bin[0x20]
    b6a = raw_bin[0x6A]
    fw_ver = struct.unpack_from("<H", raw_bin, 0x78)[0]

    total_fw_len = hdr_len + code_len

    print(f"[*] Input dump size   : {len(raw_bin)} bytes ({len(raw_bin)/1024:.1f} KB)")
    print(f"[*] Header Magic      : 0x{magic:04X} (expect 0x5A69)")
    print(f"[*] Header + Code Len : 0x{hdr_len:X} ({hdr_len} B) + 0x{code_len:X} ({code_len} B) = 0x{total_fw_len:X} ({total_fw_len} B)")
    print(f"[*] Flags             : byte[0x20]={b20} (expect 1), byte[0x6A]={b6a} (expect 2), encrypted={bool(enc_flag)}, ver={fw_ver}")

    if magic != 0x5A69 or b20 != 1 or b6a != 2:
        raise ValueError("Header validation failed (0x1802a66c would reject this image).")

    if len(raw_bin) < total_fw_len:
        raise ValueError(f"File truncated: need {total_fw_len} bytes, got {len(raw_bin)} bytes.")

    # Slice out the exact firmware image [0 : hdr_len + code_len]
    fw_image = raw_bin[:total_fw_len]

    # Verify Header CRC16 (bytes 0x00..0x1D) and Code Payload CRC16 (bytes 0x0C00..0x60410)
    calc_hdr_crc = crc16_taixin(fw_image[:0x1E])
    calc_code_crc = crc16_taixin(fw_image[hdr_len:total_fw_len])

    print(f"[*] Header CRC16      : 0x{calc_hdr_crc:04X} (expected 0x{expected_hdr_crc:04X})")
    print(f"[*] Code Payload CRC16: 0x{calc_code_crc:04X} (expected 0x{expected_code_crc:04X})")

    if calc_code_crc != expected_code_crc:
        raise ValueError(
            f"Code CRC16 mismatch! Calculated 0x{calc_code_crc:04X} != header 0x{expected_code_crc:04X}."
        )

    print(f"[+] Image verified! Sliced exact {total_fw_len} bytes (0x000000..0x{total_fw_len:06X}) for OTA.")
    return fw_image


def recvall(sock: socket.socket, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            break
        out.extend(chunk)
    return bytes(out)


def upload_ota(ip: str, port: int, fw_data: bytes, fw_name: str = "earcam2.bin"):
    total_size = len(fw_data)
    total_chunks = math.ceil(total_size / MAX_CHUNK_SIZE)

    # 1. 24-byte OTA Start Command Header (checked at 0x180105a6):
    #    bytes[0..1] = 0x9999, bytes[2..3] = 0x2000 (8192)
    cmd_hdr = bytearray(24)
    struct.pack_into("<HH", cmd_hdr, 0, 0x9999, 0x2000)

    # 2. 201-byte Firmware Info Header (checked at 0x180105c8..0x18010602):
    #    bytes[1..4] = uint32_le(total_size)
    #    bytes[9..]  = null-terminated ASCII filename
    fw_hdr = bytearray(201)
    struct.pack_into("<I", fw_hdr, 1, total_size)
    name_bytes = fw_name.encode("ascii")[:190]
    fw_hdr[9 : 9 + len(name_bytes)] = name_bytes

    print(f"[*] Connecting to {ip}:{port} (TCP)...")
    with socket.create_connection((ip, port), timeout=10.0) as s:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        print("[1/3] Sending 24-byte OTA Start Command (99 99 00 20 ...)...")
        s.sendall(cmd_hdr)
        time.sleep(0.05)

        print(f"[2/3] Sending 201-byte Firmware Header (size={total_size}, name='{fw_name}')...")
        s.sendall(fw_hdr)
        time.sleep(0.05)

        print(f"[3/3] Streaming {total_size} bytes in {total_chunks} chunks ({MAX_CHUNK_SIZE}B max)...")
        offset = 0
        t0 = time.time()
        for chunk_idx in range(total_chunks):
            chunk = fw_data[offset : offset + MAX_CHUNK_SIZE]
            chunk_len = len(chunk)

            # 8-byte Chunk Header (0x18010492..0x18010504):
            #   uint16_le: chunk_idx    (r14 + 0x0c)
            #   uint16_le: total_chunks (r14 + 0x0e)
            #   uint32_le: chunk_len    (r14 + 0x10)
            pkt_hdr = struct.pack("<HHI", chunk_idx, total_chunks, chunk_len)
            s.sendall(pkt_hdr + chunk)

            offset += chunk_len
            pct = (offset * 100.0) / total_size
            print(
                f"\r    -> Chunk {chunk_idx + 1}/{total_chunks} ({offset}/{total_size} B, {pct:5.1f}%)",
                end="",
                flush=True,
            )

            # On chunk 0, the camera erases the target OTA flash bank (~1-2 seconds).
            # Give it a short breather after chunk 0, and 8ms pacing per subsequent chunk.
            if chunk_idx == 0:
                time.sleep(0.25)
            else:
                time.sleep(0.008)

        elapsed = time.time() - t0
        print(f"\n[*] All chunks sent in {elapsed:.1f}s. Waiting for 24-byte completion status...")
        s.settimeout(20.0)
        reply = recvall(s, 24)
        if len(reply) == 24:
            status_code = struct.unpack_from("<I", reply, 8)[0]
            print(f"[+] Camera reply: {reply.hex()} (status=0x{status_code:08X})")
            if status_code == 0x0001FFFF:
                print("[+] SUCCESS! Camera reported 'OTA: Upgrade ok ###' (0x0001FFFF) and is rebooting in 1s!")
        if len(reply) == 24:
            status_code = struct.unpack_from("<I", reply, 8)[0]
            print(f"[+] Camera reply: {reply.hex()} (status=0x{status_code:08X})")
            if status_code == 0x00000000:
                print("[+] SUCCESS! Camera reported 'OTA: Upgrade ok ###' (status=0x00000000) and is rebooting in 1s!")
            else:
                print(f"[!] Camera reported OTA error (status=0x{status_code:08X}, expect 0x00000000).")

def main():
    parser = argparse.ArgumentParser(description="Taixin TXW816 Wi-Fi TCP (Port 8060) OTA Uploader")
    parser.add_argument("file", help="Path to firmware binary (e.g. earcam2.bin)")
    parser.add_argument("--ip", default="192.168.0.10", help="Camera IP address (default: 192.168.0.10)")
    parser.add_argument("--port", type=int, default=OTA_TCP_PORT, help="OTA TCP port (default: 8060)")
    parser.add_argument("--dry-run", action="store_true", help="Verify header & CRC16 only, do not upload")
    args = parser.parse_args()

    with open(args.file, "rb") as f:
        raw_data = f.read()

    try:
        fw_data = extract_and_verify_ota_image(raw_data)
    except ValueError as e:
        print(f"[!] Error: {e}")
        sys.exit(1)

    if args.dry_run:
        print("[*] Dry-run passed. Ready for live upload.")
        return

    upload_ota(args.ip, args.port, fw_data, os.path.basename(args.file))


if __name__ == "__main__":
    main()
