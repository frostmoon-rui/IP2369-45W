# IP2369 · 45 W bidirectional USB-C charger

**Rev 1.4 · KiCad 10 · Six layers · 38.80 × 24.50 mm**

[中文下单与验收](下单与验收.md) · [Illustrated notes](https://frostmoonrui.com/en/notes/ip2369-45w/) · [Schematic PDF](renders/ip2369_45w_charger_sch.pdf) · [STEP model](production/ip2369_45w_charger.step)

![Rev 1.4 board with USB-C, eight-position switch and horizontal NTC connector](renders/3D_iso.png)

All 57 placements are on top. The bottom has an exposed ground pad under U1 and no components. Allow clearance for solder at the four USB-C anchor slots. Open the [unit project](ip2369_45w_charger.kicad_pro) or the [single-board 74 × 74 mm production frame](ip2369_45w_charger_frame.kicad_pro) with the local libraries intact.

## Changes in Rev 1.4

- The circuit and [BOM](production/JLCPCB_BOM.csv) are unchanged. Moving R1, C16 and C17 increased nominal clearance between L1 and the two capacitors from 0.25 to 0.56 mm. Use the [new placement file](production/JLCPCB_CPL.csv) with the [matching Gerbers and drills](production/gerbers.zip).
- Q1 has separate drain apertures. U1 pads 61–64 each have two windows. [Compare the stencil layouts](renders/Stencil_compare.png).
- The nearest via hole is 1.149 mm from a USB-C anchor slot. The battery bus and two inductor connections are wider. The [DC estimates](reports/DC_estimates.json) cover selected copper paths only.

## Verification and assembly

| Check | Rev 1.4 result |
|---|---|
| KiCad 10.0.9, unit and frame | Zero reported DRC or ERC violations, unconnected items or schematic mismatches |
| [Gerber and drill readback](reports/fabrication.json) | 226 numbered pads, 56 logical nets, one intentional JP1 bridge, zero unexpected shorts or opens |
| [Placement comparison](reports/CPL_to_Gerber.csv) | All 217 numbered pads on the 57 mounted parts match the Gerber centers |
| [Nominal STEP geometry](reports/STEP_bounds.txt) | 1,596 component pairs checked, minimum XY envelope clearance 0.31 mm |

See the active and ignored checks in the [unit DRC](drc_report.json), [unit ERC](erc_report.json), [frame DRC](reports/drc_frame.json) and [frame ERC](reports/erc_frame.json). Some models are simplified. Confirm U1 procurement, machine orientation, via filling and capping, and J1 anchor soldering with the assembler. Use the [placement drawing](renders/Assembly_top.png) and [fabrication notes](工厂备注.txt).

**No bench validation yet.** R24 sets a 45 W ceiling. Sustained power, efficiency, wake-up behavior, protection and temperatures still require measurements. JP1 ships closed with a fixed resistor, so the board cannot sense cell temperature in this configuration. Configure both switch groups with all power disconnected and use a protected battery system.

## Reproduce the checks

Verify the checkout against [SHA256SUMS](reports/SHA256SUMS.txt) before regenerating files. KiCad exports include timestamps. The local netlist can contain absolute paths and is intentionally excluded from Git.

```powershell
kicad-cli sch export netlist --format kicadsexpr -o ip2369_45w_charger.net ip2369_45w_charger.kicad_sch
python scripts/gen_pcb.py
python scripts/export_jlc.py kicad-cli
kicad-cli sch erc --severity-all --format json --exit-code-violations -o reports/erc_frame.json ip2369_45w_charger_frame.kicad_sch
python scripts/inspect_cam.py
python scripts/verify_fabrication.py
python scripts/check_placement.py
./scripts/render.ps1 -Cli kicad-cli
```

These scripts use KiCad 10, Python with kiutils, gerbonara, NumPy, Shapely 2 and PyMuPDF, and PowerShell. The optional STEP and DC tools use OCP and SciPy. To reproduce a before-and-after comparison, supply a Rev 1.3 project directory with its own locally generated netlist to the DC and stencil scripts.
