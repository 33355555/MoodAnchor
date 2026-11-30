"""UART0 调试日志接收，默认 115200/8N1；只读取，不向板子发送数据。"""
import argparse
import codecs
import time


class LogDecoder:
    """Handle fragmented UTF-8 and CRLF; cap unbroken input at 4096 characters."""
    def __init__(self):
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.pending = ""

    def feed(self, data):
        self.pending += self.decoder.decode(data)
        lines = []
        while "\n" in self.pending:
            line, self.pending = self.pending.split("\n", 1)
            lines.append(line.rstrip("\r"))
        while len(self.pending) >= 4096:
            lines.append(self.pending[:4096] + " [无换行，已分段]")
            self.pending = self.pending[4096:]
        return lines


def choose_port(requested, ports):
    if requested:
        return requested
    if not ports:
        raise RuntimeError("没有可用串口，请连接 USB-TTL 并确认驱动正常。")
    for i, port in enumerate(ports, 1):
        print(f"{i}. {port.device}  {port.description}")
    selection = input("输入序号或 COM 名称（例如 1 / COM5）：").strip()
    if selection.isdigit():
        index = int(selection) - 1
        if 0 <= index < len(ports):
            return ports[index].device
        raise ValueError("串口序号超出范围。")
    if not selection:
        raise ValueError("未选择串口。")
    return selection


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", nargs="?", help="例如 COM5；省略时交互选择")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--list", action="store_true", help="只列出串口，不连接")
    args = parser.parse_args(argv)
    if args.baud <= 0:
        parser.error("波特率必须大于 0。")
    try:
        import serial
        from serial.tools import list_ports
        ports = sorted(list_ports.comports(), key=lambda p: p.device)
        if args.list:
            for port in ports:
                print(f"{port.device}  {port.description}")
            if not ports:
                print("没有发现可用串口。")
            return 0
        name = choose_port(args.port, ports)
        # Set control lines before opening. Neither DTR nor RTS is used by the board.
        port = serial.Serial(port=None, baudrate=args.baud, bytesize=serial.EIGHTBITS,
                             parity=serial.PARITY_NONE, stopbits=serial.STOPBITS_ONE,
                             timeout=0.2, xonxoff=False, rtscts=False, dsrdtr=False)
        port.dtr = port.rts = False
        port.port = name
        with port:
            print(f"已打开 {name}，{args.baud}/8N1。板 P0.1 TX → 转接器 RX，GND 共地。", flush=True)
            print("只接收 UART0 文本日志；Ctrl+C 退出。", flush=True)
            decoder = LogDecoder()
            last_data = last_hint = time.monotonic()
            while True:
                data = port.read(256)
                now = time.monotonic()
                if data:
                    last_data = now
                    for line in decoder.feed(data):
                        if line:
                            print(time.strftime("[%H:%M:%S] ") + line, flush=True)
                elif now-last_data >= 5 and now-last_hint >= 5:
                    print("尚未收到新日志：检查 COM、TX/RX 接线、共地，以及固件是否已运行。", flush=True)
                    last_hint = now
    except (KeyboardInterrupt, EOFError):
        print("\n已停止串口接收。")
        return 0
    except ImportError:
        print("缺少 pyserial，请先运行交接包中的 01_setup.bat。")
        return 1
    except Exception as exc:
        print(f"串口接收失败：{exc}\n若串口被占用，请先关闭其他串口助手。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
