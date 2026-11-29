# Cube Sat

ID: PRJ-24
Status: In progress

[Final EPS Desgin ](Cube%20Sat/Final%20EPS%20Desgin%203f6c769d9dd7806fb027f26d81849e02.md)

[Cost Estimation](Cube%20Sat/Cost%20Estimation%203bac769d9dd7802e967af4fee1e7a2ea.md)

[Solar Power](Cube%20Sat/Solar%20Power%203bac769d9dd780838aebd4d8ed008970.md)

Payload component 

STM32F446 - 12×12×1.6mm
UV Sensor - VEML6075 - 4.08×2.35×0.7mm
Solar Flux Sensor - TSL2591 - 	2.0×2.0×0.75mm
magnetometer - QMC5883L - ~3×3×0.9mm
camera - piCamera

Connector - JST-PH 4-pin connector (×2 — one to top-panel sensors, one to RPi)

![WhatsApp Image 2026-08-11 at 4.01.18 PM.jpeg](Cube%20Sat/WhatsApp_Image_2026-08-11_at_4.01.18_PM.jpeg)

EPS doesn't care *what's* on the other end of the wire, it only cares about **voltage and current**. As long as you know:

1. What voltage each subsystem needs (you already know this — 5V for RPi, 3.3V for the STM32 boards/sensors)
2. Roughly how much current each subsystem will draw (you already have this from your power budget table)

## Why Option B: Shared rail ?

Let me lay out the two options properly and why shared rails make more sense for you.

## Option A: Dedicated buck per subsystem board

Each board (TT&C, ADCS, Payload sensors, RPi) gets its own buck converter physically sitting on that board, fed from the raw 7.4V bus.

**Pros:**

- Each subsystem is electrically independent — if one buck fails or one board draws a weird transient, it doesn't sag voltage for anyone else
- Each board can be tested standalone with just a 7.4V input, no dependency on EPS board being present
- Cleaner for fault isolation and later scaling if you add more boards

**Cons:**

- You need 4+ buck converter circuits (RPi 5V, TT&C 3.3V, ADCS 3.3V, Payload 3.3V) — more BOM cost, more PCB area, more failure points, more design/debug work
- Redundant regulation: you're stepping 7.4V→3.3V three separate times for basically the same voltage need

## Option B: Shared rail (what I suggested)

EPS board generates **one 5V rail and one 3.3V rail centrally**, then distributes those regulated rails out to all boards over the harness. Each board just taps the rail it needs — no local regulation.

**Pros:**

- Only 2 buck converters total instead of 4+ — this matches your diagram, which already shows a single "Buck Converters" block on the EPS board before the loads split off
- Less total board area and cost, since STM32 boards and sensors don't need regulation circuitry themselves
- Simpler to reason about and debug — one 3.3V rail, one voltage to check with a multimeter

**Cons:**

