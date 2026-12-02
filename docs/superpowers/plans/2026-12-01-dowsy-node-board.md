# dowsy node board rev B Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A fab-ready, fully scripted KiCad 10 project for the dowsy node rev B: one solar build, a 5.1 V probe boost with a 0 Ω bypass, two ultrasonic ports and a DS18B20 port, on an ESP32-C3-WROOM-02.

**Architecture:** Copy and adapt the `dowsy_boost` pipeline (`~/Documents/KiCad/10.0/projects/dowsy_boost`):
- SKiDL `circuit.py` is the single source of connectivity.
- `schematic.py` draws it, and `check_netlist.py` proves the drawing matches.
- `pcb_layout.py` places parts and hand-routes the boost loop. Freerouting routes the rest.
- kicad-cli ERC/DRC and `kifab bundle` gate the result.
- A pytest file checks the circuit's electrical intent against the netlist.

**Tech Stack:**
- KiCad 10.0.4 (`kicad-cli`, bundled pcbnew Python).
- SKiDL 3.0.0 and kicad-sch-api 0.5.6 (pinned as in `dowsy_boost`).
- kifab 0.2.2, freerouting-cli 2.5.0, pytest.
- kicad-happy skills for the review.

**Spec:** `docs/superpowers/specs/2026-12-01-dowsy-node-board-design.md`. Rev A values, by reference: `hardware/atopile-prompt.md`.

## Global Constraints

- **Units:** all dimensions in mm.
- **Location:** project in `hardware/kicad/dowsy_node/`, project name `dowsy_node`.
- **Power:** solar only: panel → CN3058E → one LiFePO4 cell. No primary-cell parts, no build strap.
- **Rev A rule:** where the spec is silent, rev A's values, parts and LCSC numbers stand.
- **Boost parts:** the `dowsy_boost` set: B5819W, 22 µH, 22 µF on VSW plus 2 × 22 µF on V5, and FB 75k/10k → 5.1 V. If a part has JLC stock < 500, or is extended while a Basic equivalent exists, swap to 10 µH and/or a 51k/6.8k FB pair, and note the swap in the README.
- **Connectors:** through-hole and hand-soldered, so they are not in the JLC BOM/CPL (`assemble_through_hole = false`).
- **Board size:** 2-layer, 1.6 mm, a rectangle no larger than 80 × 50, aiming for about 60 × 45.
- **Mounting holes:** four M3 (3.2 mm), ≥ 3.5 mm from the edges, with a 1 mm component-free ring.
- **Edges:**
  - J1 and J2 screw terminals on one long edge;
  - J3, J4 and J5 JST-XH on the other long edge;
  - the antenna at a short edge, with no copper in its keep-out.
- **Silkscreen:** "dowsy · rev B · starstucklab", the Starstuck Lab mark, pin labels, polarity marks on J1/J2, and "BYPASS" at JP1.
- **Sleep path:** with SENSE_EN# high, only U2 (RT9080), U3 (APX803L), U4 (ESP32) and U1 (CN3058E BAT/FB) draw from VBAT.
- **Git:** don't commit without Anish's OK. When he gives it, commits go on branch `board-rev-b` in the dowsy repo.

## Reference designators (shared by every task)

