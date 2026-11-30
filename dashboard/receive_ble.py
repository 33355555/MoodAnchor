"""BT311 蓝牙接收：兼容 v1 传感器帧和 v2 电池状态帧。"""
import argparse
import asyncio
import time

from monitor_stream import BatteryStatus, FrameParser, PressureStatus

NOTIFY_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"


class Receiver:
    def __init__(self):
        self.parser = FrameParser()
        self.battery = BatteryStatus()
        self.pressure = PressureStatus()
        self.last = None
        self.last_at = 0.0
        self.count = self.lost = self.resets = self.bytes = 0
        self.battery_count = 0

    def feed(self, data, now):
        self.bytes += len(data)
        for frame in self.parser.feed(data):
            if frame["type"] == "battery":
                self.battery.update(frame, now)
                self.battery_count += 1
                continue
            if frame["type"] == "pressure":
                self.pressure.update(frame, now)
                continue
            if self.last is not None:
                step = (frame["seq"] - self.last["seq"]) & 0xffff
                if step == 0:
                    continue
                if step < 0x8000:
                    self.lost += step - 1
                else:
                    self.resets += 1
                    self.battery = BatteryStatus()
                    self.pressure = PressureStatus()
            self.count += 1
            self.last, self.last_at = frame, now

    def summary(self, now):
        prefix = (f"传感器帧={self.count}/本次统计 丢帧={self.lost} "
                  f"序号重置={self.resets} 电池帧={self.battery_count} 收到字节={self.bytes}")
        self.count = self.lost = self.resets = self.battery_count = self.bytes = 0
        battery = self.battery.text(now)
        pressure, pressure_note = self.pressure.display(now)
        if self.last is None or now - self.last_at >= 2:
            return prefix + f" | 无有效传感器数据（未收到或已超时） 电池={battery}"
        f = self.last
        flags = f["flags"]
        imu = f'acc={f["accel_raw"]} gyro={f["gyro_raw"]}' if flags & 1 else "IMU=无效"
        ppg = f'red={f["red_raw"]} ir={f["ir_raw"]}' if flags & 2 else "PPG=无效"
        gsr = str(f["gsr_adc"]) if flags & 4 else "无效"
        bpm = str(f["bpm"]) if flags & 16 else "无效"
        spo2 = str(f["spo2_percent"]) + "%" if flags & 32 else "无效"
        return (prefix + f' | seq={f["seq"]} t={f["ms"]}ms flags=0x{flags:02X} '
                f"{imu} {ppg} GSR={gsr} 心率={bpm} 血氧={spo2} 电池={battery}"
                f" 压力={pressure}（{pressure_note}）")


async def receive(args):
    from bleak import BleakClient, BleakScanner

    print("正在扫描蓝牙设备，请先关闭其他连接 BT311 的程序或手机 App。", flush=True)
    devices = await BleakScanner.discover(timeout=args.timeout)
    if args.scan:
        for device in devices:
            print(f"{device.address}  {device.name or '(未提供名称)'}")
        if not devices:
            print("没有发现设备，请检查电脑蓝牙及腕带供电。")
        return
    matches = [d for d in devices if
               (d.address.casefold() == args.address.casefold() if args.address
                else args.name.casefold() in (d.name or "").casefold())]
    if not matches:
        raise RuntimeError("没有找到目标设备；可使用 --scan 查看设备，再用 --address 指定。")
    if len(matches) > 1:
        addresses = ", ".join(d.address for d in matches)
        raise RuntimeError(f"找到多个同名设备：{addresses}；请用 --address 指定一个。")
    device = matches[0]
    ended = asyncio.Event()
    loop = asyncio.get_running_loop()
    receiver = Receiver()

    def disconnected(_client):
        loop.call_soon_threadsafe(ended.set)

    def notification(_characteristic, data):
        receiver.feed(bytes(data), time.monotonic())

    async with BleakClient(device, disconnected_callback=disconnected) as client:
        await client.start_notify(NOTIFY_UUID, notification)
        print(f"已连接 {device.name} ({device.address})，已订阅 FFE1；每秒汇总，Ctrl+C 退出。",
              flush=True)
        while not ended.is_set():
            try:
                await asyncio.wait_for(ended.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                print(time.strftime("[%H:%M:%S] ") + receiver.summary(time.monotonic()), flush=True)
        raise RuntimeError("蓝牙连接已断开，停止显示旧数据；恢复设备后重新运行。")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="BT311", help="广播名称关键词，默认 BT311")
    parser.add_argument("--address", help="指定设备地址，优先于名称")
    parser.add_argument("--scan", action="store_true", help="仅扫描并列出设备")
    parser.add_argument("--timeout", type=float, default=8, help="扫描秒数，默认 8")
    args = parser.parse_args(argv)
    if args.timeout <= 0 or not args.name.strip():
        parser.error("扫描时间必须大于 0，名称不能为空。")
    try:
        asyncio.run(receive(args))
    except KeyboardInterrupt:
        print("\n已停止蓝牙接收。")
        return 0
    except ImportError:
        print("缺少 bleak，请先运行交接包中的 01_setup.bat。")
        return 1
    except Exception as exc:
        print(f"蓝牙接收失败：{exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
