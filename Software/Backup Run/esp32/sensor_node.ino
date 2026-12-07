// CubeSat bench sensor node — ESP32-S3-DevKitC-1 (Arduino framework)
//
// Sensors:
//   TSL2591 #1  addr 0x29  on Wire  (I2C0): SDA GPIO8,  SCL GPIO9,  400 kHz
//   TSL2591 #2  addr 0x29  on Wire1 (I2C1): SDA GPIO17, SCL GPIO18, 400 kHz
//   CJMCU-GUVA-S12SD UV   analog out -> GPIO4 (ADC1_CH3), 5V supply.
//                         Output stays below ~1.1 V on this board.
//
// USB CDC serial (115200 8N1) to the Raspberry Pi. One ASCII line per sample:
//
//   $ESP,<seq>,<millis>,<tsl1_full>,<tsl1_ir>,<tsl1_lux>,
//       <tsl2_full>,<tsl2_ir>,<tsl2_lux>,<uv_mV>,<uv_index>,<status_flags>*<CRC16>\n
//
//   seq          uint32, +1 per line
//   millis       millis() on the ESP32 (wraps at ~49.7 days)
//   tsl*_full    TSL2591 channel 0 counts (visible + IR)
//   tsl*_ir      TSL2591 channel 1 counts (IR only)
//   tsl*_lux     computed lux, -1 when the sensor saturated
//   uv_mV        averaged analogReadMilliVolts(GPIO4), -1 on read error
//   uv_index     APPROXIMATE: uv_mV / 100.  NOT calibrated — the GUVA-S12SD
//                needs a reference meter before this means anything real.
//   status_flags bitmask: bit0 TSL1 comm error, bit1 TSL2 comm error,
//                bit2 UV read error, bit3 TSL1 saturated, bit4 TSL2 saturated
//   CRC          CRC16-CCITT (poly 0x1021, init 0xFFFF, no reflection,
//                xorout 0) over the ASCII strictly between '$' and '*'.
//
// Commands from the Pi (one per line, '\n' terminated):
//   PING            -> "PONG"
//   RATE <hz>       -> "OK RATE <hz>"     (10.0 .. 50.0)
//   STATUS          -> "OK TSL1=<ok|err> TSL2=<ok|err> RATE=<hz>"
//
// TSL2591 notes:
//   Both sensors share address 0x29 but sit on separate buses, so no address
//   conflict. Registers are accessed directly (datasheet):
//     ENABLE 0x00  (PON|AEN = 0x03), CONFIG 0x01 (AGAIN|ATIME),
//     ID     0x12  (=0x50), CH0 ADC 0x14/0x15, CH1 ADC 0x16/0x17.
//   Command byte 0xA0 | reg sets auto-increment, so one 4-byte read at 0x14
//   returns full+IR together. Gain starts at MEDIUM (25x), 100 ms integration;
//   on saturation it drops one step (MEDIUM->LOW) and flags bit3/4. When the
//   light drops it steps back up after ~5 s of clean readings.
//
// Board settings: ESP32S3 Dev Module, "USB CDC On Boot" = Enabled.
// No external libraries needed — raw Wire only.

#include <Wire.h>

// ------------------------------------------------------------------ pins
static const int      PIN_UV      = 4;      // ADC1_CH3, GUVA-S12SD analog out
static const int      W1_SDA      = 17;     // Wire1 -> TSL2591 #2
static const int      W1_SCL      = 18;
static const uint8_t  TSL_ADDR    = 0x29;
static const uint32_t I2C_HZ      = 400000; // 400 kHz, both buses
static const uint32_t BAUD        = 115200;
static const float    RATE_MIN    = 10.0f;
static const float    RATE_MAX    = 50.0f;
static const int      UV_AVG_N    = 32;

// TSL2591 registers (datasheet)
static const uint8_t R_ENABLE = 0x00, R_CONFIG = 0x01, R_ID = 0x12;
static const uint8_t R_CH0_L  = 0x14, R_STATUS = 0x13;
static const uint8_t CMD_AUTO = 0xE0;   // 0xA0 base | auto-increment bit4

// CONFIG bit fields: AGAIN bits[3:0], ATIME bits[7:4] = (ms/100)-1
static const uint8_t GAMMA[4]  = {0x00, 0x10, 0x20, 0x30}; // low med high max
static const float   GAIN_X[4] = {1.0f, 25.0f, 428.0f, 9876.0f};
static const uint32_t SAT_COUNT = 36863;  // 100 ms integration full-scale-ish