| Block | Refs |
|---|---|
| Solar input | J1 KF350-2P, D1 SS34, DZ1 1SMA5919, C1 10 µF |
| Charger | U1 CN3058E, R1 15k ISET, R2 3.9k + R3 30k TEMP, RT1 NTC (charge window, beside J2), R4 1k + LED1 red CHRG#, C2 10 µF at BAT |
| Battery | J2 KF350-2P, F1 PTC 0.75 A, Q1 AO3401A (rev-pol), C3 100 µF 1206, C4 100 nF |
| MCU rail | U2 RT9080-33, C5/C6 1 µF, U3 APX803L-29 |
| MCU | U4 ESP32-C3-WROOM-02, C7 10 µF, C8 100 nF, R5 10k + C9 1 µF on EN, SW1 RESET, SW2 BOOT, R6 10k IO9, R7 10k IO8, R8 1k + LED2 status, R9 10k IO2 |
| Sensor switch | Q2 AO3401A, R10 100k pull-up, R11 10k series gate, C10 100 nF gate–VBAT |
| Boost | C11 22 µF (VSW), U5 MT3608, L1 22 µH, D2 B5819W, R12 75k, R13 10k, C12/C13 22 µF (V5), JP1 0 Ω 0805 VSW→V5 **DNP** |
| Probes | J3, J4 JST-XH-4; R14/R15 1k TRIG; R16 10k/R17 20k ECHO_A; R18 10k/R19 20k ECHO_B |
| Sensing | J5 JST-XH-3, R20 4.7k ONEWIRE; R21 10k + RT2 NTC + C14 10 nF (NTC_ADC); R22/R23 470k + C15 10 nF (VBAT_ADC) |
| Programming / test | J8 1×6 header (GND, 3V3, TXD, RXD, EN, IO9); TP1 IO3; TP2 IO10 |

**Nets:**
- power: PANEL_IN, VIN_CHG, BAT_IN, BAT_F, VBAT, 3V3, VSW, V5, GND;
- control: EN, SENSE_EN_N, Q2_GATE, SW, FB;
- probes: TRIG_A/B, ECHO_A/B and their GPIO-side nets ECHO_A_IO/ECHO_B_IO;
- sensing: ONEWIRE, NTC_ADC, VBAT_ADC;
- charger: CHRG_N, TEMP, ISET;
- MCU: IO2_STRAP, LED_N, BOOT, U0RXD, U0TXD, IO3_TP, IO10_TP.

## Review Focus

1. **Dead cell recovering in sun.** The 3V3 rail ramps slowly, so the ESP32 must stay in reset until 3V3 > 2.93 V. Test: U3 RESET drives the EN net, and nothing else drives EN except R5/C9/SW1/J8.
2. **Battery wired backwards.** Q1 must block it. Test: Q1 D=BAT_F, S=VBAT, G=GND.
3. **Panel wired backwards, or a cold-morning Voc above 6.5 V.** Test: D1 anode=PANEL_IN, cathode=VIN_CHG; DZ1 cathode=VIN_CHG, anode=GND.
4. **Boot with nothing attached.** Strapping pins must read high. Test: IO2, IO8 and IO9 each have a 10k to 3V3.
5. **Bypass board built from the README.** JP1 is DNP in the default BOM and sits exactly between VSW and V5. Test in Task 2; the README procedure in Task 5.

---

### Task 1: Project scaffold, environment, JLC parts

**Files:**
- Create in `hardware/kicad/dowsy_node/`:
  - `kifab.toml` (as `dowsy_boost`, with `project = "dowsy_node"` and `assemble_through_hole = false`);
  - `.gitignore` (copy from `dowsy_boost`);
  - `fp-lib-table`, `sym-lib-table`;
  - `lib/dowsy/art/` (copy the logo SVG);
  - `make_footprints.py`, `logo_svg.py` (copy, rename the project);
  - `Makefile`.
- Create: `hardware/kicad/dowsy_node/layout/empty_board.kicad_pcb`. Copy the `dowsy_boost` one; it is the pcbnew seed.

