/*
 * TT&C hardware on the real board (pin map from TTC_LoRa.kicad_pcb, U3 STM32F446RET6):
 *
 *   OBC link   I2C3   PA8 SCL, PC9 SDA (J5 "OBC I2C")             (i2c_slave.c)
 *   OBC UART   USART1 PA9 TX, PA10 RX (J6) -> lean log at 115200   (log.c)
 *   Radio      SPI1   PA5 SCK, PA6 MISO, PA7 MOSI, PA4 NSS, PC4 RESET (sx1278.c)
 *              DIO0 PB0, DIO1 PB1, DIO2..5 PB12..PB15 (inputs, unused)
 *   Temp       I2C1   PB6 SCL, PB7 SDA, TMP102 at 0x48 (ADD0 = GND)
 *   Mission    J2:    not used on the bench (the antenna is already open).
 *                     BURN_EN PC2 is driven low at init; DEPLOY_SW PC0, RBF_IN PC1 unread.
 *   LED        PC11 (D7 green, via 1k)
 *   Emergency  lines (PC6/PC7/PC8 on J8): J8 is not fitted, so the bench build
 *              leaves them as reset-state inputs.
 *   Flash      sector 7 (0x08060000, 128 KB) = ttc_nv journal; the linker
 *              script stops code at 384 KB so it never lands there.
 *   Debug      SWD on J4 Tag-Connect TC2030
 */
#include "i2c_master.h"
#include "platform.h"
#include "spi1.h"
#include "ttc_hw.h"

#define TMP102_ADDR 0x48

#define NV_BASE   0x08060000u
#define NV_SIZE   (128u * 1024u)
#define NV_SECTOR 7u

bool ttc_hw_init(void)
{
    gpio_write(GPIOC, 2, false);
    gpio_config(GPIOC, 2, GPIO_MODE_OUT, GPIO_PP, GPIO_PULLDOWN, 0); /* BURN_EN: always off on the bench */
    gpio_config(GPIOC, 11, GPIO_MODE_OUT, GPIO_PP, GPIO_NOPULL, 0);  /* LED */
    static const uint32_t dio_b[] = {0, 1, 12, 13, 14, 15};
    for (unsigned i = 0; i < sizeof dio_b / sizeof dio_b[0]; i++)
        gpio_config(GPIOB, dio_b[i], GPIO_MODE_IN, GPIO_PP, GPIO_PULLDOWN, 0);
    spi1_init();
    i2cm_init();
    return true;
}

bool ttc_hw_temp_read(int16_t *centi)
{
    uint8_t b[2];
    if (!i2cm_read_regs(TMP102_ADDR, 0x00, b, 2)) return false;
    int16_t raw = (int16_t)(((int16_t)b[0] << 8) | b[1]) >> 4; /* 12-bit, 0.0625 C */
    *centi = (int16_t)(raw * 625 / 100);
    return true;
}

void ttc_hw_led(bool on) { gpio_write(GPIOC, 11, on); }
uint16_t ttc_hw_local_i2c_errors(void) { return i2cm_error_count(); }

void ttc_hw_system_reset(void) { NVIC_SystemReset(); }

/* ---------------- flash sector 7 (ttc_nv) ---------------- */

#define FLASH_ERRORS (FLASH_SR_PGSERR | FLASH_SR_PGPERR | FLASH_SR_PGAERR | FLASH_SR_WRPERR | FLASH_SR_SOP) /* SOP = operation error (RM0390 OPERR) */

static bool flash_wait(void)
{
    while (FLASH->SR & FLASH_SR_BSY) {
    }
    bool ok = !(FLASH->SR & FLASH_ERRORS);
    FLASH->SR = FLASH_ERRORS | FLASH_SR_EOP; /* write 1 to clear */
    return ok;
}

static void flash_unlock(void)
{
    if (FLASH->CR & FLASH_CR_LOCK) {
        FLASH->KEYR = 0x45670123u;
        FLASH->KEYR = 0xCDEF89ABu;
    }
}

/* The ART data cache may still hold the old words. */
static void flash_done(void)
{
    FLASH->CR |= FLASH_CR_LOCK;
    uint32_t acr = FLASH->ACR;
    FLASH->ACR = acr & ~FLASH_ACR_DCEN;
    FLASH->ACR = (acr & ~FLASH_ACR_DCEN) | FLASH_ACR_DCRST;
    FLASH->ACR = acr & ~FLASH_ACR_DCRST;
}

uint32_t ttc_hw_nv_size(void) { return NV_SIZE; }

uint32_t ttc_hw_nv_read(uint32_t ofs)
{
    if (ofs + 4u > NV_SIZE) return 0xFFFFFFFFu;
    return *(volatile const uint32_t *)(uintptr_t)(NV_BASE + ofs);
}

bool ttc_hw_nv_program(uint32_t ofs, uint32_t word)
{
    if (ofs + 4u > NV_SIZE || (ofs & 3u) || ttc_hw_nv_read(ofs) != 0xFFFFFFFFu) return false;
    flash_unlock();
    (void)flash_wait();
    FLASH->CR = (FLASH->CR & ~FLASH_CR_PSIZE) | FLASH_CR_PSIZE_1 | FLASH_CR_PG; /* x32, 2.7-3.6 V */
    *(volatile uint32_t *)(uintptr_t)(NV_BASE + ofs) = word;
    __DSB();
    bool ok = flash_wait();
    FLASH->CR &= ~FLASH_CR_PG;
    flash_done();
    return ok && ttc_hw_nv_read(ofs) == word;
}

bool ttc_hw_nv_erase(void)
{
    flash_unlock();
    (void)flash_wait();
    FLASH->CR = (FLASH->CR & ~(FLASH_CR_PSIZE | FLASH_CR_SNB)) | FLASH_CR_PSIZE_1 | FLASH_CR_SER |
                (NV_SECTOR << FLASH_CR_SNB_Pos);
    FLASH->CR |= FLASH_CR_STRT;
    bool ok = flash_wait();              /* the CPU stalls here: about 1 s, at most 2 s */
    FLASH->CR &= ~(FLASH_CR_SER | FLASH_CR_SNB);
    flash_done();
    return ok;
}
