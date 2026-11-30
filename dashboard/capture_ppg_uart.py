"""Capture the samples consumed by the wristband PPG algorithm over UART0."""
import argparse
import json
import statistics
import time
from contextlib import nullcontext
from pathlib import Path

import serial

MASK = 0xFFFFFFFF


def decode_ppg(line):
    if not line.startswith(b"PPG,"):
        return None
    seq, us, red, ir, complete, valid, bpm = map(int, line.split(b",")[1:])
    if not (0 <= seq <= MASK and 0 <= us <= MASK and
            0 <= red < 2**18 and 0 <= ir < 2**18 and
            complete in (0, 1) and valid in (0, 1) and valid <= complete and
            (40 <= bpm <= 200 if valid else bpm == 0)):
        raise ValueError("invalid PPG fields")
    return dict(seq=seq, us=us, red=red, ir=ir, complete=complete, valid=valid, bpm=bpm)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="e.g. COM6")
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--output", type=Path, help="new JSONL file for raw samples")
    parser.add_argument("--reference", type=float, help="synchronized reference BPM for a steady interval")
    parser.add_argument("--after-flash", action="store_true", help="require a recent board restart")
    args = parser.parse_args()
    if not 0 < args.seconds <= 3600:
        parser.error("--seconds must be in (0, 3600]")
    if args.reference is not None and not 0 < args.reference <= 300:
        parser.error("--reference must be in (0, 300]")

    port = serial.Serial(port=None, baudrate=115200, timeout=0.15)
    port.dtr = port.rts = False
    port.port = args.port
    rows = []
    statuses = []
    malformed = 0
    pending = b""
    output = args.output.open("x", encoding="utf-8") if args.output else nullcontext(None)
    with output as sink, port:
        port.reset_input_buffer()
        print(f"Capturing {args.port} for {args.seconds:g} s...", flush=True)
        deadline = time.monotonic() + args.seconds
        while time.monotonic() < deadline:
            pending += port.read(min(8192, max(1, port.in_waiting)))
            *lines, pending = pending.split(b"\n")
            if len(pending) > 4096:
                pending = b""
                malformed += 1
            for line in lines:
                if line.startswith(b"MPU="):
                    statuses.append(line.strip().decode("ascii", errors="replace"))
                try:
                    row = decode_ppg(line)
                except ValueError:
                    malformed += 1
                    continue
                if row is not None:
                    rows.append(row)
                    if sink:
                        sink.write(json.dumps(row) + "\n")

    if statuses:
        print(statuses[-1])
    if not rows:
        print("No PPG sample rows received. Check firmware and UART0.")
        return 1
    if args.after_flash and rows[0]["us"] >= 60_000_000:
        print("PPG data arrived, but board uptime exceeds 60 s. A fresh flash could not be verified.")
        return 1
    steps = [(b["seq"] - a["seq"]) & MASK for a, b in zip(rows, rows[1:])]
    lost = sum(step - 1 for step in steps if 1 < step < 0x80000000)
    resets = sum(step >= 0x80000000 for step in steps)
    intervals = [(b["us"] - a["us"]) & MASK for a, b, step in zip(rows, rows[1:], steps)
                 if step == 1]
    windows = [(r["seq"], r["bpm"] if r["valid"] else None) for r in rows if r["complete"]]
    bpms = [bpm for _, bpm in windows if bpm is not None]
    print(f"Samples={len(rows)}/ {args.seconds:g}s  sequence gaps={lost}  resets={resets}  malformed={malformed}")
    if intervals:
        print(f"Median sample interval={statistics.median(intervals):.0f} us")
    for key in ("red", "ir"):
        xs = [r[key] for r in rows]
        print(f"{key} min/median/max={min(xs)}/{statistics.median(xs):g}/{max(xs)}")
    print(f"Windows (final seq, BPM or None): {windows}")
    if bpms and args.reference is not None:
        error = statistics.mean(abs(bpm - args.reference) for bpm in bpms)
        print(f"Mean absolute error vs {args.reference:g} BPM: {error:.2f} BPM ({len(bpms)} valid windows)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, serial.SerialException) as exc:
        raise SystemExit(str(exc)) from exc

