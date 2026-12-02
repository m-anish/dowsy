"""dowsy node rev D: every part, by reference designator.

Single table shared by circuit.py (connectivity), schematic.py (drawing) and the
README. Each entry: (symbol "lib:name", footprint "lib:name", value, LCSC#).

Symbols are KiCad's official ones where a pin-compatible symbol exists (proper
pin types, so ERC means something). The JLC symbol is used where KiCad has none
(RT9080, CN3058E, the RJ11 block), and for the 4-pad tact switch (pads A+B and
C+D are internally joined; the switch is between the pairs). The SX1262 and S09
modules have project-drawn symbols (lib/src/dowsy_src.kicad_sym, written by
make_footprints.py).

Every resistor and capacitor is 0805 or larger (Anish, 2026-12-02: hand
rework), all JLC Basic except the 75k (a "preferred" part, no extended fee).

Rev D (docs/superpowers/specs/2026-12-02-dowsy-node-rev-d-design.md): one board
for tank node, motor node and coordinator, with
  - U7 ATmega4809-AU (C1340041, TQFP-48), placed by JLC: the only Extended part
    JLC places. Fallback if it runs out: ATMEGA4809-AFR (C189475).
  - U6 IndieSemiC ISC-SX1262-B LoRa (SPI), hand-fitted, antenna on its IPEX.
  - U5 SRBI-S09 buck-boost, 5 V for the probes, switched by its EN (PROBE_EN).
    JP1 (0R) feeds it from VBAT; Q2 + R10 are a not-fitted fallback switch in
    case the S09 draws too much when disabled. R12/R13 set EN's idle level
    (R13 pull-down fitted: EN assumed active-high until the bench check).
  - J3 Heling MJ5964B 2 x 4 RJ11 block (C19943793): eight probe ports, each with
    a 1k TRIG series resistor (R3n) and a 10k/15k ECHO divider (R4n/R5n).
    J4, a single DS1133 jack in parallel with port 1, is the single-probe
    build's alternative (not fitted by default).
  - U8 ESP-12F, fitted on the coordinator only (not fitted by default). Its EN
    is held low by R5, so nothing on the board depends on it.
Retired from rev C: U3 supervisor, U4 ESP32-C3, U5 MT3608 + L1/D2 boost, the
E220 radio, the two single jacks.
"""

# Board outline (mm): origin and size, and the four M3 holes (4 mm in from the
# corners). 100 x 85 stays inside JLC's 100 x 100 base price and leaves the
# ~95 parts hand-solderable gaps and two-layer routing room (at 100 x 70 the
# parts and their labels alone covered ~77% of the board).
X0, Y0, W, H = 100.0, 100.0, 100.0, 85.0
HOLES = ((X0 + 4, Y0 + 4), (X0 + W - 4, Y0 + 4), (X0 + 4, Y0 + H - 4), (X0 + W - 4, Y0 + H - 4))

# The 8-port RJ11 block (J3, dowsy:RJ11_8P_MJ5964B): port -> pads for probe
# contacts 1-4 (1 5V, 2 TRIG, 3 ECHO, 4 GND). The datasheet numbers no pins, and
# its front view shows all eight ports the same way up (latch slot down, toward
# the board). Ports 1-4 are the lower tier (pads 17-32), 5-8 the upper tier
# (pads 1-16, the rear rows), each tier numbered from the footprint's +x end
# (port 1, 5) to its -x end (port 4, 8). The mouths face the footprint's +y; on
# the board (rotated 180, mouths out of the top edge) port 1 is the left-hand
# column as the board is read, and the silkscreen prints the numbers. Contact
# order is ascending pad number. Check every port with a meter before fitting a
# probe (README).
RJ_PORT_PADS = {
    1: ("29", "30", "31", "32"), 2: ("25", "26", "27", "28"),
    3: ("21", "22", "23", "24"), 4: ("17", "18", "19", "20"),
    5: ("13", "14", "15", "16"), 6: ("9", "10", "11", "12"),
    7: ("5", "6", "7", "8"), 8: ("1", "2", "3", "4"),
}

