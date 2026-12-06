// ===================================================================================
// plataboy26 framework extensions: UP + DOWN -> menu, low-battery beep (see sysx.h)
// ===================================================================================

#ifdef SYSX_ADC_READ
#define JOYCAL_VALUES
#ifndef SYSX_SELFCAL
#define SYSX_SELFCAL
#endif
#endif
#ifdef SYSX_SELFCAL
#define JOYCAL_COMPUTE
#endif
#include "system.h"
#include "gpio.h"
#include "sysx.h"

#ifndef SYSX_POWER_ONLY                 // (the menu: only the power part below)
void SYS_exit(void) {
  __asm volatile("csrci mstatus, 8");   // no more interrupts: the game's handlers go away
  ((void (*)(uint32_t))(KBASE + 4))(0); // install(0): the menu, then a reset
  while(1);
}

// A CPU exception or the NMI (system.c's vector table / mtvec, games/common/systrap.py):
// back to the menu like SYS_exit. install(0) starts by resetting every peripheral, so the
// buzzer pin (PA1, active low) is released at once instead of staying frozen (a low one
// keeps the coil on DC and can pull the coin cell into a brownout: devkit issue #13).
// Naked, no stack: sp may be what faulted. Interrupts are already off in a trap.
#define SYSX_STR_(x) #x
#define SYSX_STR(x) SYSX_STR_(x)
__attribute__((naked, used, aligned(4))) void SYS_trap(void) {
  __asm volatile("li a0, 0 \n li a5, " SYSX_STR(KBASE) " + 4 \n jr a5");
}

static uint32_t held_at;                // STK->CNT when UP + DOWN were first seen
static uint8_t  held;

#ifndef SYSX_NO_BATTERY
static uint32_t batt_at;                // next check (0: at the first reading)

static void beep(void) {                // ~2 kHz for 70 ms on the buzzer (PA1, active low)
  for(uint8_t i = 0; i < 140; i++) {    // low only BUZ_PULSE_US of each 500 us (buzzer.h)
    GPIOA->BCR = 1 << 1;  DLY_us(BUZ_PULSE_US);
    GPIOA->BSHR = 1 << 1; DLY_us(500 - BUZ_PULSE_US);
  }
}

// (called from SYS_poll, right after a joypad reading: the ADC goes back to PC4, channel 2)
static void battery(void) {
  ADC1->CTLR2 |= ADC_TSVREFE;
  ADC1->SAMPTR2 |= 7UL << 24;           // Vref (channel 8): longest sample time (only it uses it)
  ADC1->RSQR3 = 8;
  ADC1->CTLR2 |= ADC_SWSTART;
  while(!(ADC1->STATR & ADC_EOC));
  uint16_t raw = ADC1->RDATAR;
  ADC1->RSQR3 = 2;
  if(raw > (uint32_t)1200 * 1023 / SYSX_BATT_MV) { beep(); DLY_ms(80); beep(); }
}
#endif

uint8_t SYS_cal[JOYCAL_N];             // joypad thresholds (joycal.h), see sysx.h

uint8_t SYS_poll(uint16_t pad) {
#ifdef SYSX_SELFCAL
  if(!SYS_cal[0]) {                     // the first reading: the idle level (a button held
    if(pad >= JOYCAL_IDLE_MAX) pad = 0;  // then: idle 0, and this reading is taken as idle)
    joycal_thresholds(SYS_cal, pad);
  }
#endif
  uint8_t k = joycal_dec(pad, SYS_cal);
  uint32_t now = STK->CNT;
  if(k == JOYCAL_UD) {
    if(!held) { held = 1; held_at = now; }
    else if(now - held_at > (uint32_t)SYSX_HOLD_S * F_CPU) SYS_exit();
  }
  else held = 0;
#ifdef SYSX_IDLE
  SYS_idle(k != 0 || !(GPIOA->INDR & (1 << 2)), SYSX_CONTRAST, SYS_cal[0] * 4u);
#endif
#ifndef SYSX_NO_BATTERY
  if(!batt_at || (int32_t)(now - batt_at) >= 0) {
    batt_at = (now + (uint32_t)SYSX_BATT_S * F_CPU) | 1;
    battery();
  }
#endif
  return k;
}

#endif // SYSX_POWER_ONLY

// ---- power ---------------------------------------------------------------------------
// The core sleeps (WFI taken as WFE) instead of spinning. Woken by any interrupt that becomes
// pending, enabled in the PFIC or not (SEVONPEND): the SysTick compare, a DMA transfer end,
// the game's own interrupts (a sound on SysTick), which run right after each wake-up.
static void sleep_setup(void) {
  PFIC->SCTLR = (PFIC->SCTLR & ~PFIC_SLEEPDEEP) | PFIC_SEVONPEND | PFIC_WFITOWFE;
}
static inline uint32_t irq_off(void) { uint32_t m; __asm volatile("csrrci %0, mstatus, 8" : "=r"(m)); return m; }
static inline void irq_restore(uint32_t m) { __asm volatile("csrw mstatus, %0" :: "r"(m)); }

