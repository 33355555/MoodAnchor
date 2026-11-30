/* Board-specific bounded I/O. Only acquisition ISR owns the sensor bus. */
#include "zf_common_headfile.h"
#include "wearable_hal.h"
#define BUS_SCL P05_0
#define BUS_SDA P05_1
static volatile uint32_t uptime_us;
static uint32_t systick_cycles;
static uint32_t transaction_start;
static uint8_t imu_burst;
static uint32_t imu_half_cycles;
static uint8_t i2c_error;
static wearable_i2c_stats_t i2c_stats;
uint8_t wearable_i2c_last_error(void) { return i2c_error; }
wearable_i2c_stats_t wearable_i2c_stats_get(void)
{
    wearable_i2c_stats_t copy; uint32_t p=wearable_lock();
    copy=i2c_stats; wearable_unlock(p); return copy;
}
static void wearable_systick(void) { uptime_us+=2000u; }
uint32_t wearable_lock(void) { uint32_t p=__get_PRIMASK(); __disable_irq(); __DMB(); return p; }
void wearable_unlock(uint32_t p) { __DMB(); __set_PRIMASK(p); }
uint32_t wearable_now_us(void)
{
    uint32_t p=wearable_lock(),base=uptime_us,val=SysTick->VAL;
    if(SCB->ICSR & SCB_ICSR_PENDSTSET_Msk) { base+=2000u; val=SysTick->VAL; }
    wearable_unlock(p);
    return base+(systick_cycles-1u-val)/(SystemCoreClock/1000000u);
}
void wearable_hal_init(void)
{
    systick_cycles=SystemCoreClock/500u; uptime_us=0;
    imu_half_cycles=SystemCoreClock/500000u; /* 2 us minimum per half-cycle */
    NVIC_SetPriorityGrouping(0x04);
    NVIC_SetPriority(SysTick_IRQn,0);
    Cy_SysTick_Init(CY_SYSTICK_CLOCK_SOURCE_CLK_CPU,systick_cycles-1u);
    Cy_SysTick_SetCallback(0,wearable_systick);
    Cy_SysTick_Enable(); Cy_SysTick_EnableInterrupt();
    gpio_init(BUS_SCL,GPI,GPIO_HIGH,GPI_FLOATING_IN);
    gpio_init(BUS_SDA,GPI,GPIO_HIGH,GPI_FLOATING_IN);
    /* The generic FLOATING mode maps to resistive pull-up/down in this BSP. */
    Cy_GPIO_SetDrivemode(get_port(BUS_SCL),BUS_SCL%8u,CY_GPIO_DM_HIGHZ);
    Cy_GPIO_SetDrivemode(get_port(BUS_SDA),BUS_SDA%8u,CY_GPIO_DM_HIGHZ);
    adc_init(ADC0_CH06_P06_6,ADC_12BIT);
    adc_init(ADC1_CH22_P14_2,ADC_12BIT);
    uart_init(UART_6,9600,UART6_TX_P18_1,UART6_RX_P18_0);
}
uint8_t wearable_adc_read(uint16_t *value)
{
    uint32_t start=wearable_now_us();
    un_PASS_SAR_CH_RESULT_t result;
    /* Clear completion before triggering; never accept an old ADC result. */
    PASS0_SAR0->CH[6].unINTR.u32Register=PASS_SAR_CH_INTR_GRP_DONE_Msk;
    PASS0_SAR0->CH[6].unTR_CMD.stcField.u1START=1u;
    while(!PASS0_SAR0->CH[6].unINTR.stcField.u1GRP_DONE) {
        if((uint32_t)(wearable_now_us()-start)>=100u) return 0;
    }
    /* Read the sample and its hardware validity from the same register snapshot. */
    result.u32Register=PASS0_SAR0->CH[6].unRESULT.u32Register;
    if(!result.stcField.u1VALID_MIR || result.stcField.u16RESULT>4095u) return 0;
    *value=(uint16_t)result.stcField.u16RESULT;
    return 1;
}
uint8_t wearable_battery_adc_read(uint16_t *value)
{
    uint32_t start=wearable_now_us();
    PASS0_SAR1->CH[22].unINTR.u32Register=PASS_SAR_CH_INTR_GRP_DONE_Msk;
    PASS0_SAR1->CH[22].unTR_CMD.stcField.u1START=1u;
    while(!PASS0_SAR1->CH[22].unINTR.stcField.u1GRP_DONE) {
        if((uint32_t)(wearable_now_us()-start)>=100u) return 0;
    }
    *value=(uint16_t)PASS0_SAR1->CH[22].unRESULT.stcField.u16RESULT;
    return 1;
}
void wearable_motor_pin_init(void) { gpio_init(P12_0,GPO,GPIO_LOW,GPO_PUSH_PULL); }
void wearable_motor_pin_write(uint8_t active) { if(active) gpio_high(P12_0); else gpio_low(P12_0); }
uint8_t wearable_debug_tx_byte(uint8_t value)
{
    if(Cy_SCB_GetNumInTxFifo(SCB0)>=Cy_SCB_GetFifoSize(SCB0)) return 0;
    Cy_SCB_WriteTxFifo(SCB0,value); return 1;
}
uint8_t wearable_tx_ready(void)
{
    /* UART6 is SCB1; never wait for the shift register or FIFO. */
    return Cy_SCB_GetNumInTxFifo(SCB1)<Cy_SCB_GetFifoSize(SCB1);
}
uint8_t wearable_tx_byte(uint8_t value)
{
    if(!wearable_tx_ready()) return 0;
    Cy_SCB_WriteTxFifo(SCB1,value); return 1;
}
static void bus_delay(void)
{
    volatile unsigned int n;
    if (imu_burst) {
        uint32_t start=SysTick->VAL, elapsed;
        do {
            uint32_t current=SysTick->VAL;
            elapsed=start>=current ? start-current : systick_cycles-current+start;
        } while (elapsed<imu_half_cycles);
        return;
    }
    for (n = 0; n < 90u; ++n) { }
}

