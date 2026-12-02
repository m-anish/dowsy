"""Electrical intent of circuit.py (rev D), checked on the netlist it writes.

Pin numbers are the footprint pad numbers (what gets soldered), not symbol
pin names: Q AO3401A / AO3400A 1 G 2 S 3 D; D 1 K 2 A; LED (JLC) 1 A 2 K;
CN3058E 1 TEMP 2 ISET 3 GND 4 VIN 5 BAT 6 DONE# 7 CHRG# 8 FB 9 EP;
RT9080 1 VIN 2 GND 3 EN 4 NC 5 VOUT; tact switch 1 A 2 B 3 C 4 D (A+B, C+D);
ATmega4809 TQFP-48: the pin map in docs/superpowers/plans/2026-12-02-dowsy-node-rev-d.md;
ISC-SX1262-B 1 ANT 2 GND 3 3V3 4 RESET 5 TXEN 6 DIO1 7 DIO2 8 DIO3 9 GND 10 BUSY
11 RXEN 12 SCK 13 MISO 14 MOSI 15 NSS 16 GND; SRBI-S09 1 EN 2 VIN+ 3 VIN- 4 VOUT+
5 VOUT-; ESP-12F 1 RST 3 EN 8 VCC 15 GND 16 IO15 17 IO2 18 IO0 21 RXD 22 TXD;
RJ11 block J3: contacts per port in parts.RJ_PORT_PADS, shield pins 33-36.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from netlist import components, net_of, nets  # noqa: E402
from parts import DNP, MPN, PARTS, RJ_PORT_PADS  # noqa: E402

NETFILE = HERE / "dowsy_node.net"

SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "M": 1e6}


def value(s):
    """'75k 1%' -> 75000.0, '4.7k' -> 4700.0, '100nF' -> 1e-7."""
    m = re.match(r"\s*([\d.]+)\s*([pnumkM]?)", s)
    return float(m.group(1)) * SI[m.group(2)]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    # Writes to a temporary netlist: the project's dowsy_node.net (date-stamped)
    # is only rewritten by `make net`, not by every test run.
    out = tmp_path_factory.mktemp("net") / "dowsy_node.net"
    subprocess.run([sys.executable, str(HERE / "circuit.py"), "--no-schematic", "--out", str(out)],
                   cwd=HERE, check=True, capture_output=True)
    return nets(out), components(out)


@pytest.fixture(scope="module")
def N(built):
    return built[0]


@pytest.fixture(scope="module")
def C(built):
    return built[1]


def on(N, net):
    return N.get(net, frozenset())


def refs_on(N, net):
    return {r for r, _ in on(N, net)}


def other_net(N, ref, net):
    """For a 2-terminal part with one pin on `net`, the net of its other pin."""
    pins = [p for r, p in on(N, net) if r == ref]
    assert len(pins) == 1, f"{ref} has {len(pins)} pins on {net}"
    return net_of(N, ref, "2" if pins[0] == "1" else "1")


# ------------------------------------------------------------------ inventory
def test_parts_match_table(C):
    assert set(C) == set(PARTS)
    for ref, (_sym, fp, _val, lcsc) in PARTS.items():
        assert C[ref]["footprint"] == fp, ref
        if lcsc:
            assert C[ref]["fields"].get("LCSC Part") == lcsc, ref
            assert C[ref]["fields"].get("MPN") == MPN[lcsc], ref


def test_passives_at_least_0805():
    """Every small chip part (R, C, L, LED, thermistor, fuse, link, diode...) is
    0805 or larger for hand rework. Judged by footprint, whatever the reference."""
    tiny = ("0201", "0402", "0603", "L1.0-W0.5", "L1.6-W0.8", "SOD-523", "SOD-323")
    small = [ref for ref, (_sym, fp, _v, _l) in PARTS.items() if any(s in fp for s in tiny)]
    assert not small, sorted(small)


def test_no_loop_port(N, C):
    assert not [n for n in N if "LOOP" in n.upper()]
    assert "J6" not in C


def test_retired_parts(C):
    """Rev D drops the supervisor, the ESP32-C3, the MT3608 boost and the E220."""
    for ref in ("U3", "U4", "L1", "D2"):
        assert ref not in C, ref
    assert not [r for r in C if "E220" in C[r]["value"] or "ESP32" in C[r]["value"]]


def test_dnp(C):
    assert DNP == {"Q2", "R10", "R12", "U8", "J4"}
    for ref in DNP:
        assert C[ref]["fields"].get("DNP") == "1", ref
    for ref in set(C) - DNP:
        assert C[ref]["fields"].get("DNP") in (None, ""), ref


# ------------------------------------------------------------------ values
def test_charge_current(N, C):
    assert net_of(N, "U1", 2) == "ISET"
    assert other_net(N, "R1", "ISET") == "GND"
    ich = 1011 * 1.205 / value(C["R1"]["value"])
    assert 0.075 <= ich <= 0.090


# ------------------------------------------------------------------ power path
def test_sleep_path(N):
    """Only these touch VBAT. R22's divider is cut off by Q4; JP1 feeds the S09
    (off by its EN); Q2/R10 are the not-fitted fallback switch."""
    allowed = {"Q1": {"2"}, "Q2": {"2"}, "U1": {"5", "8"}, "U2": {"1", "3"},
               "JP1": None, "R10": None, "R22": None,
               "C2": None, "C3": None, "C4": None, "C5": None}
    for ref, pin in on(N, "VBAT"):
        assert ref in allowed, f"{ref}.{pin} draws from VBAT"
        if allowed[ref] is not None:
            assert pin in allowed[ref], f"{ref}.{pin} on VBAT"


def test_reverse_battery_fet(N):
    assert net_of(N, "J2", 1) == "BAT_IN" and net_of(N, "J2", 2) == "GND"
    assert {net_of(N, "F1", 1), net_of(N, "F1", 2)} == {"BAT_IN", "BAT_F"}
    assert net_of(N, "Q1", 3) == "BAT_F"
    assert net_of(N, "Q1", 2) == "VBAT"
    assert net_of(N, "Q1", 1) == "GND"


def test_panel_protection(N):
    assert net_of(N, "J1", 1) == "PANEL_IN" and net_of(N, "J1", 2) == "GND"
    assert net_of(N, "D1", 2) == "PANEL_IN"   # anode
    assert net_of(N, "D1", 1) == "VIN_CHG"    # cathode
    assert net_of(N, "DZ1", 1) == "VIN_CHG"   # cathode
    assert net_of(N, "DZ1", 2) == "GND"
    assert net_of(N, "U1", 4) == "VIN_CHG"


def test_charger_pins(N):
    assert net_of(N, "U1", 5) == "VBAT" and net_of(N, "U1", 8) == "VBAT"
    assert net_of(N, "U1", 3) == "GND" and net_of(N, "U1", 9) == "GND"
    assert net_of(N, "U1", 1) == "TEMP"
    assert other_net(N, "R2", "TEMP") == "VIN_CHG"
    assert other_net(N, "R3", "TEMP") == "GND"
    assert other_net(N, "RT1", "TEMP") == "GND"
    assert net_of(N, "U1", 6) == "GND"        # DONE# unused: datasheet says tie it to ground


def test_led_polarity(N):
    # 0805 LED (C84256, JLC LED0805-RD): pad 1 cathode, pad 2 anode.
    assert net_of(N, "LED1", 1) == "CHRG_N" and net_of(N, "U1", 7) == "CHRG_N"
    assert other_net(N, "R4", net_of(N, "LED1", 2)) == "VIN_CHG"
    assert net_of(N, "LED2", 1) == "LED_N"
    assert other_net(N, "R8", net_of(N, "LED2", 2)) == "3V3"


def test_3v3_rail(N):
    assert net_of(N, "U2", 1) == "VBAT" and net_of(N, "U2", 3) == "VBAT"
    assert net_of(N, "U2", 5) == "3V3" and net_of(N, "U2", 2) == "GND"
    for pad in (14, 42, 28):
        assert net_of(N, "U7", pad) == "3V3", pad
    for pad in (15, 29, 43):
        assert net_of(N, "U7", pad) == "GND", pad


def test_mcu_decoupling(N, C):
    for ref, val in (("C7", 100e-9), ("C8", 100e-9), ("C9", 100e-9), ("C10", 1e-6)):
        assert {net_of(N, ref, 1), net_of(N, ref, 2)} == {"3V3", "GND"}, ref
        assert value(C[ref]["value"]) == pytest.approx(val), ref


# ------------------------------------------------------------------ MCU
# Pad numbers rise right to left across U7's top (it sits at 90 degrees), so
# each port's ECHO/TRIG pair is adjacent and in the probe columns' order: ports
# 4/8 on the right-hand pads, 1/5 on the left. Nets that leave for the
# relay (top right) and the bottom of the board use pins on those sides. Pad
# 13 is left free so VCC pad 14's track can reach C7 at U7's top-right corner
# without crossing a probe net.
GPIO = {44: "RF_RESET", 45: "RF_TXEN", 46: "RF_BUSY", 47: "RF_DIO1", 48: "RF_MOSI",
        1: "RF_MISO", 2: "RF_SCK", 3: "RF_NSS", 4: "AVR_TXD", 5: "ESP_TXD", 6: "ESP_EN_IO",
        7: "RF_RXEN", 8: "RELAY_EN",
        9: "ECHO4_IO", 10: "TRIG4", 11: "ECHO8_IO", 12: "TRIG8",
        16: "ECHO3_IO", 17: "TRIG3", 18: "ECHO7_IO", 19: "TRIG7",
        20: "ECHO2_IO", 21: "TRIG2", 22: "ECHO6_IO", 23: "TRIG6",
        24: "ECHO1_IO", 25: "TRIG1", 26: "ECHO5_IO", 27: "TRIG5",
        30: "VBAT_ADC", 31: "VBAT_MEAS", 32: "ONEWIRE", 33: "PROBE_EN",
        37: "CHRG_IO", 38: "LED_N", 39: "PROBE_PWR_N", 40: "RESET_N", 41: "UPDI"}


def test_gpio_map(N):
    for pad, net in GPIO.items():
        assert net_of(N, "U7", pad) == net, f"U7 pad {pad}"
    for pad in (13, 34, 35, 36):                      # PC3, PF0-PF2 spare
        assert net_of(N, "U7", pad) is None, pad


def test_updi_header(N):
    assert [net_of(N, "J9", i) for i in range(1, 4)] == ["GND", "UPDI", "3V3"]


def test_reset(N):
    assert net_of(N, "SW1", 1) == "RESET_N" and net_of(N, "SW1", 2) == "RESET_N"
    assert net_of(N, "SW1", 3) == "GND" and net_of(N, "SW1", 4) == "GND"


def test_buttons(N):
    for sw, net in (("SW1", "RESET_N"), ("SW2", "ESP_BOOT")):
        assert net_of(N, sw, 1) == net and net_of(N, sw, 2) == net
        assert net_of(N, sw, 3) == "GND" and net_of(N, sw, 4) == "GND"


# ------------------------------------------------------------------ radio
def test_radio(N, C):
    """ISC-SX1262-B on 3V3, SPI and control straight to the 4809. ANT, DIO2 and
    DIO3 unconnected (antenna on the IPEX; no TCXO). NSS pulled up so the radio
    is deselected while the 4809 is in reset."""
    want = {2: "GND", 9: "GND", 16: "GND", 3: "3V3", 4: "RF_RESET", 5: "RF_TXEN",
            6: "RF_DIO1", 10: "RF_BUSY", 11: "RF_RXEN", 12: "RF_SCK", 13: "RF_MISO",
            14: "RF_MOSI", 15: "RF_NSS"}
    for pad, net in want.items():
        assert net_of(N, "U6", pad) == net, f"U6 pad {pad}"
    for pad in (1, 7, 8):
        assert net_of(N, "U6", pad) is None, pad
    assert other_net(N, "R28", "RF_NSS") == "3V3" and value(C["R28"]["value"]) == 10e3
    for c in ("C14", "C16"):
        assert {net_of(N, c, 1), net_of(N, c, 2)} == {"3V3", "GND"}, c
    assert value(C["C16"]["value"]) >= 22e-6


# ------------------------------------------------------------------ probe power
def test_probe_power(N, C):
    assert [net_of(N, "U5", p) for p in range(1, 6)] == ["PROBE_EN", "VSW", "GND", "V5", "GND"]
    assert other_net(N, "R13", "PROBE_EN") == "GND" and "R13" not in DNP
    assert other_net(N, "R12", "PROBE_EN") == "VSW" and "R12" in DNP
    assert {net_of(N, "C11", 1), net_of(N, "C11", 2)} == {"VSW", "GND"}
    assert {net_of(N, "C12", 1), net_of(N, "C12", 2)} == {"V5", "GND"}
    assert value(C["C12"]["value"]) >= 22e-6


def test_fallback_switch(N, C):
    """JP1 fitted: VBAT straight to the S09. Fit Q2 + R10 and remove JP1 if the
    S09 draws too much when disabled; PROBE_PWR_N then drives Q2 open-drain."""
    assert {net_of(N, "JP1", 1), net_of(N, "JP1", 2)} == {"VBAT", "VSW"}
    assert [net_of(N, "Q2", p) for p in range(1, 4)] == ["Q2_GATE", "VBAT", "VSW"]
    assert other_net(N, "R10", "VBAT") == "Q2_GATE"
    assert other_net(N, "R11", "PROBE_PWR_N") == "Q2_GATE"


# ------------------------------------------------------------------ probes
def test_probe_ports(N):
    for n in range(1, 9):
        want = ["V5", f"TRIG{n}_P", f"ECHO{n}", "GND"]
        assert [net_of(N, "J3", p) for p in RJ_PORT_PADS[n]] == want, n
    for pad in ("33", "34", "35", "36"):              # shield
        assert net_of(N, "J3", pad) == "GND", pad
    assert [net_of(N, "J4", p) for p in "1234"] == ["V5", "TRIG1_P", "ECHO1", "GND"]


def test_trig_series(N, C):
    for n in range(1, 9):
        r = f"R3{n}"
        assert {net_of(N, r, 1), net_of(N, r, 2)} == {f"TRIG{n}", f"TRIG{n}_P"}, r
        assert value(C[r]["value"]) == 1e3


def test_echo_dividers(N, C):
    """Review Focus 5: an empty port reads 0 through the bottom leg, and a 5 V
    echo never puts more than 3.1 V on a 4809 input."""
    for n in range(1, 9):
        top, bot = f"R4{n}", f"R5{n}"
        assert {net_of(N, top, 1), net_of(N, top, 2)} == {f"ECHO{n}", f"ECHO{n}_IO"}, top
        assert {net_of(N, bot, 1), net_of(N, bot, 2)} == {f"ECHO{n}_IO", "GND"}, bot
        top_r, bot_r = value(C[top]["value"]), value(C[bot]["value"])
        assert top_r == 10e3
        assert 5.1 * bot_r / (top_r + bot_r) <= 3.1


# ------------------------------------------------------------------ sensing
def test_battery_divider(N, C):
    assert other_net(N, "R22", "VBAT_ADC") == "VBAT"
    assert other_net(N, "R23", "VBAT_ADC") == "VBAT_LO"
    assert other_net(N, "C15", "VBAT_ADC") == "GND"
    assert [net_of(N, "Q4", p) for p in range(1, 4)] == ["VBAT_MEAS", "GND", "VBAT_LO"]
    assert other_net(N, "R29", "VBAT_MEAS") == "GND"


def test_sensing(N):
    assert [net_of(N, "J5", p) for p in range(1, 4)] == ["3V3", "ONEWIRE", "GND"]
    assert other_net(N, "R20", "ONEWIRE") == "3V3"


def test_chrg_input(N, C):
    assert {net_of(N, "R24", 1), net_of(N, "R24", 2)} == {"CHRG_N", "CHRG_IO"}
    assert value(C["R24"]["value"]) == 100e3


# ------------------------------------------------------------------ WiFi (coordinator only)
def test_esp_optional(N, C):
    """Review Focus 4: nothing on the board needs U8. ESP_EN is held low by R5
    alone; the 4809 reaches ESP_EN and ESP_RXD only through 1k, so the J8
    adapter can override it."""
    assert net_of(N, "U8", 8) == "3V3" and net_of(N, "U8", 15) == "GND"
    assert net_of(N, "U8", 3) == "ESP_EN"
    assert other_net(N, "R5", "ESP_EN") == "GND"
    ups = [r for r in refs_on(N, "ESP_EN") if r.startswith("R") and other_net(N, r, "ESP_EN") == "3V3"]
    assert not ups
    assert other_net(N, "R27", "ESP_EN") == "ESP_EN_IO" and value(C["R27"]["value"]) == 1e3
    assert other_net(N, "R26", "ESP_RXD") == "AVR_TXD" and value(C["R26"]["value"]) == 1e3
    assert net_of(N, "U8", 21) == "ESP_RXD" and net_of(N, "U8", 22) == "ESP_TXD"


def test_esp_straps(N, C):
    for pad, net, rail in ((1, "ESP_RST", "3V3"), (18, "ESP_BOOT", "3V3"),
                           (17, "ESP_IO2", "3V3"), (16, "ESP_IO15", "GND")):
        assert net_of(N, "U8", pad) == net, pad
        pulls = [r for r in refs_on(N, net) if r.startswith("R") and other_net(N, r, net) == rail
                 and value(C[r]["value"]) == 10e3]
        assert pulls, f"U8 pad {pad} ({net}) has no 10k to {rail}"
    for c in ("C17", "C18"):
        assert {net_of(N, c, 1), net_of(N, c, 2)} == {"3V3", "GND"}, c


def test_prog_header(N):
    want = ["GND", "3V3", "ESP_TXD", "ESP_RXD", "ESP_EN", "ESP_BOOT"]
    assert [net_of(N, "J8", i) for i in range(1, 7)] == want


# ------------------------------------------------------------------ relay
def test_relay_port(N, C):
    """J7: VIN, RELAY- (AO3400A low side), GND. Gate pulled down so the relay
    stays off through reset; flyback diode from RELAY- to VIN."""
    assert [net_of(N, "J7", p) for p in range(1, 4)] == ["VIN_CHG", "RELAY_N", "GND"]
    assert [net_of(N, "Q3", p) for p in range(1, 4)] == ["RELAY_EN", "GND", "RELAY_N"]
    assert other_net(N, "R21", "RELAY_EN") == "GND" and value(C["R21"]["value"]) == 100e3
    assert net_of(N, "D3", 1) == "VIN_CHG" and net_of(N, "D3", 2) == "RELAY_N"
