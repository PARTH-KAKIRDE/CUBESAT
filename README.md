# A 2U CubeSat, built on a bench

Satellites are usually built by space agencies with large budgets. This one was built by students on a lab table.

It is a **2U CubeSat engineering model**: a 10 × 10 × 20 cm aluminium body holding three circuit boards we designed ourselves, a Raspberry Pi as its brain, and software that measures sunlight and UV, takes pictures, calms its own spin, and radios the results home.

It will never fly. It exists to answer one question: **does this design actually work?** A final-year project at VJTI Mumbai, supervised by Dr. N. S. Agrawal.

> **Want to run it?** [**HOW_TO_RUN.md**](HOW_TO_RUN.md) takes you from `git clone` to live readings.
> **Want the whole story?** Read [the project report](Documents/report/CubeSat_Report_final.docx).

## What it does

| | |
|---|---|
| **Measures the Sun** | Light and UV sensors, plus a magnetometer that maps Earth's magnetic field |
| **Takes pictures** | A Pi camera pointing down; small thumbnails are sent home first |
| **Stops its own spin** | A freshly released satellite tumbles. Three magnetic coils push against Earth's field to slow it (the B-dot law) |
| **Talks to the ground** | Beacons and signed commands over a 433 MHz LoRa radio |
| **Powers itself** | Solar panels, a battery, and a burn wire that lets the panels unfold |

## How it's put together

Three small computers, each with one job:

```
   Ground laptop ~~~ LoRa ~~~> TT&C board ─┐
                                           ├── I²C ──>  Raspberry Pi (the brain)
                              ADCS board ──┘               ├── power monitor
                                                           └── sensors + camera
```

- **TT&C** is the radio and **ADCS** is the sense of direction. Each is an STM32 chip that starts working the moment it has power.
- The **Pi** is in charge: it checks on the other boards, reads the power system, and carries out commands from the ground.
- The **power board (EPS)** has no processor; the Pi watches it directly.

Every board speaks the same language, defined once in an interface document, so the code on all of them agrees.

## Where things are

| | |
|---|---|
| [`Software/`](Software) | The code: firmware, Pi program, ground station, tests. Start in `Bench Software/` |
| [`ADCS/`](ADCS) · [`EPS/`](EPS) · [`TTC/`](TTC) | The three circuit boards, as KiCad designs |
| [`PANEL*/`](PANEL_pcbpower) | The boards laid out for the factory, ready to order |
| [`satellite_parts/`](satellite_parts) | The 3D model of the body and its stress analysis |
| [`Documents/`](Documents) | Design notes for each board, and the report |

## Try it without any hardware

The software runs against a simulated satellite on an ordinary PC:

```
cd "Software/Bench Software"
python3 firmware/build.py test
```

It should finish with `1742 checks, 0 failed`.

## Where we are, honestly

**Working:** the three boards are built and power up. The sensors and camera are tested and read correctly. The software passes all its tests against the simulation.

**Not yet done:** running the firmware on the real boards, the radio over the air (the bench demo uses Wi-Fi for now), and real detumbling, which needs a rig to hang the satellite from. The coils and antenna are demonstration models. And the sums say four small solar panels probably can't power it indefinitely, so that needs measuring.

The gap between *works in simulation* and *works on the bench* is the next chapter.

## Team

**Parth Kakirde, Abhijit Dalal and Aahaan Phadnis**, with Pushkar Dube, Arpit Rajput, Krish Sitafale and Rayon Biswas on the board designs.

## License

[MIT](LICENSE)
