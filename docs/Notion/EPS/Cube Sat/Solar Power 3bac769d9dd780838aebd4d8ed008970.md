# Solar Power

Yes — for your **2U CubeSat = 10 × 10 × 20 cm**, the entire calculation needs to be scaled to the 2U geometry. Here is the **same full section**, corrected for 2U.

Your existing architecture puts the sensors on the top face, camera/antenna on the nadir face, and solar arrays on the side faces. Your baseline power requirement is about **5.97 W**, with 6.33 W during TX.

# 1. Faces vs edges — choose **faces**

For your **2U CubeSat**, I would use the **four long side faces**, not the edges.

Your 2U body is:

- **Top:** 100 × 100 mm
- **Bottom/Nadir:** 100 × 100 mm
- **Each side face:** **100 × 200 mm**
- Four side faces → total geometric solar area:

$$
[
4\times(10cm\times20cm)
]
[
\boxed{800cm^2}
]
$$

So compared with the 3U version, your available solar surface has decreased from **1200 cm² to 800 cm²**.

### Recommended arrangement

```
                         TOP
                     100 × 100 mm
                 ┌───────────────┐
                 │    SENSORS    │
                 │ Magnetometer   │
                 │ Sun/UV/Flux   │
                 └───────┬───────┘
                         │
             ┌───────────┼───────────┐
             │           │           │
             │   SIDE    │   SIDE    │
             │   FACE    │   FACE    │
             │   +X      │   −X      │
             │           │           │
             │   SOLAR   │   SOLAR   │
             │   PANEL   │   PANEL   │
             │           │           │
             │ 100×200   │ 100×200   │
             │    mm     │    mm     │
             │           │           │
             └───────────┼───────────┘
                         │
                     2U BODY
                   100×100×200
                         │
             ┌───────────┼───────────┐
             │           │           │
             │   SIDE    │   SIDE    │
             │   FACE    │   FACE    │
             │   +Y      │   −Y      │
             │           │           │
             │   SOLAR   │   SOLAR   │
             │   PANEL   │   PANEL   │
             │           │           │
             └───────────┼───────────┘
                         │
                 ┌───────┴───────┐
                 │    NADIR      │
                 │ CAMERA + RF   │
                 │ 100 × 100 mm  │
                 └───────────────┘
```

So:

**+X, −X, +Y, −Y → solar panels**

and

**+Z → sensors**

**−Z → camera + antenna**

This is consistent with the subsystem layout already defined in your project.

---

# 2. What panel area do we need?

Your formula is:

[

\boxed{

A=\frac{P_{req}}

{I_0\cos(q_i)\eta}

}

]

Your system baseline is:

[

P_{req}=5.97W

]

from your power budget.

For the same engineering-model assumptions:

- Solar irradiance:

[

I_0=1000W/m^2

]

- Solar-cell efficiency:

[

\eta=20%=0.20

]

- Incidence angle:

[

q_i=60^\circ

]

Therefore:

[

A=

\frac{5.97}

{1000\times\cos(60^\circ)\times0.20}

]

Since:

[

\cos60^\circ=0.5

]

we get:

[

A=\frac{5.97}{100}

]

[

\boxed{A=0.0597m^2}

]

or:

[

\boxed{A\approx597cm^2}

]

### So the theoretical minimum is:

[

\boxed{\approx597cm^2}

]

---

# 3. Add engineering margin

We shouldn't design for exactly 597 cm² because of:

- temperature losses
- wiring losses
- MPPT losses
- charger losses
- cell mismatch
- imperfect illumination
- structural shading
- non-optimal incidence angle
- degradation

With **30% margin**:

[

597\times1.3

]

[

\boxed{776cm^2}

]

With **50% margin**:

[

597\times1.5

]

[

\boxed{896cm^2}

]

But your four side faces provide only:

[

\boxed{800cm^2}

]

So this is an important result:

> **A 2U body does not physically have enough side-face area to provide 597 cm² plus a full 50% margin while keeping the entire face covered.**
> 

However, **597 cm² is achievable geometrically**, and about **776 cm² is very close to the maximum physical area**.

For your **ground engineering model**, I would therefore target approximately:

[

\boxed{600-750cm^2}

]

of actual solar-cell area.

---

# 4. Actual panel dimensions for your 2U

Each side face is:

[

100\times200mm

]

Don't make the panel exactly 100 × 200 mm because you need space for:

- CubeSat rails
- screws
- mounting
- wiring
- connectors
- mechanical tolerances

### I would target:

[

\boxed{90\times180mm}

]

per side.

Area of one panel:

[

90\times180=16,200mm^2

]

[

=162cm^2

]

Four panels:

[

4\times162

]

[

\boxed{648cm^2}

]

So your practical array would have:

[

\boxed{\approx648cm^2}

]

of solar-panel area.

