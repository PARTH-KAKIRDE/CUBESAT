/*
 * LilyGO LoRa32 (433 MHz, SX1278) <-> USB serial bridge for ground/gs.py (ICD v0.9).
 *
 * Arduino IDE: board "TTGO LoRa32-OLED" (or "ESP32 Dev Module"), library
 * "RadioLib" 6.x or 7.x. Flashing this replaces TinyGS on the board (you can put
 * TinyGS back later from https://installer.tinygs.com).
 *
 * Serial 115200, one line per message:
 *   PC -> board   TX <hex>                         transmit one packet (1..255 bytes)
 *                 CFG <tx_hz> <rx_hz> <sf> <bw_khz> <cr> <power_dbm> <sync_hex>
 *   board -> PC   RX <rssi_dbm> <snr_db> <freq_err_hz> <hex>
 *                 TXDONE | OK ... | ERR ...
 *
 * Split frequency, as on the satellite (TTC/sx1278.c), mirrored: the ground
 * transmits on the satellite's uplink (433.800 MHz) and listens on its downlink
 * (433.300 MHz). The SX1278 is half duplex, so it retunes for every packet it
 * sends and goes back to the receive frequency right after.
 *
 * gs.py sends CFG with the ICD defaults on connect; the values below are only
 * used until then. Power is capped at MAX_POWER_DBM: 10 dBm is the licence-free
 * limit the ICD uses (10 mW ERP, antenna gain <= 0 dBd).
 */
#include <RadioLib.h>

// LilyGO T3 v1.6.1 pin map. Check your board revision.
#define LORA_SCK 5
#define LORA_MISO 19
#define LORA_MOSI 27
#define LORA_NSS 18
#define LORA_RST 23
#define LORA_DIO0 26
#define LORA_DIO1 33

#ifndef MAX_POWER_DBM
#define MAX_POWER_DBM 10
#endif

SX1278 radio = new Module(LORA_NSS, LORA_DIO0, LORA_RST, LORA_DIO1);

static float g_tx_mhz = 433.800, g_rx_mhz = 433.300, g_bw = 125.0;
static uint8_t g_sf = 9, g_cr = 8, g_sync = 0x12;
static int8_t g_power = 10;
static volatile bool g_rx_flag = false;

#if defined(ESP32)
ICACHE_RAM_ATTR
#endif
void on_dio0(void) { g_rx_flag = true; }

static bool apply_config(void)
{
    int st = radio.begin(g_rx_mhz, g_bw, g_sf, g_cr, g_sync, g_power, 8, 0);
    if (st != RADIOLIB_ERR_NONE) {
        Serial.printf("ERR begin %d\n", st);
        return false;
    }
    radio.setCRC(true);
    radio.setPacketReceivedAction(on_dio0);
    g_rx_flag = false;
    radio.startReceive();
    Serial.printf("OK tx %.3f rx %.3f sf %u bw %.1f cr %u pwr %d sync 0x%02X\n", g_tx_mhz, g_rx_mhz, g_sf, g_bw,
                  g_cr, g_power, g_sync);
    return true;
}

static int hexval(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static void transmit(const uint8_t *buf, size_t n)
{
    radio.standby();
    radio.setFrequency(g_tx_mhz);
    int st = radio.transmit(buf, n);
    radio.standby();
    radio.setFrequency(g_rx_mhz);
    /* DIO0 is TxDone while transmitting, so the receive interrupt fired for
     * our own packet: clear it, or the loop reads the FIFO (still holding the
     * packet just sent) and reports it as received. */
    g_rx_flag = false;
    radio.startReceive();
    Serial.println(st == RADIOLIB_ERR_NONE ? "TXDONE" : "ERR tx");
}

static void handle_line(String line)
{
    line.trim();
    if (line.startsWith("TX ")) {
        String h = line.substring(3);
        if (h.length() == 0 || h.length() % 2 || h.length() > 2 * 255) {
            Serial.println("ERR length");
            return;
        }
        uint8_t buf[255];
        size_t n = 0;
        for (size_t i = 0; i < h.length(); i += 2) {
            int a = hexval(h[i]), b = hexval(h[i + 1]);
            if (a < 0 || b < 0) {
                Serial.println("ERR hex");
                return;
            }
            buf[n++] = (uint8_t)(a * 16 + b);
        }
        transmit(buf, n);
    } else if (line.startsWith("CFG ")) {
        unsigned long tx, rx;
        unsigned sf, cr, sync;
        float bw;
        int p;
        if (sscanf(line.c_str() + 4, "%lu %lu %u %f %u %d %x", &tx, &rx, &sf, &bw, &cr, &p, &sync) != 7) {
            Serial.println("ERR cfg");
            return;
        }
        if (p > MAX_POWER_DBM) {
            Serial.printf("ERR power %d dBm is above MAX_POWER_DBM %d\n", p, MAX_POWER_DBM);
            return;
        }
        g_tx_mhz = tx / 1e6f;
        g_rx_mhz = rx / 1e6f;
        g_sf = sf;
        g_bw = bw;
        g_cr = cr;
        g_power = p;
        g_sync = sync;
        apply_config();
    } else if (line.length()) {
        Serial.println("ERR unknown");
    }
}

void setup()
{
    Serial.begin(115200);
    SPI.begin(LORA_SCK, LORA_MISO, LORA_MOSI, LORA_NSS);
    apply_config();
}

void loop()
{
    static String line;
    while (Serial.available()) {
        char c = (char)Serial.read();
        if (c == '\n') {
            handle_line(line);
            line = "";
        } else if (line.length() < 600) {
            line += c;
        }
    }
    if (g_rx_flag) {
        g_rx_flag = false;
        uint8_t buf[255];
        size_t n = radio.getPacketLength();
        int st = radio.readData(buf, n);
        if (st == RADIOLIB_ERR_NONE) {
            Serial.printf("RX %d %.2f %ld ", (int)radio.getRSSI(), radio.getSNR(), (long)radio.getFrequencyError());
            for (size_t i = 0; i < n; i++) Serial.printf("%02x", buf[i]);
            Serial.println();
        } else if (st == RADIOLIB_ERR_CRC_MISMATCH) {
            Serial.println("ERR crc");
        }
        radio.startReceive();
    }
}
