# dowsy node rev B: pre-order design review

Date: 2026-12-01. kicad-happy 3.0.2 (`kicad`, `emc` skills), KiCad 10.0.4, analysis run
`analysis/2026-12-01_2257-2`. First review of this board, so there is no previous-review delta.
Rev A was never laid out.

## Verdict: ready to order, after one decision (H1)

- **Clean checks:**
  - ERC 0 errors.
  - DRC 0 items at every severity, with schematic parity.
  - 0 unconnected.
  - The drawn schematic is identical to the SKiDL circuit (37 nets).
  - 32/32 intent and mechanical tests pass.
  - `kifab bundle` succeeds.
- **The one open item, H1:** a design decision on panel size, not a board defect.
- **Fixed during this review:** M1, vias inside SMD pads.

| # | Severity | Finding | Status |
|---|---|---|---|
| H1 | High | DZ1 clamp dissipates 0.6 W (0.5 W panel) to 1.2 W (1 W panel) with a full cell in full sun | **Decide:** limit the panel to 0.5 W, then bench-check |
| M1 | Medium | Freerouting placed 16 vias inside SMD pads (5 on the ESP32 module) | **Fixed** (see below) |
| M2 | Medium | Sleep current about 14 µA, about 3 µA over the spec's ~11 µA goal | Accept (stock-forced supervisor) |
| L1 | Low | 5 "major" / 15 "partial" reference-plane gaps (GP-001) | Accept: slow signals on a 2-layer board |
| L2 | Low | MT3608 harmonics fall in the 30–216 MHz bands (SW-001) | Accept: runs about 1 s per report; hot loop is the reviewed dowsy_boost geometry |
| L3 | Low | No ESD/TVS parts on the probe, DS18B20 and panel lines | Accept for rev B; consider for rev C |
| L4 | Low | No fiducials (FD-001) | Accept: JLC assembles single boards from pads |
| L5 | Low | U3 has no dedicated decoupling capacitor (DC-001) | Accept: the TPV803 datasheet asks for no bypass, U3 draws a few µA, and it now sits on VBAT with the reset parts (see addendum) |
| I1 | Info | U2 (C841192) is Tech Public's RT9080-33GJ5, not Richtek's | Pinout and ratings checked against Tech Public's datasheet |
| I2 | Info | Polarized parts: LEDs (pad 1 = anode), D1, D2, DZ1 | Check orientation in JLC's placement preview, as kifab also advises |

## Addendum 2026-12-02: 0805 passives and re-layout

Anish asked for three things: every passive 0805 or larger, a tidier hand-solderable placement
with the charger around the solar input, and a reference and value on the silkscreen for every
part.

**What changed:**
- **Parts:** all 0402/0603 resistors and capacitors became 0805 JLC Basic parts with the same
  values (the 75k is "preferred"). New MPNs were added, and the unused small footprints were
  removed from `lib/jlcpcb`.
  `tests/test_circuit.py::test_passives_at_least_0805` went RED→GREEN.
- **Board:** now 80 × 50 mm, the spec's ceiling. Holes are 4 mm from the corners.
- **Blocks:**
  - charger (D1, DZ1, U1, R1–R4, LED1, C1, C2) around J1;
  - battery parts and RT1 by J2;
  - 3V3 parts under the module;
  - probe and DS18B20 resistors in rows under their connectors;
  - reset/boot/status parts by J8 and the buttons.
- **Silkscreen:** every part is labelled (`test_silk_labels` went RED→GREEN). The LEDs carry an
  anode dot, and the screw terminals a "+" at pin 1.
- **Back silkscreen:** a label beside every pin of J1–J5 and J8 (`test_back_pin_labels`
  went RED→GREEN), panel and cell notes, a 7.5 mm logo and dowsy.starstucklab.com.
- **Boost core:** the same topology and hot-loop order (L1→U5.SW→D2→C12/C13→U5.GND on top
  copper), opened up for 0805 parts and labels. The loop is a few mm longer than on
  dowsy_boost.
  - The FB divider (R13/R12) now stands upright on U5's centre line, so FB runs under the IC
    body, clear of EN.
  - C11 sits 1.4 mm from U5.IN; EMC DC-001 for U5 is cleared.

**Re-verified** on run `2026-12-02_0724-2`, plus the PCB/EMC re-run after the C11 move:

