"""dowsy node rev C, described in SKiDL: the single source of connectivity.

    .venv/bin/python circuit.py --no-schematic     # -> dowsy_node.net

Rev A (hardware/atopile-prompt.md) minus the 4-20 mA loop port, with the 5.1 V
probe boost taken from the reviewed dowsy_boost board and a 0 R bypass (JP1,
not fitted). Design: docs/superpowers/specs/2026-12-01-dowsy-node-board-design.md.

    panel -> D1 -> VIN_CHG -> U1 CN3058E -> VBAT <- Q1 <- F1 <- J2 (LiFePO4)
    VBAT -> U2 RT9080 -> 3V3 -> U4 ESP32-C3      (U3 holds EN while VBAT < 2.93 V)
    VBAT -> Q2 (SENSE_EN_N) -> VSW -> U5 MT3608 -> V5 -> probes J3, J4
                                  \\-> DS18B20 J5, VBAT/2 divider
    3V3 -> U6 E220-900T22D LoRa (UART on IO10/IO3, M0+M1 on IO2)
    IO4 -> Q3 -> J7 RELAY- (open drain, D3 flyback to VIN_CHG)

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

from parts import DNP, MPN, PARTS  # noqa: E402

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
    "TEMP", "ISET", "CHRG_N", "CHRG_LED_A",
    "EN", "BOOT", "LED_N", "LED2_A", "RF_M", "U0RXD", "U0TXD", "RF_TXD", "RF_RXD", "RELAY_EN", "RELAY_N",
    "SENSE_EN_N", "Q2_GATE", "SW", "FB",
    "TRIG_A", "TRIG_B", "PROBE_A_TRIG", "PROBE_B_TRIG",
    "ECHO_A", "ECHO_B", "ECHO_A_IO", "ECHO_B_IO",
    "ONEWIRE", "VBAT_ADC",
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
# DONE# (open drain) is unused in rev B; the datasheet says to ground an unused
# status output.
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
two("C3", "VBAT", "GND")              # WiFi TX peaks
two("C4", "VBAT", "GND")

# ---------------------------------------------------------------- 3V3 rail
# The charger tops out at 3.65 V, above the ESP32-C3's 3.6 V maximum.
u2 = part("U2")
for pin, net in ((1, "VBAT"), (2, "GND"), (3, "VBAT"), (5, "3V3")):
    u2[pin] += N[net]
u2[4] += NC  # noqa: F405
two("C5", "VBAT", "GND")
two("C6", "3V3", "GND")
# U3 watches the cell and holds EN low while VBAT < 2.93 V (a flat cell, or a
# slow recovery in weak sun). It watches VBAT, not 3V3: during a WiFi burst 3V3
# sits ~0.3 V under the cell (LDO dropout, F1, Q1), which would trip it with
# the LiFePO4 cell still on its plateau. R5 is 100k so the pull-up costs only
# ~33 uA while U3 holds reset.
u3 = part("U3")
u3[1] += N["GND"]
u3[2] += N["EN"]
u3[3] += N["VBAT"]

# ---------------------------------------------------------------- MCU
u4 = part("U4")
gpio = {1: "3V3", 2: "EN", 3: "RELAY_EN", 4: "SENSE_EN_N", 5: "TRIG_A", 6: "ECHO_A_IO",
        7: "LED_N", 8: "BOOT", 9: "GND", 10: "RF_RXD", 11: "U0RXD", 12: "U0TXD",
        13: "TRIG_B", 14: "ECHO_B_IO", 15: "RF_TXD", 16: "RF_M", 17: "ONEWIRE",
        18: "VBAT_ADC", 19: "GND"}
for pin, net in gpio.items():
    u4[pin] += N[net]
two("C7", "3V3", "GND")
two("C8", "3V3", "GND")
two("R5", "3V3", "EN")
two("C9", "EN", "GND")
for ref, net in (("SW1", "EN"), ("SW2", "BOOT")):
    sw = part(ref)                    # pads A+B joined, C+D joined
    sw[1] += N[net]
    sw[2] += N[net]
    sw[3] += N["GND"]
    sw[4] += N["GND"]
two("R6", "3V3", "BOOT")              # IO9 strapping: high = normal boot
two("R7", "3V3", "LED_N")             # IO8 strapping: must be high at boot
two("R8", "3V3", "LED2_A")
led2 = part("LED2")
led2["A"] += N["LED2_A"]
led2["K"] += N["LED_N"]
# IO2 strapping: held high at reset. It also drives the radio's M0+M1, so
# while the ESP32 sleeps (IO2 released) R9 holds the E220 in mode 3, its
# 5 uA sleep/config mode. Firmware drives IO2 low for mode 0 (transmit/receive).
two("R9", "3V3", "RF_M")
j8 = part("J8")
for pin, net in enumerate(("GND", "3V3", "U0TXD", "U0RXD", "EN", "BOOT"), start=1):
    j8[pin] += N[net]

# ---------------------------------------------------------------- LoRa radio
# E220-900T22D on 3V3 (2.3/3.0-5.5 V, 3.3 V UART, 110 mA at 22 dBm): always
# powered, asleep in mode 3 (M0 = M1 = 1, 5 uA) whenever IO2 is released.
# Powering it from 3V3 rather than VSW means nothing back-feeds an unpowered
# module through R9 or the UART. AUX is left open: EBYTE warns that holding it
# low at power-up forces the module's bootloader.
u6 = part("U6")
for pin, net in ((1, "RF_M"), (2, "RF_M"), (3, "RF_RXD"), (4, "RF_TXD"), (6, "3V3"),
                 (7, "GND"), (8, "GND"), (9, "GND"), (10, "GND")):
    u6[pin] += N[net]
u6[5] += NC  # noqa: F405
two("C16", "3V3", "GND")              # bulk for the 110 mA transmit burst
two("C14", "3V3", "GND")

# ---------------------------------------------------------------- relay output
# Motor node: IO4 switches Q3, which sinks a 5 V relay coil (or an active-low
# relay module's input) on J7 RELAY- from VIN on J7 pin 1. VIN is the J1 input
# after D1: the 5 V adapter on a motor node. R21 holds Q3 off through reset and
# deep sleep, so the relay drops out whenever the ESP32 isn't running.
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

# ---------------------------------------------------------------- sensor switch
# P-FET high side, off by default (R10). Firmware drives SENSE_EN_N open-drain:
# low = on, high-Z = off. R11/C10 soft-start (dowsy_boost review M1): ~1 ms
# gate ramp keeps the inrush into C11/L1 under 1 A; turn-off takes ~10 ms, so
# firmware stops the probes before releasing SENSE_EN_N.
q2 = part("Q2")
q2["S"] += N["VBAT"]
q2["D"] += N["VSW"]
q2["G"] += N["Q2_GATE"]
two("R10", "VBAT", "Q2_GATE")
two("R11", "SENSE_EN_N", "Q2_GATE")
two("C10", "Q2_GATE", "VBAT")

# ---------------------------------------------------------------- 5.1 V boost
# Vout = 0.6 V x (1 + R12/R13) = 0.6 x (1 + 75k/10k) = 5.1 V.
two("C11", "VSW", "GND")
u5 = part("U5")
u5["SW"] += N["SW"]
u5["GND"] += N["GND"]
u5["FB"] += N["FB"]
u5["EN"] += N["VSW"]
u5["IN"] += N["VSW"]
u5["NC"] += NC  # noqa: F405
two("L1", "VSW", "SW")
d2 = part("D2")
d2["A"] += N["SW"]
d2["K"] += N["V5"]
two("R12", "V5", "FB")
two("R13", "FB", "GND")
two("C12", "V5", "GND")
two("C13", "V5", "GND")
# Bypass: fit JP1 and leave off U5/L1/D2 to run the probes at VSW (README).
two("JP1", "VSW", "V5")

# ---------------------------------------------------------------- probes
for j, side in (("J3", "A"), ("J4", "B")):
    jp = part(j)
    for pin, net in enumerate(("V5", f"PROBE_{side}_TRIG", f"ECHO_{side}", "GND"), start=1):
        jp[pin] += N[net]
two("R14", "TRIG_A", "PROBE_A_TRIG")
two("R15", "TRIG_B", "PROBE_B_TRIG")
two("R16", "ECHO_A", "ECHO_A_IO")     # 5.1 V echo -> 3.06 V (under VIH max even with 3V3 in dropout)
two("R17", "ECHO_A_IO", "GND")
two("R18", "ECHO_B", "ECHO_B_IO")
two("R19", "ECHO_B_IO", "GND")

# ---------------------------------------------------------------- sensing (all on VSW)
j5 = part("J5")
for pin, net in enumerate(("VSW", "ONEWIRE", "GND"), start=1):
    j5[pin] += N[net]
two("R20", "VSW", "ONEWIRE")
two("R22", "VSW", "VBAT_ADC")         # VSW/2
two("R23", "VBAT_ADC", "GND")
two("C15", "VBAT_ADC", "GND")

# ---------------------------------------------------------------- ERC flags
# VBAT and GND arrive through the connector and FETs, VSW and V5 through
# switches, 3V3 from a JLC symbol with unspecified pin types.
for i, net in enumerate(("VBAT", "VSW", "V5", "3V3", "GND"), start=1):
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
