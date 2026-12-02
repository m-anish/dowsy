# dowsy node board, rev B: KiCad redesign

Todo #34 on todo.starstucklab.com. Written 2026-12-01. All dimensions in mm.

## Why

The first board spec (`hardware/atopile-prompt.md`, rev A) was never fabricated.
It carries more than a household tank sensor needs, most of all a 4–20 mA loop
port with its own 15 V boost converter. Anish wants:

1. **A reasonable part count.** Nothing on the board that the product does not
   need.
2. **Tanks no deeper than 1.5–2 m.** Ultrasonic sensing covers that, so the
   pressure-sensor port goes.
3. **Solar power only:** a small panel charging one LiFePO4 cell, as in rev A.
   A LiSOCl₂ primary-cell build was considered and then dropped by Anish
   (2026-12-01).

It should be built in **KiCad**, scripted the way `dowsy_boost` was.

## Goals

- **Power:** one build. Panel → CN3058E linear charger → one LiFePO4 cell.
- **Probe supply:** the ultrasonic probes run at 5.1 V. A 0 Ω bypass lets a
  board skip the boost, if bench tests show the probes reach 2.3 m at battery
  voltage.
- **Sleep current:** at or below rev A's ~11 µA.
- **Deliverables**, through the same pipeline as `dowsy_boost`:
  - schematic PDF;
  - Gerbers;
  - JLCPCB BOM + CPL;
  - clean ERC/DRC;
  - a kicad-happy review.

## Non-goals

- **4–20 mA / hydrostatic sensing.** Removed entirely, including the 15 V
  boost, the shunt and J6.
- **Other power sources.** No primary cells and no USB power.
- **USB on the board.** Flashing stays on the 6-pin UART header.
- **Radio changes.** WiFi to the house router, as rev A. ESP-NOW or sub-GHz
  links are a separate question (see Follow-ups); this board doesn't depend on
  the answer.
- **Firmware changes** beyond what the new pin map forces. They are listed
  under Follow-ups.
- **Ordering boards.** This task ends at fab-ready files.

## Anti-goals (failure even if it "works")

- Anything that draws from the battery in sleep other than the LDO, the
  supervisor, the ESP32 and the CN3058E BAT pin.
- Hand-drawn KiCad files that cannot be regenerated from the scripts.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | No boost: probes on switched VBAT (3.2–3.6 V), with pads for the castellated `dowsy_boost` module as a fallback | Fewest parts. But the evidence that 3.3 V gives enough range is anecdotal and mixed: one vendor calls 3.3 V "spotty", and one field unit was reliable only to ~1.5 m. | Rejected |
| **B** | **On-board 5.1 V MT3608 boost (the reviewed `dowsy_boost` circuit), plus a 0 Ω bypass** | About 7 more parts than A. Probe range is not in doubt, and a board can still skip the boost. | **Chosen by Anish (2026-12-01)** |
| C | DFRobot A02YYUW probe (rated for 3.3 V, UART) | No boost needed, but several times the probe cost in India | Not pursued for rev B; possibly a later option |

The old EasyEDA draft (CN3801 MPPT, USB-C) is stale. `docs/architecture.md`
already replaced it, so it is not a source for this design.

## Design

Rev B is rev A (`hardware/atopile-prompt.md`) with the changes below. Where
this document is silent, rev A's values, parts and LCSC numbers stand.

### Removed from rev A
- **The 4–20 mA loop port.** The whole "4–20 mA LOOP PORT" section goes: Q3,
  U6, its inductor and diode, the 15 V caps, J6, the shunt and the LOOP_ADC
  filter.
