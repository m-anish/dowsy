# dowsy node board, rev D: AVR + SX1262, up to 8 tanks per board

Written 2026-12-02. All dimensions in mm. Builds on rev C
(`hardware/kicad/dowsy_node`, commit `ac2aa4e`) and on the rev B spec
(`2026-12-01-dowsy-node-board-design.md`). Rev C was never ordered; rev D
replaces it.

## Why

Rev C put an ESP32-C3 on every board, though only one board per site talks
to WiFi. Each board also read at most two tanks. Anish wants:

1. **Lower cost per board.** The WiFi chip goes on one board per site only.
   Every other board gets a cheap AVR microcontroller.
2. **More tanks per board.** Several tanks in one room should share one board,
   up to **8**. Each tank has its own waterproof ultrasonic probe on a long
   lead (JSN-SR04T class, ₹297 from flyrobo).
3. **Specific modules** that Anish has chosen:
   - the **SRBI-S09** buck-boost 5 V module, because it has an EN pin;
   - the **IndieSemiC ISC-SX1262-B** LoRa module (SPI);
   - an **ESP-12F**, on the coordinator only.
4. **RJ11 probe connectors** if they fit, using the **8-port block LCSC
   C19943793**. They fit (see Constraints).
5. **IPEX antenna connection** (Anish, 2026-12-02: "less work for me"). The
   module's IPEX socket takes a pigtail to the antenna. There is no SMA or RF
   trace on our board.

## Goals

- **One PCB for all three roles** (as in rev C, README "What this is"):
  - **(A) Tank node:** solar + LiFePO4, 1–8 probes.
  - **(B) Motor node:** 5 V adapter on J1, relay output J7, always listening.
  - **(C) Coordinator:** 5 V adapter, ESP-12F fitted, bridges LoRa to WiFi.
- **The role is set by what is fitted and how it is powered.** Only the ESP-12F
  differs between builds; it is left off boards A and B.
- **Up to 8 probes per board**, each on its own RJ11 port with its own TRIG and
  ECHO lines.
- **Sleep current about as low as rev C's (~16 µA)** for a tank node with the
  ESP-12F not fitted.
