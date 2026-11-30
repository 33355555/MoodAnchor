"""Build real firmware application modules with a deterministic Windows host HAL."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

CODE = Path(__file__).resolve().parent
FIRMWARE = CODE.parents[1]
OUT = FIRMWARE / 'maplepilot/iar/Debug_m4/Obj'
VSWHERE = Path(os.environ['ProgramFiles(x86)']) / 'Microsoft Visual Studio/Installer/vswhere.exe'

def test_bus(cl, env):
    # Compile the actual board bit-banging code, replacing only GPIO and time.
    board = (CODE/'wearable_board.c').read_text(encoding='utf8')
    bus = board[board.index('static void bus_delay'):board.index('\nuint8_t wearable_tx_idle')]
    harness = r'''
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "wearable_hal.h"
#define BUS_SCL 0
#define BUS_SDA 1
#define GPI 0
#define GPO 1
#define GPI_FLOATING_IN 0
#define GPO_OPEN_DTAIN 0
#define CY_GPIO_DM_HIGHZ 8
#define get_port(pin) (pin)
static uint32_t transaction_start,us,rises,waits,fail_at,stretch,nack;
static uint32_t sda_release_at;
static uint8_t i2c_error;
static uint8_t imu_burst;
static uint32_t systick_cycles=320000u,imu_half_cycles=320u;
static struct { uint32_t VAL; } timer;
static uint32_t fake_cycle;
static void advance_clock(void) { fake_cycle+=80u; timer.VAL=319999u-fake_cycle%320000u; }
#define SysTick (advance_clock(), &timer)
static wearable_i2c_stats_t i2c_stats;
uint32_t wearable_now_us(void) { return us++; }
static void gpio_set_dir(int pin,int dir,int mode)
{ (void)mode; if(pin==BUS_SCL && dir==GPI) { ++rises; waits=0; } }
static void gpio_low(int pin) { (void)pin; }
static void Cy_GPIO_SetDrivemode(int port,int pin,int mode)
{ assert(port==pin && mode==CY_GPIO_DM_HIGHZ); gpio_set_dir(pin,GPI,0); }
static int gpio_get_level(int pin)
{
    ++us;
    if(pin==BUS_SCL) return (rises!=fail_at) && waits++>=stretch;
    if(sda_release_at) return rises>=sda_release_at;
    if(rises==10 || rises==19 || rises==28 || rises==29) return nack?1:0;
    return 1;
}
'''+bus+r'''
static void reset(void) { transaction_start=us=rises=waits=fail_at=stretch=nack=sda_release_at=0; i2c_error=0; }
int main(void)
{
    uint8_t data=0;
    _set_abort_behavior(0, _WRITE_ABORT_MSG | _CALL_REPORTFAULT);
    reset(); assert(wearable_reg_read(0x68,0x75,&data,1) && data==255);
    reset(); assert(wearable_reg_write(0x68,0x19,9));
    { uint8_t raw[14]; reset(); fake_cycle=319900u;
      assert(wearable_reg_read(0x68,0x3b,raw,14) && fake_cycle>320000u && !imu_burst);
      assert(raw[0]==255 && raw[13]==255);
    }
    assert(i2c_stats.last_us>0 && i2c_stats.max_us>=i2c_stats.last_us);
    reset(); nack=1; assert(!wearable_reg_read(0x68,0x75,&data,1)); assert(us<500);
    reset(); fail_at=1; assert(!wearable_reg_read(0x68,0x75,&data,1)); assert(us<500);
    reset(); fail_at=33; data=123;
    assert(!wearable_reg_read(0x68,0x75,&data,1) && data==123); assert(us<1000);
    reset(); stretch=40; assert(!wearable_reg_read(0x68,0x75,&data,1)); assert(us<2500);
    assert(i2c_stats.fault_error==4 && i2c_stats.fault_addr==0x68 && i2c_stats.fault_reg==0x75);
    assert(i2c_stats.fault_us>=2000 && i2c_stats.timeouts>=1);
    reset(); assert(!wearable_reg_read(0x68,0x75,&data,0));
    reset(); sda_release_at=4; assert(bus_start()); assert(rises==5 && i2c_error==0);
    reset(); sda_release_at=10; assert(bus_start()); assert(rises==11 && i2c_error==0);
    reset(); sda_release_at=1000; assert(!bus_start()); assert(rises==11 && i2c_error==3 && us<500);
    reset(); sda_release_at=4; fail_at=3; assert(!bus_start()); assert(i2c_error==2 && us<500);
    reset(); sda_release_at=4; fail_at=5; assert(!bus_start()); assert(i2c_error==2 && us<500);
    reset(); sda_release_at=4; transaction_start=UINT32_MAX-10u; assert(bus_start());
    puts("Actual board bus clear: early/ninth-clock release, stuck SDA, recovery/STOP SCL timeout, time wrap: pass");
    puts("Actual board I2C: read/write, NACK, stuck SCL, mid-byte timeout, total transaction timeout, empty read: pass");
    return 0;
}
'''
    source=OUT/'wearable_bus_generated_test.c'; source.write_text(harness,encoding='utf8')
    exe=OUT/'wearable_bus_test.exe'
    subprocess.run([str(cl),'/nologo','/W4','/WX','/std:c11','/I'+str(CODE),str(source),'/Fo'+str(OUT/'wearable_bus_host.obj'),'/Fe'+str(exe)],env=env,cwd=OUT,check=True)
    subprocess.run([str(exe)],check=True)

def run():
    OUT.mkdir(parents=True, exist_ok=True)
    vs = subprocess.check_output([str(VSWHERE), '-latest', '-products', '*', '-property', 'installationPath'], text=True).strip()
    vcvars = Path(vs) / 'VC/Auxiliary/Build/vcvars64.bat'
    text = subprocess.check_output(f'cmd.exe /d /s /c ""{vcvars}" >nul && set"', text=True, errors='replace')
    env = os.environ.copy()
    for line in text.splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            env[k] = v
    cl = next(Path(p)/'cl.exe' for p in env.get('Path', env.get('PATH', '')).split(';') if (Path(p)/'cl.exe').is_file())
    objects = []
    for name in ['wearable_acquisition', 'wearable_algorithm', 'wearable_stream', 'wearable_services', 'wearable_stress', 'wa_deploy', 'wearable_replay', 'ppg_metrics', 'wearable_host_test', 'reference_metrics']:
        source = CODE / (name+'.c')
        obj = OUT / (name+'_host.obj')
        cmd = [str(cl), '/nologo', '/c', '/W4', '/WX', '/D_CRT_SECURE_NO_WARNINGS', '/Od', '/fp:precise', '/std:c11', '/I'+str(CODE), '/Fo'+str(obj), str(source)]
        if name == 'reference_metrics':
            cmd += ['/Dppg_metrics_add=reference_add', '/Dppg_metrics_get=reference_get', '/Dppg_metrics_reset=reference_reset']
        subprocess.run(cmd, env=env, check=True, cwd=OUT)
        objects.append(str(obj))
    exe = OUT/'wearable_host_test.exe'
    subprocess.run([str(cl), '/nologo', *objects, '/Fe'+str(exe)], env=env, check=True, cwd=OUT)
    frames = OUT/'wearable_host_frames.bin'
    pressure_frames = OUT/'wearable_pressure_frames.bin'
    result = subprocess.run([str(exe), str(frames), str(pressure_frames)], capture_output=True, text=True)
    print(result.stdout)
    if result.returncode:
        print(result.stderr)
        result.check_returncode()
    test_bus(cl,env)
    spec = importlib.util.spec_from_file_location('monitor_stream', FIRMWARE.parent/'dashboard/monitor_stream.py')
    decoder = importlib.util.module_from_spec(spec); spec.loader.exec_module(decoder)
    raw = frames.read_bytes(); parser = decoder.FrameParser(); decoded=[]
    for i in range(0,len(raw),7): decoded.extend(parser.feed(raw[i:i+7]))
    sensor=[f for f in decoded if f['type']=='sensor']
    battery=[f for f in decoded if f['type']=='battery']
    pressure=[f for f in decoded if f['type']=='pressure']
    assert len(sensor)==400 and 18<=len(battery)<=20
    assert 18<=len(pressure)<=20 and not any(f['flags'] & 1 for f in pressure)
    live_pressure=[f for f in decoder.FrameParser().feed(pressure_frames.read_bytes()) if f['type']=='pressure']
    assert len(live_pressure)==2
    ready, lost_contact=live_pressure
    assert ready['seq']==0 and ready['flags']==7 and ready['baseline_samples']==480 and ready['tokens']==32
    assert ready['ms'] and ready['eda_milli_us']>5500 and 0<=ready['score_milli']<=1000
    assert lost_contact['seq']==1 and lost_contact['flags']==0 and lost_contact['score_milli']==0
    assert [f['seq'] for f in sensor]==list(range(400))
    assert max(b['ms']-a['ms'] for a,b in zip(sensor,sensor[1:]))<=75000/1000
    assert sensor[-1]['bpm']==75 and sensor[-1]['flags'] & 16
    assert all(f['flags']==1 and f['battery_adc']==2500 and f['battery_mv']==4029 for f in battery)
    # Historical parser fixture retained from before the protocol extension.
    spec_old=importlib.util.spec_from_file_location('legacy',FIRMWARE.parent/'dashboard/legacy_v1_test_fixture.py')
    legacy=importlib.util.module_from_spec(spec_old);spec_old.loader.exec_module(legacy)
    old_frames=legacy.FrameParser().feed(raw)
    assert [f['seq'] for f in old_frames]==list(range(400))
    frames_list=[]; pos=0
    while pos<len(raw):
        size=decoder.FRAME_SIZES[raw[pos+2]]; frames_list.append(raw[pos:pos+size]);pos+=size
    only_sensor=b''.join(f for f in frames_list if f[2]==1)
    only_battery=b''.join(f for f in frames_list if f[2]==2)
    assert len(decoder.FrameParser().feed(only_sensor))==400
    assert len(decoder.FrameParser().feed(only_battery))==len(battery)
    damaged=bytearray(frames_list[0]);damaged[-1]^=1
    assert len(decoder.FrameParser().feed(b'junk'+damaged+b'\xa5\x5a\xff'+raw))==len(decoded)
    for chunk in [1,2,3,15,16,35,36,1000]:
        parser=decoder.FrameParser(); got=[]
        for i in range(0,len(raw),chunk):got.extend(parser.feed(raw[i:i+chunk]))
        assert got==decoded
    state=decoder.BatteryStatus(); assert state.text(0)=='—'
    state.update(battery[0],0);assert '未校准' in state.text(0)
    state.update(battery[0],2);assert state.text(3)=='—'
    confirmed=dict(battery[0],ms=battery[0]['ms']+500,flags=3)
    state.update(confirmed,4);assert state.text(4)=='4029 mV'
    state.update(dict(confirmed,flags=0),4.5);assert state.text(4.5)=='—'
    import sys
    sys.path.insert(0,str(FIRMWARE.parent/'dashboard'))
    import wearable_dashboard
    dash=wearable_dashboard.Dashboard.__new__(wearable_dashboard.Dashboard)
    dash.battery=decoder.BatteryStatus()
    dash.pressure=decoder.PressureStatus()
    # No sensor/UI state exists here: battery frames must return before touching it.
    dash.record(0,battery[0])
    assert '4029' in dash.battery.text(0)
    dash.record(0,ready)
    assert dash.pressure.display(0)==(f'{ready["score_milli"]/1000:.3f}', '试验分数 · 电导外推')
    assert dash.pressure.display(3)[0]=='—'
    for now in range(1,9):
        dash.record(now,ready)
    assert dash.pressure.display(8)[0]=='—'  # repeated frames cannot renew the score timestamp
    dash.record(9,lost_contact)
    assert dash.pressure.display(9)==('—','等待有效皮电')
    reporter=decoder.Reporter();reporter.push(battery[0])
    reporter.push(ready)
    assert reporter.received==0 and reporter.last_seq is None
    record=json.loads((FIRMWARE.parent/'docs/firmware_refactor_changes.json').read_text(encoding='utf8'))
    assert hashlib.sha256((CODE/'reference_metrics.c').read_bytes()).hexdigest()==record['unchanged_ppg_sha256']
    print('Mixed protocol / legacy parser / CRC / chunks / status TTL / pressure after contact loss passed; original PPG reference hash unchanged.')
    (OUT/'wearable_host_test_result.json').write_text(json.dumps(dict(passed=True,frames=len(decoded),host_output=result.stdout,source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in CODE.glob('wearable*.[ch]')}),indent=2),encoding='utf8')

if __name__ == '__main__': run()
