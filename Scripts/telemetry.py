#!/usr/bin/env python3
"""Camera telemetry monitor.  Usage: python telemetry.py [--ip 192.168.0.10] [--csv log.csv]"""
import argparse, collections, csv, json, math, socket, struct, threading, time, types

ap = argparse.ArgumentParser()
ap.add_argument("--ip", default="192.168.0.10")
ap.add_argument("--csv", help="log one row per refresh to this file")
ap.add_argument("--no-clear", action="store_true")
args = ap.parse_args()
CAM, CTRL, VIDEO = args.ip, 50000, 8032

DISC  = bytes.fromhex("99991710d404" + "00" * 18)                      # status request (cmd 0x17)
INFO  = bytes.fromhex("99996010d4040000" + "00" * 8 + "e2b817c965216372")  # info request (cmd 0x60)
START = bytes.fromhex("999901" + "00" * 21)                            # video start / keepalive
# 1. near the top, replace KNOWN with:
KNOWN = {8, 9, 16, 24}
LABEL = {8: "battery mV", 9: "battery mV", 16: "battery %", 24: "temperature"}

st = types.SimpleNamespace(
    run=True, lock=threading.Lock(),
    pkts=0, nbytes=0, other_video=0,
    frames_ok=0, frames_bad=0, frames_lost=0, last_fid=None, res=None,
    frame_times=collections.deque(maxlen=200),
    imu_word=None, imu_t=0.0,
    status=None, status_t=0.0, rtt=None, status_times=collections.deque(maxlen=100),
    seen={}, info={}, info_changed=set(), ctrl_other=collections.Counter())

vs = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); vs.bind(("", 0))
vs.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
ss = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); ss.bind(("", 0))

def s10(v): return v - 1024 if v >= 512 else v

def pc_rssi():
    try:
        for ln in open("/proc/net/wireless").read().splitlines()[2:]:
            p = ln.split()
            return p[0].rstrip(":"), float(p[3].rstrip("."))
    except Exception:
        pass
    return None

def video_thread():
    parts, cur, declared, last_start = {}, None, 0, 0.0
    vs.settimeout(0.2)

    def finish():
        nonlocal parts, cur
        if cur is None: return
        seqs = sorted(parts)
        data = b"".join(parts[i] for i in seqs)
        ok = seqs == list(range(len(seqs))) and len(data) == declared
        with st.lock:
            if ok:
                st.frames_ok += 1; st.frame_times.append(time.time())
                if st.res is None:
                    i = data.find(b"\xff\xc0")
                    if i > 0 and i + 9 <= len(data):
                        h, w = struct.unpack_from(">HH", data, i + 5); st.res = (w, h)
            else:
                st.frames_bad += 1
        parts, cur = {}, None

    while st.run:
        now = time.time()
        if now - last_start > 0.5:
            vs.sendto(START, (CAM, VIDEO)); last_start = now
        try: p, _ = vs.recvfrom(4096)
        except socket.timeout: continue
        except OSError: break
        if len(p) < 24 or p[0] != 0x66:
            with st.lock: st.other_video += 1
            continue
        seq, plen = struct.unpack_from("<HH", p, 12)
        fid = p[3]
        with st.lock: st.pkts += 1; st.nbytes += len(p)
        if seq == 0:
            finish()
            cur, parts = fid, {}
            declared = struct.unpack_from("<H", p, 4)[0]
            with st.lock:
                st.imu_word = int.from_bytes(p[16:20], "little"); st.imu_t = now
                if st.last_fid is not None:
                    gap = (fid - st.last_fid) % 256
                    if gap > 1: st.frames_lost += gap - 1
                st.last_fid = fid
        if fid == cur: parts[seq] = p[24:24 + plen]

