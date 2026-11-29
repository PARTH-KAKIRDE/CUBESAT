# Chapter 13 — Conclusion and Future Scope

## 13.1 Conclusion

This project set out to design and build a 2U CubeSat engineering model within a
single-semester capstone. The team delivered a complete, documented design: three
fabricated PCBs (EPS, ADCS, TT&C) — now received and being assembled — a full
flight-software stack (OBC + two STM32 firmwares + ground tool), a defined interface
standard (ICD v0.9), and an authenticated space-to-ground link protocol — all verified
as far as possible without flight hardware, through design-rule checks and extensive PC
simulation (1,600+ firmware checks, 114 OBC tests, 15/15 link tests). Once assembly is
complete, the team will have a working ground-test CubeSat ready for bring-up and RF
contact.

The engineering model successfully demonstrates the core spacecraft functions on paper
and in simulation: power generation/storage/distribution, autonomous detumbling, science
data collection, and command/telemetry over a license-free UHF link. The disciplined
EM-first scope kept the project achievable; the evidence-based documentation ensures the
next iteration starts from verified facts rather than assumptions.

## 13.2 Future Scope

**Near term (complete the EM):**
- Board bring-up and hardware-in-the-loop testing of all three PCBs.
- ARM toolchain build; flash real boards via SWD; run BRINGUP.md procedures.
- First RF contact with the LilyGO ground station; range tests.
- Measure MTQ current, panel Voc/Isc, CM4 draw → finalize power budget and fuse/TVS values.
- Photodiode orientation check; coil polarity/compass calibration; sensor axis maps.

**Next board revision:**
- Fix TT&C PCB/schematic parity (J8, R20, R21, D9, D10; crystal caps).
- Add STM32→OBC emergency interrupt line (I2C slaves can't initiate).
- Reconcile mounting holes (Ø4.0 vs Ø4.3 mm); add load switching if power margins allow.
- Fit LC bandpass filter; resolve balun centre frequency; finalize antenna (turnstile vs
  dipole vs deployable) with measured gain for a real link budget.
- INA226 #2 for dedicated battery-current telemetry; second-sun-sensor decision.

**Toward a flight model:**
- Radiation-tolerant or screened components; Pi CM4's COTS nature is an EM constraint,
  not a flight one.
- Regulatory coordination for the 433 MHz link (licence-free vs amateur licensing,
  ERP limits, ITU frequency coordination for satellite operation).
- Deployable antenna qualification; separation switches; thermal design; mass budget.
- Orbit lifetime/deorbit analysis; conjunction/debris compliance for 600 km.

**Mission evolution:**
- Calibrated irradiance payload (TSL2591 is relative only); restore UV sensing if
  desired; add GPS for precise orbit/attitude experiments; reaction wheels if pointing
  requirements grow beyond detumble.