- Line loss / voltage drop across the harness if wires are long or thin (not a real issue at your scale — this is a 30cm stack, wire runs are centimeters)
- All 3.3V loads share one regulator, so total current draw on that rail matters for buck converter sizing (need enough margin)
- Single point of failure: if the 3.3V buck dies, TT&C + ADCS + Payload sensors all go dark simultaneously (RPi survives since it's on the separate 5V rail)

## Why Option B is the right call for you specifically

**1. Your diagram already assumes it.** The image shows one "Buck Converters" node on the EPS board, feeding out via the green arrows to everything else. You'd designed it this way already — I'm just confirming the reasoning holds up.

**2. Your load is small and centralized.** Total 3.3V-ish draw across STM32 boards + sensors is roughly:

- TT&C STM32 + RF chain: ~264mW + ~40-400mW
- ADCS STM32 + sensors: ~307mW baseline
- Payload sensors: ~15mW (tiny, camera is the only big draw and it's 5V from RPi directly)

That's well under 1W combined on the 3.3V rail — trivial for a single buck converter to handle with margin, no benefit to splitting it three ways.

**3. You already standardized the boards on STM32F446.** Since ADCS and TT&C use the same MCU and same voltage need, there's no electrical reason to give them separate regulation — they're identical consumers.

**4. Simplicity matters more than fault isolation at this stage.** This is a ground engineering model, not a flight unit going through vibration/thermal qualification where subsystem isolation is a real reliability driver. For your use case (bench testing, demoing subsystem integration), fewer regulators = fewer things to debug when something doesn't power up.

**5. It keeps INA219 monitoring meaningful.** With one central bus, one INA219 tap gives the RPi visibility into total system draw. If you split regulation per-board, you'd want current sensing on each board separately to get the same visibility — more complexity for no real gain at this power level.

**The one thing to get right:** since RPi and camera pull ~3-4.5W on the 5V rail versus <1W on 3.3V, size your two buck converters for very different current capacities — don't use identical parts for both rails. The 5V buck needs real headroom (I'd budget for at least 1.5-2A continuous), the 3.3V buck can be a much smaller/cheaper part (a few hundred mA is plenty with margin).

Want to move on to picking actual buck converter parts and their current ratings next, or fuse/switch sizing per branch?

## EPS, what goes on & off the PCB

## What goes ON the EPS PCB

Everything in the power chain up through distribution — this is nearly the whole board:

| Component | Notes |
| --- | --- |
| Reverse Polarity Protection (Schottky diode) | Small SMD part, e.g. SS34 |
| MPPT IC | e.g. a solar charge controller chip (something like the CN3065 or similar MPPT charger IC) |
| Battery Charger circuitry | Often integrated into the same MPPT/charger IC — worth picking a single chip that does both |
| Battery Protection Circuit | A dedicated protection IC (over-charge/discharge/current) or a protection module, depending on whether you use a raw 18650 or a pre-protected pack |
| DC Bus traces | Just copper pour/traces, not a component |
| INA219 + shunt resistor | Small SMD, sits on the bus |
| Buck converter #1 (5V) | For RPi + camera |
| Buck converter #2 (3.3V) | For STM32 boards + sensors |
| Fuses (per branch) | Resettable PTC fuses are common for this scale — SMD or through-hole |
| Load switches | MOSFET-based (e.g. a P-channel high-side switch) driven by RPi GPIO, one per branch |
| Output connectors | Headers/JST going out to each subsystem |
| Input connector | From solar array/battery pack |

## What goes OFF the PCB

Physically separate, connected via wires/connectors:

- **Solar panels** — mounted on the side panels of the satellite structure, wired back to the EPS board's input connector
- **Battery pack** (2S 18650s) — sits in its own physical location in the stack (per your mechanical layout: between top panel and PCB1), connected via a battery connector, not soldered onto the PCB
- **The subsystem boards themselves** (TT&C, ADCS, RPi, Payload sensors) — obviously off-board, just receiving power through the output connectors

Battery is the one people sometimes get wrong — you generally do **not** solder a battery pack directly onto a PCB. It goes in its own holder/harness for safety (swappable, no thermal stress on the pack from soldering) and mechanical reasons (it has its own slot in your stack).

## Desgin approach

Think of the EPS board as **one continuous power path plus a monitoring tap**, laid out in this rough physical order to keep traces short and avoid noise coupling:

1. **Input section** (left/top of board, say): solar input connector → reverse polarity diode → MPPT/charger IC
2. **Battery section**: battery connector + protection circuit, positioned near the charger output
3. **Bus + monitoring**: DC bus copper pour, INA219 straddling it (shunt resistor inline with the main current path)
4. **Regulation section**: the two buck converters, physically separated a bit from the input/battery section to reduce switching noise coupling into sensitive analog sections (INA219 measurement) — this matters more than people expect, buck converters are noisy
5. **Output section**: fuses → load switch MOSFETs → output connectors, laid out at the edge of the board closest to where each subsystem's wire will physically run

General layout principles worth following:

- Keep the high-current bus traces short and wide (use a trace width calculator for your expected current — the 5V rail pushing ~1A needs meaningfully wider copper than your I2C signal traces)
- Put input/battery/bus on one side, keep buck converter switching nodes away from INA219's sense resistor to avoid noisy current readings
- Ground plane matters — a solid ground pour underneath, not just skinny GND traces

## KiCad workflow

1. **Schematic first, symbols before layout.** Place all the component symbols (diode, MPPT/charger IC, protection IC, INA219, two buck ICs, MOSFETs for load switches, connectors) and wire up the electrical connections and net labels. Get ERC (Electrical Rules Check) clean before touching layout.
2. **Assign footprints.** For each symbol, pick the correct footprint (SMD package sizes matter — match what you're actually going to hand-solder or reflow). This is where you decide package sizes based on what's sourceable/solderable for you.
3. **Generate netlist / update PCB from schematic.** KiCad's "Update PCB from Schematic" pulls your footprints into the PCB editor as an unplaced ratsnest.
4. **Define board outline.** Set your PCB shape/size first — since this sits in a 3U stack, your outline dimensions are constrained by the CubeSat structural spec (roughly 9.6×9.6cm per board, minus mounting rail clearance — worth confirming your exact structure's spec).
5. **Placement.** Arrange components following the layout order above (input → battery → bus/monitor → regulation → output), keeping the physical flow matching the electrical flow so traces don't snake back and forth.
6. **Routing.** Route power traces first (widest, most critical), using the PCB calculator tool in KiCad for trace width vs current. Route signal/I2C traces last. Add a ground pour/plane at the end.
7. **DRC (Design Rules Check).** Set your manufacturer's rules (trace width/spacing minimums — check whatever fab house you're using, e.g. JLCPCB has standard presets in KiCad) and run DRC until clean.
8. **3D view + mechanical check.** Use KiCad's 3D viewer to sanity-check component heights don't collide with the board above/below in your stack, and that connector placement lines up with where your wire harness needs to exit.
9. **Generate Gerbers/fab outputs** once you're happy, ready for fabrication.

![image.png](Cube%20Sat/image.png)

## Table 1: Goes into the PCB design (footprints on the board)

| Component | Part name | Notes |
| --- | --- | --- |
| Reverse polarity diode | SS34 (SMA package) | Directly soldered SMD |
| Load switches (×4) | TPS22918 | Small SOT-23, one per output branch |
| PTC fuses (×4) | Littelfuse nanoSMDC series | Sized per branch current |
| Header pins/sockets for modules | Standard 2.54mm pin headers | Where INA219/buck modules will later plug in |
| Input connector (solar + battery in) | JST-XH or screw terminal | Your choice, lock this with connector convention |
| Output connectors (×4, to subsystems) | JST-XH or similar | Once pinout convention is finalized |
| Copper pour/bus traces | — | Not a component, just wide copper for the DC bus |

## Table 2: Soldered on later, after the bare board arrives

| Component | Part name | How it attaches |
| --- | --- | --- |
| MPPT + battery charger | BQ24650 (as breakout module, or hand-solder the bare IC in your lab if comfortable) | Header pins or direct solder |
| Battery protection | 2S BMS protection module | Wired in-line near battery connector |
| Bus monitor | INA219 breakout module | Plugs into header, 4 wires (VCC/GND/SDA/SCL) |
| Buck converter — 5V rail | MP1584EN buck module | Plugs into header pins |
| Buck converter — 3.3V rail | AP63203 (or similar) buck module | Plugs into header pins |

MPPT + battery charger

BQ24650 >>> CN3722 instead  ready-made MPPT solar charge controller module,

## Let’s work

**A 2U student technology-demonstration CubeSat combining Earth/space environmental sensing, onboard imaging, attitude determination and control, communications, and autonomous spacecraft-system operation.**

Environmental + imaging CubeSat

STUDSAT = primarily Earth observation + student technology demonstration.

## Sathyabamasat — India

This one is **especially relevant to us because it was 2U**.

Its mission was to measure greenhouse gases:

- water vapour
- CO
- CO₂
- methane
- hydrogen fluoride

using an **Argus 1000 multispectral IR spectrometer**.

Specifications included:

- 2U
- 1.591 kg
- 4.2 W solar generation
- 1800 mAh Li-ion battery
- body-mounted triple-junction cells
- 3-axis gyro
- magnetic torquers
- six sun sensors

2U + serious payload + ADCS + battery + body-mounted solar is absolutely practical for a student satellite.

A 2U technology-demonstration and environmental-observation CubeSat that measures optical/UV/magnetic environment, captures images, demonstrates autonomous attitude control and communicates collected data to a ground station.

---

## Your 4 Realistic Options for India

| Option | Panel per Side | Panels Needed (Total) | Panel Size | Power per Panel | Total Power | Total Cost (Approx.) | Time to Deliver | Difficulty |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **1. Simplest (2 per side)** | 2 | 8 | 109×83mm | ~1W | **~8W** | ~₹2,656 | **2-4 days** | ⭐ Easy |
| **2. Cheapest (2 per side)** | 2 | 8 | 110×60mm | ~1W | **~8W** | ~₹416 | **3-5 days** | ⭐ Easy |
| **3. Balanced (1 per side)** | 1 | 4 | 100×100mm | ~1W | **~4W** | ~₹1,000-2,000 | **1-2 weeks** | ⭐ Easy |

---

## Detailed Breakdown

### Option 1: Simplest & Fastest – Iyzer 109×83mm Panels (8 Panels Total)

This is the most straightforward path. You'll use **2 panels per side** (mounted side-by-side).

- **Panel:** 109mm × 83mm, 5V, 200mA (~1W)
- **Total Power:** ~8W (2 panels/side × 1W × 4 sides)
- **Total Cost:** 8 panels × ₹332 = **~₹2,656**
- **Delivery:** 2-4 days
- **Link:** [Iyzer India – 109×83mm 5V 200mA](https://iyzer.in/product/solar-panel-109x83mm-5v-200ma-mini-solar-cell-for-educational-kits-diy-electronics/)

**How to mount:** Place two panels side-by-side on each 100mm × 200mm face. Their combined width is 166mm (2 × 83mm), which fits comfortably within the 200mm length.

---

### Option 2: Cheapest – Robu 110×60mm Panels (8 Panels Total)

This is your **lowest-cost option**. You'll also use **2 panels per side**.

- **Panel:** 110mm × 60mm, 5V, up to 200mA (~1W)
- **Total Power:** ~8W (2 panels/side × 1W × 4 sides)
- **Total Cost:** 8 panels × ₹52 = **~₹416**
- **Delivery:** 3-5 days
- **Link:** [RobuKits – 5V 1W Mini Solar Panel](https://robukits.in/product/611/5v-1w-mini-solar-panel-for-diy-projects-and-battery-charging)

**How to mount:** Place two panels side-by-side on each face. Their combined width is 120mm (2 × 60mm), which fits within the 200mm length.

---

### Option 3: Balanced – 100×100mm Panels (4 Panels Total)

If you prefer **1 panel per side**, 100×100mm is the closest standard size to your 100mm width.

- **Panel:** 100mm × 100mm, 5V, 200mA (~1W)
- **Total Power:** ~4W (1 panel/side × 1W × 4 sides)
- **Total Cost:** ~₹1,000-2,000 (depending on source)
- **Delivery:** 1-2 weeks (may need to import)
- **Sources:** Available on [Amazon.sg](http://amazon.sg/) or Desertcart, but may take longer to ship to India.

**Note:** 4W is low but may be sufficient for basic V1 testing if you keep the load minimal.

---

## Summary: My Recommendation

| Your Priority | Go With This | Why |
| --- | --- | --- |
| **Fastest & Easiest** | **Option 1** (Iyzer, 8 panels) | ~₹2,656, 2-4 days, ~8W power ✅ |
| **Cheapest** | **Option 2** (Robu, 8 panels) | ~₹416, 3-5 days, ~8W power ✅ |

**My recommendation:** Go with **Option 2 (Robu)** if budget is your primary concern. At ~₹416 for 8 panels, it's almost free. If you want slightly larger panels that are easier to mount, go with **Option 1 (Iyzer)** for ~₹2,656.

Both will give you ~8W total power, which meets your EPS target. You can always upgrade to custom-built panels later for V2.

| **Option** | **Panels Needed** | **Panel Size** | **Power per Panel** | **Total Power** | **Total Cost** | **Delivery** | **Link** |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Iyzer (2 per side)** | 8 | 109×83mm | ~1W | **~8W** | **~₹2,656** | **2-4 days** | [Iyzer India](https://iyzer.in/product/solar-panel-109x83mm-5v-200ma-mini-solar-cell-for-educational-kits-diy-electronics/) |
| **Robu (2 per side)** | 8 | 110×60mm | ~1W | **~8W** | **~₹416** | **3-5 days** | [RobuKits](https://robukits.in/product/611/5v-1w-mini-solar-panel-for-diy-projects-and-battery-charging) |
|  |  |  |  |  |  |  |  |

### **Option 1: Robu 5V 1W Mini Solar Panel – BEST VALUE**

This is your best option. Here are the exact specifications from the product page:

| **Specification** | **Detail** |
| --- | --- |
| **Rated Power** | 1W |
| **Output Voltage** | 5V DC |
| **Output Current** | Up to 200mA (depending on sunlight intensity) |
| **Cell Type** | Monocrystalline |
| **Panel Material** | Epoxy resin laminated for durability |
| **Dimensions** | Approx. 110mm × 60mm × 3mm |

**Why it fits your 2U CubeSat:**

- Each face is **100mm × 200mm**
- Two panels side-by-side: 60mm × 2 = **120mm**, which fits within the 200mm length
- The 110mm width is slightly wider than your 100mm face, but this can be managed by mounting them slightly angled or with a small overlap

**Price:** ₹52 per panel

**Total cost for 8 panels (2 per side × 4 sides):** ~₹416

**Status:** Only 1 left in stock as of the search – order quickly!

**Link:** [Robu – 5V 1W Mini Solar Panel](https://robukits.in/product/611/5v-1w-mini-solar-panel-for-diy-projects-and-battery-charging)

| Option | Panel size | Rated power / panel | Panels needed | Total nominal power | Approx. total cost | Buy link | Fit for our project |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Maxxsun 5 W** | **150 × 100 mm** | **5 W, 6 V** | **4** | **20 W** | Quote | [TradeIndia – Maxxsun](https://www.tradeindia.com/products/mini-solar-panel-c2851119.html) | ⭐ **Best 4-panel option** |
| **Electronic Spices 1.8 W** | **152.3 × 95 mm** | **~1.8 W, 6 V, 300 mA** | **8** | **~14.4 W** | **~₹1,832** | [Electronic Spices](https://electronicspices.com/product/152-3mm-x95mm-6v-300mah-rectangle-shaped-polycrystalline-mini-epoxy-solar-panels-pack-of-1) | ⭐ **Best cheap overall option** |
| **Electronic Spices 1.2 W** | **120.3 × 80.3 mm** | **~1.2 W, 6 V, 200 mA** | **8** | **~9.6 W** | **~₹1,592** | [Electronic Spices](https://electronicspices.com/product/120-3mm-x80-3mm-6v-200mah-rectangle-shaped-polycrystalline-mini-epoxy-solar-panels-pack-of-1) | ✅ Good budget option |
| **RobuKits 1 W** | **110 × 60 × 3 mm** | **1 W, 5 V, 200 mA** | **8** | **8 W** | **₹416** | [RobuKits](https://robukits.in/product/611/5v-1w-mini-solar-panel-for-diy-projects-and-battery-charging) | ✅ Cheapest, lowest power |

Yes. Based on the CubeSat examples we researched, **I'd change the preference slightly**:

| Reference satellite | Solar approach | What it tells us |
| --- | --- | --- |
| **Sathyabamasat (India, 2U)** | Body-mounted **triple-junction cells**, ~4.2 W | A 2U can work with four side solar surfaces, but it used much more efficient cells than our cheap DIY panels. |
| **SCOOB-I (NTU, student CubeSat)** | **4 body-mounted solar panels**, ~7 W | Very relevant to us: 4-panel architecture is proven for a student CubeSat. |
| **CSSWE (Colorado)** | **4 independent solar strings**, 6–8.4 V battery bus | Strong precedent for our four-string/common-bus EPS architecture. |
| **Pratham (IIT Bombay)** | Multiple solar-panel groups + large battery | Shows that higher-power student missions increase solar area/storage rather than relying on one small panel. |
| **Quetzal-1 (1U)** | **6 solar panels + 3 MPPTs** | Shows that when power needs rise, more solar area/strings can be worth the extra complexity. |

### What I'd recommend for **our 2U**

**Best practical architecture: 4 physical deployable/stowed solar panels, but each panel can contain multiple small ready-made modules.**

So I like this approach:

```
Panel assembly 1 → 2 × 1.8 W modules
Panel assembly 2 → 2 × 1.8 W modules
Panel assembly 3 → 2 × 1.8 W modules
Panel assembly 4 → 2 × 1.8 W modules
```

That gives:

**8 modules × 1.8 W ≈ 14.4 W nameplate**

while mechanically remaining **four solar assemblies**, not eight separate deployable structures.

This is closer to the spirit of the **four-side-string approach used by CSSWE/SCOOB-I**, while giving us more power than simply using one 1.8 W module per face.

### My preference among the options we've found

**1. 8 × 1.8 W Electronic Spices modules — best balance**

**2. 4 × 5 W compact modules — best if the 150 × 100 mm Maxxsun specification is confirmed**

**3. 8 × 1 W RobuKits — cheapest, but I'd only use this if budget becomes the overriding concern**

I would **not copy Sathyabamasat's 4.2 W directly**, because their triple-junction cells are much more efficient than our inexpensive terrestrial panels; comparing watt-for-watt without accounting for cell technology would be misleading. Sathyabamasat's published architecture is still useful as a precedent for the 2U/four-side concept.

For our project, **8 × 1.8 W on four deployable/stowed panel assemblies is the option I'd carry forward right now.**

You're right — **Mumbai has actual mini-panel suppliers**, and I should have searched locally much earlier.

Here are the most relevant options I found:

| Supplier | Location | What they list | Useful for us? | Link |
| --- | --- | --- | --- | --- |
| **Sigma Electronics** | **Vikhroli West, Mumbai** | **5 W mini solar panels**, monocrystalline; supplier lists ₹25/piece, but this price/spec combination needs confirmation | ⭐ **First place I'd contact** | [Sigma Electronics – Mumbai solar panels](https://www.sigmaelec.in/solar-panel.html?utm_source=chatgpt.com) |
| **Bombay Electronics / Robodo** | **Lamington Road, Mumbai 400007** | 6 V mini panels; examples include 110×60 mm 6 V/70 mA and 67×80 mm 6 V/80 mA | ✅ Excellent for cheap samples/testing | [Robodo 6V mini panel](https://robodo.in/products/6v-70ma-mini-solar-panel?utm_source=chatgpt.com) |
| **Bombay Electronics / Robodo** | **Lamington Road** | 6 V/80 mA, 6.7×8 cm, ~0.72 W max | ✅ Good for testing small-panel architecture | [Robodo 6V 80mA panel](https://robodo.in/products/6v-80ma-mini-solar-panel-for-diy-projects?utm_source=chatgpt.com) |
| **Solar power shop** | Thane West | Solar equipment supplier | ⚠️ Ask specifically for 5 W/6 V mini panels | Solar power shop**Mechsol Energy & Equipments** |

Sigma Electronics

SIGMA ELECTRONICS [Web](https://www.sigmaelec.in/?utm_source=chatgpt.com) Address: 9, Lal Bahadur Shastri Marg, Godrej & Boyce Industry Estate, Vikhroli West, Mumbai, Maharashtra 400079, India Phone: +919967994955

n site specifically lists **5 W mini solar panels**, and the address is in **Vikhroli West**. ([sigmaelec.in](https://www.sigmaelec.in/solar-panel.html?utm_source=chatgpt.com))for physical shopping

Bombay Electronics

Bombay Electronics [Web](http://www.bombayelectronics.in/?utm_source=chatgpt.com) Address: 13 B, Shamrao Vittal Ln, off Lamington Road, Grant Road East, Vithal Lane, Grant Road, Mumbai, Maharashtra 400007, India Phone: +918591991303

particularly useful because the Robodo listing itself identifies **Bombay Electronics at Lamington Road** as the contact/supplier for its mini solar panels. ([Robodo](https://robodo.in/products/6v-70ma-mini-solar-panel?utm_source=chatgpt.com))I'd ask them for

Don't ask only for "5 W solar panel." Tell the shop:

> **Need compact 6 V solar panels, preferably 2–5 W each, maximum about 100 mm wide, for a student CubeSat project. Need 4–8 pieces. Please provide Voc, Vmp, Isc, Imp, dimensions and weight.**
> 

That will save you from buying a panel that looks good on the listing but doesn't work with our 2S EPS.

**Mumbai is actually a better route for this project now:** buy **1–2 samples locally, measure them, then buy the final quantity** rather than ordering eight blindly online.

Exactly. You should give the dealer a **target range**, not ask them for whatever specs they happen to have.

For our 2S battery (**8.4 V fully charged**), I'd ask for:

| Specification | What we want |
| --- | --- |
| **Vmp** | **~9–12 V** |
| **Voc** | **~10–14 V** |
| **Imp** | **≥0.3 A**, preferably **0.5–1 A** |
| **Isc** | **≥0.3 A**, preferably **0.5–1.2 A** |
| **Size** | **≤100 mm wide, ≤200 mm long** |
| **Power** | **~2–5 W per panel** |

So tell them:

> **“Do you have a solar panel around 2–5 W, with Vmp roughly 9–12 V, Voc around 10–14 V, current around 0.5–1 A, and size not more than 100 × 200 mm?”**
> 

Then ask the price for **4 and 8 pieces**.

### Why these ranges?

We want enough voltage headroom to charge our **2S Li-ion battery up to 8.4 V** through the MPPT stage.

For example, a panel around:

**Vmp = 10 V, Imp = 0.5 A**

would be:

**≈5 W/panel**

So:

- 4 panels → **~20 W**
- 8 panels → **~40 W**

We may not need that much; we'll decide the number after seeing what the dealer has.

And yes, **Imp is important, but don't ask only for Imp**. The **Vmp** is the most important number for deciding whether the panel can actually charge the 2S battery efficiently.

Battery - [https://www.dnatechindia.com/battery_holder/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html?utm_source=chatgpt.com](https://www.dnatechindia.com/battery_holder/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html?utm_source=chatgpt.com)

[https://robodo.in/products/black-plastic-storage-box-case-holder-for-battery-2x-18650-cell-box-without-cover?utm_source=chatgpt.com](https://robodo.in/products/black-plastic-storage-box-case-holder-for-battery-2x-18650-cell-box-without-cover?utm_source=chatgpt.com)

# Final aritecture

## Final EPS V1 — ready for KiCad

| Part | Final choice | Qty | Link |
| --- | --- | --- | --- |
| **Solar panel** | **RobuKits 5 V, 1 W, 200 mA, 110×60×3 mm** | **8** | [RobuKits](https://robukits.in/product/611/5v-1w-mini-solar-panel-for-diy-projects-and-battery-charging) ([Robukits](https://robukits.in/product/611/5v-1w-mini-solar-panel-for-diy-projects-and-battery-charging?utm_source=chatgpt.com)) |
| **Battery cell** | Samsung **INR18650-30Q, 3000 mAh** | **2** | [DNA Solutions](https://www.dnatechindia.com/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html) ([DNA Solutions](https://www.dnatechindia.com/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html?utm_source=chatgpt.com)) |
| **Battery holder** | 2×18650 series holder, 7.2 V | **1** | [Robodo](https://robodo.in/products/black-plastic-storage-box-case-holder-for-battery-2x-18650-cell-box-without-cover) ([Robodo](https://robodo.in/products/black-plastic-storage-box-case-holder-for-battery-2x-18650-cell-box-without-cover?utm_source=chatgpt.com)) |
| **Battery BMS** | 2S, 8.4 V, 5 A | **1** | [Robodo](https://robodo.in/products/2s-5a-8-4v-18650-lithium-battery-charger-board-protection-module-battery-management-system-bms) ([Robodo](https://robodo.in/products/2s-5a-8-4v-18650-lithium-battery-charger-board-protection-module-battery-management-system-bms?utm_source=chatgpt.com)) |
| **MPPT/charger** | **CN3722 configured for 2S Li-ion / 8.4 V** | **1** | [Rytronics CN3722](https://www.rytronics.in/product/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module/) ([Rytronics](https://www.rytronics.in/product/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module/?utm_source=chatgpt.com)) |
| **Main monitor** | INA219 | **1** | [Robu](https://robu.in/product/cjmcu-219-ina219-i2c-interface-zero-drift-bi-directional-current-power-supply-monitoring-module/) ([Robu.in](https://robu.in/product-category/current-and-voltage-sensor/?utm_source=chatgpt.com)) |
| **5 V buck** | MP1584EN 3 A module | **1** | [Robu](https://robu.in/product/mini-mp1584-dc-dc-3a-adjustable-buck-module-india/) ([Robu.in](https://robu.in/product/mini-mp1584-dc-dc-3a-adjustable-buck-module-india/?utm_source=chatgpt.com)) |
| **3.3 V buck** | AP63203 module | **1** | [Robu AP63203](https://robu.in/product-category/smartelex-buck-converter-module/) ([Robu.in](https://robu.in/product-category/smartelex-buck-converter-module/?utm_source=chatgpt.com)) |
| **Pi 5 V load switch** | TPS22965-Q1 | **1** | TI part |
| **ADCS/TT&C switches** | TPS22918 | **2–3** | TI part |
| **Solar isolation** | Schottky diodes | **as required by final solar topology** | Local/LCSC |
| **Branch protection** | PTC/fuse | **per output** | Local/LCSC |
| **Deployment** | Logic-level N-MOSFET + burn-wire output | **1** | Local/LCSC |

### Electrical architecture

```
8 × 1 W solar panels
        ↓
solar input / isolation
        ↓
CN3722  →  8.4 V charge control
        ↕
     2S battery
        ↕
   VBAT MAIN BUS
        │
   ┌────┼─────────┐
   ↓    ↓         ↓
  5 V  3.3 V     VBAT
   │    │         │
   ↓    ├─ ADCS   ├─ special loads
  Pi    └─ TT&C   └─ deployment
   │
   ├─ Camera
   ├─ TSL2591
   ├─ VEML6075
   └─ QMC5883L

INA219 → I²C → Raspberry Pi
```

### Battery

**2S1P, 3000 mAh, ~7.2 V nominal, 8.4 V full, ~21.6 Wh.** The selected 30Q is listed at 3000 mAh and 15 A continuous discharge. ([DNA Solutions](https://www.dnatechindia.com/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html?utm_source=chatgpt.com))

### One correction before we draw the schematic

The DNA Tech CN3722 listing is explicitly a **12.6 V/3S** configuration, so **do not order that specific listing blindly for our 2S battery**. We need the **2S/8.4 V-configured CN3722 version**; a current Rytronics listing states the CN3722 can be configured for 2S/8.4 V, 3S/12.6 V, or 4S/16.8 V. ([Rytronics](https://www.rytronics.in/product/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module/?utm_source=chatgpt.com))

With that correction, **we are ready to start the EPS schematic in KiCad**.

# Ki cad desgin

[How much power we need ](Cube%20Sat/How%20much%20power%20we%20need%203bec769d9dd7800693a6e48398417bab.md)

[https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

![WhatsApp Image 2026-08-11 at 4.01.18 PM.jpeg](Cube%20Sat/WhatsApp_Image_2026-08-11_at_4.01.18_PM.jpeg)

![image.png](Cube%20Sat/image%201.png)

![image.png](Cube%20Sat/image%202.png)

### What is physically on the PCB?

| Section | On PCB? |
| --- | --- |
| Solar connector | ✅ |
| Input fuse | ✅ |
| Reverse polarity protection | ✅ |
| TVS protection | ✅ |
| MPPT module socket | ✅ |
| Battery connector | ✅ |
| BMS connector | ✅ |
| Main power bus | ✅ |
| 5V regulator/module socket | ✅ |
| 3.3V regulator/module socket | ✅ |
| Current & voltage sensing | ✅ |
| Load connectors | ✅ |

### What do we buy?

| Component | Buy ready-made? |
| --- | --- |
| MPPT | ✅ Yes |
| 2× Samsung 30Q cells | ✅ |
| 2S battery holder | ✅ |
| 2S BMS | ✅ |
| Solar panel | ✅ |
| Buck converters | ✅ (recommended) |

![image.png](Cube%20Sat/image%203.png)

# Scheamtic desgin

Where each thin will go -    [https://chatgpt.com/s/t_6a8466a96a908191838ba97b2ee025e8](https://chatgpt.com/s/t_6a8466a96a908191838ba97b2ee025e8)

![image.png](Cube%20Sat/image%204.png)

![image.png](Cube%20Sat/image%205.png)

MPPT 

J2.1 → MPPT_IN+
J2.2 → GND
J2.3 → VBUS
J2.4 → GND

VBUS
│
├──► Battery BMS P+
│
├──► 5V buck
│
├──► 3.3V buck
│
└──► power distribution

![image.png](Cube%20Sat/image%206.png)

## 5V buck conv - MP1584

[https://www.dnatechindia.com/modules/dc-dc-buck-boost-step-up-down-modules-buy-india/mp1584_step_down_regulator_module_buy_india.html?utm_source=chatgpt.com](https://www.dnatechindia.com/modules/dc-dc-buck-boost-step-up-down-modules-buy-india/mp1584_step_down_regulator_module_buy_india.html?utm_source=chatgpt.com)

| Module | Input | Output | Purpose |
| --- | --- | --- | --- |
| MP1584 #1 | VBUS | **5 V** | OBC |
| MP1584 #2 | VBUS | **3.3 V** | ADCS / TT&C |

![image.png](Cube%20Sat/image%207.png)

## **POWER MONITORING**. INA21

![image.png](Cube%20Sat/image%208.png)

## Why two capacitors?

They do slightly different jobs:

- **100 µF** → handles larger/slower load changes and provides bulk energy storage.
- **100 nF** → handles much faster high-frequency noise.

![image.png](Cube%20Sat/image%209.png)

# Componet

Yes. Since we've now decided that **CN3722, BMS, buck converters and the current monitor will all be ready-made modules**, I can give you a proper procurement list for the EPS PCB.

One important correction before you order: **do not buy the DNA Tech CN3722 listing blindly.** Its current page describes an 18 V nominal input / 12.6 V output version, so it is not the one I would use for our 2S/8.4 V battery. ([DNA Solutions](https://www.dnatechindia.com/12-volt-mppt-solar-battery-charger-module.html?utm_source=chatgpt.com))

I found a better match: the Xcluma CN3722 module explicitly supports **2S = 8.4 V**, 3S = 12.6 V, and 4S = 16.8 V, accepts up to 25 V input, and is currently listed in stock at ₹457 + GST. ([Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module))

[Xcluma CN3722 2S/3S/4S MPPT module — buy here](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module?utm_source=chatgpt.com)

---

# 1. Our complete EPS procurement list

I'm separating this into **PCB-soldered**, **plug-in modules**, and **external hardware**.

## A. Plug-in modules — buy these

| Qty | Part | What it does | Recommendation |
| --- | --- | --- | --- |
| 1 | **CN3722 MPPT module, configured for 2S/8.4 V** | Solar MPPT + battery charging | **Buy** |
| 1 | **XL4015 5 A buck module** | VBUS → 5 V for Raspberry Pi | **Buy** |
| 1 | **MP1584 buck module** | VBUS → 3.3 V | **Buy** |
| 1 | **INA226 module** | VBUS voltage/current/power monitoring | **Preferred** |
| 1 | **2S 8 A BMS** | Battery protection | **Buy** |

### CN3722

Use the Xcluma one above. Its page explicitly lists 2S 8.4 V operation and 25 V maximum input. ([Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module))

### 5 V buck — change from our earlier MP1584 plan

Because your OBC is **Raspberry Pi 4B**, I do **not** want to use an MP1584 for the 5 V rail.

Raspberry Pi officially recommends **5 V/3 A** for Pi 4B. ([Raspberry Pi](https://www.raspberrypi.com/documentation/installation/installing-images/raspberry-pi.html?utm_source=chatgpt.com))

Use an **XL4015 5 A buck module** instead. DNA Tech currently lists it in stock at ₹90.99 incl. GST. ([DNA Solutions](https://www.dnatechindia.com/xl4015_dc_to_dc_adjustable_converter_module.html?utm_source=chatgpt.com))

[XL4015 5 A buck module — DNA Tech](https://www.dnatechindia.com/xl4015_dc_to_dc_adjustable_converter_module.html?utm_source=chatgpt.com)

Set it to **5.1 V**, not 5.0 V, and verify the voltage with a multimeter before connecting the Pi. Raspberry Pi's documentation specifies a 5.1 V supply requirement and recommends 5 V/3 A at the supply level. ([Raspberry Pi](https://www.raspberrypi.com/documentation/hardware/raspberrypi/power.html?utm_source=chatgpt.com))

### 3.3 V buck

Use the **MP1584** for the 3.3 V rail. It accepts 4.5–28 V and is adjustable down to 0.8 V; Indian listings show it readily available and inexpensive. ([Directronics](https://directronics.in/product/mini-mp1584-dc-dc-3a-adjustable-buck-module?utm_source=chatgpt.com))

[MP1584 3 A buck module — Directronics](https://directronics.in/product/mini-mp1584-dc-dc-3a-adjustable-buck-module?utm_source=chatgpt.com)

### BMS

Use a **2S 8 A Li-ion BMS with B+, BM, B−, P+, P−**.

A current Indian option is DIY Cart's 2S 8 A board at ₹175, explicitly specifying 7.4/8.4 V and the required five terminals. ([Diycart](https://www.diycart.in/product/2s-8a-7-4v-8-4v-18650-li-po-li-ion-lithium-battery-protection-board-bms-circuit-module/?utm_source=chatgpt.com))

[2S 8 A 8.4 V BMS — DIY Cart](https://www.diycart.in/product/2s-8a-7-4v-8-4v-18650-li-po-li-ion-lithium-battery-protection-board-bms-circuit-module/?utm_source=chatgpt.com)

The older HX-2S-JH10 listing at DNA Tech is currently **out of stock**, so don't use that one for the order. ([DNA Solutions](https://www.dnatechindia.com/lithium-ion-battery-protection-HX-2S-JH10-BMS-module-board.html?utm_source=chatgpt.com))

### Current/voltage monitoring

I'd actually upgrade our earlier INA219 choice to **INA226** for the EPS because it gives us more headroom than the common INA219 modules.

A low-cost INA226 module is listed by ChipTronicX at ₹109 incl. GST with stock shown, and INA226 supports I²C power monitoring. ([ChipTronicX (EmbeTronicX)](https://chiptronicx.com/product/ina226-dc-voltage-and-current-sensor-power-monitoring-module/?utm_source=chatgpt.com))

[INA226 power monitoring module — ChipTronicX](https://chiptronicx.com/product/ina226-dc-voltage-and-current-sensor-power-monitoring-module/?utm_source=chatgpt.com)

**Backup:** INA219 is currently available from DNA Tech at ₹133.34 and supports high-side voltage/current monitoring up to 26 V; its common 0.1 Ω shunt version is around ±3.2 A, so I prefer INA226 for our bus. ([DNA Solutions](https://www.dnatechindia.com/current-voltage-sensor-buy-online-india/ina-219-current-sensor-module-buy-india.html?utm_source=chatgpt.com))

[INA219 module — DNA Tech](https://www.dnatechindia.com/current-voltage-sensor-buy-online-india/ina-219-current-sensor-module-buy-india.html?utm_source=chatgpt.com)

---

# 2. Components actually soldered onto our custom EPS PCB

These are the components that **we will place in KiCad and solder onto the bare board**.

## Solar input + protection

| Ref | Component | Qty | Initial selection |
| --- | --- | --- | --- |
| J1 | Solar connector | 1 | 2-pin locking connector |
| F1 | Solar input protection | 1 | **TBD after solar panel** |
| Q1 | P-channel MOSFET | 1 | IRF4905 |
| R1 | Gate pull-down | 1 | 100 kΩ |
| D1 | TVS diode | 1 | **TBD after solar panel** |
| C1 | Bulk input capacitor | 1 | 100 µF, ≥25 V |
| C2 | Ceramic input capacitor | 1 | 100 nF, ≥50 V |
| J2 | CN3722 interface | 1 | 4-pin |

The IRF4905 is a very easy-to-source through-hole P-MOSFET: 55 V, 74 A, and currently listed in stock by DNA Tech. ([DNA Solutions](https://www.dnatechindia.com/irf-4905-p-channel-power-mosfet-buy-india.html?utm_source=chatgpt.com))

[IRF4905 P-channel MOSFET — DNA Tech](https://www.dnatechindia.com/irf-4905-p-channel-power-mosfet-buy-india.html?utm_source=chatgpt.com)

**Do not buy F1/D1 yet.** Our solar array has not been finalized, and those two ratings should depend on the final panel's voltage/current.

For reference, DNA currently has 30 V/3 A resettable PPTC fuses such as RUEF300, which we could use for some branches. ([DNA Solutions](https://www.dnatechindia.com/ruef300-30v-3amp-tyco-raychem-pptc-resettable-fuse-buy-in-india.html?utm_source=chatgpt.com))

[RUEF300 3 A resettable fuse — DNA Tech](https://www.dnatechindia.com/ruef300-30v-3amp-tyco-raychem-pptc-resettable-fuse-buy-in-india.html?utm_source=chatgpt.com)

---

# 3. Battery section

Our PCB does **not** carry the cells themselves.

It gets:

### J3 — BMS connector

```
1 → BATT+
2 → BATT_MID
3 → BATT-
4 → VBUS
5 → GND
```

### J4 — battery pack connector

```
1 → BATT+
2 → BATT_MID
3 → BATT-
```

### Battery

**2 × Samsung INR18650-30Q**

2S1P:

```
7.4 V nominal
8.4 V full
3000 mAh
```

The 30Q is the cell we've been discussing.

### [Samsung INR18650-30Q 3000mAh](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹613.21*

### [Samsung INR18650-30Q 3000mAh — 2 pack](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹549*

For the physical holder, **don't order the 2-cell 2-wire Robodo holder yet**. Our BMS needs the midpoint between the two cells. The easiest solution is **two separate 1-cell holders** and wire them in series, giving us B+, BM and B−. A suitable single-cell holder with wire is currently in stock at Probots. ([Main Website](https://probots.co.in/1-x-18650-lithium-ion-battery-holder-socket-with-wire.html?utm_source=chatgpt.com))

[Single 18650 holder with wire — Probots](https://probots.co.in/1-x-18650-lithium-ion-battery-holder-socket-with-wire.html?utm_source=chatgpt.com)

Buy **2 ×**.

---

# 4. 5 V section

Our final choice:

```
VBUS_DIST
    │
   F2
    │
XL4015 module
    │
   +5V
    │
Raspberry Pi 4B
```

On our PCB:

| Ref | Component | Qty |
| --- | --- | --- |
| F2 | 3 A protection device | 1 |
| J5 | 4-pin buck module connector | 1 |
| C3 | 100 µF ≥10 V | 1 |
| C4 | 100 nF ≥16 V | 1 |
| J6 | 4-pin OBC connector | 1 |

The Raspberry Pi 4B officially needs 5 V/3 A, which is why the XL4015 is replacing the earlier MP1584 choice for this branch. ([Raspberry Pi](https://www.raspberrypi.com/documentation/installation/installing-images/raspberry-pi.html?utm_source=chatgpt.com))

---

# 5. 3.3 V section

```
VBUS_DIST
    │
   F3
    │
MP1584 module
    │
   +3V3
   ├──── ADCS
   └──── TT&C
```

PCB components:

| Ref | Component | Qty |
| --- | --- | --- |
| F3 | 1 A protection device | 1 |
| J7 | 4-pin buck module connector | 1 |
| C5 | 100 µF ≥10 V | 1 |
| C6 | 100 nF ≥16 V | 1 |
| J8 | ADCS connector | 1 |
| J9 | TT&C connector | 1 |

---

# 6. AUX

```
VBUS_DIST
    │
   F4
    │
   J10
    │
   GND
```

PCB:

| Ref | Component | Qty |
| --- | --- | --- |
| F4 | 1 A protection device | 1 |
| J10 | 2-pin AUX connector | 1 |

---

# 7. Monitoring

We're changing our schematic module name from `INA219_MODULE` to:

**`INA226_MODULE`**

because that's the better choice for our bus monitoring.

J11:

```
1 → VBUS
2 → VBUS_DIST
3 → +3V3
4 → GND
5 → SDA
6 → SCL
```

PCB:

| Ref | Component | Qty |
| --- | --- | --- |
| J11 | 6-pin INA226 module connector | 1 |
| R2 | 4.7 kΩ | 1 |
| R3 | 4.7 kΩ | 1 |
| TP1 | VBUS test point | 1 |
| TP2 | +5V test point | 1 |
| TP3 | +3V3 test point | 1 |
| TP4 | GND test point | 1 |

The R2/R3 pull-ups are **provisional**; when we receive the exact INA226 module, we'll check whether it already contains pull-ups.

---

# 8. Status LEDs

Add these to the PCB:

| Ref | LED | Resistor |
| --- | --- | --- |
| D2 | VBUS_STATUS | R4 = 1 kΩ |
| D3 | 5V_STATUS | R5 = 1 kΩ |
| D4 | 3V3_STATUS | R6 = 1 kΩ |

Circuit:

```
VBUS_DIST ── R4 1k ── D2 ── GND

+5V ──────── R5 1k ── D3 ── GND

+3V3 ─────── R6 1k ── D4 ── GND
```

For KiCad search:

**`LED` → `Device:LED`**

Use ordinary 3 mm or 5 mm LEDs; no special module is needed.

---

# 9. Capacitors

So the complete capacitor list is:

| Ref | Value | Voltage |
| --- | --- | --- |
| C1 | 100 µF | ≥25 V |
| C2 | 100 nF | ≥50 V |
| C3 | 100 µF | ≥10 V |
| C4 | 100 nF | ≥16 V |
| C5 | 100 µF | ≥10 V |
| C6 | 100 nF | ≥16 V |

I also want:

| Ref | Value | Purpose |
| --- | --- | --- |
| C7 | 220 µF | Main VBUS bulk |
| C8 | 100 nF | Main VBUS HF decoupling |

Both:

```
VBUS → capacitor → GND
```

---

# 10. Resistors

Our complete resistor list currently is:

| Ref | Value | Purpose |
| --- | --- | --- |
| R1 | 100 kΩ | Q1 gate pull-down |
| R2 | 4.7 kΩ | I²C SDA pull-up |
| R3 | 4.7 kΩ | I²C SCL pull-up |
| R4 | 1 kΩ | VBUS LED |
| R5 | 1 kΩ | 5 V LED |
| R6 | 1 kΩ | 3.3 V LED |

For hand soldering, I recommend **0805 SMD** rather than 0603.

---

# 11. Connectors

For the main power interfaces, I recommend **JST-VH 3.96 mm** because they're locking, through-hole and rated around 10 A, which is very comfortable for this ground prototype. JST's official India information lists the VH series at 3.96 mm pitch, 10 A, THT, with 2–11 circuits. ([JST](https://www.jst-india.com/productSeries.php?pid=11893&utm_source=chatgpt.com))

For example, the 2-pin VH header is currently available from Probots. ([Main Website](https://probots.co.in/2-pin-jst-vh-male-connector-3-96mm.html?utm_source=chatgpt.com))

[2-pin JST-VH header — Probots](https://probots.co.in/2-pin-jst-vh-male-connector-3-96mm.html?utm_source=chatgpt.com)

A 3-pin and 4-pin version are also available. ([Main Website](https://probots.co.in/3-pin-jst-vh-male-connector-3-96mm.html?utm_source=chatgpt.com))

For the **module sockets and I²C**, we can use standard 2.54 mm female headers instead of spending on VH everywhere.

---

# 12. What I would order NOW

### Definitely order

**Modules**

- 1 × 2S-capable CN3722 module
- 1 × XL4015 5 V buck
- 1 × MP1584 3.3 V buck
- 1 × INA226 module
- 1 × 2S 8 A BMS

**Battery**

- 2 × Samsung 30Q
- 2 × single-cell 18650 holders

**Basic components**

- 1 × IRF4905
- 1 × 100 µF / 25 V electrolytic
- 1 × 100 µF / 25 V electrolytic spare
- 2 × 100 nF / 50 V
- 2 × 100 µF / 10–25 V
- 2 × 100 nF
- 1 × 220 µF / 16–25 V
- 1 × 100 nF
- 1 × 100 kΩ
- 2 × 4.7 kΩ
- 3 × 1 kΩ
- 3 × LEDs
- 4 × test points

**Connectors**

- 2-pin: J1/J8/J9/J10 as required
- 3-pin: J4
- 4-pin: J2/J5/J7
- 5-pin: J3
- 4-pin: J6
- 6-pin: J11
- matching mating connectors/wire housings for the external boards

### DON'T order yet

**F1 and D1.**

Those depend on the final solar panel's **Voc and maximum current**. The CN3722 module we selected accepts up to 25 V input, so our solar array must be chosen accordingly. ([Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module))

Also, **don't order the PCB yet.** We still need to verify the physical dimensions/pin spacing of the exact CN3722, BMS, XL4015, MP1584 and INA226 boards so the KiCad footprints match the actual hardware.

---

## One important change to the KiCad schematic

Before we continue, change:

**`J11 INA219_MODULE` → `J11 INA226_MODULE`**

The pin labels can stay:

```
VBUS
VBUS_DIST
+3V3
GND
SDA
SCL
```

And change **J5's value** to:

**`XL4015_5V_MODULE`**

Change **J7's value** to:

**`MP1584_3V3_MODULE`**

That way the schematic now matches what we're actually going to buy.

The next stage should be **finalize the exact connector parts/footprints and exact module board dimensions**, because that is what determines whether the PCB we fabricate will physically accept all these plug-in modules.

# Final list

Yes. Let’s **freeze a practical ground-model BOM now** and stop changing the architecture. I did a fresh check of the currently available parts, and I would make a couple of changes to our previous choices before you buy anything.

## 🔒 Final ground-model EPS architecture

```
4× SOLAR PANELS
       │
       ▼
 SOLAR ARRAY
(series/parallel TBD from panel specs)
       │
       ▼
 J1 SOLAR INPUT
       │
       ▼
 F1 INPUT PROTECTION
       │
       ▼
 Q1 REVERSE POLARITY
       │
       ▼
 TVS + INPUT CAPS
       │
       ▼
 CN3722 MPPT MODULE
       │
       ├──────────────► Battery charging
       │
       ▼
     VBUS
       │
     INA226
       │
   VBUS_DIST
       │
 ┌─────┼──────────┐
 │     │          │
 F2    F3         F4
 │     │          │
 5V   3.3V       AUX
 │     │
 Pi4   ADCS/TT&C

Battery:
2× Samsung 30Q → 2S BMS → VBUS
```

The CN3722 module we found explicitly supports **2S Li-ion / 8.4 V charging**, 18 V nominal solar input, and 3 A maximum charging current; the currently listed Xcluma version is 31 × 45 mm. ([Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module?utm_source=chatgpt.com))

One caveat remains: **CN3722 is a charger/MPPT module rather than a dedicated spacecraft power-path controller**, so our common-bus arrangement is appropriate as a ground demonstration, but we should describe it honestly as a prototype implementation rather than a flight-qualified EPS power-path design. The module exposes `IN+`, `IN−`, `BAT+`, and `BAT−`. ([Xcluma](https://www.xcluma.com/cn3722-3a-mppt-solar-panel-controller-7-4v-8-4v-12v-2s-3s-li-ion-lithium-18v-input?utm_source=chatgpt.com))

---

# 1. Plug-in modules we will buy

### MPPT — 1×

**CN3722 2S/3S/4S MPPT module**

Use this particular version, not an unspecified "12 V CN3722" listing.

### [CN3722 2S/3S/4S MPPT Module](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹457*

The Xcluma listing explicitly says **2S = 8.4 V**, 3S = 12.6 V, 4S = 16.8 V and 25–28 V maximum input depending on the stated spec. ([Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module?utm_source=chatgpt.com))

[Buy the CN3722 module from Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module?utm_source=chatgpt.com)

### 5 V converter — **1× MP2338 5 V / 3 A**

I am changing this from the XL4015.

The reason is important: the XL4015 listing I found specifies an **8 V minimum input**, while our 2S battery bus can be down around 6–8 V. ([DNA Solutions](https://www.dnatechindia.com/xl4015_dc_to_dc_adjustable_converter_module.html?utm_source=chatgpt.com))

The MP2338 module accepts **4.5–28 V** and gives a fixed 5 V output up to 3 A, so it is much better suited to our 2S bus. ([7Semi](https://7semi.com/5v-3a-buck-converter-breakout-mp2338/?setCurrencyId=1&utm_source=chatgpt.com))

### [MP1584 5V Buck Module](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹49*

**However:** the product UI result above is MP1584, not the MP2338. For the actual design, I recommend the **MP2338 5 V / 3 A module** from 7Semi:

[7Semi MP2338 5 V / 3 A module](https://7semi.com/5v-3a-buck-converter-breakout-mp2338/?utm_source=chatgpt.com)

It is currently listed as shipping from their Mumbai warehouse, although only limited stock was shown when checked. ([7Semi](https://7semi.com/5v-3a-buck-converter-breakout-mp2338/?setCurrencyId=1&utm_source=chatgpt.com))

### 3.3 V converter — **1× MP1584 adjustable buck**

This one is fine because 3.3 V leaves plenty of headroom from a 2S bus.

The MP1584 module accepts about **4.5–28 V** and is readily available in India. ([Indian Robo Store](https://indianrobostore.com/product/mini-mp1584-dc-dc-step-down-45-to-28v-3a-adjustable-buck-module?utm_source=chatgpt.com))

### [MP1584EN 3A Buck Module](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹45.40*

### Battery protection — **1× 2S 8.4 V BMS**

Use a module with:

```
B+
BM
B-
P+
P-
```

The 2S BMS listing I checked explicitly provides those connections. ([Rytronics.in](https://www.rytronics.in/product/2s-8-4v-bms-18650-lithium-battery-protection-plate/?utm_source=chatgpt.com))

### [2S 8A Li-ion BMS](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹69*

### Power monitor — **1× INA226**

We'll use this instead of INA219.

INA226 supports up to **36 V bus voltage**, I²C, and bidirectional current/power monitoring; TI's datasheet also specifies the need for proper shunt/Kelvin layout. ([Texas Instruments](https://www.ti.com/lit/ds/symlink/ina226.pdf?utm_source=chatgpt.com))

### [INA226 I²C Power Monitor Module](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹129.56*

A low-cost Indian listing is also available from Techtonics at ₹120 and showed stock. ([Techtonics](https://techtonics.in/?add-to-cart=4845&utm_source=chatgpt.com))

[INA226 module — Techtonics India](https://techtonics.in/?add-to-cart=4845&utm_source=chatgpt.com)

---

# 2. Battery

### 2 × Samsung INR18650-30Q

Your choice is fine for the ground model.

### [Samsung INR18650-30Q 3000mAh](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹613.21*

Use:

```
2S1P
7.4 V nominal
8.4 V full
3 Ah
```

**Do not solder the cells directly to the PCB.**

Use a battery connection that provides:

```
B+
BM
B-
```

because the BMS needs the cell midpoint.

Your earlier 2-cell holder with only two output wires is therefore **not suitable as-is**.

I recommend two separate 1-cell holders for the ground model, wired as:

```
Cell 1 +
   │
 BATT_MID
   │
Cell 2 -
```

with separate B+ and B− endpoints.

---

# 3. Components soldered directly onto our EPS PCB

## Solar input/protection

| Ref | Part | Qty | Final choice |
| --- | --- | --- | --- |
| J1 | Solar input connector | 1 | 2-pin locking connector |
| F1 | Solar fuse/PPTC | 1 | **Depends on final 4-panel array** |
| Q1 | P-channel MOSFET | 1 | **IRF4905, TO-220** |
| R1 | Gate pull-down | 1 | **100 kΩ** |
| D1 | Input TVS | 1 | **Depends on final solar Voc** |
| D5 | Gate-source zener | 1 | **12 V 1N4742A** |
| C1 | Bulk input capacitor | 1 | **100 µF / 25 V** |
| C2 | Ceramic input capacitor | 1 | **100 nF / 50 V** |
| J2 | MPPT interface | 1 | 4-pin header/interface |

The IRF4905 is a 55 V P-channel MOSFET in TO-220, which is easy to hand-solder. ([YouTube](https://www.youtube.com/watch?v=57ruE9MTIMk&utm_source=chatgpt.com))

The **12 V gate-source zener is a new addition I want us to make**. A 1N4742A is a 12 V, 1 W through-hole zener and is readily available from Mouser India. ([Mouser Electronics](https://www.mouser.in/en/ProductDetail/onsemi/1N4742A?qs=SSucg2PyLi71ahupZUxJzg%3D%3D&utm_source=chatgpt.com))

### Add D5 like this:

```
Q1 SOURCE ────────┐
                  │
                D5 12V
                  │
Q1 GATE ──────────┘
```

Cathode toward **source**, anode toward **gate**.

That protects the MOSFET's ±20 V gate rating when the solar input gets high.

---

# 4. MPPT interface

Your J2 becomes:

| Pin | Net |
| --- | --- |
| 1 | `MPPT_IN+` |
| 2 | `GND` |
| 3 | `VBUS` |
| 4 | `GND` |

But **before PCB footprint assignment**, we will verify that this matches the exact CN3722 board you buy. The module itself specifies `IN+`, `IN−`, `BAT+`, `BAT−`. ([Xcluma](https://www.xcluma.com/cn3722-3a-mppt-solar-panel-controller-7-4v-8-4v-12v-2s-3s-li-ion-lithium-18v-input?utm_source=chatgpt.com))

---

# 5. Battery/BMS interface

### J3

```
1 → BATT+
2 → BATT_MID
3 → BATT-
4 → VBUS
5 → GND
```

### J4

```
1 → BATT+
2 → BATT_MID
3 → BATT-
```

That part of your schematic is staying.

---

# 6. Main VBUS

Add these two capacitors now:

| Ref | Value | Rating |
| --- | --- | --- |
| C7 | **220 µF** | ≥16 V |
| C8 | **100 nF** | ≥25 V |

Both:

```
VBUS → capacitor → GND
```

Put them physically near the **VBUS / INA226 entry area** on the eventual PCB.

---

# 7. 5 V branch

Use:

**MP2338 fixed 5 V / 3 A module**

The PCB side remains:

```
VBUS_DIST
    │
   F2
    │
J5
    │
   +5V
    │
J6
    │
Pi 4B
```

### PCB components

| Ref | Part | Qty |
| --- | --- | --- |
| F2 | **4 A PPTC** | 1 |
| J5 | 4-pin module connector | 1 |
| C3 | 100 µF / 10 V | 1 |
| C4 | 100 nF / 16 V | 1 |
| J6 | 4-pin OBC connector | 1 |

I'm choosing a **4 A PPTC** rather than 3 A because the Pi's supply specification is around 5 V / 3 A and we don't want the protection device to become the limiting factor during transient loads. The RUEF400 is a 30 V, 4 A hold-current, 8 A trip-current radial PPTC. ([DigiKey](https://www.digikey.in/en/products/detail/littelfuse-inc/RUEF400/5015918?utm_source=chatgpt.com))

---

# 8. 3.3 V branch

Use:

**MP1584**

```
VBUS_DIST
    │
   F3
    │
J7 MP1584
    │
   +3V3
   ├──── J8 ADCS
   └──── J9 TT&C
```

### Components

| Ref | Part | Qty |
| --- | --- | --- |
| F3 | **1.85 A PPTC** | 1 |
| J7 | 4-pin module connector | 1 |
| C5 | 100 µF / 10 V | 1 |
| C6 | 100 nF / 16 V | 1 |
| J8 | 2-pin ADCS connector | 1 |
| J9 | 2-pin TT&C connector | 1 |

I would use a ~1.85 A hold-current PPTC for this branch rather than 3 A because our expected ADCS + TT&C ground-model current should be far below that and it provides better fault isolation.

---

# 9. AUX

```
VBUS_DIST
    │
   F4
    │
J10 AUX
```

Use:

**F4 = 1 A PPTC**

No need for a large current rating on the first prototype.

---

# 10. INA226 monitoring

J11:

```
1 → VBUS
2 → VBUS_DIST
3 → +3V3
4 → GND
5 → SDA
6 → SCL
```

And:

```
R2 = 4.7 kΩ → +3V3 / SDA
R3 = 4.7 kΩ → +3V3 / SCL
```

Keep the pull-ups in the schematic for now; when we have the actual module in hand, check whether its board already includes pull-ups.

### Very important PCB rule

The INA226 module must physically sit in this path:

```
VBUS
  │
  ▼
INA226 IN+
      [shunt]
INA226 IN-
  │
  ▼
VBUS_DIST
```

Don't simply place it beside the bus.

---

# 11. Test points

Keep:

```
TP1 → VBUS
TP2 → +5V
TP3 → +3V3
TP4 → GND
```

These are excellent for the ground prototype.

---

# 12. Status LEDs

Add:

```
D2 = VBUS_STATUS
D3 = 5V_STATUS
D4 = 3V3_STATUS

R4 = 1k
R5 = 1k
R6 = 1k
```

Circuits:

```
VBUS_DIST ─ R4 ─ D2 ─ GND
+5V       ─ R5 ─ D3 ─ GND
+3V3      ─ R6 ─ D4 ─ GND
```

Use ordinary `Device:LED` symbols.

---

# 13. The two parts I am deliberately NOT finalizing yet

### F1

Do **not** order F1 until the four solar panels are selected.

### D1

Do **not** order D1 until we know the panel's maximum open-circuit voltage.

This isn't me leaving the design unfinished; those two parts **depend on the solar-array electrical specifications**.

The CN3722 module's input rating means the final combined solar array must also remain within its input range. ([Xcluma](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module?utm_source=chatgpt.com))

---

# 14. Final PCB BOM structure

So the bare PCB will contain:

**Protection:** Q1, R1, D1, D5, C1, C2, F1–F4.

**Interfaces:** J1–J11.

**Power filtering:** C3–C8.

**Monitoring:** INA226 module interface + R2/R3.

**Indicators:** D2–D4 + R4–R6.

**Test:** TP1–TP4.

And these are the plug-in/external items:

**CN3722, MP2338 5 V, MP1584 3.3 V, INA226, 2S BMS, two 30Q cells, battery holder/pack, four solar panels, Raspberry Pi 4B, ADCS and TT&C.**

---

## 🛒 What I would order now

### [CN3722 2S MPPT module](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹457*

### [MP1584 3.3V buck module](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹45.40*

### [INA226 power monitor](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹129.56*

### [2S 8A BMS](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹69*

### [Samsung 30Q 18650](https://chatgpt.com/c/6a8455df-0d24-83ee-9888-d00fcdc8d270)

*₹613.21*

Plus:

[MP2338 5 V / 3 A module — 7Semi](https://7semi.com/5v-3a-buck-converter-breakout-mp2338/?utm_source=chatgpt.com)

[4 A RUEF400 PPTC — DigiKey India](https://www.digikey.in/en/products/detail/littelfuse-inc/RUEF400/5015918?utm_source=chatgpt.com)

[12 V 1N4742A zener — Mouser India](https://www.mouser.in/en/ProductDetail/onsemi/1N4742A?utm_source=chatgpt.com)

[2S BMS with B+/BM/B-/P+/P− — Rytronics](https://www.rytronics.in/product/2s-8-4v-bms-18650-lithium-battery-protection-plate/?utm_source=chatgpt.com)

---

## 🔴 One thing I want us to do before you place the PCB order

**Do not order the PCB yet.**

The next stage is now very concrete:

**lock these exact modules → measure/verify their dimensions and pin spacing → update J2/J3/J5/J7/J11 footprints → finish ERC → assign all remaining footprints → PCB layout.**

And because the **4 solar-panel electrical specs are still unknown**, we should also finalize the panel arrangement before choosing F1 and D1.

That is the last major dependency before the design can genuinely be called **fabrication-ready**.

![image.png](Cube%20Sat/image%2010.png)

Each componet working on  schematic - [https://chatgpt.com/s/t_6a8f355032308191a417e9efe5def6d9](https://chatgpt.com/s/t_6a8f355032308191a417e9efe5def6d9)

# Almost done

### Main power

**1.5 mm**

### 3.3 V / AUX

**1.0 mm**

### SDA / SCL

**0.25–0.30 mm**

75 and 4.5 mm

Hole dim 4mm

[12:24 AM, 9/23/2026] Abhijit Dalal: share any small pieces of information related to EPS here until it get finalized.
[10:29 PM, 9/24/2026] Abhijit Dalal: On this Saturday, we will have a meeting to discuss the progress and where things stand what is the best time?
[11:12 PM, 9/24/2026] ~Sameer: On this Saturday, we will have a meeting to discuss the progress and where things stand what is the best time?
Afternoon maybe?
[4:35 PM, 9/25/2026] Krish Sitafale: Afternoon maybe?
ya afternoon works
[4:05 PM, 9/26/2026] Abhijit Dalal: ya afternoon works
6 pm?
[4:16 PM, 9/26/2026] Abhijit Dalal: Know how the PCB will work and the circuit design. @~Sameer @Krish Sitafale
[https://chatgpt.com/share/6a8fcb44-8ea8-83e8-865b-377963648365](https://chatgpt.com/share/6a8fcb44-8ea8-83e8-865b-377963648365)
[4:17 PM, 9/26/2026] ~Sameer: 6 pm?
Can do👍🏻