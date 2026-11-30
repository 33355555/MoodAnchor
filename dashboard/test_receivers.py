"""Offline receiver tests; no BLE scan or serial port is opened."""
import asyncio
import contextlib
import io
import struct
import sys
import types
import unittest
from unittest.mock import patch

from monitor_stream import crc16
from receive_ble import Receiver, receive
from receive_uart0 import LogDecoder, choose_port, main


def frame(kind=1, seq=0, flags=0x37, ms=500):
    data = bytearray(36 if kind == 1 else 16)
    data[:4] = bytes([0xa5, 0x5a, kind, flags])
    struct.pack_into("<HI", data, 4, seq, ms)
    if kind == 1:
        struct.pack_into("<HHH", data, 28, 2500, 75, 98)
    else:
        struct.pack_into("<HH", data, 10, 4029, 2500)
    struct.pack_into("<H", data, len(data)-2, crc16(data[:-2]))
    return bytes(data)


class ReceiverTests(unittest.TestCase):
    def test_mixed_fragmented_frames(self):
        rx = Receiver()
        data = frame() + frame(2, flags=1) + frame(seq=1)
        for byte in data:
            rx.feed(bytes([byte]), 0)
        self.assertEqual(rx.count, 2)
        self.assertEqual(rx.battery_count, 1)
        text = rx.summary(1)
        self.assertIn("4029", text)
        self.assertIn("未校准", text)
        self.assertIn("心率=75", text)

    def test_stale_and_invalid(self):
        rx = Receiver()
        rx.feed(frame(flags=0)+frame(2,flags=0),0)
        self.assertIn("GSR=无效",rx.summary(0))
        self.assertIn("心率=无效",rx.summary(0))
        self.assertIn("无有效传感器数据",rx.summary(3))
        self.assertNotIn("2500",rx.summary(3))

    def test_sequence_wrap_duplicate_and_reset(self):
        rx=Receiver()
        for seq in [65535,0,0,3,1]:
            rx.feed(frame(seq=seq),0)
        self.assertEqual((rx.count,rx.lost,rx.resets),(4,2,1))

    def test_crc_recovery(self):
        rx=Receiver(); bad=bytearray(frame());bad[-1]^=1
        rx.feed(b"garbage"+bad+frame(seq=8),0)
        self.assertEqual(rx.count,1)
        self.assertEqual(rx.last["seq"],8)

    def test_uart_fragment_utf8_and_buffer_bound(self):
        decoder=LogDecoder(); result=[]
        for byte in "电池=4029\r\nMOTOR=OFF\n".encode():
            result.extend(decoder.feed(bytes([byte])))
        self.assertEqual(result,["电池=4029","MOTOR=OFF"])
        self.assertTrue(decoder.feed(b"x"*5000))
        self.assertLess(len(decoder.pending),4096)

    def test_choose_port(self):
        ports=[types.SimpleNamespace(device="COM5",description="USB TTL")]
        with contextlib.redirect_stdout(io.StringIO()),patch("builtins.input",return_value="1"):
            self.assertEqual(choose_port(None,ports),"COM5")
        self.assertEqual(choose_port("COM7",[]),"COM7")
        with self.assertRaises(RuntimeError):
            choose_port(None,[])

    def test_uart_cleanup_and_no_transmit(self):
        devices=[]
        class Port:
            def __init__(self,**kwargs):
                self.options=kwargs;self.closed=False;self.reads=0;devices.append(self)
            def __enter__(self):return self
            def __exit__(self,*args):self.closed=True
            def read(self,n):
                self.reads+=1
                if self.reads==1:return b"MOTOR=OFF\r\n"
                raise KeyboardInterrupt()
        serial=types.ModuleType("serial")
        serial.Serial=Port;serial.EIGHTBITS=8;serial.PARITY_NONE="N";serial.STOPBITS_ONE=1
        tools=types.ModuleType("serial.tools")
        tools.list_ports=types.SimpleNamespace(comports=lambda:[])
        with patch.dict(sys.modules,{"serial":serial,"serial.tools":tools}),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["COM9"]),0)
        self.assertIn("MOTOR=OFF",out.getvalue())
        self.assertTrue(devices[0].closed)
        self.assertFalse(devices[0].dtr)
        self.assertEqual(devices[0].options["baudrate"],115200)

    def test_ble_disconnect_cleanup(self):
        devices=[]
        class Scanner:
            @staticmethod
            async def discover(timeout):
                return [types.SimpleNamespace(name="BT311",address="AA")]
        class Client:
            def __init__(self,device,disconnected_callback):
                self.callback=disconnected_callback;self.closed=False;devices.append(self)
            async def __aenter__(self):return self
            async def __aexit__(self,*args):self.closed=True
            async def start_notify(self,uuid,callback):
                callback(None,frame())
                self.callback(self)
        bleak=types.ModuleType("bleak");bleak.BleakScanner=Scanner;bleak.BleakClient=Client
        args=types.SimpleNamespace(timeout=1,scan=False,address=None,name="BT311")
        with patch.dict(sys.modules,{"bleak":bleak}),contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,"断开"):
                asyncio.run(receive(args))
        self.assertTrue(devices[0].closed)


if __name__ == "__main__":
    unittest.main()
