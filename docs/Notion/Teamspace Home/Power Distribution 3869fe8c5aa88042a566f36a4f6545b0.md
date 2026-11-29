# Power Distribution

![image.png](Power%20Distribution/image.png)

The flow has 5 layers. Solar panels on each face feed into the PCU, which runs MPPT to squeeze maximum power regardless of incidence angle. The PCU outputs an unregulated DC bus (roughly 6–8.4 V, tracking battery voltage). The battery both charges from and discharges onto this bus — so in sunlight, panels power everything and top up the battery; in eclipse, the battery takes over completely. The STM32 monitors depth of discharge and can shed non-critical loads. The PDU sits below the bus and uses buck converters or LDOs to produce clean 3.3 V and 5 V rails, with individual load switches per subsystem so the OBC can power-cycle any subsystem over I²C.

**Key design decisions already in notes that**

- STM32 as EPS manager (you noted this explicitly)
- RPi CM4 as OBC on 5 V
- UHF transceiver as a switched load (important — TX draws ~1 W peak, you don't want it on during eclipse if SoC is low)
- Magnetorquers and reaction wheels as sub-loads of ADCS, driven by STM32 H-bridge drivers
- 437 MHz is your registered frequency, so the TT&C node is the gateway for all ground commands

**Reference links for more block diagram examples:**

- ResearchGate has a direct EPS block diagram from a published CubeSat paper — go to
- https://www.researchgate.net/figure/Block-diagram-of-EPS-subsystem_fig7_259509038

[CubePMT_ActaAstronautica.pdf](Power%20Distribution/CubePMT_ActaAstronautica.pdf)

Look into pdf for power diagram 

- The University of Hawaii open textbook "A Guide to CubeSat Mission and Bus Design" has a full EPS chapter with schematics at  https://pressbooks-dev.oer.hawaii.edu/epet302/chapter/5-8-power-management-and-distribution/

- The Aalto-1 CubeSat paper on arXiv (arxiv.org/pdf/2101.10691) has their actual EPS block diagram — battery charge regulators, power conditioning modules, and switched bus architecture — very close to what you're building

https://arxiv.org/abs/2101.10691

- More read on Aalto 1 This is 3U sate close to our thing
    
    The design, integration, testing, and launch of the first Finnish satellite Aalto-1 is briefly presented in this paper. Aalto-1, a three-unit CubeSat, launched into Sun-synchronous polar orbit at an altitude of approximately 500 km, is operational since June 2017. It carries three experimental payloads: Aalto Spectral Imager (AaSI), Radiation Monitor (RADMON), and Electrostatic Plasma Brake (EPB). AaSI is a hyperspectral imager in visible and near-infrared (NIR) wavelength bands, RADMON is an energetic particle detector and EPB is a de-orbiting technology demonstration payload. The platform was designed to accommodate multiple payloads while ensuring sufficient data, power, radio, mechanical and electrical interfaces. The design strategy of platform and payload subsystems consists of in-house development and commercial subsystems. The CubeSat Assembly, Integration & Test (AIT) followed Flatsat -- Engineering-Qualification Model (EQM) -- Flight Model (FM) model philosophy for qualification and acceptance.
    
    The paper briefly describes the design approach of platform and payload subsystems, their integration and test campaigns, and spacecraft launch. The paper also describes the ground segment & services that were developed by the Aalto-1 team.