That's above the **597 cm² theoretical requirement**.

### This is the key number for your 2U:

> **4 × approximately 90 × 180 mm solar panels**
> 

---

# 5. Orientation

The orientation remains:

| Face | Size | Solar panel |
| --- | --- | --- |
| **+X** | 100 × 200 mm | ✅ |
| **−X** | 100 × 200 mm | ✅ |
| **+Y** | 100 × 200 mm | ✅ |
| **−Y** | 100 × 200 mm | ✅ |
| **+Z / Top** | 100 × 100 mm | ❌ |
| **−Z / Nadir** | 100 × 100 mm | ❌ |

So you have:

[

\boxed{4\text{ solar-panel faces}}

]

This is preferable to putting panels on the edges because the edges contribute essentially no useful photovoltaic area.

---

# 6. Why not the top and bottom?

### Top / +Z

Your design already has:

- Magnetometer
- Solar flux sensor
- UV sensor
- Sun sensor

on the top face.

So putting a large solar panel there would interfere with the sensors.

### Bottom / −Z

Your design has:

- Camera
- Fixed antenna

on the nadir face.

So that face should remain available for the payload.

Therefore:

[

\boxed{\text{Four side faces are the best choice.}}

]

---

# 7. Don't expect 5.97 W continuously

This is especially important for your project.

Your report explicitly says this is a **ground engineering model**, and the solar array is primarily for demonstrating the solar → MPPT → charger → battery system rather than sustaining the satellite through orbital eclipse cycles.

So you don't need:

> "5.97 W regardless of satellite orientation."
> 

Instead, your demonstration is:

```
SUN
 ↓
SOLAR PANELS
 ↓
REVERSE POLARITY PROTECTION
 ↓
MPPT
 ↓
BATTERY CHARGER
 ↓
2S BATTERY
 ↓
7.4 V DC BUS
 ↓
BUCK CONVERTERS
 ↓
OBC + ADCS + TT&C + PAYLOAD
```

That matches your EPS architecture.

---

# 8. What I'd actually build for your 2U

### Physical dimensions

[

\boxed{100\times100\times200mm}

]

### Solar faces

[

\boxed{4}

]

### Solar panel dimensions

[

\boxed{90\times180mm\text{ each}}

]

### Total panel area

[

4\times90\times180

]

[

\boxed{648cm^2}

]

### Face orientation

[

\boxed{+X,-X,+Y,-Y}

]

### Top

[

\boxed{\text{Sensors — no solar panel}}

]

### Nadir

[

\boxed{\text{Camera + antenna — no solar panel}}

]

---

# 9. Cell arrangement matters

This is **very important** before you buy the panels.

Your battery is a **2S 18650 pack**, nominally:

[

\boxed{7.4V}

]

and your report specifies that 7.4 V is the DC-bus voltage.

A 2S Li-ion battery reaches approximately:

[

8.4V

]

when fully charged.

Therefore, we shouldn't simply connect a random **6 V solar panel** to the charger.

The solar array needs a suitable voltage above the battery charging voltage for the MPPT/charger you select.

For example, with cells approximately:

[

V_{OC}=0.6-0.7V

]

and:

[

V_{MP}=0.5-0.6V

]

we need enough cells **in series** to obtain a useful array voltage.

Then we select the number of parallel strings to obtain the desired current.

---

# 10. Final recommendation for your 2U

| Parameter | **2U Recommendation** |
| --- | --- |
| CubeSat | **100 × 100 × 200 mm** |
| Solar faces | **4 side faces** |
| Top | ❌ No solar |
| Nadir | ❌ No solar |
| Each side | **100 × 200 mm** |
| Recommended panel | **~90 × 180 mm** |
| Number of panels | **4** |
| Total physical solar area | **~648 cm²** |
| Theoretical required area | **~597 cm²** |
| With 30% margin | **~776 cm²** |
| Available side-face area | **800 cm²** |
| Orientation | **+X, −X, +Y, −Y** |
| Mounting | **Fixed/body-mounted** |
| Assumed cell efficiency | **20%** |
| Assumed irradiance | **1000 W/m²** |
| Design incidence angle | **60°** |
| Battery | **2S, 7.4 V nominal** |
| Approach | **Faces, not edges** |

### **Bottom line**

For your **10 × 10 × 20 cm 2U CubeSat**, I'd design around:

[

\boxed{\textbf{4 × 90 × 180 mm solar panels}}

]

giving:

[

\boxed{\textbf{648 cm² total solar area}}

]

with **one panel on each of the four 10 × 20 cm side faces**.

And I would **not buy the panels yet until we calculate the exact series/parallel cell configuration**, because your **2S 7.4 V battery + MPPT + charger** determines what voltage/current the panels must actually produce. That electrical calculation is the next step that will tell us **exactly which panel/cells to buy and how many**.