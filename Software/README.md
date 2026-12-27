# Software

Everything that runs on the CubeSat engineering model and its ground station.

| Folder | What it is | Use it for |
|---|---|---|
| [`Bench Software/`](Bench%20Software) | The working software: STM32 firmware for ADCS and TT&C, the OBC program for the Raspberry Pi, the ICD, the ground station and all tests | **Start here.** This is what runs on the boards |
| [`Flight Software/`](Flight%20Software) | The full-feature version, with every feature meant for unattended operation in orbit | Reference only. It is frozen and not changed |
| [`Backup Run/`](Backup%20Run) | Fallback: every sensor wired straight to the Pi, readings sent to a laptop over Wi-Fi, plus an ESP32 sensor node | When the STM32 boards or the radio are not working |

The folder names contain spaces, so put them in quotes in a terminal.

## How the pieces fit

```
 Ground laptop ──LoRa──> TT&C (STM32) ──┐
                                        ├─ I²C (the ICD) ──> OBC (Raspberry Pi, Python)
              ADCS (STM32) ─────────────┘                       ├─ EPS: INA226, pyro
                                                                └─ Payload: light, UV, camera
```

- **ICD**: one interface control document (v0.9) defines the I²C link and the ground radio packets. C headers are the source of truth, and a script generates the Python side so they cannot drift apart.
- **OBC** is the I²C master. It polls ADCS and TT&C, reads power and payload, and runs ground commands.
- **ADCS** and **TT&C** are firmware on STM32F446 boards that run by themselves once powered.
- **Ground**: `gs.py` for commands and files over LoRa, `live_view.py` for the live screen.

## Bench vs Flight

Both are the same system. The bench build drops features that only matter in orbit with nobody watching (holds that lapse when the OBC goes silent, staged power saving, antenna deployment) so the code is easier to follow in a demo. The magnetorquers are a model in both. See [`Bench Software/README.md`](Bench%20Software/README.md) for exactly what was left out.

## Getting started

From `Bench Software/`:

```
python3 firmware/build.py test          # firmware tests on a PC
python3 firmware/build.py arm all       # STM32 images (needs arm-none-eabi-gcc)
pip install pytest
python3 -m pytest -q OBC/tests ICD/tests
```

To run it on real hardware, follow [`HOW_TO_RUN.md`](../HOW_TO_RUN.md) in the repository root, then [`docs/BRINGUP.md`](Bench%20Software/docs/BRINGUP.md) the first time.

## Status

All of it passes its tests on a PC against a simulation of the firmware. Flashing the real boards and the over-the-air radio link have not been tested yet.
