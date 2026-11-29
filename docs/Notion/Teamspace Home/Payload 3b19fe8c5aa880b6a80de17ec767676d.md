# Payload

STM32 - STM32F446RET6

1. Optical camera
2. Solar Flux sensor
3. UV sensor - VEML6075

STM32F446RET6

| **Specification** | **Value** |
| --- | --- |
| **Package** | LQFP64 (10 × 10 mm, 0.5 mm pitch) |
| **Flash / RAM** | 512 KB Flash / 128 KB RAM |
| **Core Voltage** | 3.3 V (VDD, VDDA, and VBAT tied to the same 3.3 V rail) |
| **Pins Used** | I2C1 (local sensor bus), I2C2 (Raspberry Pi-facing bus), UART (OBC communication, if required), SWD (PA13/PA14), BOOT0, NRST |
| **KiCad Symbol** | `MCU_ST_STM32F4:STM32F446RETx` (official KiCad library) |
| **KiCad Footprint** | `Package_QFP:LQFP-64_10x10mm_P0.5mm` |

## UV Sesor - VEML6075

| **Specification** | **Value** |
| --- | --- |
| **Manufacturer / Part** | Vishay VEML6075 |
| **Interface** | I2C (7-bit address: `0x10`) |
| **Package** | OPLGA-10 (4.08 × 2.35 × 0.7 mm) |
| **Supply Voltage** | 1.7–3.6 V |
| **Current Consumption** | ~1.5 mA (active mode) |
| **KiCad Library** | No official KiCad library entry. Use a footprint from SnapEDA or Ultra Librarian, or create a custom 10-pad footprint based on the datasheet. |

## solar flux sensor - TSL2591 1FN

## magnetometer - QMC5883L

## Componet details

Since your UV and solar-flux sensors are physically on the **top panel**, not on PCB1 itself (per your layout), the Payload board is really: MCU + connectors + local decoupling, with the sensors living on remote headers. Here's the full spec set for KiCad.

**STM32F446 (MCU)**

| Spec | Value |
| --- | --- |
| Exact part | STM32F446RET6 (LQFP64, matches your existing F401 footprint/pin count) |
| Flash / RAM | 512KB / 128KB |
| I2C peripherals | 3× (use I2C1 = local sensor bus, I2C2 = RPi-facing bus) |
| KiCad symbol/footprint | `MCU_ST_STM32F4:STM32F446RETx` — official lib, no custom part needed |
| Power | VDD 3.3V, VDDA/VREF+ tied to filtered 3.3V, VBAT to 3.3V (no coin cell needed if always powered) |

**UV Sensor — VEML6075**

| Spec | Value |
| --- | --- |
| Mfr / interface | Vishay, I2C, addr 0x10 |
| Package | OPLGA-10, 4.08×2.35×0.7mm |
| Supply | 1.7–3.6V |
| Output | Digital UVA/UVB counts (no ADC pin needed) |
| KiCad | Not in default lib — pull from SnapEDA/Ultra Librarian, or hand-draw (10-pad footprint, small) |
| Mounting | Lives on the top-panel sensor board, not PCB1 — bring out via connector |

**Solar Flux Sensor — TSL2591**

| Spec | Value |
| --- | --- |
| Mfr / interface | ams-OSRAM, I2C, addr 0x29 |
| Package | FN 6-pin, 2×2mm |
| Supply | 2.7–3.6V |
| Output | Digital lux/IR+visible counts, high dynamic range — good proxy for solar irradiance |
| KiCad | Custom footprint via SnapEDA (small QFN-style pads) |
| Mounting | Also on top-panel board, same connector as VEML6075 |
| Alt if you want fully analog instead | OPT101 (photodiode+amp, 1 ADC channel) — skip if staying I2C |

**Local I2C bus (STM32 ↔ VEML6075 + TSL2591, panel-mounted)**

- Pull-ups: 2× 4.7kΩ on SDA/SCL, placed on PCB1 near the STM32 (matches your magnetometer board convention)
- Bus runs off the panel connector — use a 4-pin connector (VCC, GND, SDA, SCL), e.g. JST-PH 2.0mm (small, locking, vibration-resistant — good for a satellite harness)
- Keep trace/cable length short; add 100pF–330pF footprint pads near connector for optional bus filtering if cable run is long

**RPi-facing I2C bus (STM32 as slave)**

- Separate physical bus (I2C2), own pull-ups: 4.7kΩ SDA/SCL (don't share with local bus even though same chip)
- Connector: 4-pin (VCC 3.3V ref if needed, GND, SDA, SCL) to match the same connector style used on your ADCS/TT&C boards for consistency

**Power input (from EPS DC bus)**

- 2-pin connector matching your EPS-H1 convention, 3.3V rail in
- Bulk cap: 10µF ceramic at the input
- Per-VDD decoupling: 100nF ceramic at each STM32 VDD pin (4 total pins on LQFP64), placed right at the pin
- VDDA/VREF+: separate 100nF + 1µF filtering, small ferrite bead or inductor between VDD and VDDA if you want extra analog-rail cleanliness (good practice this close to EPS switching noise, as you already flagged)

**Support circuitry**

- NRST: 100nF to GND at the pin (standard ST reference design)
- BOOT0: 10kΩ pull-down to GND (normal boot from flash) — same as your R3 in the F401 schematic
- Oscillator: skip external HSE crystal, run on internal HSI — payload I2C/ADC timing doesn't need crystal-grade accuracy, saves 2 parts and 2 pads
- SWD debug header: 4-pin 2.54mm (VDD, SWDIO, SWCLK, GND) for programming/debug

**Camera** — no footprint on this board at all; CSI ribbon goes straight from the nadir-panel camera module to the RPi's CSI connector, bypassing Payload PCB entirely as you specified.

One decision to confirm before you start placing parts: do you want the top-panel sensors (VEML6075 + TSL2591 + magnetometer) as a single small breakout PCB with one connector back to PCB1, or three separate connectors? One combined panel-board with a single 6–8 pin harness connector is simpler to route and more robust mechanically — worth doing unless there's a reason to keep them separable.

+-------------------------------------------------------+
|                PAYLOAD BOARD                                               |
|                                                                                               |
|  Power Input      STM32F446        RPi I2C                     |
|                                                                                               |
|  UV Connector     Solar Connector   Camera Connector  |
|                                                                                                         |
|  SWD Debug                                      LEDs                                 |
+-------------------------------------------------------+