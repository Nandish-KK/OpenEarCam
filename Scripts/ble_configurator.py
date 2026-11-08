#!/usr/bin/env python3
import argparse
import json
import struct

MAX_BLE_CHUNK_DATA = 18  # 20-byte BLE ATT payload limit minus 2-byte [total_len, offset] header


def xor_checksum(data: bytes) -> int:
    chk = 0
    for b in data:
        chk ^= b
    return chk


def generate_ble_packets(mode: int, ssid: str, password: str = "") -> list[bytes]:
    """
    Generates BLE 0x2B11 chunks for callback 0x1800f150:
      Inner format: [0x20, 0x01, len, "<mode_char>,<ssid>,<pass>", xor_chk]
      Chunk format: [total_inner_len, current_offset, chunk_bytes...]
    """
    if len(ssid.encode("utf-8")) > 32:
        raise ValueError("SSID cannot exceed 32 bytes (checked at 0x1800d220).")
    if len(password.encode("utf-8")) > 32:
        raise ValueError("Password cannot exceed 32 bytes (checked at 0x1800d244).")

    # At 0x1800d206: '1' -> mode 1 (Open STA); anything else ('0') -> mode 2 (WPA2 STA)
    if mode == 1:
        payload_str = f"1,{ssid}"
    elif mode == 2:
        if not password:
            raise ValueError("Mode 2 (WPA2 STA) requires --password.")
        payload_str = f"0,{ssid},{password}"
    else:
        raise ValueError("BLE 0x2B11 only supports mode 1 (Open STA) or mode 2 (WPA2 STA).")

    payload_bytes = payload_str.encode("utf-8")
    chk = xor_checksum(payload_bytes)

    inner = bytes([0x20, 0x01, len(payload_bytes)]) + payload_bytes + bytes([chk])
    total_len = len(inner)

    chunks = []
    for offset in range(0, total_len, MAX_BLE_CHUNK_DATA):
        part = inner[offset : offset + MAX_BLE_CHUNK_DATA]
        chunks.append(bytes([total_len, offset]) + part)

    return chunks, inner, chk


def generate_udp_0x61_packet(config_dict: dict) -> tuple[bytes, int, str]:
    """
    Generates a UDP port 50000 cmd 0x61 (CMD_SET_BOARD_INFO) packet with XOR checksum in param.
    """
    json_str = json.dumps(config_dict, separators=(",", ":"))
    payload = json_str.encode("utf-8")
    chk = xor_checksum(payload)

    hdr_prefix = bytes.fromhex("10d4040000")
    hdr_token = bytes.fromhex("e2b817c965216372")
    pkt = (
        bytes([0x99, 0x99, 0x61])
        + hdr_prefix
        + struct.pack("<II", chk, len(payload))
        + hdr_token
        + payload
    )
    return pkt, chk, json_str


def main():
    parser = argparse.ArgumentParser(
        description="Taixin TXW816 Manual BLE (0x2B11) & UDP (0x61) Command Generator"
    )
    sub = parser.add_subparsers(dest="target", required=True)

    # Subcommand 1: BLE STA Provisioning
    p_ble = sub.add_parser("ble", help="Generate BLE 0x2B11 hex chunks for nRF Connect (STA mode)")
    p_ble.add_argument("--ssid", required=True, help="Router SSID to join (sta_ssid)")
    p_ble.add_argument("--password", default="", help="Router Password (sta_key)")
    p_ble.add_argument(
        "--mode",
        type=int,
        choices=[1, 2],
        default=2,
        help="1 = Open STA (no password), 2 = WPA2 STA (default: 2)",
    )

    # Subcommand 2: BLE Buffer Reset
    sub.add_parser("ble-reset", help="Generate BLE 0x2B11 chunk-offset reset packet")

    # Subcommand 3: UDP 0x61 Config / Switch back to AP Mode
    p_udp = sub.add_parser("udp", help="Generate UDP port 50000 cmd 0x61 packet (AP mode / SSID / brightness)")
    p_udp.add_argument("--wifi-mode", type=int, choices=[0, 1, 2], help="0 = AP Mode, 1 = Open STA, 2 = WPA2 STA")
    p_udp.add_argument("--ap-ssid", help="Set Camera AP SSID ('ssid')")
    p_udp.add_argument("--ap-key", help="Set Camera AP Password ('key', empty string '' for open)")
    p_udp.add_argument("--channel", type=int, choices=range(1, 14), help="Set Wi-Fi Channel (1-13)")
    p_udp.add_argument("--brightness", type=int, choices=range(0, 101), help="Set LED Brightness (0-100)")
    p_udp.add_argument("--ip", default="192.168.0.10", help="Camera IP for netcat one-liner")

    args = parser.parse_args()

    if args.target == "ble-reset":
        print("=== BLE 0x2B11 Reassembly Buffer Reset Packet ===")
        print("Write this 2-byte hex in nRF Connect if a multi-chunk write got interrupted:")
        print("  00FF")
        return

    if args.target == "ble":
        chunks, inner, chk = generate_ble_packets(args.mode, args.ssid, args.password)
        print("=== BLE Characteristic 0x2B11 (Handle 8) Provisioning ===")
        print(f"Mode          : {args.mode} ({'Open STA' if args.mode == 1 else 'WPA2 STA'})")
        print(f"ASCII Payload : {inner[3:-1].decode()}")
        print(f"XOR Checksum  : 0x{chk:02X}")
        print(f"Inner Length  : {len(inner)} bytes ({len(chunks)} BLE write{'s' if len(chunks) > 1 else ''})")
        print("-" * 57)
        if len( chunks ) > 1:
            print("NOTE: If a previous write failed mid-way, write '00FF' first to reset offset=0.\n")
        for i, c in enumerate(chunks):
            print(f"Packet #{i + 1} ({len(c):2d} bytes) -> Paste in nRF Connect (0x2B11):")
            print(f"  {c.hex().upper()}")
        return

    if args.target == "udp":
        cfg = {}
        if args.wifi_mode is not None:
            cfg["wifi_mode"] = args.wifi_mode
        if args.ap_ssid is not None:
            cfg["ssid"] = args.ap_ssid
        if args.ap_key is not None:
            cfg["key"] = args.ap_key
        if args.channel is not None:
            cfg["wifi_channel"] = args.channel
        if args.brightness is not None:
            cfg["cam_brightness"] = args.brightness

        if not cfg:
            parser.error("Specify at least one setting (--wifi-mode, --ap-ssid, --ap-key, --channel, --brightness)")

        pkt, chk, json_str = generate_udp_0x61_packet(cfg)
        reboot_pkt = bytes.fromhex("99996410d40400000000000000000000e2b817c965216372")

        print("=== UDP Port 50000 (cmd 0x61 CMD_SET_BOARD_INFO) ===")
        print(f"JSON Payload  : {json_str}")
        print(f"XOR Checksum  : 0x{chk:02X} ({chk})")
        print(f"Raw Hex ({len(pkt)}B) : {pkt.hex()}")
        print("-" * 57)
        print("1. Send Config One-Liner (Ubuntu terminal):")
        print(f"   python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(bytes.fromhex(\"{pkt.hex()}\"), (\"{args.ip}\", 50000)); print(s.recvfrom(1024)[0].hex())'")
        print("\n2. Reboot Camera One-Liner (cmd 0x64, required for Wi-Fi mode/SSID changes):")
        print(f"   python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(bytes.fromhex(\"{reboot_pkt.hex()}\"), (\"{args.ip}\", 50000))'")


if __name__ == "__main__":
    main()
