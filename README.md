# IP2369 · 45 W bidirectional charger

[中文下单与验收](下单与验收.md) · [Project notes](https://frostmoonrui.com/en/notes/ip2369-45w/) · [Assembly files](production/)

![Rev 1.3 assembly](renders/3D_iso.png)

Rev 1.3 fits 57 top-side placements on a 38.80 × 24.50 mm six-layer PCB. Open [the board project](ip2369_45w_charger.kicad_pro) in KiCad 10 with the local libraries intact. The separate [framed project](ip2369_45w_charger_frame.kicad_pro) adds a 74 mm square production frame.

Compare the [BOM](production/JLCPCB_BOM.csv) and [placements](production/JLCPCB_CPL.csv) with the [assembly view](renders/Assembly_top.png) before using the [Gerbers](production/gerbers.zip). Confirm U1 availability, J1 anchor soldering and via filling with the fabricator.

The archived [DRC](drc_report.json) reports zero violations and zero unconnected items. Check ignored rules in both reports. 45 W is the configured ceiling. Sustained output, thermal performance and protection behavior still require bench testing.

Maintained by CacheTide.
