"""Live BT311 dashboard. Run with Python 3 and bleak installed."""

import asyncio
from collections import deque
from queue import Empty, SimpleQueue
from threading import Event, Thread
import time
import tkinter as tk
from tkinter import ttk

from monitor_stream import FrameParser, BatteryStatus, PressureStatus


NOTIFY_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"
WINDOW = 10
PPG_BASELINE_SECONDS = 2
BG = "#eef3f5"
PANEL = "#ffffff"
TEXT = "#172e39"
MUTED = "#526773"
COLORS = ("#087366", "#365da2", "#9b5812")


async def receive(name, stop, messages):
    from bleak import BleakClient, BleakScanner

    device = await BleakScanner.find_device_by_filter(
        lambda d, a: name.casefold() in (a.local_name or d.name or "").casefold(),
        timeout=8,
    )
    if stop.is_set():
        return
    if device is None:
        raise RuntimeError(f"找不到 {name}。请确认模块正在广播，且没有被其他设备占用。")
    parser = FrameParser()
    async with BleakClient(device, timeout=12) as client:
        def on_data(_characteristic, data):
            for frame in parser.feed(bytes(data)):
                messages.put(("frame", (time.monotonic(), frame)))

        await client.start_notify(NOTIFY_UUID, on_data)
        messages.put(("state", f"已订阅 {device.name or name} · 等待有效帧"))
        while client.is_connected and not stop.is_set():
            await asyncio.sleep(0.15)
        if not stop.is_set():
            raise RuntimeError("蓝牙连接已断开，可以重新连接。")


def ble_worker(name, stop, messages):
    try:
        asyncio.run(receive(name, stop, messages))
    except ImportError:
        messages.put(("state", "缺少 bleak。请运行 python -m pip install bleak"))
    except Exception as error:
        if not stop.is_set():
            messages.put(("state", f"连接结束 · {error}"))
    finally:
        messages.put(("done", stop.is_set()))


def ppg_without_baseline(points):
    """Subtract each channel's recent mean, starting over after a data gap."""
    recent = deque()
    red_sum = ir_sum = 0
    for timestamp, (red, ir) in points:
        if recent and timestamp - recent[-1][0] > 0.5:
            recent.clear()
            red_sum = ir_sum = 0
        while recent and timestamp - recent[0][0] > PPG_BASELINE_SECONDS:
            _, (old_red, old_ir) = recent.popleft()
            red_sum -= old_red
            ir_sum -= old_ir
        recent.append((timestamp, (red, ir)))
        red_sum += red
        ir_sum += ir
        if timestamp - recent[0][0] >= 0.5:
            yield timestamp, (red - red_sum / len(recent), ir - ir_sum / len(recent))


