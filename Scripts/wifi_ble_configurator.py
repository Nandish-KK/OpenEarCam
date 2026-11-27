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
        + b"\x00"  # Null-terminate JSON string for cJSON_Parse
    )
    return pkt, chk, json_str


def main():
    parser = argparse.ArgumentParser(
        description="Taixin TXW816 Manual BLE (0x2B11) & UDP (0x61) Command Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
examples:
  # Provision router Wi-Fi over BLE (WPA2), then paste the hex into nRF Connect:
  %(prog)s ble --mode 2 --ssid "Test_router_2_4G" --password "test@1234"

  # Provision an open (no-password) router over BLE:
  %(prog)s ble --mode 1 --ssid "Test_router_2_4G"

  # Reset the BLE reassembly buffer after an interrupted multi-chunk write:
  %(prog)s ble-reset

  # Switch the camera to WPA2 STA mode and join a router over UDP:
  %(prog)s udp --wifi-mode 2 --sta-ssid "Test_router_2_4G" --sta-key "test@1234" --ip 192.168.0.10

  # Switch the camera to open STA mode (no router password):
  %(prog)s udp --wifi-mode 1 --sta-ssid "Test_router_2_4G" --ip 192.168.0.10

  # Put the camera back into AP mode and rename its own hotspot/password:
  %(prog)s udp --wifi-mode 0 --ap-ssid "MyCamera_AP" --ap-key "campass123" --ip 192.168.0.10

  # Just change Wi-Fi channel and LED brightness without touching Wi-Fi mode:
  %(prog)s udp --channel 6 --brightness 50 --ip 192.168.0.10
""",
    )
    sub = parser.add_subparsers(dest="target", required=True)

    # Subcommand 1: BLE STA Provisioning
    p_ble = sub.add_parser(
        "ble",
        help="Generate BLE 0x2B11 hex chunks for nRF Connect (STA mode)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
examples:
  %(prog)s --mode 2 --ssid "Test_router_2_4G" --password "test@1234"
  %(prog)s --mode 1 --ssid "Test_router_2_4G"
""",
    )
    p_ble.add_argument(
        "--ssid",
        required=True,
        help='Router SSID to join (sta_ssid). Example: --ssid "Test_router_2_4G"',
    )
    p_ble.add_argument(
        "--password",
        default="",
        help='Router password (sta_key), required for --mode 2. Example: --password "test@1234"',
    )
    p_ble.add_argument(
        "--mode",
        type=int,
        choices=[1, 2],
        default=2,
        help="1 = Open STA (no password), 2 = WPA2 STA (default: 2). Example: --mode 2",
    )

    # Subcommand 2: BLE Buffer Reset
    sub.add_parser("ble-reset", help="Generate BLE 0x2B11 chunk-offset reset packet (no arguments)")

    # Subcommand 3: UDP 0x61 Config (AP or STA Mode)
    p_udp = sub.add_parser(
        "udp",
        help="Generate UDP port 50000 cmd 0x61 packet (AP/STA mode, SSID, brightness)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
examples:
  # Join a WPA2 router (STA mode):
  %(prog)s --wifi-mode 2 --sta-ssid "Test_router_2_4G" --sta-key "test@1234" --ip 192.168.0.10

  # Join an open router (STA mode):
  %(prog)s --wifi-mode 1 --sta-ssid "Test_router_2_4G" --ip 192.168.0.10

  # Switch back to the camera's own AP and rename it:
  %(prog)s --wifi-mode 0 --ap-ssid "MyCamera_AP" --ap-key "campass123" --ip 192.168.0.10

  # Change channel/brightness only, no mode change:
  %(prog)s --channel 6 --brightness 50 --ip 192.168.0.10
""",
    )
    p_udp.add_argument(
        "--wifi-mode",
        type=int,
        choices=[0, 1, 2],
        help="0 = AP Mode, 1 = Open STA, 2 = WPA2 STA. Example: --wifi-mode 2",
    )
    p_udp.add_argument(
        "--sta-ssid",
        help='Target router SSID to join ("sta_ssid"), required for --wifi-mode 1 or 2. '
        'Example: --sta-ssid "Test_router_2_4G"',
    )
    p_udp.add_argument(
        "--sta-key",
        help='Target router password ("sta_key"), required for --wifi-mode 2. '
        'Example: --sta-key "test@1234"',
    )
    p_udp.add_argument(
        "--ap-ssid",
        help='Set the camera\'s own AP SSID ("ssid") -- only relevant in --wifi-mode 0. '
        'Example: --ap-ssid "MyCamera_AP"',
    )
    p_udp.add_argument(
        "--ap-key",
        help='Set the camera\'s own AP password ("key"); use \'\' for an open AP -- only relevant '
        'in --wifi-mode 0. Example: --ap-key "campass123"',
    )
    p_udp.add_argument(
        "--channel",
        type=int,
        choices=range(1, 14),
        help="Set Wi-Fi channel 1-13. Example: --channel 6",
    )
    p_udp.add_argument(
        "--brightness",
        type=int,
        choices=range(0, 101),
        help="Set LED brightness 0-100. Example: --brightness 50",
    )
    p_udp.add_argument(
        "--ip",
        default="192.168.0.10",
        help="Camera IP address for the generated one-liner. Example: --ip 192.168.0.10 (default: 192.168.0.10)",
    )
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
        if args.wifi_mode in (1, 2) and not args.sta_ssid:
            parser.error(f"--wifi-mode {args.wifi_mode} requires --sta-ssid.")
        if args.wifi_mode == 2 and not args.sta_key:
            parser.error("--wifi-mode 2 (WPA2 STA) requires --sta-key.")

        cfg = {}
        if args.wifi_mode is not None:
            cfg["wifi_mode"] = args.wifi_mode
        if args.sta_ssid is not None:
            cfg["sta_ssid"] = args.sta_ssid
        if args.sta_key is not None:
            cfg["sta_key"] = args.sta_key
        if args.ap_ssid is not None:
            cfg["ssid"] = args.ap_ssid
        if args.ap_key is not None:
            cfg["key"] = args.ap_key
        if args.channel is not None:
            cfg["wifi_channel"] = args.channel
        if args.brightness is not None:
            cfg["cam_brightness"] = args.brightness

        if not cfg:
            parser.error("Specify at least one setting.")

        pkt, chk, json_str = generate_udp_0x61_packet(cfg)
        # cmd 0x58 (0x1058) triggers a soft reboot after 500ms (0x1801246c -> 0x18013bd8)
        reboot_pkt = bytes.fromhex("99995810d40400000200000000000000e2b817c965216372")

        print("=== UDP Port 50000 (cmd 0x61 CMD_SET_BOARD_INFO) ===")
        print(f"JSON Payload  : {json_str}")
        print(f"XOR Checksum  : 0x{chk:02X} ({chk})")
        print("-" * 57)
        print("1. Send Config One-Liner:")
        print(f"   python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(bytes.fromhex(\"{pkt.hex()}\"), (\"{args.ip}\", 50000)); print(s.recvfrom(1024)[0].hex())'")
        print("\n2. Reboot Camera One-Liner (cmd 0x58, or power-cycle manually):")
        print(f"   python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(bytes.fromhex(\"{reboot_pkt.hex()}\"), (\"{args.ip}\", 50000))'")


if __name__ == "__main__":
    main()
