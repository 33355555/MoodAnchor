"""Read GSR ADC observations from the UART0 firmware status log."""
import argparse
import json
import re
import statistics
import time

import serial

GSR_FIELD = re.compile(rb"(?:^|\s)GSR=READY\s+GSR_ADC=(\d{1,4})(?:\s|$)")


def capture(port, seconds):
    samples = []
    uart = serial.Serial(port=None, baudrate=115200, timeout=0.25)
    uart.dtr = uart.rts = False
    uart.port = port
    with uart:
        uart.reset_input_buffer()
        end = time.monotonic() + seconds
        pending = b""
        while time.monotonic() < end:
            pending += uart.read(min(4096, max(1, uart.in_waiting)))
            *lines, pending = pending.split(b"\n")
            if len(pending) > 4096:
                pending = b""
            for line in lines:
                if not line.startswith(b"MPU="):
                    continue
                field = GSR_FIELD.search(line)
                if field:
                    value = int(field.group(1))
                    if value <= 4095:
                        samples.append(value)
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("ohms", help="measured or nominal resistance in ohms, or 'open'")
    parser.add_argument("--seconds", type=int, default=16)
    args = parser.parse_args()
    if not 8 <= args.seconds <= 120:
        parser.error("--seconds must be 8–120")
    resistance = None
    if args.ohms.lower() != "open":
        try:
            resistance = float(args.ohms)
        except ValueError:
            parser.error("provide a resistance in ohms or 'open'")
        if not 0 < resistance < 1e9:
            parser.error("resistance out of range")
    try:
        samples = capture(args.port, args.seconds)
    except serial.SerialException as exc:
        parser.exit(1, f"UART0 unavailable: {exc}\n")
    if len(samples) < 5:
        parser.exit(1, f"Only {len(samples)} valid GSR observations; check firmware and UART0.\n")
    middle = statistics.median(samples)
    print(json.dumps(dict(
        resistance_ohms=resistance, conductance_us=0 if resistance is None else 1e6/resistance,
        samples=samples, adc_min=min(samples), adc_median=middle, adc_max=max(samples),
        adc_mad=statistics.median(abs(v-middle) for v in samples),
    )))


if __name__ == "__main__":
    main()