def handle_ctrl(d, t_send):
    now = time.time()
    if len(d) < 24 or d[:2] != b"\x99\x99":
        with st.lock: st.ctrl_other[("raw", len(d), d[:4].hex())] += 1
        return
    cmd = d[2]
    if cmd == 0x17:
        with st.lock:
            st.status, st.status_t, st.rtt = d, now, (now - t_send) * 1000
            st.status_times.append(now)
            for i, b in enumerate(d):
                s = st.seen.setdefault(i, set())
                if len(s) < 64: s.add(b)
    elif cmd == 0x60:
        i = d.find(b"{")
        try: j = json.loads(d[i:].rstrip(b"\x00"))
        except Exception: return
        with st.lock:
            for k, v in j.items():
                if k in st.info and st.info[k] != v: st.info_changed.add(k)
            st.info = j
    else:
        with st.lock: st.ctrl_other[(f"cmd {cmd:#04x}", len(d), d[:8].hex())] += 1

def status_thread():
    last_info = 0.0
    while st.run:
        now = time.time()
        try:
            ss.sendto(DISC, (CAM, CTRL)); t_send = time.time()
            if now - last_info > 2.0:
                ss.sendto(INFO, (CAM, CTRL)); last_info = now
        except OSError: break
        end = time.time() + 0.5
        while time.time() < end:
            ss.settimeout(max(0.01, end - time.time()))
            try: d, _ = ss.recvfrom(4096)
            except socket.timeout: break
            except OSError: return
            handle_ctrl(d, t_send)

def hexdump(d, varied):
    rows = []
    for off in range(0, len(d), 16):
        cells = []
        for i in range(off, min(off + 16, len(d))):
            h = f"{d[i]:02x}"
            if i in KNOWN: h = f"\033[32m{h}\033[0m"
            elif i in varied: h = f"\033[33m{h}\033[0m"
            cells.append(h)
        rows.append(f"  {off:3d}: " + " ".join(cells))
    return rows

def render(now, kbps):
    with st.lock:
        status, rtt = st.status, st.rtt
        sage = now - st.status_t if status else None
        srate = sum(1 for t in st.status_times if now - t <= 2.0) / 2.0
        w, iage = st.imu_word, now - st.imu_t
        fps = sum(1 for t in st.frame_times if now - t <= 1.0)
        ok, bad, lost, res = st.frames_ok, st.frames_bad, st.frames_lost, st.res
        info, changed = dict(st.info), set(st.info_changed)
        varied = {i for i, s in st.seen.items() if len(s) > 1}
        other = dict(st.ctrl_other); ov = st.other_video
       row = dict(mv="", pct="", temp="", x="", y="", z="", roll="", tilt="", rtt="", fps=fps, kbps=round(kbps, 1), rssi="")
    L = [f"Camera telemetry  {CAM}     (Ctrl+C = stop + summary)", "", "BATTERY"]
    if status and sage < 3:
        mv, pct, temp = status[8] | status[9] << 8, status[16], status[24]
        L.append(f"  {mv} mV   {pct} %      temperature byte {temp}")
        row.update(mv=mv, pct=pct, temp=temp)
    else:
        L.append("  no recent status reply")
    L += ["", "ORIENTATION (accelerometer: gravity direction only, no yaw)"]
    if w is not None and iage < 2:
        x, y, z = s10(w & 0x3ff), s10((w >> 10) & 0x3ff), s10((w >> 20) & 0x3ff)
        g = math.sqrt(x * x + y * y + z * z) / 256
        roll = math.degrees(math.atan2(x, y)); tilt = math.degrees(math.atan2(z, math.hypot(x, y)))
        L += [f"  X {x:+5d}  Y {y:+5d}  Z {z:+5d} counts     |g| = {g:.2f}",
              f"  roll {roll:+7.1f} deg    tilt {tilt:+6.1f} deg"]
        row.update(x=x, y=y, z=z, roll=round(roll, 1), tilt=round(tilt, 1))
    else:
        L.append("  no recent video frames")
    L += ["", "VIDEO"]
    L.append(f"  {res[0]}x{res[1]}" if res else "  resolution unknown")
    L[-1] += f"   {fps} fps   {kbps:6.0f} kB/s   frames ok/bad/lost {ok}/{bad}/{lost}   non-video pkts {ov}"
    L += ["", "LINK"]
    r = pc_rssi()
    if rtt is not None: row["rtt"] = round(rtt, 1)
    if r: row["rssi"] = r[1]
    L.append(f"  status RTT {rtt:.1f} ms   replies {srate:.1f}/s" if rtt is not None else "  no RTT yet")
    L.append(f"  PC WiFi RSSI {r[1]:.0f} dBm ({r[0]})  <- PC's view of the camera AP, not a camera field" if r
             else "  PC RSSI unavailable (/proc/net/wireless)")
    if info:
        f = lambda k: f"{k}={info.get(k)!r}" + ("*" if k in changed else "")
        L += ["", "DEVICE INFO (JSON, every 2 s; * = value changed)",
              "  " + " ".join(f(k) for k in ("brand", "model", "soc", "hardware", "firmware", "fw_date", "mac")),
              "  " + " ".join(f(k) for k in ("wifi_channel", "wifi_mode", "ssid", "key", "has_ble", "stream_type")),
              "  " + " ".join(f(k) for k in ("rotate_angle", "cam_brightness", "video_time", "powerup_cnt",
                                              "device_mode", "calibrated", "activation_date"))]
    if status:
        L += ["", f"STATUS PACKET ({len(status)} bytes)   green = battery, yellow = changed this session"]
        L += hexdump(status, varied)
    if other:
        L += ["", "UNRECOGNISED CONTROL PACKETS: " + str(other)]
    return L, row