# Antenna keep-out of U8 (ESP-12E footprint coordinates, mm: x0, y0, x1, y1),
# from the footprint's own keep-out zone: no copper on either layer, and the
# antenna end sits at or over the board edge.
ANTENNA_KEEPOUT = (-8.12, -12.12, 8.12, -4.8)

R0805 = "jlcpcb:R0805"
C0805 = "jlcpcb:C0805"
SOT23 = "jlcpcb:SOT-23_L2.9-W1.3-P1.90-LS2.4-BR"
SW = ("jlcpcb:TS-1187A-B-A-B", "jlcpcb:SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5")

PARTS = {
    # ---- solar input
    "J1": ("Connector_Generic:Conn_01x02", "jlcpcb:CONN-TH_P3.50_KF350-3.5-2P", "SOLAR", "C474892"),
    "D1": ("Device:D_Schottky", "jlcpcb:SMA_L4.3-W2.6-LS5.2-RD", "SS34", "C8678"),
    "DZ1": ("Device:D_Zener", "jlcpcb:SMA_L4.3-W2.6-LS5.2-RD", "5V6 1.5W", "C20555"),
    "C1": ("Device:C", C0805, "10uF 25V", "C15850"),
    # ---- charger
    "U1": ("jlcpcb:CN3058E", "jlcpcb:SOIC-8_L4.9-W3.9-P1.27-LS6.0-BL-EP3.3", "CN3058E", "C112011"),
    "R1": ("Device:R", R0805, "15k 1%", "C17475"),
    "R2": ("Device:R", R0805, "3.9k 1%", "C17614"),
    "R3": ("Device:R", R0805, "30k 1%", "C17621"),
    "RT1": ("Device:Thermistor_NTC", "jlcpcb:R0805", "10k B3950", "C51597"),
    "R4": ("Device:R", R0805, "1k", "C17513"),
    "LED1": ("Device:LED", "jlcpcb:LED0805-RD", "CHRG red", "C84256"),
    "C2": ("Device:C", C0805, "10uF 25V", "C15850"),
    "R24": ("Device:R", R0805, "100k", "C149504"),
    # ---- battery
    "J2": ("Connector_Generic:Conn_01x02", "jlcpcb:CONN-TH_P3.50_KF350-3.5-2P", "BATTERY", "C474892"),
    "F1": ("Device:Polyfuse", "jlcpcb:R1206", "0.75A hold", "C269118"),
    "Q1": ("Transistor_FET:AO3401A", SOT23, "AO3401A", "C15127"),
    "C3": ("Device:C", "jlcpcb:C1206", "100uF 6.3V", "C15008"),
    "C4": ("Device:C", C0805, "100nF", "C49678"),
    # ---- 3V3
    "U2": ("jlcpcb:RT9080-33GJ5", "jlcpcb:TSOT-23-5_L2.9-W1.6-P0.95-LS2.8-BL", "RT9080-33", "C841192"),
    "C5": ("Device:C", C0805, "1uF", "C28323"),
    "C6": ("Device:C", C0805, "1uF", "C28323"),
    # ---- MCU
    "U7": ("MCU_Microchip_ATmega:ATmega4809-A", "jlcpcb:TQFP-48_L7.0-W7.0-P0.50-LS9.0-BL", "ATmega4809", "C1340041"),
    "C7": ("Device:C", C0805, "100nF", "C49678"),
    "C8": ("Device:C", C0805, "100nF", "C49678"),
    "C9": ("Device:C", C0805, "100nF", "C49678"),
    "C10": ("Device:C", C0805, "1uF", "C28323"),
    "SW1": (SW[0], SW[1], "RESET", "C318884"),
    "J9": ("Connector_Generic:Conn_01x03", "dowsy:PinHeader_1x03_P2.54mm_Vertical", "UPDI", ""),
    "R8": ("Device:R", R0805, "1k", "C17513"),
    "LED2": ("Device:LED", "jlcpcb:LED0805-RD", "STATUS red", "C84256"),
    # ---- LoRa radio
    "U6": ("dowsy_src:ISC-SX1262-B", "dowsy:IndieSemiC_ISC-SX1262-B", "ISC-SX1262-B", ""),
    "C16": ("Device:C", C0805, "22uF 25V", "C45783"),
    "C14": ("Device:C", C0805, "100nF", "C49678"),
    "R28": ("Device:R", R0805, "10k", "C17414"),
    # ---- probe 5 V
    "JP1": ("Device:R", R0805, "0R", "C17477"),
    "Q2": ("Transistor_FET:AO3401A", SOT23, "AO3401A", "C15127"),
    "R10": ("Device:R", R0805, "100k", "C149504"),
    "R11": ("Device:R", R0805, "10k", "C17414"),
    "U5": ("dowsy_src:SRBI-S09", "dowsy:SRBI-S09", "SRBI-S09 5V", ""),
    "R12": ("Device:R", R0805, "100k", "C149504"),
    "R13": ("Device:R", R0805, "100k", "C149504"),
    "C11": ("Device:C", C0805, "22uF 25V", "C45783"),
    "C12": ("Device:C", C0805, "22uF 25V", "C45783"),
    # ---- ultrasonic probes
    "J3": ("jlcpcb:MJ5964B-B024-HPRDS1", "dowsy:RJ11_8P_MJ5964B", "PROBES 1-8", "C19943793"),
    "J4": ("Connector_Generic:Conn_01x04", "dowsy:RJ11_DS1133-S40BPX", "PROBE 1", "C77856"),
    **{f"R3{n}": ("Device:R", R0805, "1k", "C17513") for n in range(1, 9)},
    **{f"R4{n}": ("Device:R", R0805, "10k", "C17414") for n in range(1, 9)},
    **{f"R5{n}": ("Device:R", R0805, "15k", "C17475") for n in range(1, 9)},
    # ---- sensing
    "J5": ("Connector_Generic:Conn_01x03", "dowsy:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "DS18B20", "C144394"),
    "R20": ("Device:R", R0805, "4.7k", "C17673"),
    "R22": ("Device:R", R0805, "470k", "C17709"),
    "R23": ("Device:R", R0805, "470k", "C17709"),
    "C15": ("Device:C", C0805, "10nF", "C1710"),
    "Q4": ("Transistor_FET:AO3400A", SOT23, "AO3400A", "C20917"),
    "R29": ("Device:R", R0805, "100k", "C149504"),
    # ---- relay output (motor node)
    "J7": ("Connector_Generic:Conn_01x03", "dowsy:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "RELAY", "C144394"),
    "Q3": ("Transistor_FET:AO3400A", SOT23, "AO3400A", "C20917"),
    "D3": ("Device:D_Schottky", "jlcpcb:SOD-123_L2.7-W1.6-LS3.7-RD-1", "B5819W", "C8598"),
    "R21": ("Device:R", R0805, "100k", "C149504"),
    # ---- WiFi: coordinator only
    "U8": ("RF_Module:ESP-12F", "dowsy:ESP-12E", "ESP-12F", ""),
    "C17": ("Device:C", C0805, "22uF 25V", "C45783"),
    "C18": ("Device:C", C0805, "100nF", "C49678"),
    "R5": ("Device:R", R0805, "10k", "C17414"),
    "R6": ("Device:R", R0805, "10k", "C17414"),
    "R7": ("Device:R", R0805, "10k", "C17414"),
    "R9": ("Device:R", R0805, "10k", "C17414"),
    "R25": ("Device:R", R0805, "10k", "C17414"),
    "R26": ("Device:R", R0805, "1k", "C17513"),
    "R27": ("Device:R", R0805, "1k", "C17513"),
    "SW2": (SW[0], SW[1], "BOOT", "C318884"),
    "J8": ("Connector_Generic:Conn_01x06", "dowsy:PinHeader_1x06_P2.54mm_Vertical", "PROG", "C492405"),
}

# Manufacturer part numbers, by LCSC number (from JLC's catalogue, 2026-12-01).
MPN = {
    "C49678": "CC0805KRX7R9BB104",
    "C1710": "CL21B103KBANNNC",
    "C28323": "CL21B105KBFNNNE",
    "C149504": "0805W8F1003T5E",
    "C17414": "0805W8F1002T5E",
    "C17819": "0805W8F7502T5E",
    "C17475": "0805W8F1502T5E",
    "C17513": "0805W8F1001T5E",
    "C17614": "0805W8F3901T5E",
    "C17621": "0805W8F3002T5E",
    "C17673": "0805W8F4701T5E",
    "C17709": "0805W8F4703T5E",
    "C474892": "KF350-3.5-2P",
    "C8678": "SS34",
    "C20555": "1SMA5919BT3G",
    "C15850": "CL21A106KAYNNNE",
    "C112011": "CN3058E",
    "C51597": "CMFB103F3950FANT",
    "C84256": "NCD0805R1",
    "C15127": "AO3401A",
    "C15008": "CL31A107MQHNNNE",
    "C841192": "RT9080-33GJ5",
    "C318884": "TS-1187A-B-A-B",
    "C8598": "B5819W",
    "C45783": "CL21A226MAQNNNE",
    "C17477": "0805W8F0000T5E",
    "C77856": "DS1133-S40BPX",
    "C20917": "AO3400A",
    "C144394": "B3B-XH-A(LF)(SN)",
    "C492405": "PZ254V-11-06P",
    "C269118": "SMD1206B075TF/16",
    "C1340041": "ATMEGA4809-AU",
    "C19943793": "MJ5964B-B024-HPRDS1",
}

# Not fitted in the default build (BOM/CPL exclude them): the fallback probe
# switch, the S09 EN pull-up option, the coordinator's ESP-12F and the
# single-probe build's jack.
DNP = {"Q2", "R10", "R12", "U8", "J4"}

# Hand-soldered parts (not in the JLC BOM/CPL; listed in the README).
HAND_FITTED = {"J1", "J2", "J3", "J4", "J5", "J7", "J8", "J9", "U5", "U6", "U8"}

# Parts kept out of JLC's BOM/CPL and fitted by hand: the Extended SMD parts
# bought in India (assembly-options.md) and the three SMD modules, which LCSC
# doesn't stock. U7 (Extended) is the one exception JLC places.
HAND_SMD = {"U1", "U2", "RT1", "F1", "DZ1", "U5", "U6", "U8"}

# Copper only, nothing to buy.
BOARD_ONLY = set()

# Nets routed in the 0.5 mm "Power" net class.
POWER_NETS = ("PANEL_IN", "VIN_CHG", "BAT_IN", "BAT_F", "VBAT", "VSW", "V5")
# Nets routed in the 0.3 mm "Supply" class: GND is poured on both layers, and
# 3V3 peaks at ~0.4 A (ESP-12F WiFi + SX1262 TX), well inside 0.3 mm of 1 oz.
SUPPLY_NETS = ("3V3", "GND")


def short_value(ref):
    """The value as printed beside the part: '10uF 25V' -> '10u', '75k 1%' -> '75k'."""
    special = {"RT1": "NTC", "F1": "0.75A", "DZ1": "5V6", "LED1": "CHRG", "LED2": "STAT",
               "U2": "RT9080", "U5": "S09 5V", "U6": "SX1262", "U7": "ATmega4809", "U8": "ESP-12F",
               "J1": "SOLAR", "J2": "BAT", "J3": "PROBES", "J4": "PROBE 1", "J5": "DS18B20",
               "J7": "RELAY", "J8": "ESP PROG", "J9": "UPDI", "Q1": "AO3401", "Q2": "AO3401",
               "Q3": "AO3400", "Q4": "AO3400", "D3": "B5819", "SW1": "RESET", "SW2": "BOOT"}
    if ref in special:
        return special[ref]
    v = PARTS[ref][2].split()[0]
    return v[:-1] if v.endswith("F") and v[-2] in "pnu" else v