- **A single-probe build of the same PCB** (Anish, 2026-12-02: "Reserve one
  jack"):
  - A single 6P4C jack footprint (rev C's `dowsy:RJ11_DS1133-S40BPX`, C77856)
    overlaps the 8-port block's position. It is wired as port 1.
  - A board carries either the block or the one jack, never both.
  - The one-jack build leaves ports 2–8's resistors unfitted. It is lower than
    the block, so it fits a lower box.
- **Same deliverables and pipeline as rev C:**
  - scripted KiCad;
  - `make … drc test`;
  - kifab bundle (Gerbers, JLC BOM + CPL);
  - README with renders;
  - clean ERC/DRC.
- **PCB rules from CLAUDE.md:**
  - every small chip part 0805 or larger, LEDs included;
  - tidy grouped placement for hand soldering;
  - reference and value on silkscreen for every part, plus connector legends
    and polarity marks.

## Non-goals

- **Firmware.** The pin map and the follow-ups below are as far as this goes.
  `firmware/` stays untracked.
- **A separate low-cost board** (for example CH32V003). The single-probe build
  is this same PCB with one jack (see Goals).
- **Ordering boards.** This task ends at fab-ready files.
- **4–20 mA, USB, primary cells.** These are still out, as in rev B.

## Anti-goals (failure even if it "works")

- **A sleep current that grows with the number of ports.** The probe rail
  must be truly off between readings, whatever the port count.
- **A board that only works with all 8 probes plugged in.** Empty ports must
  read as "no probe" and must not hang the firmware or float an input.
- **A tank node that depends on parts it doesn't carry.** Nothing on A or B
  may need the ESP-12F (no strap pins, no back-powering through its pads).
- **Hand-drawn KiCad files** that the scripts cannot regenerate.

## Constraints

- **Board:** at most 100 × 100 mm, 2 layers, 1.6 mm (JLC's base price).
  - Expected about 100 × 70.
- **The 8-port RJ11 block (Heling MJ5964B-B024-HPRDS1, C19943793)** sets the
  size and the enclosure height:
  - 2 × 4 stacked 6P4C ports;
  - 49.4 wide, 25.3 deep, **28.2 tall**;
  - port pitch 11.94; THT on 1.27 / 3.81 pitch with rows 2.54 apart;
  - 0.90 holes, 3.20 pegs, 1.60 shield pins;
  - $1.55, 56 in stock, Extended.
  - Datasheet: https://www.lcsc.com/datasheet/C19943793.pdf
  - Its mouths face out of one board edge.
- **ISC-SX1262-B:**
  - 17 × 16 × 2, 16 castellated pads at 2.0 pitch;
  - pad rows 13.83 apart inside and 16.06 outside, first pad 2.262 from the
    top;
  - 2.7–3.6 V, more than 200 mA peak at +22 dBm;
  - **Pins:** 1 ANT, 2 GND, 3 3V3, 4 RESET, 5 TXEN, 6 DIO1, 7 DIO2, 8 DIO3,
    9 GND, 10 BUSY, 11 RXEN, 12 SCK, 13 MISO, 14 MOSI, 15 NSS, 16 GND.
  - Antenna on its IPEX socket; pad 1 (ANT) is left unconnected.
  - From Evelta (₹459), hand-fitted.
- **SRBI-S09:**
  - about 19 × 14, 5 castellated pads: EN, VIN+, VIN−, VOUT+, VOUT−;
  - input 3–15 V; output set to 5 V by its solder jumper; 600 mA;
  - from ifuturetech (₹99), hand-fitted.
  - **No dimensioned drawing exists.** Draw the footprint from the product
    photos, with generous pads (Anish, 2026-12-02). **Check it against a real
    module before the board is ordered;** this is a gate in the plan.
  - It is a SEPIC, so its output really is 0 V when disabled.
  - **EN polarity and off-state current are not published.**
- **ESP-12F:**
  - 24 × 16, castellated;
  - its PCB antenna must sit at a board edge with no copper under it;
  - hand-fitted on coordinators only.
- **Probe:** JSN-SR04T-class driver board.
  - +5V, TRIG, ECHO, GND.
  - 5 V supply: 5 mA at rest, 30–40 mA while ranging.
  - ECHO is a 5 V push-pull output; range 0.25–3 m.
  - The driver board sits at the tank. A phone cord of any reasonable length
    runs back to our board.
- **India LoRa:** 865–867 MHz.
- **JLC:** 4809 is placed by JLC (Extended, $3 fee); other modules hand-fitted.
  - JLC places the SMD parts that are Basic, plus the ATmega4809 (see
    Decided parts).
  - Everything THT and every module is hand-fitted, as in rev C.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **A** | **One board for all roles. ATmega4809 on every board runs the SX1262. ESP-12F footprint on every board, fitted on the coordinator only. Up to 8 probes on the 8-port RJ11 block.** | One design to maintain, and any board can become a coordinator. The 4809 costs more than a tiny MCU, but it is the cheapest AVR with enough pins for 8 probes plus the radio. | **Chosen (Anish, 2026-12-02: "lets do upto 8", "rj11 if it can fit")** |
| B | Two boards: a tank board (AVR + radio + probes) and a separate small coordinator board (ESP-12F + radio) | Each board is smaller, but there are two designs, two orders, and the coordinator can't also read tanks. | Not chosen |
| C | CH32V003 ($0.29) on every board instead of an AVR | Cheapest MCU, but a 20-pin part can't serve 8 probes plus SPI radio, and it is a new toolchain. | Kept in mind for the single-probe variant only |

ATmega328P (preferred at JLC, no fee) was checked and does not fit. It has 23
I/O, while 8 probes (16 pins) plus the radio (9 pins) need 25. The
ATmega4808 has only 56 in stock.

## Decided parts and blocks

### Kept from rev C unchanged

- **Solar input and charger:** J1 SOLAR, D1, DZ1, C1, U1 CN3058E, R1–R3, RT1
  cell NTC, R4 + LED1 CHRG, C2.
- **Battery:** J2 BATTERY, F1, Q1 reverse protection, C3, C4.
- **3.3 V LDO** U2 RT9080-33 with C5, C6. All logic and the radio run from it.
- **DS18B20 port** J5 (3V3, DATA, GND) with its 4.7k pull-up. It moves from
  VSW to 3V3 (its standby is about 1 µA), my call.
- **Relay output:** J7 (1 VIN, 2 RELAY−, 3 GND), Q3 AO3400A, R21 gate
  pull-down, D3 flyback.
- **Status LED** LED2 STAT, 0805.

### Removed

| Part(s) | Why |
|---|---|
| U4 ESP32-C3-WROOM-02 and its parts | Replaced by the 4809 + ESP-12F |
| U6 E220-900T22D and its parts | Replaced by the SX1262 |
| U5 MT3608 boost, L1, D2, R12, R13, C11–C13, JP1 | Replaced by the S09 |
| U3 supervisor | Replaced by the 4809's brown-out detector |
| J3, J4 single RJ11 jacks | Replaced by the 8-port block |

### New

- **U7 ATmega4809-AFR (TQFP-48):**
  - placed by JLC;
  - internal 20 MHz oscillator prescaled to 10 MHz or less, since 20 MHz is
    out of spec at 3.3 V; no crystal;
  - programmed over UPDI;
  - 100 nF per VDD pin, plus 1 µF.
- **Radio U6, ISC-SX1262-B** on 3V3:
  - 22 µF bulk and 100 nF at its VDD pad;
  - SPI and control lines go straight to the 4809.
  - TXEN and RXEN come from two 4809 pins, set by the driver before TX and
    RX.
  - Antenna: a pigtail antenna with an IPEX plug, lying inside the box. Nothing
    passes through the wall (Anish, 2026-12-02). Keep the IPEX socket reachable
    after assembly, and away from the ESP-12F's antenna.
- **Probe 5 V rail, S09:**
  - VIN from VBAT after Q1, VOUT is `5V_PROBE`;
  - EN from a 4809 pin, through a footprint pair (pull-up and pull-down
    pads) so either polarity can be fitted after the bench check (see Decided after
    review);
  - 22 µF on its output.
  - **Fallback load switch (my call):** rev C's Q2 (AO3401A) + R10 footprint
    stays ahead of the S09's VIN, with a 0 Ω link across it. Rev D ships with
    the link fitted and Q2 left off. If the bench check finds the S09 draws
    too much when disabled, fit Q2, remove the link, and drive Q2's gate from
    the spare pin reserved for it. This costs one pin and three pads, and
    saves a redesign.
- **Probe ports J3, the 8-port RJ11 block:**
  - Each port uses the rev B/C pinout (**1 5V, 2 TRIG, 3 ECHO, 4 GND**), so
    existing cords work.
  - **Per port:**
    - TRIG: 4809 pin through a series resistor (1k: rev C's reviewed value, already a Basic BOM line) for
      cable protection;
    - ECHO: a divider from 5 V down to 3.3 V logic (10k / 15k, as rev C's
      R16–R19). The bottom leg also pulls an empty port's input to 0.
- **Coordinator only, ESP-12F U8** on 3V3:
  - UART to a 4809 USART;
  - its EN driven by a 4809 pin with a pull-down, so it is off unless the
    4809 wakes it;
  - GPIO0 / GPIO2 / GPIO15 strapped with resistors for normal boot.
  - **Fitted on A/B boards too, it stays off** (EN low). Not fitted, its
    pads float harmlessly.
  - Bulk capacitance near it for WiFi peaks (about 300 mA); exact value is
    the builder's call.
- **Battery divider:** R22/R23, switched by a 4809 pin, read by its ADC (my
  call).
- **Programming:**
  - a header for UPDI (4809);
  - a header for the ESP-12F's UART + GPIO0 + RST.
  - Both can be flashed on the board. One combined header if it fits; the
    builder's call.

### Pin budget (ATmega4809, 41 I/O)

| Use | Pins |
|---|---|
| 8 × TRIG | 8 |
| 8 × ECHO | 8 |
| SX1262 (SCK, MISO, MOSI, NSS, RESET, BUSY, DIO1, TXEN, RXEN) | 9 |
| ESP-12F (TX, RX, EN) | 3 |
| S09 EN | 1 |
| Q2 gate (fallback, see above) | 1 |
| Battery divider (switch + ADC) | 2 |
| DS18B20 | 1 |
| Relay | 1 |
| LED2 STAT | 1 |
| CN3058E CHRG status (input) | 1 |
| **Total** | **36 of 41** |

That leaves five spare pins. The builder should take the pins for UARTs, SPI,
the ADC and timer captures from the 4809's fixed mappings.

## Power and current (estimates; the builder checks them against datasheets)

- **Tank node asleep, all of these off:**
  - 4809 power-down with the RTC: about 1 µA;
  - SX1262 sleep: under 1 µA;
  - LDO Iq: 2 µA;
  - charger BAT pin: as rev C;
  - S09 off: unknown, to be measured;
  - ESP-12F: not fitted.
- **Target:** at most about 16 µA, as rev C.
- **One reading cycle:**
  - S09 on;
  - wait for the probes to boot;
  - trigger the 8 ports in turn, about 60 ms apart, a few times each for a
    median;
  - S09 off.
- **Cycle current:** with 8 probes, about 3 s at about 60 mA on 5 V, so
  roughly 0.1 mAh per cycle from the cell.
- **The S09's 600 mA covers this.** Only one probe ranges at a time; the
  others idle at 5 mA each.
- **The coordinator and the motor node run from a 5 V adapter on J1,** as in
  rev C, with the cell as backup. The radio listens continuously there (RX
  about 4–5 mA). WiFi peaks come from the LDO and the cell.

## Layout (the builder's call within these lines)

- **RJ11 block** along one long edge, mouths facing out.
- **ESP-12F** at another edge, antenna end overhanging or flush with the edge,
  with a copper keep-out under the antenna.
- **SX1262**, with its IPEX socket reachable for the pigtail and clear of the
  ESP-12F antenna.
- **Each functional block next to the connector it serves:**
  - solar/charger next to J1;
  - battery protection next to J2;
  - relay parts next to J7;
  - probe resistors in a neat row behind the RJ11 block, one pair per port,
    labelled by port number.
- **Silkscreen:** port numbers 1–8 at the block's mouths, the pinout legend
  once, and the usual ref + value on every part.
- **Mounting holes:** 4 × M3, as rev C.

## Left to the builder

- Footprints for the SX1262, S09, 8-port block and ESP-12F, from their
  drawings. Check them against the actual parts or 3D models where possible.
- Exact placement, routing and the outline (≤ 100 × 100).
- Decoupling values beyond those named above, and ESP-12F bulk.
- Whether the SX1262's IO lines get the datasheet's 10–100 Ω series
  resistors. My call: no, because the traces are short and on the same board.
  Add them if the layout makes them long.
- ESD on the probe lines beyond the series and divider resistors. My call: no
  extra TVS parts for rev D.
- Test updates in `tests/test_circuit.py` and `tests/test_board.py`.
- The README, `assembly-options.md` and `docs/architecture.md`, updated to
  rev D.
- The pin map in `docs/architecture.md`.

## Decided after review (Anish, 2026-12-02)

- **S09 footprint:** drawn from photos, checked against a real module before
  ordering. Settle EN polarity and off-current on the same bench check, using
  the EN pads and the Q2 fallback above.
- **Single-probe:** same PCB, with a one-jack footprint under the block.
- **Enclosure:** a new box. The antenna is an IPEX pigtail lying inside it.
  The box design itself is a follow-up.

## Follow-ups (not this task)

- **New ASA enclosure** for the rev D board: room for the 28.2 mm block (or the
  lower one-jack build), with the pigtail antenna inside.

- **Firmware for the 4809:**
  - RadioLib for the SX1262;
  - probe ranging in turn on 8 ports;
  - DS18B20;
  - relay rules on the motor node;
  - UART link to the ESP-12F.
- **Firmware for the ESP-12F:** WiFi upload, woken by the 4809.