**Interfaces:**
- Produces: `.venv/bin/python` with skidl 3.0.0, kicad-sch-api 0.5.6, pillow and pytest.
- Produces: `lib/jlcpcb/jlcpcb.pretty` with every SMD part's footprint and 3D model, plus `lib/dowsy/dowsy.pretty`, which has `Logo_StarstuckLab_5mm`.
- Produces: `Makefile` targets `net`, `sch`, `check`, `erc`, `pcb`, `route`, `drc`, `bundle`, `readme` and `all`. Each later task fills its own target.
- Produces: `PARTS` in `hardware/kicad/dowsy_node/parts.py`, a dict of ref → (LCSC#, footprint name, value), filled from the table above. Later tasks import it.

- [ ] **Step 1:** Run `kifab init` in the new folder, or copy `dowsy_boost`'s config files. Then:

  ```bash
  uv venv --python 3.13 .venv
  uv pip install --python .venv/bin/python skidl==3.0.0 kicad-sch-api==0.5.6 pillow pytest
  ```

- [ ] **Step 2:** For each SMD LCSC number in rev A plus the `dowsy_boost` boost set, check JLC stock and Basic/Extended status (kicad-happy `lcsc` skill or `kifab component`). Apply the swap rule from Global Constraints. Record the final numbers in `parts.py`.
- [ ] **Step 3:** `kifab component add <LCSC#>` for each part.
  - Expected: footprints appear in `lib/jlcpcb/jlcpcb.pretty`, and `kifab.lock` lists each one.
- [ ] **Step 4:** From the Espressif ESP32-C3-WROOM-02 and -02U datasheets, check whether the two share pad layout and pin numbering. Write the answer and the keep-out dimensions as a comment block at the top of `parts.py`.
- [ ] **Step 5:** `$KPY make_footprints.py`.
  - Expected: `lib/dowsy/dowsy.pretty/Logo_StarstuckLab_5mm.kicad_mod` exists.
- [ ] **Step 6:** `kifab check`.
  - Expected: no errors (rules drift is fine before a board exists).

### Task 2: Circuit (SKiDL) with intent tests

**Files:**
- Create: `hardware/kicad/dowsy_node/circuit.py`
- Create: `hardware/kicad/dowsy_node/netlist.py`, which moves `_sexp` / `_find` / `nets(netfile) -> dict[str, frozenset[tuple[str, str]]]` out of `dowsy_boost/check_netlist.py`.
- Test: `hardware/kicad/dowsy_node/tests/test_circuit.py`

**Interfaces:**
- Consumes: `PARTS` from `parts.py`.
- Produces: `dowsy_node.net` (from `circuit.py --no-schematic`). It uses the ref designators and net names above, with the pin names of KiCad's official symbols.
- Produces: `netlist.nets(path)`, used by Task 3's `check_netlist.py` and by the tests.
- Produces: a field `DNP` = "1" on JP1, and on nothing else.

- [ ] **Step 1:** Write `tests/test_circuit.py`. A module fixture runs `circuit.py --no-schematic` and loads `nets("dowsy_node.net")`. Tests:
  - **Removed parts:** `test_no_loop_port`: no net name contains "LOOP"; there is no U6, Q3 or J6.
  - **Boost:** `test_boost_setpoint`: 0.6 × (1 + R12/R13) is within 5.1 V ± 2%. Values come from the part value fields.
  - **Charger:** `test_charge_current`: 1011 × 1.205 / R1 is within 75–90 mA.
  - **Sleep path:** `test_sleep_path`: every (ref, pin) on VBAT is in {Q1.S, C3, C4, C2, U1.BAT, U1.FB, U2.VIN, U2.EN, C5, Q2.S, R10, C10}. In particular, no R22, R21, R20 or J-pin is on VBAT.
  - **Switched dividers:** `test_dividers_on_vsw`: R22 top, R21 top, R20 and J5.1 are on VSW.
  - **Bypass link:** `test_bypass_link`: JP1's pins are on {VSW, V5}, and JP1 is DNP.
  - **Echo dividers:** `test_echo_dividers`: R16 is ECHO_A→ECHO_A_IO and R17 is ECHO_A_IO→GND, with values 10k/20k. The same holds for R18/R19 on B.
  - **Pin map:** `test_gpio_map`: U4's IO0..IO21 nets equal the spec's GPIO table (IO0 VBAT_ADC, IO1 ONEWIRE, IO2 IO2_STRAP, IO3 IO3_TP, IO4 NTC_ADC, IO5 SENSE_EN_N, IO6 TRIG_A, IO7 ECHO_A_IO, IO8 LED_N, IO9 BOOT, IO10 IO10_TP, IO18 TRIG_B, IO19 ECHO_B_IO, IO20 U0RXD, IO21 U0TXD).
  - **Review Focus 1–4:**
    - `test_supervisor_holds_en`;
    - `test_reverse_battery_fet`;
    - `test_panel_protection`;
    - `test_strapping_pullups` (IO2, IO8 and IO9 each reach 3V3 through a 10k).
- [ ] **Step 2:** `.venv/bin/pytest tests/test_circuit.py -v`.
  - Expected: FAIL (no `circuit.py`).
- [ ] **Step 3:** Write `circuit.py` from `dowsy_boost/circuit.py`'s pattern, using its `part(lib, name, ref, fp, lcsc, value)` helper.
  - Pin-level connections follow rev A, minus the loop section, with the spec's changes.
  - PWR_FLAGs go on VBAT, VSW, V5, 3V3 and GND.
  - J8 pin order is 1 GND, 2 3V3, 3 TXD(IO21), 4 RXD(IO20), 5 EN, 6 IO9.
- [ ] **Step 4:** `.venv/bin/pytest tests/test_circuit.py -v`.
  - Expected: all PASS.

### Task 3: Schematic drawing, netlist parity, ERC

**Files:**
- Create: `hardware/kicad/dowsy_node/schematic.py`, adapted from `dowsy_boost/schematic.py`. Keep its quirk handling: `pin_offset`, `_mirror`, `_place_fields`, `_justify_text`, `_vendor_symbols`.
- Create: `hardware/kicad/dowsy_node/check_netlist.py`, which uses `netlist.nets`.
- Output: `dowsy_node.kicad_sch` (and `.kicad_pro` via kifab/kicad-cli).

**Interfaces:**
- Consumes: `dowsy_node.net`, `PARTS`.
- Produces: `dowsy_node.kicad_sch`, with the same refs as the netlist, the DNP flag on JP1, and footprints from `lib/jlcpcb` / `lib/dowsy`.

- [ ] **Step 1:** Write `schematic.py`. Draw labelled sections, laid out left→right on an A4 or A3 sheet:
  - SOLAR + CHARGER;
  - BATTERY + 3V3;
  - MCU;
  - SENSOR POWER + BOOST;
  - PROBES + SENSING.

  Local net labels are fine between sections.
- [ ] **Step 2:** `.venv/bin/python schematic.py && .venv/bin/python check_netlist.py`.
  - Expected: `identical`, exit 0.
- [ ] **Step 3:** `kicad-cli sch erc --severity-error --exit-code-violations dowsy_node.kicad_sch`.
  - Expected: exit 0.
- [ ] **Step 4:** `kicad-cli sch export pdf` to `build/schematic.pdf`. Open the PDF and check that the sections are readable and that no text overlaps symbols.

### Task 4: PCB placement, routing, DRC

**Files:**
- Create: `hardware/kicad/dowsy_node/pcb_layout.py`, adapted from `dowsy_boost/pcb_layout.py`. Reuse its `place`, `P`, `track`, `via`, `rect` and `text` helpers.
- Create: `hardware/kicad/dowsy_node/route.py`. It exports Specctra DSN from pcbnew, runs `freerouting-cli -de board.dsn -do board.ses -mp 20`, imports the SES and refills zones.
- Create: `hardware/kicad/dowsy_node/tests/test_board.py`.
- Output: `dowsy_node.kicad_pcb`.

**Interfaces:**
- Consumes: `dowsy_node.net`, `layout/empty_board.kicad_pcb`, and the footprint libraries.
- Produces: `dowsy_node.kicad_pcb`, routed, with GND pours on both layers and stitching vias.

- [ ] **Step 1:** Write `tests/test_board.py`. It loads the board with KiCad's Python (`$KPY -m pytest`). Tests:
  - `test_outline_size`: the Edge.Cuts bbox is ≤ 80 × 50.
  - `test_mounting_holes`: 4 NPTH/PTH holes of 3.2 mm, each ≥ 3.5 mm from the edges, with no footprint courtyard within 1 mm of the hole edge.
  - `test_connector_edges`: J1 and J2 lie within 3 mm of the same long edge; J3, J4 and J5 lie within 3 mm of the opposite long edge.
  - `test_antenna_keepout`: no track, via, pad or zone copper on either layer inside U4's antenna keep-out rectangle (from Task 1's notes). The rule area exists and is set to "no copper".
  - `test_all_routed`: the board's unrouted connection count is 0.
