"""Electrical intent of circuit.py, checked on the netlist it writes.

Pin numbers are the footprint pad numbers (what gets soldered), not symbol
pin names: Q AO3401A / AO3400A 1 G 2 S 3 D; D 1 K 2 A; LED (JLC) 1 A 2 K;
CN3058E 1 TEMP 2 ISET 3 GND 4 VIN 5 BAT 6 DONE# 7 CHRG# 8 FB 9 EP;
RT9080 1 VIN 2 GND 3 EN 4 NC 5 VOUT; TLV803S/TPV803S 1 GND 2 RESET# 3 VCC;
MT3608 1 SW 2 GND 3 FB 4 EN 5 IN 6 NC; tact switch 1 A 2 B 3 C 4 D (A+B, C+D);
E220-900T22D 1 M0 2 M1 3 RXD 4 TXD 5 AUX 6 VCC 7 GND, 8-10 fixing holes.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from netlist import components, net_of, nets  # noqa: E402
from parts import DNP, MPN, PARTS  # noqa: E402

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


# ------------------------------------------------------------------ values
def test_boost_setpoint(N, C):
    assert other_net(N, "R12", "V5") == "FB"
    assert other_net(N, "R13", "GND") == "FB"
    vout = 0.6 * (1 + value(C["R12"]["value"]) / value(C["R13"]["value"]))
    assert abs(vout - 5.1) / 5.1 < 0.02


def test_charge_current(N, C):
    assert net_of(N, "U1", 2) == "ISET"
    assert other_net(N, "R1", "ISET") == "GND"
    ich = 1011 * 1.205 / value(C["R1"]["value"])
    assert 0.075 <= ich <= 0.090


# ------------------------------------------------------------------ power path
def test_sleep_path(N):
    allowed = {"Q1": {"2"}, "Q2": {"2"}, "U1": {"5", "8"}, "U2": {"1", "3"}, "U3": {"3"},
               "C2": None, "C3": None, "C4": None, "C5": None, "R10": None, "C10": None}
    for ref, pin in on(N, "VBAT"):
        assert ref in allowed, f"{ref}.{pin} draws from VBAT"
        if allowed[ref] is not None:
            assert pin in allowed[ref], f"{ref}.{pin} on VBAT"


def test_dividers_on_vsw(N):
    for ref in ("R20", "R22"):
        assert ref in refs_on(N, "VSW"), ref
    assert net_of(N, "J5", 1) == "VSW"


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
    assert net_of(N, "U4", 1) == "3V3"
    assert net_of(N, "U4", 9) == "GND" and net_of(N, "U4", 19) == "GND"


def test_supervisor_holds_en(N, C):
    # U3 watches the cell, not 3V3: WiFi bursts pull 3V3 ~0.3 V below the cell
    # (LDO dropout, F1, Q1), which would trip a 2.93 V supervisor on 3V3 while
    # the LiFePO4 cell is still on its plateau (final review, Important 2).
    assert net_of(N, "U3", 3) == "VBAT" and net_of(N, "U3", 1) == "GND"
    # R5 is pulled to GND while U3 holds reset (a flat cell): 100k keeps that
    # drain at ~33 uA instead of ~330 uA (final review, Important 3).
    assert value(C["R5"]["value"]) == 100e3
    assert net_of(N, "U3", 2) == "EN" and net_of(N, "U4", 2) == "EN"
    assert on(N, "EN") <= {("U4", "2"), ("U3", "2"), ("R5", "1"), ("R5", "2"),
                           ("C9", "1"), ("C9", "2"), ("SW1", "1"), ("SW1", "2"), ("J8", "5")}
    assert other_net(N, "R5", "EN") == "3V3"
    assert other_net(N, "C9", "EN") == "GND"


def test_buttons(N):
    for sw, net in (("SW1", "EN"), ("SW2", "BOOT")):
        assert net_of(N, sw, 1) == net and net_of(N, sw, 2) == net
        assert net_of(N, sw, 3) == "GND" and net_of(N, sw, 4) == "GND"


def test_strapping_pullups(N, C):
    for pin in (16, 7, 8):  # IO2, IO8, IO9
        net = net_of(N, "U4", pin)
        pulls = [r for r in refs_on(N, net) if r.startswith("R")
                 and other_net(N, r, net) == "3V3" and value(C[r]["value"]) == 10e3]
        assert pulls, f"U4 pin {pin} ({net}) has no 10k to 3V3"


def test_gpio_map(N):
    # pad -> net: 16 IO2, 15 IO3, 3 IO4, 10 IO10 carry the radio and relay (rev C)
    want = {18: "VBAT_ADC", 17: "ONEWIRE", 16: "RF_M", 15: "RF_TXD", 3: "RELAY_EN",
            4: "SENSE_EN_N", 5: "TRIG_A", 6: "ECHO_A_IO", 7: "LED_N", 8: "BOOT",
            10: "RF_RXD", 13: "TRIG_B", 14: "ECHO_B_IO", 11: "U0RXD", 12: "U0TXD"}
    for pin, net in want.items():
        assert net_of(N, "U4", pin) == net, f"U4 pin {pin}"


def test_prog_header(N):
    want = ["GND", "3V3", "U0TXD", "U0RXD", "EN", "BOOT"]
    assert [net_of(N, "J8", i) for i in range(1, 7)] == want


# ------------------------------------------------------------------ sensor power
def test_sensor_switch(N, C):
    assert net_of(N, "Q2", 2) == "VBAT" and net_of(N, "Q2", 3) == "VSW"
    assert net_of(N, "Q2", 1) == "Q2_GATE"
    assert other_net(N, "R10", "VBAT") == "Q2_GATE"
    assert other_net(N, "R11", "SENSE_EN_N") == "Q2_GATE"
    assert other_net(N, "C10", "Q2_GATE") == "VBAT"
    assert value(C["R11"]["value"]) == pytest.approx(10e3) and value(C["C10"]["value"]) == pytest.approx(100e-9)


def test_boost_pins(N):
    assert [net_of(N, "U5", i) for i in range(1, 7)] == ["SW", "GND", "FB", "VSW", "VSW", None]
    assert {net_of(N, "L1", 1), net_of(N, "L1", 2)} == {"VSW", "SW"}
    assert net_of(N, "D2", 2) == "SW" and net_of(N, "D2", 1) == "V5"
    for c in ("C12", "C13"):
        assert {net_of(N, c, 1), net_of(N, c, 2)} == {"V5", "GND"}
    assert {net_of(N, "C11", 1), net_of(N, "C11", 2)} == {"VSW", "GND"}


def test_bypass_link(N, C):
    assert {net_of(N, "JP1", 1), net_of(N, "JP1", 2)} == {"VSW", "V5"}
    assert DNP == {"JP1"}
    assert C["JP1"]["fields"].get("DNP") == "1"
    for ref in set(C) - DNP:
        assert C[ref]["fields"].get("DNP") in (None, ""), ref


def test_probe_ports(N):
    for j, side in (("J3", "A"), ("J4", "B")):
        assert net_of(N, j, 1) == "V5" and net_of(N, j, 4) == "GND"
        assert net_of(N, j, 2) == f"PROBE_{side}_TRIG"
        assert net_of(N, j, 3) == f"ECHO_{side}"


def test_trig_series(N, C):
    for r, side in (("R14", "A"), ("R15", "B")):
        assert {net_of(N, r, 1), net_of(N, r, 2)} == {f"TRIG_{side}", f"PROBE_{side}_TRIG"}
        assert value(C[r]["value"]) == 1e3


def test_echo_dividers(N, C):
    for top, bot, side in (("R16", "R17", "A"), ("R18", "R19", "B")):
        assert {net_of(N, top, 1), net_of(N, top, 2)} == {f"ECHO_{side}", f"ECHO_{side}_IO"}
        assert {net_of(N, bot, 1), net_of(N, bot, 2)} == {f"ECHO_{side}_IO", "GND"}
        top_r, bot_r = value(C[top]["value"]), value(C[bot]["value"])
        assert top_r == 10e3
        # 5.1 V echo -> at most 3.1 V: stays under VIH max (VDD + 0.3 V) even
        # when the LDO is in dropout and 3V3 sits near 2.9 V (final review).
        assert 5.1 * bot_r / (top_r + bot_r) <= 3.1


def test_sensing(N):
    assert other_net(N, "R20", "ONEWIRE") == "VSW"
    assert net_of(N, "J5", 2) == "ONEWIRE" and net_of(N, "J5", 3) == "GND"
    assert other_net(N, "R22", "VBAT_ADC") == "VSW"
    assert other_net(N, "R23", "VBAT_ADC") == "GND"
    assert other_net(N, "C15", "VBAT_ADC") == "GND"


def test_no_board_ntc(N, C):
    """Rev C reads temperature from the ESP32-C3's internal sensor."""
    assert "RT2" not in C and "NTC_ADC" not in N