__attribute__((noinline)) void SYS_sleep_until(uint32_t t) {
  sleep_setup();
  while(1) {
    uint32_t m = irq_off();               // (no handler between the check and the WFI)
    if((int32_t)(STK->CNT - t) >= 0) { irq_restore(m); return; }
    uint32_t ctlr = STK->CTLR;            // a game's SysTick interrupt running (a sound): it
    uint8_t own = !((ctlr & STK_CTLR_STIE) && (PFIC->ISR[0] & (1u << SysTicK_IRQn)));   // wakes us
    if(own) { STK->CMP = t; STK->SR = 0; STK->CTLR = ctlr | STK_CTLR_STIE; }   // else: the compare
    if((int32_t)(STK->CNT - t) < 0) __asm volatile("wfi");   // a compare from here on still wakes it
    if(own) { STK->CTLR = ctlr; STK->SR = 0; PFIC->IPRR[0] = 1u << SysTicK_IRQn; }
    irq_restore(m);                       // the game's interrupt, if it woke us, runs here
  }
}

__attribute__((noinline)) void SYS_i2c_dma(const uint8_t *p, uint16_t n) {
  RCC->AHBPCENR |= RCC_DMA1EN;
  DMA1_Channel6->CFGR = 0;
  DMA1_Channel6->PADDR = (uint32_t)&I2C1->DATAR;
  DMA1_Channel6->MADDR = (uint32_t)p;
  DMA1_Channel6->CNTR = n;
  DMA1->INTFCR = DMA_CGIF6;
  DMA1_Channel6->CFGR = DMA_CFGR1_MINC | DMA_CFGR1_DIR | DMA_CFGR1_TCIE | DMA_CFGR1_EN;
  I2C1->CTLR2 |= I2C_CTLR2_DMAEN;
  sleep_setup();
  uint8_t done;
  do {
    uint32_t m = irq_off();
    done = (DMA1->INTFR & DMA_TCIF6) != 0;
    if(!done) __asm volatile("wfi");
    irq_restore(m);
  } while(!done);
  DMA1->INTFCR = DMA_CGIF6;
  DMA1_Channel6->CFGR = 0;
  PFIC->IPRR[0] = 1u << DMA1_Channel6_IRQn;
  I2C1->CTLR2 &= ~I2C_CTLR2_DMAEN;
}

#if defined(SYSX_IDLE) || defined(SYSX_POWER_ONLY)
// OLED commands, polled; 0 (nothing sent) while the bus is in use (a game's transfer: the
// caller tries again at its next input reading)
__attribute__((noinline)) static uint8_t oled_cmds(const uint8_t *c, uint8_t n) {
  if(I2C1->STAR2 & I2C_STAR2_BUSY) return 0;
  I2C1->CTLR1 |= I2C_CTLR1_START;
  while(!(I2C1->STAR1 & I2C_STAR1_SB));
  I2C1->DATAR = 0x78;                   // SSD1306 at 0x3C, write
  while(!(I2C1->STAR1 & I2C_STAR1_ADDR));
  (void)I2C1->STAR2;
  I2C1->DATAR = 0x00;                   // commands follow
  while(n--) { while(!(I2C1->STAR1 & I2C_STAR1_TXE)); I2C1->DATAR = *c++; }
  while(!(I2C1->STAR1 & I2C_STAR1_BTF));
  I2C1->CTLR1 |= I2C_CTLR1_STOP;
  return 1;
}

__attribute__((noinline)) static uint16_t adc_ch(uint8_t ch) {   // one conversion, then back to the joypad (channel 2)
  ADC1->RSQR3 = ch;
  ADC1->CTLR2 |= ADC_SWSTART;
  while(!(ADC1->STATR & ADC_EOC));
  uint16_t v = ADC1->RDATAR;
  ADC1->RSQR3 = 2;
  return v;
}

// anything held: the joypad (PC4) at or above pad_min, A or B (PA2 below its idle level)
static uint16_t ab_idle;
static uint8_t held_any(uint16_t pad_min) {
  uint16_t ab = adc_ch(0);
  return adc_ch(2) >= pad_min || ab + (ab_idle >> 4) < ab_idle;
}

