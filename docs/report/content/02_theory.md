# Chapter 2 — Theoretical Background and Design Methodology

## 2.1 CubeSat Form Factor and Standards

The CubeSat standard defines a 10 × 10 × 10 cm unit (1U) with a mass of up to 1.33 kg per
U for typical deployers (the project's CDS Rev 14 reference uses 2 kg per U, giving a
4 kg limit for 2U). Units stack along one axis; this project uses the 2U configuration
(10 × 10 × 20 cm). Standard interfaces include the PCB form factor (84 × 84 mm class
boards in this project, on a common 74 × 76 mm mounting-hole pattern), the deployer
interface rails, and separation switches.

## 2.2 Attitude Determination and Control Theory

### 2.2.1 Attitude control approaches

- **Passive control:** gravity-gradient stabilization (elongated mass distribution aligns
  the long axis to the local vertical) and magnetic hysteresis damping. Low power but
  coarse pointing.
- **Active control:** sensors determine attitude; actuators apply torque. Actuator types
  include magnetorquers (used here), reaction wheels (deferred — require power and
  desaturation), and thrusters (out of scope).

### 2.2.2 Detumbling and the B-dot law

After deployment the spacecraft tumbles. The B-dot law commands a magnetic dipole

  m = −k · dB/dt

which opposes the field change and extracts rotational energy through interaction with
Earth's field. It is the lowest-power active detumble method and needs only a
3-axis magnetometer and 3-axis magnetorquers — matching this project's minimal sensor
suite. Gyro data is used to refine the estimate and to propagate the Sun direction between
sun-sensor samples.

**Time multiplexing is mandatory:** coil current produces a magnetic field orders of
magnitude larger than Earth's, so the magnetometer must be sampled only while coils are
off. The ADCS firmware implements a strict cycle — de-energize, settle 20 ms, measure,
compute, re-energize — verified in simulation on every sample.

### 2.2.3 Magnetorquer sizing

The dipole moment is m = N·I·A (turns × current × coil area). The required dipole for
detumbling within a few orbits is on the order of 0.01–0.05 A·m² per axis (project notes
carry both figures; the final air-core coil parameters are recorded in the ADCS chapter).
The DRV8833 drivers limit coil current to ~200 mA per axis via a 1 Ω sense resistor, so
coil turns and area must be chosen to reach the required dipole within that current cap.

PCB-trace coils were evaluated and rejected: even at 3 oz copper the achievable dipole was
~537× below the requirement, and the required trace area was too large for the 2U
envelope. The final design uses off-board air-core coils on JST-PH connectors.

### 2.2.4 Sun sensing

BPW34 photodiodes in a transimpedance-amplifier (TIA) front end feed the STM32's ADC.
Six faces are populated on the board (one per side face plus zenith/nadir as fitted).
Firmware uses the brighter diode of each opposite pair, applies sunlight/eclipse
thresholds, and propagates the Sun vector with the gyro between samples. Dead-diode
detection reclassifies a failed channel as HIDDEN rather than a false eclipse.

## 2.3 Electrical Power System Theory

### 2.3.1 Solar array sizing

Array power at incidence angle θ: P = I₀·cosθ·η·A. For a tumbling spacecraft the
cosine factor averages well below 1, so area margin is essential. The project sized the
array on a ~6 W baseline load with margin; see Chapter 10 for the final numbers.

### 2.3.2 MPPT charging

The CN3722-based 2S MPPT charger module tracks the panel's maximum power point and
charges the 2S Li-ion pack (8.4 V full). The charger and BMS module autonomously switch
between solar and battery; the bus voltage equals battery voltage (~6.2–8.4 V).

### 2.3.3 Power distribution

Two independent buck regulators step the battery bus down to 5 V (XL4015 module) and
3.3 V (MP1584 module). The 3.3 V rail feeds the STM32 boards, sensors and radio; the 5 V
rail feeds the OBC and the magnetorquer coil drivers. Distribution is protected by
polyfuses (F1–F6) on every feed; there are no switched loads on the EM board (load
switching is deferred to the flight model).

### 2.3.4 Power monitoring

An INA226 high-side monitor sits between the battery bus and the distribution rail,
reporting bus voltage and total load current to the OBC over I2C. The OBC estimates
solar input power, state of charge and charge/discharge state from voltage trends,
load current and sun/eclipse flags.

## 2.4 Communications Theory

### 2.4.1 LoRa physical layer

LoRa is a chirp-spread-spectrum modulation: the spreading factor SF spreads each symbol
over 2^SF chips, trading data rate for processing gain (~SF dB of sensitivity
improvement). The project uses SF9, 125 kHz bandwidth, CR 4/8, explicit header, CRC on.
Raw bit rate ≈ 1.1 kbit/s; airtime for a 24-byte packet ≈ 280 ms.

### 2.4.2 Link budget

Free-space path loss at 433 MHz over a 600 km slant range is ~141 dB at zenith and up to
~154 dB at the horizon. With 10 dBm transmit power and unity-gain antennas the link is
marginal at SF9; SF11/SF12 or antenna gain restores margin. The earlier project decision
to drop the external PA/LNA was based on a link budget that could not be fully reproduced
from surviving records — flagged as an open item for the flight model.

### 2.4.3 Protocol design

The custom ground link (GL v4) uses 24-byte maximum packets: SAT_ID | TYPE | SEQ | body
| CRC16 (CCITT-FALSE). Commands carry an HMAC-SHA256 authentication tag and a monotonic
counter for replay protection. Telemetry flows through OBC beacons; file downlink uses
Selective-Repeat ARQ with CRC-32. Emergency commands (ECMD) are authenticated with a
separate key and executed by the TT&C MCU itself so that a hung OBC cannot block the
safety path.

## 2.5 Design Methodology

The project followed an iterative, evidence-driven methodology:

1. **EM-first scoping** — only features testable on the bench within one semester.
2. **Module over bare IC** — MPU-6050, MMC5983MA, RFM98W and buck modules instead of
   discrete implementations, to control risk.
3. **Design records** — every subsystem maintains an evidence-based design record
   (sources, status tags, revision history, open items) so that report claims can be
   traced to files.
4. **Verification hierarchy** — ERC/DRC clean, firmware unit tests on PC, host
   simulation of the whole satellite, then bench bring-up. Nothing is claimed tested
   without evidence.
5. **Honest trade-off documentation** — rejected options (PCB-trace coils, external
   PA/LNA, 4-layer ADCS board, UV sensor) are recorded with reasons.
