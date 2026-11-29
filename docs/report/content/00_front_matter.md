# Front Matter (placeholders — fill in before submission)

## Title page

VEERMATA JIJABAI TECHNOLOGICAL INSTITUTE
MUMBAI, MAHARASHTRA - 400019

A Project Report on

**DESIGN AND DEVELOPMENT OF A 2U CUBESAT ENGINEERING MODEL**

Submitted By
- Abhijit Dalal (241060901)
- [Name] [Roll No.]
- [Name] [Roll No.]
- [Name] [Roll No.]
- [Name] [Roll No.]

Department of Electrical Engineering

Guided by
[Guide name]

---

## Abstract (draft)

This project presents the design and development of a 2U CubeSat engineering model (EM) — a
10 × 10 × 20 cm, 4 kg-class small satellite built as a single-semester capstone project at
Veermata Jijabai Technological Institute. The satellite is a passive science platform whose
mission is relative solar-flux measurement and opportunistic Earth imaging, with a
magnetorquer-based detumbling attitude control system as its primary AOCS goal.

The spacecraft follows a master–slave architecture: a Raspberry Pi Compute Module 4 acts as
the onboard computer (OBC) and I2C master, while two STM32F446RET6 microcontrollers operate
the ADCS and TT&C subsystems as I2C slaves. Three custom two-layer PCBs (85 × 84 mm) were
designed in KiCad — an Electrical Power System (EPS) board with MPPT charging and switched
power distribution, an ADCS board implementing B-dot detumbling with three DRV8833-driven
air-core magnetorquers, and a TT&C board carrying an RFM98W LoRa transceiver at 433 MHz with
a custom authenticated ground-link protocol. Payload sensors (TSL2591 solar flux sensor and
a Pi Camera) connect directly to the OBC.

All three PCBs were fabricated as a single panel and the complete flight software stack —
OBC application in Python, STM32 firmware in C, and a ground-station tool — was implemented
and verified in PC-based simulation (over 1,600 firmware checks and 114 OBC tests). This
report documents the mission definition, subsystem designs, power budget, communication
architecture, and the engineering decisions and trade-offs made under a compressed
single-semester timeline.

**Keywords:** CubeSat, 2U form factor, engineering model, EPS, ADCS, TT&C, LoRa,
STM32F446, Raspberry Pi, B-dot detumbling, KiCad.

---

## Team members (confirm before submission)

Names seen in PCB silkscreen and git history: Abhijit Dalal, Parth Kakirde, Pushkar Dube,
Arpit Rajput, Rayon Biswas, Krish Sitafale. [User to confirm final list, roll numbers, guide.]

**Project status update (Nov 2026):** the fabricated PCBs have arrived and component
soldering is in progress; the mechanical casing has also arrived. Once assembly is
complete the team will have a working ground-test CubeSat.