# ------------------------------------------------------------------ radio, relay
def test_radio(N, C):
    """E220 UART LoRa on 3V3. M0+M1 share IO2 with a 10k pull-up, so the module
    sits in mode 3 (sleep) whenever the ESP32 isn't driving it. Crossed UART.
    AUX is left open (it must not be held low at power-up)."""
    assert [net_of(N, "U6", p) for p in range(1, 7)] == ["RF_M", "RF_M", "RF_RXD", "RF_TXD", None, "3V3"]
    for p in range(7, 11):
        assert net_of(N, "U6", p) == "GND", p
    assert other_net(N, "R9", "RF_M") == "3V3" and value(C["R9"]["value"]) == 10e3
    for c in ("C14", "C16"):
        assert {net_of(N, c, 1), net_of(N, c, 2)} == {"3V3", "GND"}, c
    assert value(C["C16"]["value"]) >= 22e-6


def test_relay_port(N, C):
    """J7: VIN, RELAY- (AO3400A low side), GND. Gate pulled down so the relay
    stays off through reset; flyback diode from RELAY- to VIN."""
    assert [net_of(N, "J7", p) for p in range(1, 4)] == ["VIN_CHG", "RELAY_N", "GND"]
    assert [net_of(N, "Q3", p) for p in range(1, 4)] == ["RELAY_EN", "GND", "RELAY_N"]
    assert other_net(N, "R21", "RELAY_EN") == "GND" and value(C["R21"]["value"]) == 100e3
    assert net_of(N, "D3", 1) == "VIN_CHG" and net_of(N, "D3", 2) == "RELAY_N"