- **GPIO2 and GPIO3.** GPIO2 (LOOP_EN#) and GPIO3 (LOOP_ADC) become unused.
  GPIO2 is a strapping pin: it keeps a 10 kΩ pull-up to 3V3, or is left
  floating, which the ESP32-C3 tolerates (builder's call).
- **The green DONE# LED on the charger.** Only the red CHRG# LED stays, so an
  installer can see the panel is wired. *(My call, to save two parts.)*

### Power
- **Solar input:** J1, D1 SS34, DZ1 5.6 V zener, the VIN cap.
- **Charger:** U1 CN3058E, with its ISET resistor (81 mA), the TEMP divider
  (2 R + NTC beside J2) and the CHRG# LED + resistor. Values as rev A.
- **Battery:** J2, the F1 PTC and the Q1 reverse-polarity P-FET, as rev A. The
  cell is wired to J2 and sits in the box, not on the board.
- **VBAT bulk:** 100 µF 1206 + 100 nF.
- **MCU rail:** RT9080-33 LDO → 3V3, and the APX803L-29 supervisor → EN, as
  rev A.

### Sensor power
- **Q2 load switch.** SENSE_EN# on GPIO5 (100 kΩ pull-up) feeds VSW through
  Q2, as rev A.
  - Q2 now feeds the boost's input cap and inductor directly, so it takes the
    `dowsy_boost` review's soft-start fix: series gate R plus gate-to-source C,
    10 kΩ / 100 nF.
  - Firmware must stop the probes before it releases SENSE_EN#.
- **5.1 V boost.** MT3608, with IN = EN = VSW.
  - Circuit and layout rules come from the reviewed
    `~/Documents/KiCad/10.0/projects/dowsy_boost`, including its review fix M2
    (output loop on top copper).
  - **Parts** are the `dowsy_boost` set, not rev A's: B5819W, its 22 µH
    inductor, 22 µF on VSW plus 2 × 22 µF on V5, and the FB pair. Those are
    the parts its review and soft-start model checked. *(My call.)*
  - **Swaps:** if a part is short in JLC stock (< 500), or is extended while a
    Basic equivalent exists, take the swap that review's finding L3 names
    (10 µH inductor, 51k/6.8k FB pair). Note any swap in the README.
- **Bypass, JP_BYP.** A 0 Ω 0805 from VSW to V5 (the probe supply), not fitted
  by default. Fit it and leave out the boost parts (U, L, D) to run the probes
  at VSW.
- **Probe ports J3/J4.** JST-XH 4-pin. Pinout: 1 V5, 2 TRIG, 3 ECHO, 4 GND.
  - TRIG goes through a 1 kΩ series resistor.
  - ECHO goes through a 10 kΩ top / 20 kΩ bottom divider (5.1 V → 3.4 V).
  - **Bypass board:** the echo high is ≤ 3.65 V, and the 20 kΩ bottom
    resistor would pull it down to the edge of the input threshold. So fit
    the top resistor as 0 Ω or 1 kΩ, and leave the bottom one off. The README
    notes this.
- **Unchanged from rev A:** the J5 DS18B20 port, the board NTC and the VBAT
  divider, all on VSW.

### MCU and GPIO map (rev B)

The module is the ESP32-C3-WROOM-02 (PCB antenna). The builder checks the
datasheet for whether the -02U (u.FL connector, external antenna) shares its
pads. If it does, the footprint and keep-out should accept either module, so
an external antenna stays a BOM choice.

| GPIO | Net | Change from rev A |
|---|---|---|
| 0 | VBAT_ADC | — |
| 1 | ONEWIRE | — |
| 2 | (unused, strapping) | was LOOP_EN# |
| 3 | spare, test pad | was LOOP_ADC |
| 4 | NTC_ADC | — |
| 5 | SENSE_EN# | — |
| 6 / 7 | TRIG_A / ECHO_A | — |
| 8 | status LED, strapping | — |
| 9 | BOOT | — |
| 10 | spare, test pad | — |
| 18 / 19 | TRIG_B / ECHO_B | — |
| 20 / 21 | U0RXD / U0TXD | — |

### Board
- **Outline.** 2-layer, 1.6 mm, a plain rectangle.
  - The enclosure will be custom 3D-printed in ASA around the board (Anish,
    2026-12-01), so no bought box constrains it.
  - Make it as small as clean routing, the antenna keep-out and hand-soldering
    of the connectors allow. Expect roughly 60 × 45; rev A's 80 × 50 is the
    ceiling. **Changed 2026-12-02 (Anish):** every part gets its reference and
    value on the silkscreen and the placement is grouped and hand-solderable,
    which uses the full 80 × 50.
- **Mounting.** Four M3 holes (3.2 mm, ≥ 3.5 mm from the edges) for M3 heat-set
  inserts in the printed box. Keep a 1 mm component-free margin around each
  hole for the boss.
- **Connectors.** Through-hole, hand-soldered.
  - JLC assembles SMD only (`assemble_through_hole = false`), so the
    connectors are not in the JLC BOM/CPL.
  - The README lists them with part numbers for hand-fitting.
- **Edges.**
  - Screw terminals J1 (solar) and J2 (battery) on one long edge.
  - JST-XH ports J3/J4/J5 on the other long edge.
  - The antenna at a short edge, with a copper keep-out.
  - J8 and the buttons reachable with the lid off.
- **Silkscreen.**
  - "dowsy · rev B · starstucklab", with the Starstuck Lab mark (as on
    `dowsy_boost`).
  - Connector pin labels and polarity marks, as rev A.
  - "BYPASS" beside JP_BYP.

### Toolchain and where it lives
- **Location:** `hardware/kicad/dowsy_node/` in this repo.
- **Pipeline:** the same scripted pipeline as `dowsy_boost`, copied and
  adapted:
  - SKiDL 3 `circuit.py` → netlist;
  - kicad-sch-api `schematic.py` → drawn schematic;
  - `check_netlist.py`;
  - pcbnew `pcb_layout.py`;
  - kicad-cli ERC/DRC with schematic parity;
  - `kifab bundle`;
  - `kifab readme`.
- **Parts:** JLC Basic wherever one exists.
- **BOM:** one BOM/CPL, with the boost fitted. A bypass build is a README note
  listing the part changes, until the bench test says bypass boards are worth
  ordering. *(My call.)*

## Acceptance

1. ERC and DRC are clean, with schematic parity, and `check_netlist.py` passes.
2. The sleep-path check passes: with SENSE_EN# high, only the RT9080,
   APX803L, ESP32 and CN3058E BAT pin connect to VBAT.
3. There is no copper in the antenna keep-out.
4. A kicad-happy review (kicad + emc + jlcpcb) finds no blocking issues, or
   they are fixed.
5. The fitted part count is recorded in the hardware README. Estimate: about
   54, connectors included.

## Left to the builder
- Passive sizes: ~~0603 by default, 0402 where `dowsy_boost` used it~~. **Changed 2026-12-02 (Anish): 0805 or larger for every resistor and capacitor.**
- Exact placement and routing within the edge rules.
- GPIO2: pull-up or floating.

## Follow-ups (not this task)
- **Enclosure:** an ASA-printed box designed from the final board outline
  (STEP export from KiCad). It needs glands for the panel, cell and probe
  cables, and room for the cell and the two probe driver boards.
- **Firmware:**
  - drop the loop code;
  - wait for the probes to stop before releasing SENSE_EN#, because the
    soft-start turn-off is slow.
- **`docs/architecture.md`:** update to rev B. The loop port is removed and
  the power section changes.
- **Radio range:** if rooftop-to-router WiFi proves weak in the field, the
  options are:
  - an external-antenna module (-02U);
  - ESP-NOW long-range mode to a mains-powered indoor gateway (firmware only).
- **Bench:**
  - probe range at 3.3 V vs 5.1 V at 2.3 m, to decide whether the boost can be
    skipped;
  - sleep current.
