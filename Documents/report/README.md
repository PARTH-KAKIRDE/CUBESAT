# CubeSat Project Report — working folder

## Layout

- `content/` — report source, one markdown file per chapter. Edit these, then rebuild.
- `images/` — figures: KiCad PCB renders (top/bottom), schematic exports, panel render,
  and project photos/diagrams. Generated 2026-11-26 with KiCad 10 `kicad-cli` + PyMuPDF.
- `build_docx.py` — converts `content/*.md` → `CubeSat_Project_Report.docx`
  (python-docx; handles headings, lists, tables, images, code blocks, bold/italic).
- `CubeSat_Project_Report.docx` — current build output.

## Rebuild

```
python report/build_docx.py
```

## Regenerate PCB images (if boards change)

```
kicad-cli pcb export pdf --mode-single -l "F.Cu,F.SilkS,F.Fab,Edge.Cuts" \
    -o report/images/<name>_pcb_top.pdf <board>.kicad_pcb
kicad-cli sch export pdf -o report/images/<name>_sch.pdf <sch>.kicad_sch
# then rasterize with PyMuPDF (see build history / session notes)
```

## Content notes

- Written from the evidence-based design records in `Documents/Electronics/` +
  `docs/fyp_record.md` + `Software/ICD`. Conflicts resolved to the **final design**:
  2U, Pi CM4, 433 MHz, six sun sensors, INA226.
- Chapter 4 (Mechanical) is a **placeholder** — teammate to supply structure/mass data.
- Front matter has placeholders for names/roll numbers/guide.
- Appendix D consolidates every open item — review before submission.
- Schematic PNGs are full-sheet exports (large); consider exporting per-sheet crops
  or using the PCB renders only if file size matters.