static void sda_release(void) { Cy_GPIO_SetDrivemode(get_port(BUS_SDA),BUS_SDA%8u,CY_GPIO_DM_HIGHZ); }
static void sda_low(void) { gpio_set_dir(BUS_SDA, GPO, GPO_OPEN_DTAIN); gpio_low(BUS_SDA); }
static void scl_release(void) { Cy_GPIO_SetDrivemode(get_port(BUS_SCL),BUS_SCL%8u,CY_GPIO_DM_HIGHZ); }
static void scl_low(void) { gpio_set_dir(BUS_SCL, GPO, GPO_OPEN_DTAIN); gpio_low(BUS_SCL); }

static uint8_t scl_high_wait(void)
{
    uint32_t start = wearable_now_us();
    scl_release();
    if ((uint32_t)(start-transaction_start)>=2000u) { if(!i2c_error)i2c_error=4; return 0; }
    while (!gpio_get_level(BUS_SCL)) { if ((uint32_t)(wearable_now_us()-start)>=100u) { if(!i2c_error)i2c_error=2; return 0; } }
    bus_delay();
    return gpio_get_level(BUS_SCL) != 0;
}

static uint8_t bus_clear(void)
{
    uint8_t i;
    /* A CPU reset can leave a powered slave waiting for more clocks.
       Single-controller bus: release SDA and supply at most nine clocks. */
    sda_release();
    for (i=0; i<9u; ++i) {
        scl_low(); bus_delay();
        if (!scl_high_wait()) return 0;
        if (gpio_get_level(BUS_SDA)) break;
    }
    /* Generate STOP, then verify that the slave really released SDA. */
    scl_low(); sda_low(); bus_delay();
    if (!scl_high_wait()) { sda_release(); return 0; }
    sda_release(); bus_delay();
    if (!gpio_get_level(BUS_SDA)) { if(!i2c_error)i2c_error=3; return 0; }
    return 1;
}

static uint8_t bus_start(void)
{
    sda_release();
    if (!scl_high_wait()) return 0;
    if (!gpio_get_level(BUS_SDA) && !bus_clear()) return 0;
    sda_low(); bus_delay(); scl_low();
    return 1;
}

