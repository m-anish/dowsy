"""dowsy node rev D, described in SKiDL: the single source of connectivity.

    .venv/bin/python circuit.py --no-schematic     # -> dowsy_node.net

Design: docs/superpowers/specs/2026-12-02-dowsy-node-rev-d-design.md; pin map
in docs/superpowers/plans/2026-12-02-dowsy-node-rev-d.md.

    panel -> D1 -> VIN_CHG -> U1 CN3058E -> VBAT <- Q1 <- F1 <- J2 (LiFePO4)
    VBAT -> U2 RT9080 -> 3V3 -> U7 ATmega4809, U6 SX1262 (SPI), U8 ESP-12F (coordinator)
    VBAT -> JP1 (or Q2) -> VSW -> U5 SRBI-S09 (EN = PROBE_EN) -> V5 -> J3 ports 1-8
    PB4 -> Q3 -> J7 RELAY- (open drain, D3 flyback to VIN)

Parts, footprints and LCSC numbers: parts.py.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
KICAD_SHARE = "/Applications/KiCad/KiCad.app/Contents/SharedSupport"
os.environ.setdefault("KICAD10_SYMBOL_DIR", f"{KICAD_SHARE}/symbols")
os.environ.setdefault("KICAD10_FOOTPRINT_DIR", f"{KICAD_SHARE}/footprints")

from skidl import *  # noqa: E402,F403  (also provides NC, the no-connect net)
import skidl  # noqa: E402

from parts import DNP, MPN, PARTS, RJ_PORT_PADS  # noqa: E402

set_default_tool(KICAD10)  # noqa: F405
lib_search_paths[KICAD10].append(os.path.join(HERE, "lib", "jlcpcb"))  # noqa: F405


def part(ref):
    """Instantiate a part from the PARTS table."""
    sym, fp, value, lcsc = PARTS[ref]
    lib, name = sym.split(":", 1)
    if lib in ("jlcpcb", "dowsy_src"):
        lib = os.path.join(HERE, "lib", "jlcpcb" if lib == "jlcpcb" else "src", f"{lib}.kicad_sym")
    p = Part(lib, name, ref=ref, footprint=fp, tag=ref)  # noqa: F405
    p.value = value
    if lcsc:
        p.fields["LCSC Part"] = lcsc
        p.fields["MPN"] = MPN[lcsc]
    if ref in DNP:
        p.fields["DNP"] = "1"
    return p


N = {name: Net(name) for name in (  # noqa: F405
    "PANEL_IN", "VIN_CHG", "BAT_IN", "BAT_F", "VBAT", "3V3", "VSW", "V5", "GND",
    "TEMP", "ISET", "CHRG_N", "CHRG_LED_A", "CHRG_IO", "LED_N", "LED2_A", "RESET_N", "UPDI",
    "RF_RESET", "RF_TXEN", "RF_RXEN", "RF_BUSY", "RF_DIO1", "RF_MOSI", "RF_MISO", "RF_SCK", "RF_NSS",
    "PROBE_EN", "PROBE_PWR_N", "Q2_GATE",
    *[f"TRIG{n}" for n in range(1, 9)], *[f"TRIG{n}_P" for n in range(1, 9)],
    *[f"ECHO{n}" for n in range(1, 9)], *[f"ECHO{n}_IO" for n in range(1, 9)],
    "ONEWIRE", "VBAT_ADC", "VBAT_LO", "VBAT_MEAS", "RELAY_EN", "RELAY_N",
    "AVR_TXD", "ESP_TXD", "ESP_RXD", "ESP_EN", "ESP_EN_IO", "ESP_RST", "ESP_BOOT", "ESP_IO2", "ESP_IO15",
)}


def two(ref, a, b):
    """A 2-terminal part from net a (pin 1) to net b (pin 2)."""
    p = part(ref)
    p[1] += N[a]
    p[2] += N[b]
    return p


# ---------------------------------------------------------------- solar input
j1 = two("J1", "PANEL_IN", "GND")
d1 = part("D1")                       # reverse-polarity block
d1["A"] += N["PANEL_IN"]
d1["K"] += N["VIN_CHG"]
dz1 = part("DZ1")                     # clamps VIN_CHG under the CN3058E's 6.5 V
dz1["K"] += N["VIN_CHG"]
dz1["A"] += N["GND"]
two("C1", "VIN_CHG", "GND")

# ---------------------------------------------------------------- charger
# CN3058E: 3.6 V CV for one LiFePO4 cell; I = 1011 x 1.205 V / R1 = 81 mA.
# TEMP pauses charging outside 45-80 % of VIN: R2/R3 with RT1 beside J2 set a
# 0-50 degC window. FB senses VBAT at the charger (tied to BAT at the chip).
u1 = part("U1")
for pin, net in ((1, "TEMP"), (2, "ISET"), (3, "GND"), (4, "VIN_CHG"),
                 (5, "VBAT"), (6, "GND"), (7, "CHRG_N"), (8, "VBAT"), (9, "GND")):
    u1[pin] += N[net]
# DONE# (open drain) is unused; the datasheet says to ground an unused status
# output.
two("R1", "ISET", "GND")
two("R2", "VIN_CHG", "TEMP")
two("R3", "TEMP", "GND")
two("RT1", "TEMP", "GND")
two("R4", "VIN_CHG", "CHRG_LED_A")    # lit from the panel only: free
led1 = part("LED1")                   # 0805 LED: pad 1 cathode, pad 2 anode
led1["A"] += N["CHRG_LED_A"]
led1["K"] += N["CHRG_N"]
two("C2", "VBAT", "GND")

# ---------------------------------------------------------------- battery
two("J2", "BAT_IN", "GND")
two("F1", "BAT_IN", "BAT_F")
q1 = part("Q1")                       # reverse-polarity P-FET: body diode D->S
q1["D"] += N["BAT_F"]
q1["S"] += N["VBAT"]
q1["G"] += N["GND"]
two("C3", "VBAT", "GND")              # radio and WiFi TX peaks
two("C4", "VBAT", "GND")

# CHRG# reaches the 4809 (PF3) through R24: with no panel it is pulled up by
# the LED from VIN_CHG (up to 5.6 V), so 100k limits the clamp current into the
# 3.3 V pin to a few uA. Low = charging.
two("R24", "CHRG_N", "CHRG_IO")

# ---------------------------------------------------------------- 3V3 rail
# The charger tops out at 3.65 V, above the SX1262's 3.6 V maximum; the RT9080
# (2 uA quiescent) feeds everything on 3V3. No supervisor: the 4809's
# brown-out detector holds it in reset on a flat cell.
u2 = part("U2")
for pin, net in ((1, "VBAT"), (2, "GND"), (3, "VBAT"), (5, "3V3")):
    u2[pin] += N[net]
u2[4] += NC  # noqa: F405
two("C5", "VBAT", "GND")
two("C6", "3V3", "GND")

# ---------------------------------------------------------------- MCU
# ATmega4809 on 3V3: run its 20 MHz oscillator prescaled to <= 10 MHz (20 MHz
# needs 4.5 V). Pin map: docs/superpowers/plans/2026-12-02-dowsy-node-rev-d.md.
# SPI0 (PA4-PA7) to the radio, USART3 (PB0/PB1) to the ESP-12F, battery ADC
# on PE0 (AIN8). Probes on ports C and D, each port's ECHO/TRIG on adjacent
# pads in the probe columns' order (U7 sits at 90 degrees, so pad numbers rise
# right to left across its top: ports 4/8 on the right, 1/5 on the left).
# ECHO is read by pin-change timing or the event system (ports C/D feed
# channels 0-3), one probe at a time. RELAY_EN leaves on the right side
# toward the relay; CHRG_IO, LED_N and PROBE_PWR_N on the bottom. Pad 13
# (PC3) stays free so VCC pad 14's track reaches C7 at the top-right corner
# without crossing a probe net.
u7 = part("U7")
gpio = {44: "RF_RESET", 45: "RF_TXEN", 46: "RF_BUSY", 47: "RF_DIO1", 48: "RF_MOSI",
        1: "RF_MISO", 2: "RF_SCK", 3: "RF_NSS", 4: "AVR_TXD", 5: "ESP_TXD", 6: "ESP_EN_IO",
        7: "RF_RXEN", 8: "RELAY_EN",
        30: "VBAT_ADC", 31: "VBAT_MEAS", 32: "ONEWIRE", 33: "PROBE_EN",
        37: "CHRG_IO", 38: "LED_N", 39: "PROBE_PWR_N", 40: "RESET_N", 41: "UPDI",
        14: "3V3", 42: "3V3", 28: "3V3", 15: "GND", 29: "GND", 43: "GND"}
probe_pads = (9, 10, 11, 12, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27)    # PB5, PC0-2, PC4-7, PD0-7
probe_nets = [f"{s}{n}" for col in (4, 3, 2, 1) for n in (col, col + 4)
              for s in ("ECHO", "TRIG")]
for pad, net in zip(probe_pads, probe_nets):
    gpio[pad] = net + "_IO" if net.startswith("ECHO") else net
for pad, net in gpio.items():
    u7[pad] += N[net]
for pad in (13, 34, 35, 36):                                          # PC3, PF0-PF2 spare
    u7[pad] += NC  # noqa: F405
two("C7", "3V3", "GND")               # at VCC pad 14
two("C8", "3V3", "GND")               # at VCC pad 42
two("C9", "3V3", "GND")               # at AVCC pad 28
two("C10", "3V3", "GND")
sw1 = part("SW1")                     # RESET (PF6 has an internal pull-up)
sw1[1] += N["RESET_N"]
sw1[2] += N["RESET_N"]
sw1[3] += N["GND"]
sw1[4] += N["GND"]
j9 = part("J9")                       # UPDI (SerialUPDI order: GND, UPDI, VCC)
for pin, net in enumerate(("GND", "UPDI", "3V3"), start=1):
    j9[pin] += N[net]
two("R8", "3V3", "LED2_A")
led2 = part("LED2")
led2["A"] += N["LED2_A"]
led2["K"] += N["LED_N"]

# ---------------------------------------------------------------- LoRa radio
# ISC-SX1262-B on 3V3 (2.7-3.6 V, >200 mA peak at +22 dBm). The antenna is a
# pigtail on its IPEX socket, so ANT (pad 1) stays open; DIO2/DIO3 are unused
# (crystal module, TXEN/RXEN driven by the 4809). R28 deselects it while the
# 4809 is in reset.
u6 = part("U6")
for pad, net in ((2, "GND"), (9, "GND"), (16, "GND"), (3, "3V3"), (4, "RF_RESET"),
                 (5, "RF_TXEN"), (6, "RF_DIO1"), (10, "RF_BUSY"), (11, "RF_RXEN"),
                 (12, "RF_SCK"), (13, "RF_MISO"), (14, "RF_MOSI"), (15, "RF_NSS")):
    u6[pad] += N[net]
for pad in (1, 7, 8):
    u6[pad] += NC  # noqa: F405
two("C16", "3V3", "GND")              # bulk for the transmit burst
two("C14", "3V3", "GND")
two("R28", "3V3", "RF_NSS")

# ---------------------------------------------------------------- probe 5 V
# The S09 is a SEPIC: disabled, its output is 0 V. JP1 (0R, fitted) feeds it
# from VBAT. If the bench check finds its off-current too high, fit Q2 + R10,
# remove JP1, and drive PROBE_PWR_N open-drain (low = on). R13 holds EN low
# through reset (EN assumed active-high); fit R12 instead if it proves
# active-low.
two("JP1", "VBAT", "VSW")
q2 = part("Q2")
q2["S"] += N["VBAT"]
q2["D"] += N["VSW"]
q2["G"] += N["Q2_GATE"]
two("R10", "VBAT", "Q2_GATE")
two("R11", "PROBE_PWR_N", "Q2_GATE")
u5 = part("U5")
for pad, net in ((1, "PROBE_EN"), (2, "VSW"), (3, "GND"), (4, "V5"), (5, "GND")):
    u5[pad] += N[net]
two("R12", "VSW", "PROBE_EN")
two("R13", "PROBE_EN", "GND")
two("C11", "VSW", "GND")
two("C12", "V5", "GND")

# ---------------------------------------------------------------- probes
# Eight JSN-SR04T-class probes on the RJ11 block, rev B/C pinout on every port:
# 1 5V, 2 TRIG, 3 ECHO, 4 GND. TRIG through 1k (cable protection); ECHO (5 V)
# through 10k/15k to the 4809: 3.0 V, and an empty port reads 0. J4 (not
# fitted) is the single-probe build's jack, in parallel with port 1.
j3 = part("J3")
for n, pads in RJ_PORT_PADS.items():
    for pad, net in zip(pads, ("V5", f"TRIG{n}_P", f"ECHO{n}", "GND")):
        j3[pad] += N[net]
    two(f"R3{n}", f"TRIG{n}", f"TRIG{n}_P")
    two(f"R4{n}", f"ECHO{n}", f"ECHO{n}_IO")
    two(f"R5{n}", f"ECHO{n}_IO", "GND")
for pad in ("33", "34", "35", "36"):  # shield
    j3[pad] += N["GND"]
j4 = part("J4")
for pin, net in enumerate(("V5", "TRIG1_P", "ECHO1", "GND"), start=1):
    j4[pin] += N[net]

# ---------------------------------------------------------------- sensing
# DS18B20 on 3V3 (about 1 uA standby). The battery divider (470k/470k) is cut
# off by Q4 between readings: PE1 high closes it, R29 holds it open.
j5 = part("J5")
for pin, net in enumerate(("3V3", "ONEWIRE", "GND"), start=1):
    j5[pin] += N[net]
two("R20", "3V3", "ONEWIRE")
two("R22", "VBAT", "VBAT_ADC")
two("R23", "VBAT_ADC", "VBAT_LO")
two("C15", "VBAT_ADC", "GND")
q4 = part("Q4")
q4["G"] += N["VBAT_MEAS"]
q4["S"] += N["GND"]
q4["D"] += N["VBAT_LO"]
two("R29", "VBAT_MEAS", "GND")

# ---------------------------------------------------------------- relay output
# Motor node: PB4 switches Q3, which sinks a 5 V relay coil (or an active-low
# relay module's input) on J7 RELAY- from VIN on J7 pin 1. VIN is the J1 input
# after D1: the 5 V adapter on a motor node. R21 holds Q3 off through reset.
q3 = part("Q3")
q3["G"] += N["RELAY_EN"]
q3["S"] += N["GND"]
q3["D"] += N["RELAY_N"]
two("R21", "RELAY_EN", "GND")
d3 = part("D3")                       # coil flyback
d3["A"] += N["RELAY_N"]
d3["K"] += N["VIN_CHG"]
j7 = part("J7")
for pin, net in enumerate(("VIN_CHG", "RELAY_N", "GND"), start=1):
    j7[pin] += N[net]

# ---------------------------------------------------------------- WiFi (coordinator only)
# ESP-12F, fitted only on the coordinator. R5 holds EN low, so a fitted module
# stays off until the 4809 (through R27) or J8 pin 5 lifts it; unfitted, its
# pads float harmlessly. The 4809's TX reaches it through R26, so a USB-serial
# adapter on J8 wins while flashing. Straps: RST, GPIO0, GPIO2 up; GPIO15 down.
u8 = part("U8")
for pad, net in ((1, "ESP_RST"), (3, "ESP_EN"), (8, "3V3"), (15, "GND"), (16, "ESP_IO15"),
                 (17, "ESP_IO2"), (18, "ESP_BOOT"), (21, "ESP_RXD"), (22, "ESP_TXD")):
    u8[pad] += N[net]
for pad in (2, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 19, 20):
    u8[pad] += NC  # noqa: F405
two("C17", "3V3", "GND")              # WiFi bursts (~300 mA)
two("C18", "3V3", "GND")
two("R5", "ESP_EN", "GND")
two("R27", "ESP_EN_IO", "ESP_EN")
two("R6", "3V3", "ESP_RST")
two("R7", "3V3", "ESP_BOOT")
two("R9", "3V3", "ESP_IO2")
two("R25", "ESP_IO15", "GND")
two("R26", "AVR_TXD", "ESP_RXD")
sw2 = part("SW2")                     # BOOT: hold while lifting EN to flash
sw2[1] += N["ESP_BOOT"]
sw2[2] += N["ESP_BOOT"]
sw2[3] += N["GND"]
sw2[4] += N["GND"]
j8 = part("J8")
for pin, net in enumerate(("GND", "3V3", "ESP_TXD", "ESP_RXD", "ESP_EN", "ESP_BOOT"), start=1):
    j8[pin] += N[net]

# ---------------------------------------------------------------- ERC flags
# VBAT and GND arrive through the connector and FETs, VSW through JP1/Q2, 3V3
# from a JLC symbol with unspecified pin types. V5 is driven by the S09's
# power-output pin.
for i, net in enumerate(("VBAT", "VSW", "3V3", "GND"), start=1):
    flag = Part("power", "PWR_FLAG", ref=f"#FLG0{i}", tag=f"FLG{i}")  # noqa: F405
    flag[1] += N[net]

_report_missing_footprint = empty_footprint_handler  # noqa: F405


def _footprint_handler(p):
    if not p.ref.startswith("#"):
        _report_missing_footprint(p)


if __name__ == "__main__":
    skidl.empty_footprint_handler = _footprint_handler
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(HERE, "dowsy_node.net")
    generate_netlist(file_=out)  # noqa: F405