| Check | Result |
|---|---|
| ERC / DRC (all severities, schematic parity) | 0 |
| Tests | 35/35 (39/39 after the final review) |
| `kifab bundle` | OK: 56 SMD, 62 fitted, no 0402/0603 passives in the BOM |
| Analyzer errors | Unchanged in kind: GP-001 heuristic plane gaps on slow nets, SW-001 boost harmonics |
| Vias in pads | None |

**One accepted change.** DC-001 now flags U3 (TPV803S): it sits with the reset parts it drives
(R5, C9, SW1), away from the 3V3 caps. The TPV803 datasheet asks for no bypass capacitor, and U3
draws 2.2 µA. Accepted (it was L5).

## Final whole-project review (2026-12-02)

A fresh reviewer read the spec, the plan, the ledger, the scripts, the board and the datasheets.

**Verdict:** ready to order with fixes.

**Confirmed against the datasheets:**
- every IC pinout on the actual JLC footprints;
- diode and LED polarity;
- the switch pairing;
- the five plan focus items;
- the values (81 mA, 0–50 °C, 5.10 V, the soft-start timing);
- the antenna overhang against Espressif's land pattern.

**Fixed, each with a test that failed first:**

| Finding | Fix | Test |
|---|---|---|
| Power nets routed at 0.25 mm: the net-class patterns missed KiCad's "/VBAT" names | Patterns now match "/VBAT" etc.; power nets route at 0.5 mm | `test_power_track_widths` |
| U3 on 3V3 would reset the ESP32 during WiFi bursts with the cell at ~3.2–3.3 V (3V3 ≈ cell − 0.3 V) | U3 now watches VBAT: it holds EN while the cell itself is below 2.93 V | `test_supervisor_holds_en` |
| R5 10k drew ~0.3 mA from a flat cell while U3 held reset | R5 = 100k (C149504): ~33 µA in that state; EN RC 100 ms, under U3's 200 ms | `test_supervisor_holds_en` |
| CN3058E DONE# floated; the datasheet says to ground an unused status output | DONE# to GND | `test_charger_pins` |
| JP1 not marked "BYPASS" (a spec requirement) | Value label "BYPASS" | `test_jp1_marked_bypass` |
| C1's label within JLC's 0.15 mm clip zone of L1.1 | Boost core moved 0.5 mm right | `check_silk.py`, run by `make drc`, uses KiCad's own text and pad outlines |
| LED anode dots contradicted the footprints' cathode brackets | Dots removed | `test_no_loose_silk_dots` |
| Via-in-pad test tolerated a 0.25 mm overlap | Now checks that the via disc doesn't overlap the pad, at the pad's real orientation | `test_no_via_in_smd_pad` |
| Silk-label test accepted any text as the value | Compares against the part's value | `test_silk_labels` |
| Makefile `pcb` built from a possibly stale schematic | `pcb: sch` | — |
| Schematic PDF deliverable missing | `make pdf` → `build/dowsy_node_schematic.pdf` | — |
| Sleep current understated: TPV803S is 2.2 µA at 1.8 V, ~4 µA at 3.3 V | Docs now say ~14 µA | — |

Wiring notes are in the README: flash with the cell fitted and leave the adapter's 3V3 off; a
reversed cell is blocked, but trickle-charged in sun with LED1 lit.

**Minor findings, fixed 2026-12-02** (Anish: "fix everything else"; J1/J2 stay screw terminals):

| Finding | Fix | Test |
|---|---|---|
| Echo high 3.4 V above VIH max once 3V3 < 3.1 V | Divider 10k/15k: 3.06 V; bypass build uses R16/R18 = 1k | `test_echo_dividers` |
| C9 (EN RC) ~70 mm from U4's EN pin | C9 right under U4 pin 2 | `test_en_cap_at_module` |
| EN once cut the boost's return plane on B.Cu | B.Cu no-tracks rule area under the boost core | `test_boost_return_plane_clear` |
| Same-net vias 0.02–0.04 mm from SMD pads | Freerouting sees SMD pads 0.15 mm larger, plus a post-route nudge: every via now clears every SMD pad by ≥ 0.1 mm | `test_vias_clear_of_pads` |
| `test_antenna_keepout` couldn't fail | Also asserts the antenna strip is off the board | `test_antenna_keepout` |
| Tests rewrote the date-stamped netlist | `circuit.py --out`; the tests write a temp file | `test_circuit` fixture |
| GPIO5 reset state (declined to judge) | Checked: no pull at or after reset (ESP32-C3 datasheet v2.5, Table 2-1), so Q2 stays off through boot | — |