def print_ports():
    print(f"PORT MAP   camera {CAM}")
    print(f"  Video     UDP  camera {VIDEO:<6} local {vs.getsockname()[1]:<6} send 99 99 01 every 0.5 s; JPEG chunks come back")
    print(f"  Status    UDP  camera {CTRL:<6} local {ss.getsockname()[1]:<6} cmd 0x17 every 0.5 s -> 88-byte reply (battery, ...)")
    print(f"  Info      UDP  camera {CTRL:<6} local {ss.getsockname()[1]:<6} cmd 0x60 every 2 s   -> JSON reply")
    print(f"  IMU       (inside every video packet, header bytes 16-19, same port as video)")
    print(f"  DNS/DHCP  UDP  camera 53 / 67  camera's own AP services, not used here")
    print(f"  Not used by this firmware: TCP 7060 (refused), TCP 7070 (no reply); the app only probes them")

threading.Thread(target=video_thread, daemon=True).start()
threading.Thread(target=status_thread, daemon=True).start()
print_ports()
print("\nCollecting data for 2 s ...")
time.sleep(2)

fcsv = writer = None
if args.csv:
    fcsv = open(args.csv, "w", newline=""); writer = csv.writer(fcsv)
    writer.writerow(["t", "mv", "pct", "x", "y", "z", "roll_deg", "tilt_deg", "rtt_ms", "fps", "kBps", "pc_rssi_dbm"])
t0 = time.time(); prev_t, prev_b = t0, st.nbytes
try:
    while True:
        time.sleep(0.5)
        now = time.time()
        kbps = (st.nbytes - prev_b) / 1000 / (now - prev_t); prev_t, prev_b = now, st.nbytes
        lines, row = render(now, kbps)
        if not args.no_clear: print("\033[H\033[J", end="")
        print("\n".join(lines))
        if writer:
            writer.writerow([round(now - t0, 2)] + [row[k] for k in ("mv", "pct", "x", "y", "z", "roll", "tilt", "rtt", "fps", "kbps", "rssi")])
            fcsv.flush()
except KeyboardInterrupt:
    pass
st.run = False
print("\n=== Session summary ===")
with st.lock:
    print("Status-packet bytes that changed (offset: min..max, distinct values):")
    for i, s in sorted(st.seen.items()):
         if len(s) > 1: print(f"  byte {i:2d}: {min(s)}..{max(s)}  ({len(s)} values)  {LABEL.get(i, '')}")
    print("Info JSON keys that changed:", sorted(st.info_changed) or "none")
    print("Unrecognised control packets:", dict(st.ctrl_other) or "none")
