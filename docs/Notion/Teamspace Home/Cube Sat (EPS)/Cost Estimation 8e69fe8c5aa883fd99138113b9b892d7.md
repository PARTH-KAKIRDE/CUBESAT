# Cost Estimation

hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk hulk

![WhatsApp Image 2026-08-11 at 4.01.18 PM.jpeg](../Cube%20Sat%20(1)/Cost%20Estimation/WhatsApp_Image_2026-08-11_at_4.01.18_PM.jpeg)

## Is any PCB redundant?

No — your 3-PCB split (EPS, ADCS, TT&C) is correct, not redundant. Here's the reasoning:

- **EPS** has no MCU, purely power — distinct domain, has to be separate from digital/RF boards for noise reasons (switching converters are electrically noisy).
- **ADCS** drives magnetic torquer coils via DRV8833 — this switches significant current and generates electrical noise.
- **TT&C** carries your RF transceiver chain — this is **noise-sensitive**, and RF performance can degrade badly if it sits on the same board as a switching motor driver (ADCS) or switching power converters (EPS).

**Merging ADCS + TT&C onto one board to save space would actively hurt your RF link performance** — that's a real engineering reason to keep them apart, not just a convenience choice. Your current 3-board split is the right call. (Payload is already correctly folded into the RPi directly with no dedicated board, so there's no fat to trim there either.)

## EPS cost estimate

**Part A — Components in the PCB Gerber files (fabricator can assemble these via PCBA service, or you hand-solder — either way, cost is per-unit part cost, not "free" just because it's on the board)**

| Component | Qty | Unit price (₹) | Total (₹) | Source |
| --- | --- | --- | --- | --- |
| SS34 Schottky diode | 1 | ₹5–10 | ₹10 | LCSC / local electronics shop |
| TPS22918 load switch | 4 | ₹30–50 | ₹120–200 | LCSC / Mouser |
| PTC resettable fuse | 4 | ₹15–30 | ₹60–120 | LCSC / Robu |
| Output connectors (JST-XH, 4-pin) | 4 | ₹15–25 | ₹60–100 | Robu |
| Input connector (solar+battery) | 1 | ₹20–30 | ₹25 | Robu |
| Pin headers (for modules below) | ~6 sets | ₹10–20 | ₹90 | Robu |
| **PCB fabrication (bare board, 5pc min order, JLCPCB)** | 1 order | — | ₹500–800 (incl. shipping) | JLCPCB |
| **Subtotal, Part A** |  |  | **≈ ₹865–1,335** |  |

*(If you use JLCPCB's PCBA assembly service instead of hand-soldering these, add roughly ₹800–1,500 in setup + placement fees on top — optional, not required since you have lab access.)*

**Part B — Modules to buy separately and mount on headers**

| Component | Qty | Unit price (₹) | Total (₹) | Link |
| --- | --- | --- | --- | --- |
| INA219 breakout (CJMCU-219) | 1 | ₹150–200 | ₹175 | [Robu.in](https://robu.in/product/cjmcu-219-ina219-i2c-interface-no-drift-bi-directional-current-power-monitoring-sensor-module/) |
| MP1584EN buck module (5V) | 1 | ₹80–150 | ₹115 | Search "MP1584 buck module" on Robu.in |
| AP63203 / generic 3.3V buck module | 1 | ₹80–150 | ₹115 | Search "3.3V buck converter module" on Robu.in |
| 2S BMS protection module | 1 | ₹150–300 | ₹225 | Search "2S BMS 20A module" on Robu.in |
| CN3722 MPPT module (2S version) | 1 | ₹700–900 | ₹800 | [QuartzComponents](https://quartzcomponents.com/products/cn3722-12v-mppt-solar-charge-controller-module-for-3s-lithium-ion-18650-battery) — ⚠️ confirm 2S variant, not 3S, when ordering |
| 2S 18650 battery pack + holder | 1 | ₹700–1,200 | ₹950 | Robu / local battery shop |
| Small solar panel(s) | 1 set | ₹1,500–2,500 | ₹2,000 | Robu.in |
| **Subtotal, Part B** |  |  | **≈ ₹4,380** |  |

## EPS total: **≈ ₹5,250 – ₹6,500**

A few honest caveats on this:

- I verified the INA219 price directly (Robu.in, ~₹150–200). The buck converter, BMS, and CN3722 prices are estimated from typical listings I've seen for these exact part categories in India — worth double-checking current prices when you actually order, since they shift.
- The CN3722 link I found is listed as the 12V/3S version — you specifically need the **2S (7.4V)** variant, so search directly on the seller site or confirm with them before ordering, per the mislabeling issue I flagged earlier.
- This is EPS only, not the whole satellite — want me to build out the same price/qty/link table for ADCS and TT&C next, so you have a full BOM?