**Also on 2026-12-02:**
- The LEDs became 0805 (NCD0805R1, C84256). `test_passives_at_least_0805` now judges every part by its footprint size.
- Routing now drops dangling stubs.
- `starved_thermal` is ignored, because thermal spokes vary per route; unconnected items still fail DRC.

## H1: DZ1 dissipation

**Mechanism.** With the cell full, the CN3058E stops drawing current. The panel's short-circuit
current then flows into DZ1 (1SMA5919, 5.6 V) at about 5.6 V. The helper script
`analysis/helpers/power_checks.py` gives:

| Panel | Isc | P(DZ1) | Rise at 60 / 100 °C/W |
|---|---|---|---|
| 5 V 0.5 W | ~110 mA | 0.62 W | +37 / +62 °C |
| 5 V 1 W | ~220 mA | 1.23 W | +74 / +123 °C |

**Why it matters.** The box is sealed and sits on a roof. A 1 W panel can take DZ1 past its
junction limit, and it heats the CN3058E and the cell next to it.

**Scope.** This was in rev A's design and open items. Rev B did not introduce it, and the layout
cannot remove it.

**Recommendation:**
- Specify a **5 V, 0.5 W** panel.
- Measure DZ1's temperature in full sun with a full cell.
- If a bigger panel is ever wanted, replace the zener clamp with a current-limited input. That is a
  rev C topology change.

## M1: vias in SMD pads (fixed)

**What happened.** The first routing put 16 vias inside SMD pads:
- five on U4 (pins 10, 13, 14, 15, 18);
- also SW1, SW2, U3, DZ1, C9, C15, R6, R9, TP1 and TP2.

**Why it matters.** Open vias in pads wick solder away from the joint during reflow. On the module
that can leave a pin unsoldered.

**Cause.** Freerouting 2.6 ignores the DSN `(control (via_at_smd off))` statement.

**Fix.** `route.py` now passes `--router.autorouter.via_in_pad=false` and
`--router.autorouter.via_touching_pad=false`. The new test `tests/test_board.py::test_no_via_in_smd_pad`
pins this: it failed on the old board and passes now. The only vias in a pad are the six
intentional thermal vias in U1's exposed pad.

**Also added in this pass:**
- GND stitching vias that tie the top and bottom pours together (`test_gnd_stitching`;
  114 on the first layout, 205 after the re-layout).
- MPN fields on every part, which moves MPN coverage from 0 to 100 %, so SS-001 is resolved.

## M2: sleep current

The typical figures add up to about 12.2 µA, or 0.29 mAh/day:

| Part | Typical sleep current |
|---|---|
| ESP32-C3 deep sleep | 5 µA |
| RT9080 | 2 µA |
| TPV803S | 2.2 µA (datasheet p.8) |
| CN3058E BAT pin, panel dark | < 3 µA |

Rev A's APX803L draws about 1 µA but has 3 in stock at JLC. This changes nothing in practice: a
1500 mAh cell covers about 14 years of sleep.

## Verification basis

Datasheets were synced from LCSC into `datasheets/`; the ESP32-C3-WROOM-02 datasheet (v1.7) came
from Espressif.

