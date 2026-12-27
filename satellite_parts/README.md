# Satellite parts (mechanical)

CAD, 3D-print files and structural analysis for the 2U CubeSat: a 100 × 100 × 200 mm aluminium body with hinged solar panels and an antenna deployer. The enclosure was machined from this CAD by a local fabricator.

The files are SolidWorks (`.SLDPRT`, `.SLDASM`), neutral CAD (`.STEP`, `.IGS`, `.x_t`), meshes (`.STL`, `.3mf`) and ANSYS Workbench output. Open the SolidWorks files in SolidWorks; use the STEP or STL files in anything else.

## Folders

| Folder | Contents |
|---|---|
| `satellite parts/` | The main working folder (below) |
| `step files/` | STEP export of the assembly (`Assem new step 1.STEP`, `Assem new step2.STEP`) for use outside SolidWorks |
| `ansys results/` | ANSYS Workbench project of the structural analysis: `model analysis of cubesat.wbpj` and its `_files` folder with the solver output |
| `battery recycling/` | A separate write-up on battery recycling and an IGES model for ANSYS. Not part of the satellite itself |

### Inside `satellite parts/`

| Item | What |
|---|---|
| `Assem new.SLDASM`, `Assem1.SLDASM`, `Assem2.SLDASM`, `Assem3.SLDASM` | Assemblies, apparently successive revisions. `Assem new` looks newest (largest, with the latest date inside its zip) and has matching IGES, parasolid and STL exports beside it |
| `Part1`–`Part4`, `upper plate`, `lower plate`, `flange`, `square rod`, `hinge pin 1` (`.SLDPRT`) | Individual structural parts |
| `Cubesat Updated/` | A fuller assembly: `Parts/` (frame, locks, panel and antenna assemblies, power supply and flight-computer mock-ups), `Presentations/` (renders), `STL files/`, and `Tests/` (buckling-analysis output) |
| `Cubesat Josh Chang/` | A separate CubeSat model (frame, component assemblies, STL files), kept by name as found. Check whether it is your own work or an outside reference before citing it |
| `3d stl satellite/` | STL and 3mf files prepared for 3D printing (solar panel, plates, hinge pin) |
| `antenna deployment/`, `dipoledeployer_*`, `new assembly antenna*` | The dipole antenna deployer, in several revisions |
| `ansys satellite/` | IGES model used for the analysis |
| `Renderings/`, `*.JPG` | Renders and photos |
| `2U_draft1/`, `*.zip` | Early drafts and zipped copies of single files |

## Notes

- The enclosure has had **no mass, centre-of-gravity, vibration or thermal testing**. The CAD is for a ground engineering model, not a flight structure, and says nothing about fit in a launch deployer.
- The solar array is four panels of 152.3 × 95 mm in two hinged wings, as described in the report.
- Several folders are earlier attempts kept for history. When in doubt, start from `Assem new`.
- The ANSYS result files (`file.rst`, `ds.dat`, `*.mechdb`) are large (about 55 MB together). They can be regenerated from the project.

See the report's mechanical chapter (chapter 3, section 3.7) in [`Documents/report/`](../Documents/report).