// Display off and the MCU in standby (~10 uA) until a button: A wakes it at once (EXTI on
// PA2, falling), the joypad and B are looked at every ~0.26 s (AWU wake-up + 2 ADC readings,
// ~0.3 ms awake). Then the clock, the display and the contrast as they were, and back to
// the caller once the button is released (the press that woke it is not taken as input).
// SysTick stands still meanwhile: a game's frame timing goes on as if no time had passed.
__attribute__((noinline)) void SYS_standby(uint8_t contrast, uint16_t pad_min) {
  static const uint8_t OFF[] = { 0xAE, 0x8D, 0x10 };      // display off, charge pump off
  uint8_t on[] = { 0x8D, 0x14, 0xAF, 0x81, contrast };     // and back
  while(!oled_cmds(OFF, sizeof OFF));
  uint32_t m = irq_off();
  uint32_t cfgr = RCC->CFGR0;
  GPIOA->BSHR = 1 << 1;                 // buzzer released (PA1 high: no coil current)
  ab_idle = adc_ch(0);
  ADC1->CTLR2 &= ~ADC_ADON;             // the ADC's analog part off (datasheet: 370 uA)
  RCC->APB1PCENR |= RCC_PWREN;
  RCC->RSTSCKR |= RCC_LSION;
  while(!(RCC->RSTSCKR & RCC_LSIRDY));
  PWR->AWUPSC = 0x0C;                   // LSI 128 kHz / 2048
  PWR->AWUWR = 16;                      // x 16: every 0.256 s
  PWR->AWUCSR = PWR_AWUCSR_AWUEN;
  EXTI->EVENR |= (1 << 9) | (1 << 2);   // AWU (line 9) and PA2 (line 2, AFIO default: port A)
  EXTI->RTENR |= 1 << 9;
  EXTI->FTENR |= (1 << 9) | (1 << 2);
  PWR->CTLR |= PWR_CTLR_PDDS;
  PFIC->SCTLR |= PFIC_SLEEPDEEP | PFIC_SEVONPEND | PFIC_WFITOWFE;
  uint8_t woke;
  do {
    __asm volatile("wfi");              // standby; wakes on HSI (24 MHz, no PLL, same AHB divider)
    ADC1->CTLR2 |= ADC_ADON;
    for(volatile uint8_t i = 0; i < 20; i++);   // ADC power-up (~1 us)
    woke = held_any(pad_min);
    if(!woke) ADC1->CTLR2 &= ~ADC_ADON;
  } while(!woke);
  PFIC->SCTLR &= ~PFIC_SLEEPDEEP;
  PWR->CTLR &= ~PWR_CTLR_PDDS;
  PWR->AWUCSR = 0;
  EXTI->EVENR &= ~((1 << 9) | (1 << 2));
  if((cfgr & 3) == RCC_SW_PLL) {        // the clock as it was
    RCC->CTLR |= RCC_PLLON;
    while(!(RCC->CTLR & RCC_PLLRDY));
  }
  RCC->CFGR0 = cfgr;
  while((RCC->CFGR0 & RCC_SWS) != ((cfgr & 3) << 2));
  irq_restore(m);
  while(!oled_cmds(on, sizeof on));
  while(held_any(pad_min)) SYS_sleep_until(STK->CNT + F_CPU / 50);
}

// Called with every input reading (SYS_poll; the menu): after SYSX_DIM_S seconds without
// a button the display dims, after SYSX_OFF_S it goes off and the MCU into standby.
// contrast: the one to go back to; pad_min: the lowest joypad reading that is a button.
static uint32_t idle_last, idle_acc;
static uint16_t idle_s;
static uint8_t dimmed;

__attribute__((noinline)) void SYS_idle(uint8_t active, uint8_t contrast, uint16_t pad_min) {
  uint32_t now = STK->CNT;
  if(!idle_last) idle_last = now;
  idle_acc += now - idle_last;
  idle_last = now;
  if(active) idle_acc = idle_s = 0;
  while(idle_acc >= F_CPU) { idle_acc -= F_CPU; idle_s++; }
  uint8_t dim = idle_s >= SYSX_DIM_S;
  if(dim != dimmed) {
    uint8_t c[] = { 0x81, dim ? SYSX_DIM_CONTRAST : contrast };
    if(oled_cmds(c, 2)) dimmed = dim;
  }
  if(idle_s >= SYSX_OFF_S) {
    SYS_standby(contrast, pad_min);
    dimmed = 0; idle_acc = idle_s = 0; idle_last = STK->CNT;
  }
}
#endif

#ifdef SYSX_ADC_READ
// the Tiny games' ADC_read (gpio.h's inline one is renamed away): every joypad reading
// goes through SYS_poll and comes back calibrated
uint16_t ADC_read(void) {
  ADC1->CTLR2 |= ADC_SWSTART;
  while(!(ADC1->STATR & ADC_EOC));
  uint16_t v = ADC1->RDATAR;
  if(ADC1->RSQR3 == 2) v = joycal_val(SYS_poll(v));
  return v;
}

// gcc may emit calls to these at -Os even with -fno-builtin
__attribute__((used)) void *memset(void *d, int c, unsigned n) { uint8_t *p = d; while(n--) *p++ = (uint8_t)c; return d; }
__attribute__((used)) void *memcpy(void *d, const void *s, unsigned n) { uint8_t *p = d; const uint8_t *q = s; while(n--) *p++ = *q++; return d; }
#endif