| Ref | Part | Pin / value check | Basis |
|---|---|---|---|
| U1 | CN3058E | 1 TEMP, 2 ISET, 3 GND, 4 VIN, 5 BAT, 6 DONE, 7 CHRG, 8 FB, EP GND; I = 1011·1.205/R_ISET → 81 mA; TEMP window 45–80 % VIN; VIN abs-max 6.5 V | Datasheet pp.1–4 |
| U2 | RT9080-33GJ5 (Tech Public) | 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT; 1–10 µF in/out; VIN abs-max 6.5 V | Datasheet p.2 (image PDF, read visually) |
| U3 | TPV803S-3STR | 1 GND, 2 RESET (open-drain, active low), 3 VCC; Vth 2.85–3.00 V | Datasheet pp.4, 8 |
| U4 | ESP32-C3-WROOM-02-N4 | All 19 pins (Table 3-1); EN RC 10 k / 1 µF; strapping IO2/8/9 pulled up; ADC on ADC1 (IO0, IO4) | Datasheet pp.10–12, 33 |
| U5 | MT3608 | 1 SW, 2 GND, 3 FB (0.6 V), 4 EN, 5 VIN, 6 NC; EN tied to VIN; 0.6 × (1 + 75k/10k) = 5.10 V | Datasheet p.2 |
| Q1, Q2 | AO3401A | 1 G, 2 S, 3 D; Vgs ±12 V (VBAT ≤ 3.65 V) | Datasheet p.1 |
| D1 | SS34 | Pad 1 K (JLC symbol and footprint) | Datasheet present; polarity from JLC library (consistency) |
| D2, DZ1, L1 | B5819W, 1SMA5919BT3G, CMLW4030S220MST | Pad 1 = cathode for D2/DZ1 (JLC symbol) | **No datasheet found on LCSC; consistency only** |
| LED1, LED2 | NCD0805R1 (C84256, 0805) | Pad 1 = cathode (JLC footprint's chamfer); `Device:LED` K = 1, A = 2 | JLC library (consistency); was KT-0603R until 2026-12-02 |
| SW1, SW2 | TS-1187A | A+B and C+D joined; switch between the pairs | JLC symbol graphic |
| J1–J5, J8 | Connectors | Pinouts as the README tables; J1/J2 wire entry on the board-edge side (silk openings at +y) | Footprint inspection |

`tests/test_circuit.py` checks pin-level connectivity, set-points and the sleep path against the
netlist. `check_netlist.py` proves the drawing matches it.

Raw-file counts:
- 65 schematic parts (111 `lib_id`s minus 46 power symbols and flags);
- 70 PCB footprints (65 + 4 mounting holes + logo);
- board 80 × 50 mm (64 × 46 before the 2026-12-02 re-layout).

## Analyzer findings triaged as false positives or expected

- **RS-001** "VBAT_ADC / NTC_ADC have no declared source": these are divider nets fed from VSW.
- **PU-001** "U5 EN pull-up R22 470k too high": R22 is the VBAT/2 divider; U5's EN is tied to VSW.
- **Sleep audit 330 µA pull-ups (R5, R6, R9):** these assume the pins are driven low, which they are not in sleep. EN is held high by R5 with U3 released; IO2 and IO9 are inputs.
- **PM-002** "J1/J2/holes near board edge": intended; the connectors are edge-mounted and the holes sit 4 mm from the corners.
- **GR-004** "paste flashes 46 % of copper": the copper count includes 168 vias and the through-hole pads; every SMD pad has paste.
- **VD-004** "C7 25 V over-designed": a Basic part; the voltage margin is harmless.
- **RP-001** "missing stitching via at layer transition": slow signals; the stitching vias now cover the board.

## Analyses run / not run

| Analysis | Status |
|---|---|
| analyze_schematic | Run |
| analyze_pcb --full --schematic | Run |
| cross_analysis | Run: no warnings or errors |
| analyze_emc | Run: GP-001, SW-001, DC-001 discussed above (heuristic screening, not compliance) |
| analyze_thermal | Run, ambient 45 °C: U2 Tj ≈ 56 °C. The analyzer does not model DZ1 or the CN3058E, so H1 was computed by hand |
| analyze_gerbers | Run: layer set complete |
| SPICE | **Not run**: no ngspice, LTspice or Xyce installed |
| Lifecycle audit | **Not run**: not needed for a prototype order; all parts are in stock at JLC as of today |
| Datasheets | 11 of 14 key parts; B5819W, 1SMA5919BT3G and CMLW4030S220MST missing (see table) |
| Deep review | `analysis/deep_review.json`: 6 findings, all verified by the gate |

## Order-form notes

- JLC assembles 56 SMD parts on the top side only. J1–J5 and J8 are hand-soldered; part numbers
  are in the README.
- JP1 is not fitted (it is the bypass link).
- Extended parts, each with a setup fee: DZ1, F1, L1, RT1/RT2, U1, U2, U3, U4, U5.
- In JLC's placement preview, check the orientation of the LEDs, D1, D2, DZ1, U1 (EP), U4 and the
  SOT-23 parts.
