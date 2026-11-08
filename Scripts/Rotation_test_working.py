import socket, struct, time, math
import numpy as np, cv2

CAM  = "192.168.0.107"
SIGN = 1        # set to -1 if the picture rotates the wrong way
disc  = bytes.fromhex("99991710d404" + "00"*18)
start = bytes.fromhex("999901" + "00"*21)

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("", 0)); s.settimeout(0.05)
s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
s.sendto(disc, (CAM, 50000))
try: s.recvfrom(2048)
except socket.timeout: pass

def s10(v): return v - 1024 if v >= 512 else v

def imu(p):
    w = int.from_bytes(p[16:20], "little")
    return s10(w & 0x3ff), s10((w >> 10) & 0x3ff), s10((w >> 20) & 0x3ff)

sx, sy = 0.0, 1.0          # smoothed gravity direction
parts, cur, cur_imu = {}, None, None

def show():
    global sx, sy
    seqs = sorted(parts)
    if seqs != list(range(len(seqs))): return
    data = b"".join(parts[i] for i in seqs)
    end = data.rfind(b"\xff\xd9")
    if end < 0 or not data.startswith(b"\xff\xd8"): return
    img = cv2.imdecode(np.frombuffer(data[:end + 2], np.uint8), cv2.IMREAD_COLOR)
    if img is None: return
    x, y, _ = cur_imu
    n = math.hypot(x, y)
    if n > 100:                                  # ignore when gravity is along the lens axis
        sx += 0.3 * (x / n - sx); sy += 0.3 * (y / n - sy)
    ang = math.degrees(math.atan2(sx, sy))
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), SIGN * ang, 1.0)
    out = cv2.warpAffine(img, M, (w, h))
    cv2.putText(out, f"{ang:6.1f} deg", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 1)
    cv2.imshow("camera", out)

last = 0
while True:
    if time.time() - last > 0.5:
        s.sendto(start, (CAM, 8032)); last = time.time()
    try: p, _ = s.recvfrom(4096)
    except socket.timeout: p = None
    if p and len(p) >= 24 and p[0] == 0x66:
        seq, plen = struct.unpack_from("<HH", p, 12)
        if seq == 0:
            if cur is not None: show()
            parts, cur, cur_imu = {}, p[3], imu(p)
        if p[3] == cur:
            parts[seq] = p[24:24 + plen]
    if cv2.waitKey(1) & 0xFF == ord("q"): break
