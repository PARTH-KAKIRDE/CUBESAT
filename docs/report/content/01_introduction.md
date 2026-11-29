# Chapter 1 — Introduction

## 1.1 Introduction

A CubeSat is a class of miniature satellites built around the CubeSat form factor standard
defined by California Polytechnic State University: a basic 1U unit measures 10 × 10 × 10 cm,
and larger satellites are expressed as multiples of that unit (2U = 10 × 10 × 20 cm, etc.).
CubeSats have become a standard platform for university research because they offer
hands-on experience of the full spacecraft engineering cycle — mission definition,
subsystem design, fabrication, software, integration and test — at a fraction of the cost
and complexity of traditional satellites.

This project is the design and development of a **2U CubeSat engineering model (EM)** —
a 10 × 10 × 20 cm spacecraft with a 4 kg maximum mass per the CubeSat Design Specification
(Rev 14: 2 kg per U). The satellite is built and tested entirely at ground level as a
single-semester capstone project. The goal is to build a working engineering model that
demonstrates how the major spacecraft subsystems are architected, how they interface with
each other, and how power is generated, stored and distributed across the system.

The project covers the following subsystems:

- **STR** — Structure and mechanical subsystem (frame, PCB stack, mounting)
- **EPS** — Electrical Power System (solar array, battery, charge management, power distribution)
- **OBC** — Onboard computer (command & data handling, mission logic)
- **ADCS** — Attitude Determination and Control System (sensors and magnetorquer actuators)
- **TT&C** — Telemetry, Tracking and Command (radio link to the ground station)
- **Payload** — Science instruments (solar flux sensor, camera)

### 1.1.1 Why an engineering model

The project is explicitly scoped as an **engineering model**: the aim is to validate the
electrical, software and communication architecture on real hardware, not to produce a
flight unit. Features with no clear EM validation value were deliberately deferred to a
future flight model (e.g., radiation-tolerant parts, deployable mechanisms qualification,
regulatory licensing for orbital operations). This scope discipline was a driving
constraint throughout the design.

## 1.2 Mission Definition

- **Mission type:** passive science data collection in low Earth orbit (LEO), ~600 km
  polar orbit.
- **Payload objectives:**
  - Relative solar-flux measurement using a TSL2591 light sensor (documented as a relative
    indicator, not a calibrated irradiance instrument).
  - Opportunistic Earth imaging with a Raspberry Pi Camera on the nadir face.
- **ADCS success criterion:** detumble the spacecraft within a couple of orbits after
  deployment. No precision pointing is required.
- **Communications:** UHF LoRa link at 433 MHz to an amateur/licence-free ground station.

An earlier brief considered a 3U (10 × 10 × 30 cm, 6 kg) configuration. The 2U form factor
was declared final during the project; the smaller envelope directly shaped the ADCS
magnetorquer design (air-core coils mounted off-board) and the mass/volume budget of all
subsystems.

## 1.3 Literature Review

The design drew on standard CubeSat references and mission heritage:

- **CubeSat Design Specification (CDS)** — the 1U/2U/3U form-factor, mass and deployment
  constraints that bound every mechanical and electrical decision.
- **A Guide to CubeSat Mission and Bus Design** (Univ. of Hawaii open textbook) — subsystem
  architecture, EPS and ADCS fundamentals.
- **KiboCUBE Academy** course material (ADCS, EPS, TTC modules) — attitude control theory,
  power system design and communication subsystem practice.
- **Aalto-1 mission paper** (arXiv:2101.10691) — a 3U CubeSat with a similar platform/
  payload split, used as an architectural reference for the power and data system.
- **ISTSAT-2Q TT&C dissertation** and the **Satellite-TTC module** notes — TT&C subsystem
  practice.
- **CubePMT (Acta Astronautica)** and related power-distribution literature — EPS
  architecture reference.
- **ISRO/NASA small-spacecraft technology surveys** — general subsystem context.

## 1.4 Theoretical Background

### 1.4.1 Orbital environment

The target orbit is a ~600 km polar LEO. At this altitude the orbital period is about 96.5
minutes and the orbital velocity about 7.56 km/s. A satellite in this orbit experiences
regular eclipse periods (roughly 35–40% of each orbit for a 600 km SSO, depending on beta
angle), which is the dominant driver of the EPS energy budget: the solar array must
generate enough energy during sunlight both to run the spacecraft and to recharge the
battery for eclipse operation.

The Earth's magnetic field at 600 km is approximately 25–50 µT and is the medium through
which the magnetorquers produce control torque. In a polar orbit the field direction
varies along the orbit, which is favourable for B-dot detumbling because the field vector
rotates relative to the spacecraft, giving the magnetorquers persistent control authority.

