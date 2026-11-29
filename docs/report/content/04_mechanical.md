# Chapter 4 — Mechanical Subsystem

> **NOTE FOR TEAM:** This chapter is a placeholder. Mechanical details (structure,
> materials, mass budget, deployment, panel mounting) were not yet recorded in the
> project documentation — a teammate will add this section. What follows is what is
> verified from the electronics side.

## 4.1 What is known

- **Form factor:** 2U CubeSat, 10 × 10 × 20 cm, 4 kg maximum mass (CDS Rev 14).
- **PCB stack:** three custom boards, each 85 × 84 mm (ADCS outline 85.2 × 84.2 mm with
  edge), 2-layer, 1.6 mm FR-4. All three share a **74 × 76 mm mounting-hole pattern** so
  they stack on common standoffs.
- **Board arrangement** (panel layout, `PANEL/` variants):

  ```
   ADCS (85.2 x 84.2) | EPS (85.05 x 84.05)
   TTC  (85.05 x 84.05) | empty (reserved; TTC SMA points this way)
  ```

  Boards sit 3 mm apart on a fabricated panel held by 5 mm mouse-bite tabs.
- **Mounting holes:** M4. ADCS and TT&C drilled Ø4.0 mm; EPS drilled Ø4.3 mm — the
  difference must be reconciled (an M4 rod wants ~4.3 mm clearance). [open item]
- **Sensor placement intent (early notes):** magnetometer, solar-flux sensor and sun
  sensors on the zenith/top face away from the coils; camera and antenna on the nadir face;
  solar arrays on the side faces. Final placement to be confirmed by the mechanical design.
- **Magnetorquer coils:** air-core coils are **off-board** (connected to ADCS J1–J3) and
  must be mounted away from the magnetometer to avoid self-interference — physical
  placement is a mechanical-design input.
- **Antenna:** TT&C drives an antenna through an SMA edge connector + RG-316 cable; the
  antenna type (turnstile COTS vs dipole vs deployable) was still open at last record —
  see Chapter 7.

## 4.2 To be added by mechanical teammate

- Chassis/frame design, material, mass budget, center-of-mass.
- Solar panel mounting (4 × side faces, per the solar-array analysis).
- Harness routing and connector locations.
- Deployment mechanism (antenna, if deployable) and separation interface.
- Thermal design notes.
