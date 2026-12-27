# Original panel

The first fabrication panel: the ADCS, EPS and TT&C boards laid out together in one KiCad file (`Panel.kicad_pcb`) so that all three are made in a single order.

| | |
|---|---|
| Layers | 2, 1.6 mm FR-4 |
| Size | 85.05 × 259.03 mm (the boards in a single column) |
| Gerbers | `Panel Gerber/` (Gerber and drill files, KiCad naming) |

## Files

| File | What |
|---|---|
| `Panel.kicad_pcb`, `Panel.kicad_pro` | KiCad panel project |
| `Panel Gerber/` | Gerbers, drill files and the job file |

## Which panel to order from

This is the **original** panel. Two newer versions were generated from it with fixed rules for a particular fabricator, and these are the ones to use:

| Folder | Fabricator | Notes |
|---|---|---|
| [`PANEL_pcbpower/`](../PANEL_pcbpower) | PCB Power (India) | 5 mm frame on all four sides. **Preferred**: it can be made in India, so no import |
| [`PANEL_jlc/`](../PANEL_jlc) | JLCPCB | 5 mm rails top and bottom, JLC layer naming |

Each of those folders has its own README with the layout, a compliance checklist against the fabricator's rules, and how to regenerate the panel.

More detail: [`Documents/Electronics/Panels_and_Fabrication.md`](../Documents/Electronics/Panels_and_Fabrication.md).
