# How much power we need

Let's build this from first principles using your actual component table, step by step. I'll flag every assumption so you can swap in real numbers once you have them.

**Assumptions (adjust these later if you get better data):**

- Orbit: 95 min total, 60 min sunlight, 35 min eclipse (standard LEO reference)
- TX (ground pass): 10% duty, occurs independent of sun/eclipse
- MTQ (1 axis firing): 15% duty, occurs independent of sun/eclipse (conservative — you said "not sure yet")
- Camera: 2% duty, **sunlight only** (can't image an unlit Earth, so it can't fire during eclipse)

**Step 1 — Split components into continuous vs duty-cycled**

| Component | Power | Type |
| --- | --- | --- |
| RPi 4B | 3.000 W | continuous |
| TT&C STM32 + RFM98W (RX baseline) | 0.310 W | continuous |
| ADCS STM32 + sensors (baseline, no MTQ) | 0.307 W | continuous |
| Payload sensors (flux, UV, sci-mag) | 0.015 W | continuous |
| RFM98W TX (extra over RX baseline) | 0.357 W | 10% duty |
| MTQ coil, 1 axis (extra over idle logic) | 2.220 W | 15% duty |
| Camera | 1.500 W | 2% duty, sun only |

Continuous total: 3.000+0.310+0.307+0.015 = **3.632 W**

**Step 2 — Energy per orbit phase (Wh), phase by phase**

Sunlight = 1.0 h, Eclipse = 0.5833 h

Continuous load energy:

- Sun: 3.632 × 1.0 = 3.632 Wh
- Eclipse: 3.632 × 0.5833 = 2.119 Wh

TX energy (0.357 W × 10% duty):

- Sun: 0.0357 Wh
- Eclipse: 0.0208 Wh

MTQ energy (2.220 W × 15% duty):

- Sun: 0.333 Wh
- Eclipse: 0.194 Wh

Camera energy (1.5 W × 2% duty, sun only):

- Sun: 0.030 Wh
- Eclipse: 0 Wh

**Step 3 — Totals**

| Phase | Energy consumed |
| --- | --- |
| Sunlight (1.0h) | 3.632+0.036+0.333+0.030 = **4.03 Wh** |
| Eclipse (0.583h) | 2.119+0.021+0.194+0 = **2.33 Wh** |
| **Orbit total** | **6.36 Wh** |

So average orbit power = 6.36 / 1.583 = **4.02 W** — this is your realistic average load, not ChatGPT's 5.55 W.

**Step 4 — What the solar array must deliver**

During the 1h sunlight window, the array has to do two jobs: power the spacecraft live (4.03 Wh) AND fully recharge what eclipse just drained from the battery (2.33 Wh).

Required energy from solar during sunlight = 4.03 + 2.33 = **6.36 Wh** (this always equals total orbit energy — energy balance)

Required average power delivered to the bus = 6.36 Wh / 1.0 h = **6.36 W**

**Step 5 — Derate for real-world losses**

- 80% — pointing/thermal/wiring losses (body-mounted, no active sun-tracking, only magnetic torquers so pointing isn't precise)
- 90% — MPPT/charge-path efficiency
- Combined: 0.8 × 0.9 = 0.72

Required nameplate array = 6.36 / 0.72 = **8.83 W**

**Step 6 — Add margin**

Standard practice: 25% engineering margin for degradation, off-nominal attitude, aging cells.

8.83 × 1.25 = **11.0 W target solar array (nameplate, full sun, normal incidence)**

**Step 7 — Battery check**

- 2S 3000mAh @ 7.4V nominal = 22.2 Wh
- At 80% DoD limit = 17.76 Wh usable
- Eclipse need = 2.33 Wh
- Margin = 17.76 − 2.33 = **15.4 Wh spare** — battery is heavily oversized relative to actual eclipse draw, which is fine; it's really there to cover your ground-bench runtime per your own report's Section 6 approach, not eclipse.

**Step 8 — Panel count against 11.0 W target**

| Panel option | Count needed | Fits body-mount? |
| --- | --- | --- |
| 1.0 W (RobuKits) | 11 panels | Too many for 4 usable faces |
| 1.2 W (Electronic Spices) | 10 panels | Too many |
| 1.8 W (Electronic Spices) | 7 panels | Tight — 2/face on 4 faces ≈ 8 max |
| 5 W (Maxxsun) | 3 panels | Best fit if size allows |

**Step 9 — Physical constraint you need to check next**

Per your own mechanical layout, top face is taken by the sensor panel (magnetometer, sun sensor) and the nadir face by camera + antenna — so you only have **4 side faces** for solar, each 10×20cm (200 cm², 800 cm² total for 2U). I don't have the actual physical dimensions of the RobuKits/Electronic Spices/Maxxsun panels from your documents, so I can't confirm which option physically tiles onto those 4 faces without gaps or overlap — that's the next real bottleneck, not the wattage math.

**Bottom line: your target is ~11.0 W, not 15.3 W or 20 W** — meaningfully lower than ChatGPT's number because your MTQ and camera duty cycles are much lower than continuous, and your ADCS baseline draw is lower than the generic 1W lump they used.

Want me to work backward from actual panel dimensions (if you can share the datasheet or panel size in cm) to check how many physically fit per face?

Found one that actually satisfies the requirement. It's bare solar cells (not assembled panels), from MR WATT, a supplier that sells individual monocrystalline cells for DIY builds.

| Cell | Power | Size | Qty | Layout per face |
| --- | --- | --- | --- | --- |
| Mono cell 62×125mm, 2BB | 1.5 W | 62×125mm | 4 (1 per face) | length: 125mm of 200mm |
| Mono cell 62×62mm, 1BB | 0.75 W | 62×62mm | 4 (1 per face) | stacked below, fills remaining 75mm |

Per face: 1.5 + 0.75 = **2.25 W**
4 faces: **9.0 W total nameplate**

That clears your 8.83W minimum (barely — 0.17W spare, still short of the 11W margin target, but it's the first option that actually passes).

Links: https://www.mrwatt.eu/en/store/solar-cells/monocrystalline-and-polycrystalline/

Before you go this route, know what you're actually signing up for — I'm not going to sugarcoat it:

- These are **bare, uncased cells**. The listing itself says "interconnection and encapsulation required" — meaning you tab-solder wires onto them yourself and laminate/pot them for protection. Crystalline cells crack easily if handled wrong; this is a real skill, not a plug-and-play part.
- MR WATT ships from the EU — check shipping cost/customs to Mumbai before committing, could easily add more than the cells cost.
- It gets you to 9.0W, still under the 11W margin target, so you're not fully off the hook on trimming load either.

Realistically: if you want genuine plug-and-play with zero assembly risk, stick with the 8W KEJNYT panels + trim the load in firmware. If you want to actually hit spec on hardware alone and don't mind soldering/lamination work, this bare-cell route gets you there. Which one matches your team's skill level and timeline?