- [ ] **Step 2:** Run the tests.
  - Expected: FAIL (no board).
- [ ] **Step 3:** In `pcb_layout.py`, place everything and draw the outline, holes, keep-out rule area and silkscreen. Rules:
  - U4 antenna overhanging or flush at a short edge;
  - boost U5/L1/D2/C11–C13 clustered, with the output loop hand-routed on F.Cu per `dowsy_boost` review M2;
  - U1's exposed pad to a GND area with ≥ 6 vias;
  - RT1 within 5 mm of J2;
  - SW1, SW2 and J8 reachable from the top.
- [ ] **Step 4:** `route.py`.
  - Freerouting must not touch the hand-routed boost tracks: lock them before export.
  - Then add the GND pours (both layers) and refill.
- [ ] **Step 5:** `$KPY -m pytest tests/test_board.py -v`.
  - Expected: all PASS.
- [ ] **Step 6:** `kicad-cli pcb drc --schematic-parity --severity-error --exit-code-violations dowsy_node.kicad_pcb`.
  - Expected: exit 0.

### Task 5: Fab outputs and README

**Files:**
- Modify: `hardware/kicad/dowsy_node/README.md`. The kifab block is generated; the hand-written sections are added.
- Output: `build/` (Gerbers zip, `dowsy_node_bom_jlcpcb.csv`, `dowsy_node_cpl_jlcpcb.csv`).