static uint32_t seq       = 0;
static float    rate_hz   = 10.0f;
static uint32_t next_ms   = 0;
static int      gain_idx  = 1;            // start MEDIUM
static uint32_t sat_since = 0;            // millis() when saturation began
static uint32_t clean_since = 0;

static bool tsl1_ok = false, tsl2_ok = false;

// ------------------------------------------------------------- CRC16-CCITT
static uint16_t crc16_ccitt(const char *d, size_t n) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < n; i++) {
        crc ^= (uint16_t)d[i] << 8;
        for (int b = 0; b < 8; b++)
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

// --------------------------------------------------------------- TSL2591
static bool tsl_write(TwoWire &bus, uint8_t reg, uint8_t val) {
    bus.beginTransmission(TSL_ADDR);
    bus.write(0xA0 | reg);
    bus.write(val);
    return bus.endTransmission() == 0;
}

// Read 4 bytes starting at ch0 low: ch0 low, ch0 high, ch1 low, ch1 high.
static bool tsl_read_raw(TwoWire &bus, uint16_t &ch0, uint16_t &ch1) {
    bus.beginTransmission(TSL_ADDR);
    bus.write(CMD_AUTO | R_CH0_L);
    if (bus.endTransmission(false) != 0) return false;
    if (bus.requestFrom((int)TSL_ADDR, 4) != 4) return false;
    uint8_t b0 = bus.read(), b1 = bus.read(), b2 = bus.read(), b3 = bus.read();
    ch0 = (uint16_t)(b0 | (b1 << 8));
    ch1 = (uint16_t)(b2 | (b3 << 8));
    return true;
}

static bool tsl_begin(TwoWire &bus) {
    bus.beginTransmission(TSL_ADDR);
    bus.write(0xA0 | R_ID);
    if (bus.endTransmission(false) != 0) return false;
    if (bus.requestFrom((int)TSL_ADDR, 1) != 1) return false;
    if (bus.read() != 0x50) return false;      // TSL2591 ID
    // power on + ALS enable, then config (gain + 100 ms integration)
    if (!tsl_write(bus, R_ENABLE, 0x03)) return false;
    uint8_t cfg = GAMMA[gain_idx] | 0x00;       // ATIME=0 -> 100 ms
    if (!tsl_write(bus, R_CONFIG, cfg)) return false;
    return true;
}

// lux from raw counts — same formula the Pi-side TSL2591 driver uses
// (Backup Run sensors.py), so both ends agree:
//   cpl = atime_ms * gain / 408 ; lux = max(0, (full-1.64*ir)/cpl,
//                                       (0.59*full-0.86*ir)/cpl)
static float tsl_lux(uint16_t full, uint16_t ir, float again, uint32_t atime_ms) {
    if (full == 0) return 0.0f;
    float cpl = (float)atime_ms * again / 408.0f;
    float l1 = ((float)full - 1.64f * (float)ir) / cpl;
    float l2 = (0.59f * (float)full - 0.86f * (float)ir) / cpl;
    float lux = l1 > l2 ? l1 : l2;
    return lux > 0.0f ? lux : 0.0f;
}

struct TslSample { bool ok; uint16_t full, ir; float lux; bool sat; };

static TslSample read_tsl(TwoWire &bus) {
    TslSample s{false, 0, 0, -1.0f, false};
    uint16_t f, ir;
    if (!tsl_read_raw(bus, f, ir)) return s;
    s.ok = true; s.full = f; s.ir = ir;
    s.sat = (f >= SAT_COUNT) || (ir >= SAT_COUNT);
    if (!s.sat) s.lux = tsl_lux(f, ir, GAIN_X[gain_idx], 100);
    return s;
}

// --------------------------------------------------------------- UV read
static float read_uv_mv() {
    uint32_t sum = 0;
    for (int i = 0; i < UV_AVG_N; i++) {
        sum += analogReadMilliVolts(PIN_UV);
        delayMicroseconds(300);
    }
    return (float)sum / (float)UV_AVG_N;
}

// --------------------------------------------------------------- serial IO
static void send_line(const String &payload) {
    uint16_t crc = crc16_ccitt(payload.c_str(), payload.length());
    Serial.print('$');
    Serial.print(payload);
    Serial.print('*');
    Serial.print(crc, HEX);
    Serial.println();
}

static void handle_command(const String &line) {
    String c = line;
    c.trim();
    c.toUpperCase();
    if (c == "PING") {
        Serial.println("PONG");
    } else if (c.startsWith("RATE ")) {
        float hz = c.substring(5).toFloat();
        if (hz >= RATE_MIN && hz <= RATE_MAX) {
            rate_hz = hz;
            next_ms = millis();
            Serial.print("OK RATE ");
            Serial.println(hz, 1);
        } else {
            Serial.println("ERR RATE out of range");
        }
    } else if (c == "STATUS") {
        Serial.print("OK TSL1=");
        Serial.print(tsl1_ok ? "ok" : "err");
        Serial.print(" TSL2=");
        Serial.print(tsl2_ok ? "ok" : "err");
        Serial.print(" RATE=");
        Serial.println(rate_hz, 1);
    } else if (c.length()) {
        Serial.println("ERR unknown command");
    }
}

// ------------------------------------------------------------- auto gain
// Drop one gain step on saturation, step back up after ~5 s clean.
static void gain_manage(bool sat1, bool sat2) {
    bool sat = sat1 || sat2;
    uint32_t now = millis();
    if (sat) {
        clean_since = now;
        if (gain_idx > 0) { gain_idx--; sat_since = now; }
    } else if (clean_since == 0) {
        clean_since = now;
    } else if (gain_idx < 3 && now - clean_since > 5000) {
        gain_idx++;
        clean_since = now;
    }
    // apply if changed: rewrite CONFIG on both buses
    static int applied = -1;
    if (applied != gain_idx) {
        applied = gain_idx;
        uint8_t cfg = GAMMA[gain_idx];
        tsl_write(Wire,  R_CONFIG, cfg);
        tsl_write(Wire1, R_CONFIG, cfg);
    }
}

// ------------------------------------------------------------------ setup
void setup() {
    Serial.begin(BAUD);
    analogSetPinAttenuation(PIN_UV, ADC_6db);
    Wire.begin(8, 9, I2C_HZ);                  // TSL2591 #1
    Wire1.begin(W1_SDA, W1_SCL, I2C_HZ);       // TSL2591 #2
    delay(200);
    tsl1_ok = tsl_begin(Wire);
    tsl2_ok = tsl_begin(Wire1);
    Serial.print("BOOT TSL1="); Serial.print(tsl1_ok ? "ok" : "MISSING");
    Serial.print(" TSL2="); Serial.println(tsl2_ok ? "ok" : "MISSING");
    next_ms = millis();
}

// ---------------------------------------------------------------- main loop
void loop() {
    while (Serial.available()) {
        String line = Serial.readStringUntil('\n');
        if (line.length()) handle_command(line);
    }

    uint32_t now = millis();
    if ((int32_t)(now - next_ms) < 0) return;   // paced by rate_hz
    next_ms = now + (uint32_t)(1000.0f / rate_hz);

    TslSample s1{false,0,0,-1,false}, s2{false,0,0,-1,false};
    uint8_t flags = 0;

    if (tsl1_ok) {
        s1 = read_tsl(Wire);
        if (!s1.ok) { tsl1_ok = false; flags |= 0x01; }
        else if (s1.sat) flags |= 0x08;
    } else flags |= 0x01;

    if (tsl2_ok) {
        s2 = read_tsl(Wire1);
        if (!s2.ok) { tsl2_ok = false; flags |= 0x02; }
        else if (s2.sat) flags |= 0x10;
    } else flags |= 0x02;

    // try to re-init a missing sensor every ~2 s
    static uint32_t retry_ms = 0;
    if ((!tsl1_ok || !tsl2_ok) && now - retry_ms > 2000) {
        retry_ms = now;
        if (!tsl1_ok) tsl1_ok = tsl_begin(Wire);
        if (!tsl2_ok) tsl2_ok = tsl_begin(Wire1);
    }

    gain_manage(s1.sat, s2.sat);

    float uv_mv = read_uv_mv();
    if (uv_mv < 0) flags |= 0x04;
    float uv_idx = uv_mv / 100.0f;   // APPROXIMATE — uncalibrated

    String p;
    p.reserve(170);
    p += "ESP,"; p += seq++; p += ','; p += now; p += ',';
    p += s1.full; p += ','; p += s1.ir; p += ',';
    p += (s1.lux < 0) ? "-1" : String(s1.lux, 2); p += ',';
    p += s2.full; p += ','; p += s2.ir; p += ',';
    p += (s2.lux < 0) ? "-1" : String(s2.lux, 2); p += ',';
    p += String(uv_mv, 1); p += ',';
    p += String(uv_idx, 3); p += ',';
    p += flags;
    send_line(p);
}