class Chart:
    def __init__(self, parent, title, series, decimals, *, ppg=False):
        self.series = series
        self.decimals = decimals
        self.ppg = ppg
        self.box = tk.Frame(parent, bg=PANEL, padx=14, pady=9)
        heading = tk.Frame(self.box, bg=PANEL)
        heading.pack(fill="x")
        tk.Label(heading, text=title, bg=PANEL, fg=TEXT,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(side="left")
        if ppg:
            self.show_ac = tk.BooleanVar(value=True)
            ttk.Checkbutton(heading, text="去基线（AC）", variable=self.show_ac).pack(side="right")
        self.readout = tk.Frame(self.box, bg=PANEL)
        self.readout.pack(anchor="w")
        self.labels = []
        for name, color in series:
            label = tk.Label(self.readout, text=f"{name} —", bg=PANEL, fg=color,
                             font=("Microsoft YaHei UI", 10))
            label.pack(side="left", padx=(0, 15))
            self.labels.append(label)
        self.canvas = tk.Canvas(self.box, bg=PANEL, height=140, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.points = deque()

    def draw(self, now, live):
        cutoff = now - WINDOW
        keep_from = cutoff - PPG_BASELINE_SECONDS if self.ppg else cutoff
        while self.points and self.points[0][0] < keep_from:
            self.points.popleft()
        latest = self.points[-1][1] if live and self.points and now - self.points[-1][0] < 2 else None
        for index, ((name, _), label) in enumerate(zip(self.series, self.labels)):
            value = f"{latest[index]:,.{self.decimals}f}" if latest else "—"
            label.configure(text=f"{name}  {value}")
        ac = self.ppg and self.show_ac.get()
        trace = ppg_without_baseline(self.points) if ac else self.points
        points = [(t, values) for t, values in trace if t >= cutoff]

        canvas = self.canvas
        canvas.delete("all")
        left, right = 58, canvas.winfo_width() - 10
        top, bottom = 10, canvas.winfo_height() - 22
        if right <= left or bottom <= top:
            return
        if ac and points:
            limit = max(5, 1.08 * max(abs(value) for _, values in points for value in values))
            low, high = -limit, limit
        elif points:
            low = min(min(values) for _, values in points)
            high = max(max(values) for _, values in points)
            padding = max((high - low) * 0.08, 10 ** -self.decimals)
            low, high = low - padding, high + padding
        else:
            low, high = 0, 1
        for i in range(3):
            y = top + (bottom - top) * i / 2
            value = high - (high - low) * i / 2
            canvas.create_line(left, y, right, y, fill="#dce5e8")
            if points:
                canvas.create_text(left - 6, y, text=f"{value:,.{self.decimals}f}",
                                   anchor="e", fill=MUTED, font=("Consolas", 9))
        canvas.create_text(left, bottom + 12, text=f"−{WINDOW} s", anchor="w", fill=MUTED)
        canvas.create_text(right, bottom + 12, text="现在", anchor="e", fill=MUTED)
        if not points:
            canvas.create_text((left + right) / 2, (top + bottom) / 2,
                               text="等待有效样本", fill=MUTED)
        for index, (_, color) in enumerate(self.series):
            line = []
            previous = None
            for timestamp, values in points:
                if previous is not None and timestamp - previous > 0.5:
                    if len(line) >= 4:
                        canvas.create_line(*line, fill=color, width=2)
                    line = []
                x = right - (now - timestamp) * (right - left) / WINDOW
                y = bottom - (values[index] - low) * (bottom - top) / (high - low)
                line.extend((x, y))
                previous = timestamp
            if len(line) >= 4:
                canvas.create_line(*line, fill=color, width=2)
            elif line:
                x, y = line
                canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, outline="")


class SerialView:
    def __init__(self, page):
        from receive_uart0 import LogDecoder
        self.decoder_type = LogDecoder
        self.port = None
        self.last = 0
        toolbar = tk.Frame(page, bg=BG, padx=18, pady=12)
        toolbar.pack(fill="x")
        self.name = ttk.Combobox(toolbar, width=13, state="readonly")
        self.name.pack(side="left")
        ttk.Button(toolbar, text="刷新端口", command=self.refresh).pack(side="left", padx=6)
        self.button = ttk.Button(toolbar, text="连接串口", command=self.toggle)
        self.button.pack(side="left")
        self.status = tk.StringVar(value="选择 USB 串口连接 · 115200 / 8N1")
        tk.Label(toolbar, textvariable=self.status, bg=BG, fg=MUTED).pack(side="left", padx=12)
        self.values = metric_strip(page, ("IMU", "心率模块", "皮电", "电池", "累计超时"))
        self.chart = Chart(page, "I²C 事务耗时 · μs", (("最近", COLORS[0]), ("上电峰值", COLORS[2])), 0)
        self.chart.box.pack(fill="both", expand=True, padx=18, pady=8)
        tk.Label(page, text="设备日志", bg=BG, fg=TEXT, font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w", padx=18)
        box = tk.Frame(page, bg=PANEL)
        box.pack(fill="both", expand=True, padx=18, pady=(4,12))
        self.log = tk.Text(box, height=6, bg=PANEL, fg=TEXT, relief="flat", padx=12, pady=8,
                           font=("Consolas",10), wrap="word", state="disabled")
        scroll = ttk.Scrollbar(box, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self):
        from serial.tools import list_ports
        ports = sorted(list_ports.comports(), key=lambda p: (p.vid is None,p.device))
        self.name.configure(values=[p.device for p in ports])
        if not self.port and self.name.get() not in [p.device for p in ports]:
            self.name.set(ports[0].device if ports else "")

    def close(self):
        if self.port:
            self.port.close()
        self.port = None
        self.last = 0
        self.button.configure(text="连接串口")
        self.name.configure(state="readonly")
        for v in self.values:
            v.set("—")

    def toggle(self):
        import serial
        if self.port:
            self.close()
            self.status.set("串口已断开")
            return
        if not self.name.get():
            self.status.set("请接入 USB 转串口后刷新端口")
            return
        try:
            port = serial.Serial(port=None, baudrate=115200, timeout=0)
            port.dtr = port.rts = False
            port.port = self.name.get()
            port.open()
            port.reset_input_buffer()
            self.port = port
        except (OSError, serial.SerialException) as exc:
            port.close()
            self.status.set(f"打开失败 · {exc}")
            return
        self.decoder = self.decoder_type()
        self.chart.points.clear()
        self.button.configure(text="断开串口")
        self.name.configure(state="disabled")
        self.status.set("已连接 · 等待状态日志")

    def update(self, now):
        if self.port:
            try:
                chunk = self.port.read(min(self.port.in_waiting, 8192))
                for line in self.decoder.feed(chunk):
                    self.log.configure(state="normal")
                    follow = self.log.yview()[1] >= .99
                    self.log.insert("end", time.strftime("%H:%M:%S  ") + line + "\n")
                    self.log.delete("1.0", "end-201lines")
                    if follow:
                        self.log.see("end")
                    self.log.configure(state="disabled")
                    fields = dict(word.split("=",1) for word in line.split() if "=" in word)
                    if "MPU" not in fields:
                        continue
                    self.last = now
                    self.status.set(f"{self.port.port} · 正在接收")
                    battery = fields.get("BAT_MV","—")+" mV" if fields.get("BAT_VALID")=="1" else "—"
                    if battery!="—" and fields.get("CAL")=="UNCALIBRATED":
                        battery += " 未校准"
                    for v,key in zip(self.values,("MPU","MAX","GSR","BAT_MV","TO")):
                        v.set(battery if key=="BAT_MV" else fields.get(key,"—"))
                    if all(fields.get(k,"").isdigit() for k in ("I2C_US","MAX_US")):
                        self.chart.points.append((now,(int(fields["I2C_US"]),int(fields["MAX_US"]))))
            except OSError as exc:
                self.close()
                self.status.set(f"串口中断 · {exc}")
        live = self.last and now-self.last<3
        if self.port and self.last and not live:
            self.status.set("超过 3 秒没有新状态")
            for v in self.values:
                v.set("—")
        self.chart.draw(now, live)


def metric_strip(parent, titles):
    strip = tk.Frame(parent, bg=PANEL)
    strip.pack(fill="x", padx=18, pady=5)
    values = []
    for i,title in enumerate(titles):
        strip.columnconfigure(i,weight=1)
        tk.Label(strip,text=title,bg=PANEL,fg=MUTED).grid(row=0,column=i,sticky="w",padx=12,pady=(7,0))
        value = tk.StringVar(value="—")
        tk.Label(strip,textvariable=value,bg=PANEL,fg=TEXT,font=("Microsoft YaHei UI",14,"bold")).grid(row=1,column=i,sticky="w",padx=12,pady=(0,7))
        values.append(value)
    return values


class Dashboard:
    def __init__(self, root):
        self.root = root
        self.stop = None
        self.messages = SimpleQueue()
        self.last = None
        self.battery = BatteryStatus()
        self.pressure = PressureStatus()
        self.last_at = 0
        self.lost = self.overflow = 0
        self.arrivals = deque()
        root.title("MaplePilot · 腕带实时监视")
        root.geometry("1140x780")
        root.minsize(850, 660)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)

        style = ttk.Style(root)
        style.configure("TNotebook.Tab", padding=(18,7))
        notebook = ttk.Notebook(root)
        notebook.pack(fill="both",expand=True)
        page = tk.Frame(notebook,bg=BG)
        diagnostics = tk.Frame(notebook,bg=BG)
        notebook.add(page,text="蓝牙波形")
        notebook.add(diagnostics,text="UART0 设备诊断")
        self.serial = SerialView(diagnostics)
        header = tk.Frame(page, bg=BG, padx=20, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="腕带实时监视", font=("Microsoft YaHei UI", 22, "bold"),
                 bg=BG, fg=TEXT).pack(side="left")
        self.name = tk.StringVar(value="BT311")
        self.button = ttk.Button(header, text="连接", command=self.toggle)
        self.button.pack(side="right")
        self.entry = ttk.Entry(header, textvariable=self.name, width=16)
        self.entry.pack(side="right", padx=10)
        tk.Label(header, text="BLE 广播名", bg=BG, fg=MUTED).pack(side="right")

        self.status = tk.StringVar(value="未连接")
        tk.Label(page, textvariable=self.status, bg=BG, fg=COLORS[0], anchor="w",
                 padx=20, wraplength=800).pack(fill="x")
        self.vitals = metric_strip(page, ("压力分数 · 试验", "心率 · bpm", "血氧估算", "接收帧率 · Hz", "电池电压"))
        self.metrics = tk.StringVar()
        tk.Label(page, textvariable=self.metrics, bg=BG, fg=TEXT, anchor="w",
                 padx=20, pady=8, font=("Microsoft YaHei UI", 11)).pack(fill="x")

        grid = tk.Frame(page, bg=BG, padx=14, pady=5)
        grid.pack(fill="both", expand=True)
        axes = tuple(zip("XYZ", COLORS))
        self.accel = Chart(grid, "IMU · 加速度 (g)", axes, 2)
        self.gyro = Chart(grid, "IMU · 角速度 (°/s)", axes, 1)
        self.ppg = Chart(grid, "MAX30102 · PPG（上方数值为原始计数）",
                         (("红光", "#b24561"), ("红外", COLORS[1])), 0, ppg=True)
        self.gsr = Chart(grid, "GSR · ADC 原始计数", (("ADC", COLORS[0]),), 0)
        self.charts = (self.accel, self.gyro, self.ppg, self.gsr)
        for i, chart in enumerate(self.charts):
            chart.box.grid(row=i // 2, column=i % 2, sticky="nsew", padx=5, pady=5)
        for i in range(2):
            grid.rowconfigure(i, weight=1)
            grid.columnconfigure(i, weight=1, uniform="chart")
        tk.Label(page, text="最近 10 秒 · 各图纵轴随信号范围缩放 · 心率和血氧为固件估算",
                 bg=BG, fg=MUTED, pady=7).pack()
        root.after(100, self.update)
        root.after(300, self.toggle)

    def toggle(self):
        if self.stop is not None:
            self.stop.set()
            self.button.configure(state="disabled")
            self.status.set("正在断开…")
            return
        name = self.name.get().strip()
        if not name:
            self.status.set("请输入 BLE 广播名")
            return
        self.stop = Event()
        self.last = None
        self.battery = BatteryStatus()
        self.pressure = PressureStatus()
        self.last_at = 0
        self.lost = self.overflow = 0
        self.arrivals.clear()
        for chart in self.charts:
            chart.points.clear()
        self.status.set(f"正在扫描 {name}…")
        self.button.configure(text="断开")
        self.entry.configure(state="disabled")
        Thread(target=ble_worker, args=(name, self.stop, self.messages), daemon=True).start()

    def record(self, now, frame):
        if frame.get("type") == "battery":
            self.battery.update(frame, now)
            return
        if frame.get("type") == "pressure":
            self.pressure.update(frame, now)
            return
        if self.last is not None:
            step = (frame["seq"] - self.last["seq"]) & 0xFFFF
            if step == 0:
                return
            # A backward jump can occur after a board reset.
            if step < 0x8000:
                self.lost += step - 1
            else:
                self.pressure = PressureStatus()
                self.arrivals.clear()
                for chart in self.charts:
                    chart.points.clear()
        self.last, self.last_at = frame, now
        self.arrivals.append(now)
        flags = frame["flags"]
        if flags & 1:
            self.accel.points.append((now, tuple(v / 16384 for v in frame["accel_raw"])))
            self.gyro.points.append((now, tuple(v / 131 for v in frame["gyro_raw"])))
        if flags & 2:
            self.ppg.points.append((now, (frame["red_raw"], frame["ir_raw"])))
        if flags & 4:
            self.gsr.points.append((now, (frame["gsr_adc"],)))
        self.overflow += bool(flags & 8)

    def update(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == "frame":
                    self.record(*value)
                elif kind == "state":
                    self.status.set(value)
                elif kind == "done":
                    self.stop = None
                    self.battery = BatteryStatus()
                    self.pressure = PressureStatus()
                    self.last_at = 0
                    self.button.configure(text="连接", state="normal")
                    self.entry.configure(state="normal")
                    if value:
                        self.status.set("已断开")
        except Empty:
            pass
        now = time.monotonic()
        while self.arrivals and self.arrivals[0] < now - 1:
            self.arrivals.popleft()
        live = self.stop is not None and self.last is not None and now - self.last_at < 2
        if live:
            self.status.set(f"正在接收 {self.name.get()} · CRC 校验通过")
        elif self.stop is not None and self.last is not None and not self.stop.is_set():
            self.status.set("连接中 · 超过 2 秒未收到有效帧")
        flags = self.last["flags"] if live else 0
        bpm = str(self.last["bpm"]) if flags & 16 else "—"
        spo2 = f'{self.last["spo2_percent"]}%' if flags & 32 else "—"
        rate = str(len(self.arrivals)) if live else "—"
        seq = str(self.last["seq"]) if live else "—"
        pressure, pressure_note = self.pressure.display(now)
        if not live:
            pressure, pressure_note = "—", "等待压力数据"
        for var, value in zip(self.vitals,(pressure,bpm,spo2,rate,self.battery.text(now) if live else "—")):
            var.set(value)
        self.metrics.set(f"{pressure_note}     ·     序号  {seq}     累计丢帧  {self.lost}     FIFO 溢出帧  {self.overflow}")
        self.serial.update(now)
        for chart in self.charts:
            chart.draw(now, live)
        self.root.after(100, self.update)

    def close(self):
        self.serial.close()
        if self.stop is None:
            self.root.destroy()
            return
        self.stop.set()
        self.root.withdraw()
        self.root.after(150, self.close)


def main():
    root = tk.Tk()
    Dashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()