- [ ] **Step 1:** `kifab bundle --stock`.
  - Expected: success.
  - The BOM has no J*, SW* (if THT) or JP1 rows.
  - Every BOM row has an LCSC number.
  - The CPL refs equal the BOM refs.
- [ ] **Step 2:** Write the README sections, in `dowsy_boost`'s style:
  - **What this is:** rev B versus rev A.
  - **Hand-fitted parts:** J1–J5 and J8, with part numbers.
  - **Bypass build:** fit JP1 0 Ω; leave off U5, L1 and D2; R16/R18 → 0 Ω or 1k; leave off R17/R19.
  - **Part count:** total fitted, with SMD and THT split.
  - **Swaps:** any made under the swap rule.
  - **How it is built:** the Makefile targets.
- [ ] **Step 3:** `kifab readme --views top,bottom,iso`.
  - Expected: renders in `images/`, and the BOM table is filled.
- [ ] **Step 4:** `make all` from a clean `build/`.
  - Expected: every step from netlist to bundle succeeds with no manual edits.

### Task 6: Design review and fixes

**Files:**
- Create: `hardware/kicad/dowsy_node/reviews/2026-12-0X-kicad-happy.md`
- Modify: whichever scripts the fixes touch.

- [ ] **Step 1:** Run kicad-happy `kicad`, `emc` and `jlcpcb` analyses on the schematic and the PCB. Write the findings in the `dowsy_boost` review format: verdict, then findings by severity, each with evidence.
- [ ] **Step 2:** Fix every blocking (High/M-level) finding in the scripts, then re-run `make all` and both pytest files.
  - Expected: green, and the review gets an addendum stating each finding as resolved or accepted, with reasons.

### Task 7: Project docs and todo

**Files:**
- Modify: `docs/architecture.md`:
  - §1: three ports → two ultrasonic + DS18B20;
  - §2: the 4–20 mA row becomes "removed in rev B";
  - §4: diagram and text, with the boost/bypass and no loop;
  - pin map: IO2, IO3 and IO10;
  - §8: open items.
- Modify: `hardware/atopile-prompt.md`: add one line at the top saying it is rev A, superseded by `hardware/kicad/dowsy_node/`.

- [ ] **Step 1:** Make the doc edits.
- [ ] **Step 2:** `grep -n "4–20\|LOOP" docs/architecture.md`.
  - Expected: only "removed in rev B" mentions remain.
- [ ] **Step 3:** Post a comment on todo #34 with:
  - what was built and where;
  - the part count;
  - the review verdict;
  - the follow-ups (firmware, enclosure, bench tests, radio range).

  Set `waiting_on` to anish. Use `~/Documents/GitHub/todo/tools/todo.sh POST /items/34/comments`.
