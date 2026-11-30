"""Frozen original v1 decoder, used only for compatibility regression tests."""
import struct

FRAME_SIZE = 36
HEADER = b"\xa5\x5a"


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def decode(frame: bytes) -> dict:
    if len(frame) != FRAME_SIZE or frame[:2] != HEADER:
        raise ValueError("bad frame header or length")
    if frame[2] != 1:
        raise ValueError("unsupported protocol version")
    if crc16(frame[:34]) != int.from_bytes(frame[34:36], "little"):
        raise ValueError("CRC mismatch")
    return {
        "flags": frame[3],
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
        while len(pending) >= FRAME_SIZE:
            at = pending.find(HEADER)
            if at < 0:
                del pending[:-1]
                break
            del pending[:at]
            if len(pending) < FRAME_SIZE:
                break
            candidate = bytes(pending[:FRAME_SIZE])
            try:
                sample = decode(candidate)
            except ValueError:
                del pending[0]
                continue
            del pending[:FRAME_SIZE]
            output.append(sample)
        return output