### 1.4.2 Power generation and storage

Solar array output depends on incidence angle: I_s = I₀·cos(θᵢ), where I₀ is the solar
irradiance (~1360 W/m² outside the atmosphere, ~1000 W/m² at sea level) and θᵢ is the
angle between the array normal and the Sun. Array area for a required power P_req follows
A = P_req / (I₀·cos θᵢ·η), where η is cell efficiency. Because the panels are body-mounted
and the spacecraft is tumbling during detumble, the design must tolerate large incidence
angles; this is why the array is distributed over the four side faces.

The battery is a 2S lithium-ion pack (nominal 7.4 V, operating range ~6.2–8.4 V). The EPS
keeps the bus at battery voltage and generates regulated 5 V and 3.3 V rails with buck
converters.

### 1.4.3 Attitude dynamics and detumbling

A CubeSat released from a deployer typically has initial angular rates of a few °/s to
tens of °/s. Without control, eddy currents in the conductive structure provide only weak
passive damping. Active detumbling uses **magnetorquers (MTQs)**: current-carrying coils
produce a magnetic dipole moment **m** = N·I·A that interacts with Earth's field **B** to
produce torque **T** = **m** × **B**.

The **B-dot control law** is the standard minimum-power detumbling law:

  **m** = −k·d**B**/dt

where k is a gain. The law produces a dipole opposing the rate of change of the measured
field, dissipating rotational kinetic energy. It requires only a magnetometer and
magnetorquers — no Sun sensor or gyro for the detumble itself — which is why it suits a
minimal EM.

A critical constraint: the magnetometer cannot be sampled while the coils are energized,
because the coils' own field corrupts the measurement. The firmware therefore runs a
strict time-multiplexed cycle: coils off → settle → measure field → compute → coils on.

### 1.4.4 RF communication

The link uses **LoRa** (Semtech SX1278/RFM98W) in the 433 MHz band — chosen because it is
license-free in India (433.05–434.79 MHz, 10 mW ERP limit per the project ICD), needs only
a simple transceiver, and provides high link margin at low data rates. LoRa trades data
rate for sensitivity via spreading factor (SF7–SF12); the project uses SF9 at 125 kHz
bandwidth for a balance of range and airtime. The link uses a **split-frequency** scheme:
the satellite receives commands on 433.8 MHz and transmits telemetry on 433.3 MHz.

A link budget check (free-space path loss plus receiver sensitivity) is what justified
omitting an external power amplifier and low-noise amplifier: the internal PA of the
RFM98W provides enough margin for the EM's operational distances and, with margin for
LEO, the lowest data rate.

## 1.5 Problem Statement

Design and build, within one semester and with a four-person core team (later five junior
members), a 2U CubeSat engineering model that:

1. Generates, stores and distributes power across the spacecraft subsystems.
2. Detumbles after deployment and determines basic attitude state.
3. Collects science data (solar flux, imagery).
4. Communicates with a ground station over an amateur-band radio link.
5. Is documented well enough to serve as the basis for a future flight-model design.

Constraints: no dedicated software engineer on the team; a compressed single-semester
timeline; EM-first scope discipline; all PCBs must be fabricated and firmware validated
within the semester.

## 1.6 Objectives

- Design three custom PCBs (EPS, ADCS, TT&C) in KiCad and fabricate them as a panel.
- Implement complete flight software: OBC application (Python on the Pi), STM32 firmware
  (C/FreeRTOS-style bare-metal on the two STM32F446 boards), and a ground-station tool.
- Define and implement the inter-subsystem interface (I2C link + ICD v0.9) and the
  space-to-ground packet protocol (custom LoRa ground link v4 with authentication).
- Produce a verified power budget and solar-array sizing.
- Verify everything achievable on the bench: firmware in simulation, PCB design-rule
  checks, link-protocol tests.

## 1.7 Significance

- End-to-end spacecraft engineering experience: every subsystem designed, fabricated and
  tested by the student team.
- A documented, reproducible architecture that can be extended to a flight model.
- Open, honest engineering record: design decisions, trade-offs, verification status and
  known limitations are all documented rather than assumed.

## 1.8 Overview of the Report

- **Chapter 2** — Theoretical background and design methodology.
- **Chapter 3** — System architecture and mission concept.
- **Chapters 4–8** — Subsystem designs: Mechanical, EPS, ADCS, TT&C, Payload.
- **Chapter 9** — Flight software and ground segment.
- **Chapter 10** — Power budget and energy analysis.
- **Chapter 11** — Fabrication, testing and verification.
- **Chapter 12** — Results and discussion.
- **Chapter 13** — Conclusion and future scope.
- **Appendices** — Bill of materials, interface tables, open items.
