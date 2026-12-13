"""Exercise the shipped MIPS daemon over the RAM socket, without CGI startup jitter."""
import json
from decimal import Decimal
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

# Linux MIPS errno values and little-endian o32 layouts from ram-ipc.h.
ESTALE = 151
ETIMEDOUT = 145
REQUEST = struct.Struct("<qiiiic7x")
REPLY = struct.Struct("<8i")
base, daemon, mock = (Path(p).resolve() for p in sys.argv[1:])


def now_us():
    return time.monotonic_ns() // 1000


def request(op, stamp=None, timeout=750, error=0):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.settimeout(2)
        channel.connect(str(tmp / "ptz.sock"))
        data = REQUEST.pack(now_us() if stamp is None else stamp,
                            100 if op == b"v" else 0, 0, 0, timeout, op)
        channel.sendall(data)
        state = REPLY.unpack(channel.recv(REPLY.size))
        assert state[-1] == error, (op, state, error, trace.read_text())
        return state


def events():
    return [row for row in trace.read_text().splitlines() if row[0].isdigit()]


def stale(stamp, reason):
    before = events()
    lines = trace.read_text().splitlines()
    request(b"v", stamp, error=ESTALE)
    after = trace.read_text().splitlines()
    assert len(after) == len(lines) + 1 and before == events(), after
    diagnostic = after[-1]
    assert diagnostic.startswith("PTZ ESTALE "), diagnostic
    fields = dict(part.split("=") for part in diagnostic.split()[2:])
    age = int(fields["now_us"]) - stamp
    assert int(fields["created_us"]) == stamp and fields["max_age_ms"] == "600"
    assert fields["reason"] == reason and Decimal(fields["age_ms"]) * 1000 == age
    if reason == "too_old":
        assert age > 600000 and stamp > int(fields["barrier_us"])
    elif reason == "future":
        assert age < 0
    else:
        assert 0 <= age < 600000 and stamp <= int(fields["barrier_us"])
    print("PASS", diagnostic)
    return int(fields["barrier_us"])


def check():
    for _ in range(200):
        if (tmp / "ptz.sock").is_socket():
            try:
                assert request(b"i")[4:6] == (7850, 4200)
                break
            except ConnectionRefusedError:
                pass
        time.sleep(0.01)
    else:
        raise RuntimeError(trace.read_text())

    # Start far enough after the startup barrier to test age independently.
    time.sleep(0.8)
    stale(now_us() - 601000, "too_old")
    stale(now_us() + 500000, "future")
    request(b"v", now_us() - 450000, timeout=250, error=ETIMEDOUT)
    assert not events()
    print("PASS expired 250 ms deadline at 450 ms still rejects the request")

    created = now_us() - 450000
    request(b"v", created)
    assert request(b"b")[2] == 1
    for _ in range(100):
        if len(events()) >= 3:
            break
        time.sleep(0.01)
    rows = events()
    assert [e.split(" ", 1)[1] for e in rows] == ["SPEED 100 50", "MOVE 192 0", "STOP"], rows
    move, stop = [int(Decimal(row.split()[0]) * 1000000) for row in rows[1:]]
    assert 450000 <= move - created <= 600000 and 750000 <= stop - created < 900000, rows
    print(f"PASS MOVE age {(move-created)/1000:.3f} ms; watchdog STOP "
          f"{(stop-created)/1000:.3f} ms from creation, {(stop-move)/1000:.3f} ms after MOVE")

    # The delayed command is newer than the last MOVE, but older than Stop.
    request(b"v")
    time.sleep(0.01)
    pending = now_us()
    time.sleep(0.01)
    request(b"s")
    assert events()[-1].endswith(" STOP")
    barrier = stale(pending, "barrier")
    stale(barrier, "barrier")
    assert request(b"b")[2] == 0
    count = len(events())
    time.sleep(0.8)
    assert len(events()) == count, events()
    print("PASS no late MOVE after Stop")

    # Reproduce the two observed request ages with strictly increasing timestamps.
    request(b"v", now_us() - 134000)
    time.sleep(0.27)
    request(b"v", now_us() - 357000)
    assert request(b"b")[2] == 1
    request(b"s")
    assert [row.split()[1] for row in events()[count:]] == ["SPEED", "MOVE", "STOP"]
    print("PASS consecutive 134/357 ms requests, no duplicate MOVE")


with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    trace = tmp / "trace"
    root = tmp / "root"
    (root / "etc").mkdir(parents=True)
    (root / "dev").mkdir()
    (root / "dev/motor").touch()
    (root / "lib").symlink_to((base / "lib").resolve())
    config = json.loads((base / "etc/thingino.json").read_text())
    # Mirror the active MC510 geometry only in the private QEMU fixture.
    config["motors"]["steps_tilt"] = 4200
    (root / "etc/thingino.json").write_text(json.dumps(config))
    with trace.open("w") as log:
        proc = subprocess.Popen(["qemu-mipsel", "-L", root, "-E", f"LD_PRELOAD={mock}",
                                 daemon, "-p"], cwd=tmp, stderr=log)
        try:
            check()
        finally:
            proc.terminate()
            proc.wait(timeout=3)
        assert proc.returncode == 0, trace.read_text()
