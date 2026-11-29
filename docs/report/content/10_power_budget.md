# Chapter 10 — Power Budget and Energy Analysis

## 10.1 Load Budget

The subsystem power figures below consolidate the design records. Per-subsystem detail
is in Chapters 5–8. The OBC is a Raspberry Pi Compute Module 4 (the older report draft
used a Pi 4B at ~600 mA/3 W — CM4 current draw is similar order; **final CM4 numbers
should be measured at bring-up**).

### EPS board self-consumption (estimate)

| Item | Voltage | Current | Power |
|---|---|---|---|
| Reverse-polarity/protection | 7.4 V | ~5 mA | ~37 mW |
| MPPT charger overhead | 7.4 V | ~50 mA | ~370 mW |
| Charger control | 7.4 V | ~30 mA | ~222 mW |
| BMS | 7.4 V | ~5 mA | ~37 mW |
| Buck converters (both) | 5/3.3 V | ~35 mA eq. | ~223 mW |
| INA226 + pull-ups | 3.3 V | ~9 mA | ~30 mW |
| **EPS subtotal** | | | **~0.9 W** |

### OBC + payload

| Item | Voltage | Current | Power |
|---|---|---|---|
| Pi CM4 (compute + peripherals) | 5 V | ~400–600 mA | ~2.0–3.0 W |
| TSL2591 | 3.3 V | ~1 mA | ~3 mW |
| Pi Camera (peak, active) | 5 V | ~250–300 mA | ~1.3–1.5 W |
| **Subtotal (camera off)** | | | **~2.0–3.0 W** |

### ADCS

| Item | Voltage | Current | Power |
|---|---|---|---|
| STM32F446 | 3.3 V | ~80 mA | ~264 mW |
| MMC5983MA | 3.3 V | ~2 mA | ~7 mW |
| MPU-6050 | 3.3 V | ~5 mA | ~17 mW |
| Sun-sensor TIAs ×6 | 3.3 V | ~3 mA | ~10 mW |
| DRV8833 idle ×3 | 5 V | ~1 mA | ~15 mW |
| MTQ coil, one axis @200 mA cap | 5 V | ≤200 mA | ≤1.0 W (brief pulses) |
| **Baseline** | | | **~0.31 W** |

### TT&C

| Item | Voltage | Current | Power |
|---|---|---|---|
| STM32F446 | 3.3 V | ~80 mA | ~264 mW |
| TMP102 | 3.3 V | ~1 mA | ~3 mW |
| RFM98W RX (continuous listen) | 3.3 V | ~12 mA | ~40 mW |
| RFM98W TX @10 dBm (peak) | 3.3 V | ~120 mA | ~400 mW |
| **Baseline (RX)** | | | **~0.31 W** |

### System totals

| Scenario | Total power | @ 7.4 V bus |
|---|---|---|
| Baseline (imaging off, RX listening, no MTQ) | **~3.5–4.3 W** | ~0.5–0.6 A |
| + camera active | ~4.8–5.8 W | ~0.7–0.8 A |
| Peak (TX + MTQ + camera) | ~6.3–7.3 W | ~0.9–1.0 A |
| EPS report worst case (unverified) | ~8.5 W | ~1.3 A |

> The earlier project figures (~6 W normal / ~8.5 W worst) are consistent with these
> estimates once the Pi CM4's higher draw vs the old Pi 4B assumption and the camera are
> included. MTQ firing is pulsed and duty-limited, so it adds little energy on average.

## 10.2 Energy Balance and Eclipse

At 600 km LEO the orbit period is ~96.5 min; eclipse fraction is roughly 35–40%
(depending on beta angle). Approximate energy budget per orbit:

- **Load energy/orbit:** ~4 W × 96.5 min ≈ **385 Wh**... (385 W·min ≈ 6.4 Wh)
- **Generation:** four 152.3 × 95 mm, 6 V/300 mA panels (7.2 W nameplate, 2S2P ≈ 12 V
  string) — real orbit-average generation depends on incidence angle, albedo, cell
  temperature and MPPT efficiency; body-mounted panels on a tumbling→3-axis-less
  spacecraft see a wide cosine spread. A first-order estimate with ~50% average cosine
  and ~70% combined efficiency gives roughly **2.5–4 W orbit-average** — marginal against
  the ~4 W load, meaning **the battery must cover a significant eclipse fraction and the
  array sizing should be revisited with measured panel Voc/Isc and real pointing.**

This is the key open energy-analysis item: the power budget was explicitly blocked on
MTQ current characterization and panel electrical data (Voc/Isc) that were never recorded.

## 10.3 Battery Sizing

- **Chemistry/config:** 2S Li-ion, bus = battery voltage (6.2–8.4 V operating).
- **Capacity: not finalized.** For EM bench demos the requirement is untethered runtime;
  using ~4 W baseline and 80% DoD, a 2S 18650 pack (~2600 mAh ≈ 19 Wh) gives roughly
  **4–5 hours** untethered — adequate for integration/test campaigns. For orbit
  operations, capacity must cover eclipse energy (~2.5–3.5 Wh/orbit eclipse load) plus
  margin; final selection pending the verified budget.
- **Protection:** off-board BMS module (J3/J4) with balance tap; low-voltage thresholds
  in software (SAFE at 6.6 V, storage sync at 6.2 V, full at 8.3 V).

## 10.4 Solar Array Selection

From the solar-panel analysis (`docs/Solar-panel.pdf`):

- **Geometry:** four side faces (100 × 200 mm each) carry arrays; top/bottom faces are
  reserved for sensors/camera. Four panels ≈ 579 cm² active area.
- **Selected panel:** 152.3 × 95 mm, 6 V, 300 mA polycrystalline mini panel (1.8 W each,
  7.2 W total nameplate), wired **2S2P** → ~12 V / 0.6 A strings into the MPPT input.
- **Constraints noted:** panel Voc/Isc were never verified against the D1 TVS and F1
  fuse values (both TODO on the EPS); "24 V"-class panels must be avoided (Voc ≈ 37 V
  exceeds the CN3722 input limit).
- Earlier sizing math: A = P_req/(I₀·cosθ·η) with 30–50% margin → target ~776–896 cm²;
  the four-face allocation (800 cm² geometric, ~579 cm² active) is at the edge — flag for
  review.

## 10.5 Open Items

1. Measure/confirm panel Voc, Vmp, Isc, Imp → set D1 TVS and F1 fuse.
2. Measure MTQ coil current at operating duty → close the worst-case budget.
3. Measure CM4 real current → confirm the 5 V rail fuse (F5, 5 A) and XL4015 capability.
4. Battery capacity decision (EM demo vs orbit-energy sizing).
5. Verify CN3722 float = 8.4 V and input max (28 V vs 24 V conflict).
6. Eclipse/illumination analysis with actual panel orientation and tumble profile.