static void bus_stop(void)
{
    uint32_t stop_start;
    scl_low();
    sda_low(); bus_delay();
    stop_start=wearable_now_us();
    scl_release();
    while (!gpio_get_level(BUS_SCL)) {
        if ((uint32_t)(wearable_now_us()-stop_start)>=100u) {
            if (!i2c_error) i2c_error=2;
            sda_release(); return;
        }
    }
    bus_delay();
    sda_release(); bus_delay();
}

static uint8_t bus_write_byte(uint8_t data)
{
    uint8_t i;
    for (i = 0; i < 8u; ++i) {
        if (data & 0x80u) sda_release(); else sda_low();
        bus_delay();
        if (!scl_high_wait()) return 0;
        scl_low(); data <<= 1;
    }
    sda_release(); bus_delay();
    if (!scl_high_wait()) return 0;
    i = (uint8_t)!gpio_get_level(BUS_SDA);
    if(!i && !i2c_error)i2c_error=1;
    scl_low();
    return i;
}

static uint8_t bus_read_byte(uint8_t ack, uint8_t *value)
{
    uint8_t data = 0, i;
    sda_release();
    for (i = 0; i < 8u; ++i) {
        data <<= 1;
        bus_delay();
        if (!scl_high_wait()) return 0;
        if (gpio_get_level(BUS_SDA)) data |= 1u;
        scl_low();
    }
    if (ack) sda_low(); else sda_release();
    bus_delay(); if (!scl_high_wait()) return 0;
    scl_low(); sda_release(); *value=data;
    return 1;
}

static uint8_t bus_finish(uint8_t addr, uint8_t reg, uint8_t ok)
{
    uint32_t elapsed;
    bus_stop();
    elapsed=(uint32_t)(wearable_now_us()-transaction_start);
    imu_burst=0;
    if (elapsed>=2000u && !i2c_error) i2c_error=4;
    i2c_stats.last_us=elapsed;
    if(elapsed>i2c_stats.max_us) i2c_stats.max_us=elapsed;
    if(i2c_error) {
        i2c_stats.fault_us=elapsed;
        i2c_stats.fault_addr=addr; i2c_stats.fault_reg=reg;
        i2c_stats.fault_error=i2c_error;
        if(i2c_error==2u || i2c_error==4u) ++i2c_stats.timeouts;
    }
    return (uint8_t)(ok && !i2c_error);
}

uint8_t wearable_reg_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    uint8_t ok;
    i2c_error=0; transaction_start=wearable_now_us();
    ok=bus_start();
    if (ok) ok = bus_write_byte((uint8_t)(addr << 1));
    if (ok) ok = bus_write_byte(reg);
    if (ok) ok = bus_write_byte(value);
    return bus_finish(addr,reg,ok);
}

uint8_t wearable_reg_read(uint8_t addr, uint8_t reg, uint8_t *data, uint8_t count)
{
    uint8_t ok = count != 0u, i;
    imu_burst=(uint8_t)((addr==0x68u || addr==0x69u) && reg==0x3bu && count==14u);
    i2c_error=0; transaction_start=wearable_now_us();
    if (ok) ok = bus_start();
    if (ok) ok = bus_write_byte((uint8_t)(addr << 1));
    if (ok) ok = bus_write_byte(reg);
    if (ok) {
        sda_release();
        /* Repeated START: the preceding phase leaves SCL low. */
        if (!scl_high_wait()) ok = 0;
        if (ok) { sda_low(); bus_delay(); scl_low(); }
    }
    if (ok) ok = bus_write_byte((uint8_t)((addr << 1) | 1u));
    if (ok) {
        for (i = 0; i < count; ++i) {
            if (!bus_read_byte((uint8_t)(i + 1u < count), &data[i])) { ok=0; break; }
        }
    }
    return bus_finish(addr,reg,ok);
}


uint8_t wearable_tx_idle(void) { return Cy_SCB_IsTxComplete(SCB1)!=0; }
