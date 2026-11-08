import socket, time, collections
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

CAM = "192.168.0.107"
disc  = bytes.fromhex("99991710d404" + "00"*18)
start = bytes.fromhex("999901" + "00"*21)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("", 0)); s.settimeout(0.01)
s.sendto(disc, (CAM, 50000))
time.sleep(0.2)

N = 300
t = collections.deque(maxlen=N)
ys = [collections.deque(maxlen=N) for _ in range(3)]
last, t0 = [0.0], time.time()

fig, ax = plt.subplots(2, 1, figsize=(10, 8))
lines = [ax[0].plot([], [], label=l)[0] for l in ("b16", "b17", "b18")]
ax[0].set_ylim(-5, 260); ax[0].legend(loc="upper left"); ax[0].set_title("raw bytes")
sc = ax[1].scatter([], [], s=6)
ax[1].set_xlim(0, 256); ax[1].set_ylim(0, 256)
ax[1].set_xlabel("b16"); ax[1].set_ylabel("b17")

def update(_):
    now = time.time()
    if now - last[0] > 0.5:
        s.sendto(start, (CAM, 8032)); last[0] = now
    end = now + 0.04
    while time.time() < end:
        try: p, _a = s.recvfrom(4096)
        except socket.timeout: break
        if p[0] == 0x66 and len(p) >= 24 and p[1] == 1:
            t.append(time.time() - t0)
            for q, i in zip(ys, (16, 17, 18)): q.append(p[i])
    for ln, q in zip(lines, ys): ln.set_data(list(t), list(q))
    if t: ax[0].set_xlim(max(0, t[-1] - 15), t[-1] + 0.5)
    if ys[0]: sc.set_offsets(np.c_[list(ys[0]), list(ys[1])])
    return lines

ani = FuncAnimation(fig, update, interval=50, cache_frame_data=False)
plt.show()
