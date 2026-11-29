# Final EPS Desgin

![WhatsApp Image 2026-08-11 at 4.01.18 PM.jpeg](WhatsApp_Image_2026-08-11_at_4.01.18_PM.jpeg)

- TT&C STM32 + RF chain: ~264mW + ~40-400mW
- ADCS STM32 + sensors: ~307mW baseline
- Payload sensors: ~15mW (tiny, camera is the only big draw and it's 5V from RPi directly)

![image.png](Final%20EPS%20Desgin/image.png)

![image.png](Final%20EPS%20Desgin/image%201.png)

![image.png](Final%20EPS%20Desgin/image%202.png)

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

## Why two capacitors?

They do slightly different jobs:

- **100 µF** → handles larger/slower load changes and provides bulk energy storage.
- **100 nF** → handles much faster high-frequency noise.

# Componets List (Final)

### Final BOM

# CubeSat EPS — Final BOM & Purchase Decisions

**Last reconciled:** 11 October 2026 · **Design source:** latest supplied KiCad schematic/PCB dated 7 October 2026, checked against the Notion-derived notes and WhatsApp export. This is a **ground-model prototype**, not a flight-qualified EPS.

## 1. Power target and architecture

- **Load:** ~6 W normal, up to ~8.5 W peak. At 7.4 V, this is ~0.9 A normal and ~1.3 A peak before conversion losses.
- **Battery:** 2 × Samsung INR18650-30Q in **2S1P**: 7.4 V nominal, 8.4 V full, 3 Ah (not 6 Ah), ~22.2 Wh nominal. Approximate usable runtime at 85% usable energy: **~3.1 h at 6 W** or **~2.2 h at 8.5 W**; actual results depend on converter efficiency, cutoff, temperature and battery condition.
- **Solar target:** total 20 W; array Vmp near 18 V; aim for Voc ≤22 V and Isc around 1.2 A for the single-panel option. Recheck cold-weather Voc and the exact charger module's maximum input before connecting.
- **Power path as designed:** solar input → fuse/reverse-polarity protection/TVS/capacitor → CN3722 MPPT charger → 2S battery/BMS and VBUS → INA226 in series → distribution → 5 V (Pi/camera), 3.3 V (ADCS/TT&C), AUX. The pyro/burn-wire output is a separate switched load.
- **Architecture caveat:** CN3722 is a solar charger/MPPT module, not a dedicated solar-load power-path controller. This common-bus arrangement is acceptable for a ground demo once wiring is confirmed, but it does not by itself guarantee “solar powers the load first, surplus charges the battery.”

**Status key:** **HOLD** = do not order for this PCB until the listed design check is resolved. **Candidate** = link is useful, but confirm stock, package/pinout and specs at checkout. Prices/stock can change.

## 2. Consolidated BOM and links

### External modules and battery

| Item / design ref. | Qty. | Selection / actual purchase link | Status / important note |
| --- | --- | --- | --- |
| Solar array | **1 × 20 W** *or* **4 × 5 W** | [18 V, 20 W panel — Circuit Electronics](https://circuit-electronics.com/product/solar-panel-18v-20w-450mmx350mmx17mm/) | **HOLD for mechanical fit.** Listed Vmp 18 V, Voc 21.96 V, Isc 1.16 A, but 450 × 350 mm; far too large if the earlier ≤100 mm wing-width limit still applies. Compact alternative: four 5 W panels in **2S2P** only if each panel's real Vmp is near 9 V and Voc/Isc and size are confirmed. Do not buy the old 1 W panels; they do not meet 20 W. |
| U3 — CN3722 2S MPPT/charger | 1 | [Xcluma CN3722 2S/3S lithium charger module](https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module) | **HOLD.** Listing describes 2S/8.4 V operation and up to 25 V input but does not clearly confirm charge-current rating. Ask seller to confirm true 2S Li-ion/8.4 V configuration, ≥2 A charge capability, maximum input and pinout. The explicit [3 A, 18 V-input version](https://www.xcluma.com/cn3722-3a-mppt-solar-panel-controller-7-4v-8-4v-12v-2s-3s-li-ion-lithium-18v-input) has been listed out of stock. |
| Battery cells | 2 | [Samsung INR18650-30Q, 3000 mAh — DNA Solutions](https://www.dnatechindia.com/battery_holder/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html) · [Batteryworks alternate](https://batteryworks.in/products/samsung-inr18650-30q-3-6v-3000mah-li-ion-battery) | **Candidate.** Stock/price may not cover two cells at once. Confirm authenticity, matching batch and return/warranty terms; avoid unverified unusually cheap cells. A prebuilt 2-wire 7.4 V pack is not a direct substitute because the BMS needs the cell midpoint. |
| Single-cell 18650 holder with wires | 2 | [Probots holder](https://probots.co.in/1-x-18650-lithium-ion-battery-holder-socket-with-wire.html) | **Candidate.** Wire the two holders in series and bring out **BATT+, BATT_MID, BATT−**. Keep cells external to the PCB. |
| 2S BMS, 8.4 V | 1 | [Robodo 2S 5 A BMS](https://robodo.in/products/2s-5a-8-4v-18650-lithium-battery-charger-board-protection-module-battery-management-system-bms) | **HOLD until pyro current is measured.** Board lists B+, MB/BM, B−, P+, P−; continuous rating 5 A. Measure burn-wire resistance and pulse current/duration before confirming BMS and pyro protection ratings. |
| U1 — 5 V converter for Pi/camera | 1 | [7Semi MP2338 fixed 5 V / 3 A module](https://7semi.com/5v-3a-buck-converter-breakout-mp2338/) | **HOLD for low-battery test and footprint change.** Specified 4.5–28 V input; stock was limited when checked. It is a buck, not buck-boost: verify a regulated 5 V under Pi load from the *lowest intended battery voltage* before choosing it. The current schematic's XL4015 module footprint/value must not be assumed to fit it. |
| U2 — 3.3 V converter | 1 | [Robu MP1584 adjustable buck module](https://stg.robu.in/product/mini-mp1584-dc-dc-adjustable-buck-module-3a/?add-to-cart=31179) | **Candidate.** 4.5–28 V input; 1.8 A typical, 3 A maximum. Set to 3.3 V and verify using a multimeter before connecting loads. Confirm physical dimensions against the custom PCB footprint. |
| J2 - INA226 monitor module | 1 | [Techtonics INA226 module](https://techtonics.in/product/ina226-i2c-voltage-current-and-power-monitor-module/) | **Candidate / check stock.** Verify module pinout and shunt current rating. Install electrically **in series** between VBUS and VBUS_DIST; placing it beside the bus will not measure bus current. INA219 is the older superseded option—do not buy both. |

### Components on the custom PCB (latest supplied KiCad refs.)

| Ref. / function | Qty. | Value / purchase link | Status / note |
| --- | --- | --- | --- |
| Q1 — solar reverse-polarity P-MOSFET | 1 | IRF4905PBF, TO-220 — [Robu](https://robu.in/product/irf4905pbf-infineon-technologies-55v-74a-0-02%25cf%258910v38a-200w-1-piece-p-channel-to-220ab-mosfets-rohs/) | **Candidate.** TO-220 fits the intended through-hole package; check actual lead order/orientation against the footprint. |
| Q3 — burn-wire N-MOSFET | 1 | IRLZ44N, TO-220 | **HOLD.** Present in latest schematic. Confirm it is adequately enhanced from the actual GPIO drive voltage (if 3.3 V, verify RDS(on) at that voltage or select a logic-level MOSFET specified at 2.5/3.3 V). Choose protection only after measuring the burn-wire load. |
| D1 — input TVS | 1 | **Unselected** | **HOLD.** Current footprint is SOD-123. Select standoff/clamp voltage and package based on the finalized array Voc and charger input limit. Do **not** reuse the 5 V SMAJ5.0A link from the chat; it is not suitable for an ~18 V solar input. |
| D5 — Q1 gate-source zener | 1 | 12 V zener; [1N4742A reference](https://www.mouser.in/en/ProductDetail/onsemi/1N4742A?qs=SSucg2PyLi71ahupZUxJzg%3D%3D) | **HOLD — footprint mismatch.** 1N4742A is through-hole DO-41; schematic footprint is SMA. Either change footprint to match the chosen part or choose a genuine SMA zener. If using the proposed clamp, cathode goes to Q1 source and anode to gate. |
| D6 — Schottky diode | 1 | SS34, nominal 3 A / 40 V — [KTRON listing](https://www.ktron.in/product/ss34-3a-40v-schottky-diode/) | **HOLD for package/role check.** Schematic uses SMA; some SS34 listings are SMB. Verify package drawing and what this diode does in the final circuit before ordering. Add per-string diodes only if the confirmed parallel-array design calls for them. |
| C1 — solar input bulk | 1 | 100 µF, preferably ≥35 V; [100 µF / 35 V D-case example](https://robu.in/product/100uf-35v-10-d-case-chip-tantalum-capacitorsmd-avx/) | **HOLD — footprint mismatch.** Current schematic has an 0805 footprint, which is not suitable for this 100 µF/voltage combination. Select the actual capacitor first and update its footprint. Check capacitor polarity/type. |
| C3, C5 — bus/output bulk | 2 | 100 µF, at least 10–16 V as appropriate to the rail | **HOLD — footprint mismatch.** These are also assigned 0805 footprints in KiCad; choose real parts that fit and update footprints. |
| C2, C4, C6 — ceramic decoupling | 3 | 100 nF, 50 V, 0805 — [KTRON](https://www.ktron.in/product/100nf-50v-ceramic-capacitor-smd-0805/) | **Candidate.** Current 0805 footprint matches. |
| R1 / R2–R3 / R4 / R10 / R15 | 1 / 2 / 1 / 1 / 1 | 100 kΩ / 4.7 kΩ / 220 Ω / 10 kΩ / 100 Ω; all 0805. [100 kΩ](https://www.ktron.in/product/resistor-100k-ohms-1-1-8w-smd-0805/) · [4.7 kΩ](https://www.ktron.in/product/resistor-4k7-ohms-1-1-8w-smd-0805/) · [KTRON 0805 assortment](https://www.ktron.in/product-tag/0805-resistor/) | **Candidate.** Order 0805 sizes only; values shown are from the latest schematic. KTRON listings may require minimum quantities, so check the cart before placing an order. |
| D8 — status LED | 1 | Red LED, 0805 | **Candidate.** Match color/footprint and verify R4 (220 Ω) gives suitable current from its actual rail. Do not add the three LEDs from old notes; the latest schematic shows D8 only. |
| F1 — solar input fuse | 1 | Rating TBD; 1206 fast-acting SMD fuse | **HOLD.** Choose after panel Isc, wiring, TVS and trace limits are confirmed. |
| F2, F5 | 2 | 5 A, 1206 fast-acting candidates — [ElectroPi 5 A / 32 V](https://www.electropi.in/wt1206-5.00f-32v-5a-weite-1206-smd-fast-acting-fuse) | **HOLD for circuit/trace verification.** This is a one-time SMD fuse, not a resettable PTC. Confirm interrupt rating, voltage rating and manufacturer datasheet. |
| F3 | 1 | 2.5 A, 1206 fast-acting | **HOLD.** Find an exact 2.5 A part with suitable voltage and interrupt rating; do not substitute 3 A without checking. |
| F4 | 1 | Rating TBD, 1206 fast-acting | **HOLD.** Resolve which branch it protects and size against the load and wire/trace. |
| F6 | 1 | 3 A, 1206 fast-acting — [ElectroPi](https://www.electropi.in/wt1206-3.00f-72v-3a-weite-1206-smd-fast-acting-fuse) | **Candidate only.** Confirm the assigned net/branch and ratings before buying. |

### PCB connectors (match the current footprint family)

| Ref(s.) | Qty. | Required connector | Link / note |
| --- | --- | --- | --- |
| J1, J8, J9, J10, J12, J13 | 6 | 2-pin JST-VH, 3.96 mm pitch, PCB header | [Probots 2-pin VH](https://probots.co.in/2-pin-jst-vh-male-connector-3-96mm.html). **Verify pin count and part drawing with vendor**; the listing details have shown inconsistent metadata. |
| J4 | 1 | 3-pin JST-VH, 3.96 mm pitch, battery midpoint interface | [Probots 3-pin VH](https://probots.co.in/3-pin-jst-vh-male-connector-3-96mm.html). Confirm matching wire housing/crimps and pin order. |
| J3, J6 | 2 | 5-pin JST-VH, 3.96 mm pitch | Buy exact `B5P-VH` or footprint-compatible equivalent from an authorized distributor; verify pitch and layout. The 2.5 mm JST-XH links in chat are **not compatible**. |
| J25 | 1 | 2-pin terminal block, 2.54 mm pitch, horizontal | Match the KiCad `TerminalBlock_TE-Connectivity:TerminalBlock_TE_282834-2_1x02_P2.54mm_Horizontal` footprint and its actual body dimensions. |

For JST-VH, the PCB header alone is not the full cable: buy the mating VH housing and correct crimp terminals for each harness. Do not mix 3.96 mm VH with 2.50/2.54 mm XH headers.

**Not separate purchases:** TP1–TP4 are PCB test pads; H1–H4 are M4 mounting holes (only buy screws/standoffs if needed). The battery, BMS and buck/MPPT/INA226 modules are external plug-in items, not components soldered directly onto the bare PCB.

## 3. Required checks before placing one combined order

1. **Solar + charger:** decide whether the 450 × 350 mm panel physically fits. If not, source compact panels with datasheet/label values for Vmp, Voc, Isc and dimensions. Confirm CN3722's actual 2S charge setting/current and maximum input; include cold-Voc headroom.
2. **5 V rail:** test the chosen converter at the lowest battery voltage and a Raspberry Pi load approaching 5 V / 3 A. MP2338 is a candidate, not automatically approved; it may require a footprint/layout change.
3. **Fix PCB footprints before fabrication:** C1/C3/C5 100 µF footprints; D5 zener package; D1 TVS selection/package; and physical dimensions/pin order for U1–U3 and INA226.
4. **Battery/BMS/pyro:** wire cells 2S with a real midpoint; map BMS B+, BM/MB, B−, P+, P− correctly. Measure burn-wire resistance and current with a current-limited test setup, then confirm Q3 gate drive, BMS margin and F4/branch protection.
5. **Recheck the latest PCB:** J12 and J13 are both labelled `ADCS_5V_POWER`; confirm whether both are intended outputs. Confirm connector pin order, fuse-to-branch assignment, trace current capacity and run ERC/DRC after edits.

## 4. Duplicates / obsolete options removed

- **INA219** (Sameer's link) is superseded by the chosen INA226; purchase only one monitor.
- **XL4015 as the 5 V Pi supply** is not locked: the present footprint/value predates the recommended wide-input module; verify low-battery regulation and compatibility before ordering.
- Old **8 × 1 W / 5 V** or **4 × 1 W / 6 V** panel proposals cannot reach 20 W. Do not buy them for the target array.
- The 2-wire 2-cell holder and Krish's prebuilt 7.4 V pack do not provide the required midpoint unless the pack explicitly exposes it.
- Old **INA219/current-sensor alternatives, TPS22918/TPS22965 load switches, and three-LED status circuit** are not in the latest schematic BOM; do not add them without a schematic revision.
- Sameer's **SMAJ5.0A TVS** is unsuitable for the proposed ~18 V solar input. Do not carry it forward.

**Source project:** [CUBESAT / EPS on GitHub](https://github.com/PARTH-KAKIRDE/CUBESAT/tree/main/EPS). Treat this file as the consolidated purchasing baseline; after the HOLD items are resolved, regenerate the schematic/BOM and check every

- **Solar panels**

https://www.flipkart.com/ambert-6volt-1watt-mini-solar-panel-70x70mm-75ma-project-work-4-pcs/p/itmcd0c8e11332e9?pid=SLPGHGMGFJDBJNW7&lid=LSTSLPGHGMGFJDBJNW7ZTHYWO&marketplace=FLIPKART&store=b8s%2F5cy%2Ff7w&srno=b_1_7&otracker=browse&fm=organic&iid=3c33e61b-9429-48e2-9471-a53883665236.SLPGHGMGFJDBJNW7.SEARCH&ppt=browse&ppn=browse&ssid=1qa0j81h4w0000001791717121707&ov_redirect=true&ov_redirect=true

https://www.amazon.in/Electronic-Spices-Lithium-Charging-Protection/dp/B09FGH96Y4/ref=sr_1_4?dib=eyJ2IjoiMSJ9.Mx5O4YAeLNSmQy0rvgQWHDWw8vaiC4ymO7D_VY4H0_-kSbmPE_6dnTY5gTW22YRDRz1rudDMKhHXA8Ph9qP5S3iTaHtkoVWxRQdBJDDlYz3Q-wY27IQ5hP24I-ztHwMo9GBakqQJaT8-hmMtEEw27zTTCEEaSQLGpdEr4MUCPAHnON6xANAAdwfQboZScY-eNww_RLnzbEQvdMT0GkGU_QmuxomZGuytxiy_jAGSsHuccSKKBADDT4b6SjN6gdxB4WHUcMhwg8G-gnayFpuVbT0BW5gmIcaz8ATDXN-E7hQ.9eKie9pfV-poEwSk3ijh91i4-YhZD3KFFf_hW0eAbGw&dib_tag=se&keywords=solar+panels+small&qid=1791717243&s=garden&sr=1-4

> **Need compact 6 V solar panels, preferably 2–5 W each, maximum about 100 mm wide, for a student CubeSat project. Need 4–8 pieces.**
> 

- **Battery pack** (2S 18650s)

https://www.dnatechindia.com/battery_holder/samsung-inr-18650-30q-3000mah-5c-li-ion-battery-buy-in-india.html?utm_source=chatgpt.com

https://robodo.in/products/black-plastic-storage-box-case-holder-for-battery-2x-18650-cell-box-without-cover?utm_source=chatgpt.com

https://www.dnatechindia.com/18650-battery-holder-for-2-battery.html?search=battery

## Temp

Is this right componet 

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

5V buck converter - https://www.dnatechindia.com/modules/dc-dc-buck-boost-step-up-down-modules-buy-india/mp1584_step_down_regulator_module_buy_india.html?utm_source=chatgpt.com

https://www.dnatechindia.com/xl4015_dc_to_dc_adjustable_converter_module.html?utm_source=chatgpt.com

https://www.xcluma.com/12v-mppt-solar-panel-controller-cn3722-3s-lithium-li-ion-18650-battery-charge-controller-module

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