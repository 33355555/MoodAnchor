"""Decode the MaplePilot wearable UART/Bluetooth stream.

Usage: python tools/monitor_stream.py COM5 --baud 9600
       python tools/monitor_stream.py --ble BT311
Requires: pip install pyserial bleak
"""

import argparse
import asyncio
import struct
import time


FRAME_SIZE = 36
FRAME_SIZES = {1: 36, 2: 16, 3: 20}
HEADER = b"\xa5\x5a"


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def decode(frame: bytes) -> dict:
    if len(frame) < 3 or frame[:2] != HEADER:
        raise ValueError("bad frame header or length")
    if frame[2] not in FRAME_SIZES:
        raise ValueError("unsupported protocol version")
    if len(frame) != FRAME_SIZES[frame[2]]:
        raise ValueError("bad frame length")
    if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "little"):
        raise ValueError("CRC mismatch")
    if frame[2] == 2:
        return {"type": "battery", "flags": frame[3],
                "seq": int.from_bytes(frame[4:6], "little"),
                "ms": int.from_bytes(frame[6:10], "little"),
                "battery_mv": int.from_bytes(frame[10:12], "little"),
                "battery_adc": int.from_bytes(frame[12:14], "little")}
    if frame[2] == 3:
        score, baseline = struct.unpack_from("<HH", frame, 10)
        if score > 1000 or baseline > 480 or frame[14] > 32:
            raise ValueError("bad pressure fields")
        return {"type": "pressure", "flags": frame[3],
                "seq": int.from_bytes(frame[4:6], "little"),
                "ms": int.from_bytes(frame[6:10], "little"),
                "score_milli": score, "baseline_samples": baseline, "tokens": frame[14],
                "eda_milli_us": int.from_bytes(frame[16:18], "little")}
    return {
        "type": "sensor", "flags": frame[3],
        "seq": int.from_bytes(frame[4:6], "little"),
        "ms": int.from_bytes(frame[6:10], "little"),
        "accel_raw": struct.unpack_from("<hhh", frame, 10),
        "gyro_raw": struct.unpack_from("<hhh", frame, 16),
        "red_raw": int.from_bytes(frame[22:25], "little"),
        "ir_raw": int.from_bytes(frame[25:28], "little"),
        "gsr_adc": int.from_bytes(frame[28:30], "little"),
        "bpm": int.from_bytes(frame[30:32], "little"),
        "spo2_percent": int.from_bytes(frame[32:34], "little"),
    }


class FrameParser:
    def __init__(self):
        self.pending = bytearray()

    def feed(self, chunk: bytes) -> list[dict]:
        pending = self.pending
        pending.extend(chunk)
        output = []
        while len(pending) >= 3:
            at = pending.find(HEADER)
            if at < 0:
                del pending[:-1]
                break
            del pending[:at]
            if len(pending) < 3:
                break
            size = FRAME_SIZES.get(pending[2])
            if size is None:
                del pending[0]
                continue
            if len(pending) < size:
                break
            candidate = bytes(pending[:size])
            try:
                sample = decode(candidate)
            except ValueError:
                del pending[0]
                continue
            del pending[:size]
            output.append(sample)
        return output


class BatteryStatus:
    """Track independent battery sample times; repeated old samples do not renew TTL."""
    def __init__(self):
        self.frame = None
        self.at = 0.0

    def update(self, frame, now):
        if not frame["flags"] & 1:
            self.frame = None
            return
        if self.frame is None or frame["ms"] != self.frame["ms"]:
            self.at = now
        self.frame = frame

    def text(self, now):
        if self.frame is None or now-self.at >= 3.0:
            return "—"
        label = "" if self.frame["flags"] & 2 else "（未校准）"
        return f'{self.frame["battery_mv"]} mV{label}'


class PressureStatus:
    def __init__(self):
        self.frame = None
        self.received_at = self.scored_at = 0.0

    def update(self, frame, now):
        if (self.frame is None or not self.frame["flags"] & 1
                or self.frame["ms"] != frame["ms"]):
            self.scored_at = now
        self.frame = frame
        self.received_at = now

    def display(self, now):
        frame = self.frame
        if frame is None or now - self.received_at >= 3:
            return "—", "等待压力数据"
        flags = frame["flags"]
        if flags & 1 and now - self.scored_at < 8:
            quality = "电导外推" if flags & 2 else "电导在标定范围内"
            return f'{frame["score_milli"] / 1000:.3f}', f"试验分数 · {quality}"
        if not flags & 4:
            return "—", "等待有效皮电"
        if frame["baseline_samples"] < 480:
            return "—", f'静息校准 {frame["baseline_samples"] // 4}/120 秒'
        return "—", f'积累特征 {frame["tokens"]}/32' if frame["tokens"] < 32 else "等待新分数"


class Reporter:
    def __init__(self):
        self.battery = BatteryStatus()
        self.pressure = PressureStatus()
        self.last_seq = None
        self.received = 0
        self.dropped = 0
        self.start = time.monotonic()

    def push(self, sample: dict):
        if sample.get("type") == "battery":
            self.battery.update(sample, time.monotonic())
            return
        if sample.get("type") == "pressure":
            self.pressure.update(sample, time.monotonic())
            return
        self.received += 1
        if self.last_seq is not None:
            self.dropped += (sample["seq"] - self.last_seq - 1) & 0xFFFF
        self.last_seq = sample["seq"]
        if time.monotonic() - self.start >= 1:
            flags = sample["flags"]
            score, pressure_note = self.pressure.display(time.monotonic())
            print(
                f'{self.received:3d} Hz lost={self.dropped} seq={sample["seq"]} '
                f't={sample["ms"]}ms flags=0x{flags:02x} '
                f'accel={sample["accel_raw"]} gyro={sample["gyro_raw"]} '
                f'red={sample["red_raw"]} ir={sample["ir_raw"]} '
                f'gsr={sample["gsr_adc"]} '
                f'bpm={sample["bpm"] if flags & 0x10 else "--"} '
                f'spo2={sample["spo2_percent"] if flags & 0x20 else "--"} '
                f'battery={self.battery.text(time.monotonic())} pressure={score} ({pressure_note})'
            )
            self.received = self.dropped = 0
            self.start = time.monotonic()


async def monitor_ble(name: str):
    from bleak import BleakClient, BleakScanner

    devices = await BleakScanner.discover(timeout=8.0)
    device = next((d for d in devices if name.lower() in (d.name or "").lower()), None)
    if device is None:
        raise SystemExit(f"BLE device matching {name!r} not found")
    parser = FrameParser()
    reporter = Reporter()
    async with BleakClient(device) as client:
        print(f"Connected to {device.name} ({device.address}); subscribing to FFE1")

        def on_data(_characteristic, data):
            for sample in parser.feed(bytes(data)):
                reporter.push(sample)

        await client.start_notify("0000ffe1-0000-1000-8000-00805f9b34fb", on_data)
        while True:
            await asyncio.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", nargs="?", help="COM port connected to UART6")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--ble", metavar="NAME", help="BLE device name, such as BT311")
    args = parser.parse_args()
    if args.ble:
        asyncio.run(monitor_ble(args.ble))
        return
    if not args.port:
        parser.error("provide a COM port or --ble NAME")
    import serial

    decoder = FrameParser()
    reporter = Reporter()
    with serial.Serial(args.port, args.baud, timeout=0.5) as port:
        while True:
            for sample in decoder.feed(port.read(256)):
                reporter.push(sample)


if __name__ == "__main__":
    main()
