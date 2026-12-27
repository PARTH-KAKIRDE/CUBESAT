# 🛰️ Building a 2U CubeSat

**2U CubeSat Engineering Model | VJTI Mumbai | 2026–27**

Inside a 10 × 10 × 20 cm frame, we're bringing together custom electronics, embedded software, power systems, attitude control, communications and a science payload to build a miniature satellite bus.

This is our attempt to take the building blocks of a satellite off the drawing board and bring them together as a physical engineering model.

**No launchpad. No spacecraft in orbit. Just satellite engineering, built and tested on Earth.**

---

### What's on the bench?

A 2U satellite bus, built around:

- **3 custom PCBs**: EPS, ADCS and TT&C, designed in KiCad.
- **An onboard computer**: a Raspberry Pi running the mission software.
- **Attitude control**: magnetometer, gyroscope, sun sensors and three magnetorquers (demonstration model).
- **Communication**: an STM32-based LoRa telemetry and command subsystem.
- **Science payload**: light (TSL2591) and UV (GUVA-S12SD) sensing, magnetic field measurements and a Raspberry Pi camera.
- **Mechanical structure**: CNC-machined aluminium enclosure and hinged solar panels.

All of this comes together through a common interface architecture, with the Raspberry Pi coordinating the subsystems.

### Under the hood

| Subsystem | Hardware | Software |
| --- | --- | --- |
| **EPS** (power) | Solar input, MPPT charger, 2S Li-ion battery, 5 V and 3.3 V rails, INA226 monitor | Power monitoring and burn-wire control on the Pi |
| **ADCS** (attitude) | STM32F446, magnetometer, gyro, sun sensors, magnetorquer drivers | STM32 firmware with B-dot detumbling |
| **TT&C** (radio) | STM32F446, RFM98W LoRa at 433 MHz | STM32 firmware: beacons, signed commands, file downlink |
| **OBC** (brain) | Raspberry Pi | Python mission software |
| **Ground** | Laptop and LilyGO LoRa board | Command tool and live telemetry display |
| **Structure** | CNC-machined aluminium, hinged panels | SolidWorks CAD and ANSYS analysis |

### Sense. Think. Act. Communicate.

A satellite bus is more than a collection of circuit boards. It's a system where multiple subsystems have to work together.

Here's the intended mission loop:

1. **Sense:** Collect magnetic field, angular velocity, UV and solar intensity measurements.
2. **Think:** The Raspberry Pi processes sensor data, handles mission logic and manages payload operations.
3. **Act:** The ADCS runs B-dot control to reduce rotational motion using three magnetorquers.
4. **Communicate:** The TT&C subsystem handles authenticated commands, telemetry and image downlink through LoRa.

The result is a small platform designed to bring together the fundamental systems behind a satellite mission.

*This is a ground-based Engineering Model, not a flight-qualified spacecraft. A 600 km near-polar orbit is assumed for mission analysis; no launch is planned.*

**Where it stands today:**

- **Working:** the three boards are built and power up; the sensors and camera are tested on hardware; the software passes all its tests on a PC against a simulation of the firmware.
- **Not yet done:** running the firmware on the real boards, testing the LoRa radio over the air (the bench demo uses Wi-Fi for now), and real detumbling, which needs a rig to hang the satellite from.
- **Demonstration models:** the magnetorquer coils and the antenna.

---

### Take a closer look

Want to explore how the satellite comes together? Dive into the hardware designs, firmware, onboard software and ground-station implementation.

Clone the repository and run the firmware tests right from your machine, no physical hardware required.

```bash
git clone https://github.com/PARTH-KAKIRDE/CUBESAT.git
cd CUBESAT
cd "Software/Bench Software"

python3 firmware/build.py test
```

**Explore the repository:**

- [Getting Started: HOW_TO_RUN.md](HOW_TO_RUN.md)
- [Software and firmware](Software/Bench%20Software/)
- [Interface Control Document](Software/Bench%20Software/ICD/ICD.md)
- [Project report and engineering documentation](Documents/)

**Repository map:**

| Folder | What's in it |
| --- | --- |
| [`Software/`](Software) | Firmware, Pi mission software, ground station and tests (start in `Bench Software/`) |
| [`ADCS/`](ADCS), [`EPS/`](EPS), [`TTC/`](TTC) | The three circuit boards: KiCad schematics, layouts, Gerbers |
| [`PANEL/`](PANEL), [`PANEL_jlc/`](PANEL_jlc), [`PANEL_pcbpower/`](PANEL_pcbpower) | The boards arranged into manufacturing panels, ready to order |
| [`satellite_parts/`](satellite_parts) | 3D CAD of the satellite body and its structural analysis |
| [`Documents/`](Documents) | Design records for each board, and the project report |

---

### The crew

**Project team:** Parth Kakirde and Abhijit Dalal
**Supervisor:** Dr. N. S. Agrawal
Electronics Engineering Department, VJTI Mumbai

**Board design:**

| Board | Contributors |
| ----- | ----------------------------------------- |
| ADCS  | Parth Kakirde, Pushkar Dube, Arpit Rajput |
| EPS   | Abhijit Dalal, Krish Sitafale |
| TT&C  | Parth Kakirde, Pushkar Dube, Rayon Biswas |

---

*Designed on Earth. Built for the challenges of space engineering.*

**License:** [MIT](LICENSE)
