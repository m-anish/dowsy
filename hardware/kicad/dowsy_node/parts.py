"""dowsy node rev C: every part, by reference designator.

Single table shared by circuit.py (connectivity), schematic.py (drawing) and the
README. Each entry: (symbol "lib:name", footprint "lib:name", value, LCSC#).

Symbols are KiCad's official ones where a pin-compatible symbol exists (proper
pin types, so ERC means something). The JLC symbol is used where KiCad has none
(RT9080, CN3058E, TPV803S), and for the 4-pad tact switch (pads A+B and C+D are
internally joined; the switch is between the pairs).

Every resistor and capacitor is 0805 or larger (Anish, 2026-12-02: hand
rework), all JLC Basic except the 75k (a "preferred" part, no extended fee).

LCSC numbers were checked against JLC stock on 2026-12-01 (kifab component
search). Changes from rev A (hardware/atopile-prompt.md):
  - F1   SMD1206P075TF (C146253, 0 in stock) -> SMD1206B075TF/16 (C269118):
         same 1206 body, 0.75 A hold / 1.5 A trip, 16 V.
  - U3   APX803L-29SA-7 (C2066862, 3 in stock) -> TPV803S-3STR (C2842356):
         2.93 V, open-drain, active-low, 2.2 uA, same SOT-23 pinout
         (1 GND, 2 RESET#, 3 VCC).
  - Boost block: the dowsy_boost set (B5819W, CMLW4030S220MST 22 uH, 22 uF on
    VSW and 2 x 22 uF on V5, 75k/10k; 0805 here, 0402 on dowsy_boost).
    Inductor stock 812 (>= 500) and the 75k is a JLC "preferred" part (no
    extended fee), so the swap rule in
    the spec does not trigger.
  - J3, J4 JST B4B-XH-A -> Connfly DS1133-S40BPX 6P4C jack (C77856, hand
    soldered; Anish 2026-12-02, todo #37: sturdier, latching probe cables).
  - TP1/TP2 (IO3/IO10 test pads) -> J7 AUX, JST B5B-XH-A (C157991): VSW,
    IO3, IO10, IO2, GND for an extra sensor or a motor controller (todo #37).
  - U3   TPV803S-3STR -> TI TLV803SDBZR (C132016; Evelta stocks it in India):
         same 2.93 V open-drain reset and SOT-23 pinout, so the JLC TPV803S
         symbol and footprint stay.
  - JLC places Basic parts only (Anish 2026-12-02): the nine Extended types
    (HAND_SMD) are bought in India and hand-fitted, saving the $3-per-type
    fee and duty on their value. See assembly-options.md.

Rev C (Anish 2026-12-02): every board carries a LoRa radio, so one board
serves as tank node (solar), motor node (5 V adapter, relay out) or
coordinator (5 V adapter, WiFi):
  - U6   EBYTE E220-900T22D (LLCC68 LoRa, UART, 850-930 MHz; run in India's
         865-867 MHz band), soldered by its header pins, SMA jack out of the
         bottom edge, the whip lying flat along it. On IO10 (to its RXD), IO3 (from its TXD) and IO2 (M0+M1).
  - J7 AUX (5-pin) -> J7 RELAY (3-pin JST-XH): VIN, RELAY- (Q3 open drain,
    D3 flyback to VIN), GND. Q3 is driven from IO4.
  - RT2/R21/C14 (board NTC on IO4) removed: firmware uses the ESP32-C3's
    internal temperature sensor for speed-of-sound correction. R21 and C14
    are reused for the relay gate pull-down and the radio's 100 nF.

ESP32-C3-WROOM-02 vs -02U (checked from JLC's vendored footprints, since the
Espressif PDFs would not download): pins 1-18 sit at the same 1.5 mm pitch,
y = -6.0 .. +6.0, x = +/-8.75 (02) vs +/-8.90 (02U); the 02's 2.0 x 1.0 pads
cover the 02U's 1.5 x 0.9 pads. The 3 x 3 ground-pad grid is identical (02U
numbers them 19-27, all GND). Pin numbering 1-18 is identical. So the 02
footprint takes either module; an external antenna is a BOM swap
(ESP32-C3-WROOM-02U-N4, C2926676).

Antenna: in footprint coordinates the 02's body runs y = -13.1 .. +6.9 and the
02U's y = -7.4 .. +7.0, so the PCB antenna occupies y < -7.4. The board edge
sits at footprint y = -7.0 and the antenna overhangs the board (Espressif's
preferred placement); ANTENNA_KEEPOUT is that strip, which must stay free of
copper on both layers.
"""

# Board outline (mm): origin and size, and the four M3 holes (4 mm in from the
# corners). 80 x 50 is the spec's ceiling; the labelled, hand-solderable layout
# uses all of it.
X0, Y0, W, H = 100.0, 100.0, 103.0, 50.0
# Rev C widened the board 23 mm for the radio, which sits flush with the
# bottom edge of the new strip. So the top-right hole moves out to the new
# corner, above the radio, and the bottom-right one stays at rev B's x (176),
# left of it.
HOLES = ((X0 + 4, Y0 + 4), (X0 + W - 4, Y0 + 4), (X0 + 4, Y0 + H - 4), (X0 + 76, Y0 + H - 4))

# The 8-port RJ11 block (J3, dowsy:RJ11_8P_MJ5964B): port -> pads for probe
# contacts 1-4 (1 5V, 2 TRIG, 3 ECHO, 4 GND). The datasheet numbers no pins, and
# its front view shows all eight ports the same way up (latch slot down, toward
# the board). Ports 1-4 are the lower tier (pads 17-32), 5-8 the upper tier
# (pads 1-16, the rear rows), each tier numbered left to right looking into the
# mouths, which face the footprint's +y (so the viewer's left is +x). Contact
# order is ascending pad number. Check every port with a meter before fitting a
# probe (README).
RJ_PORT_PADS = {
    1: ("29", "30", "31", "32"), 2: ("25", "26", "27", "28"),
    3: ("21", "22", "23", "24"), 4: ("17", "18", "19", "20"),
    5: ("13", "14", "15", "16"), 6: ("9", "10", "11", "12"),
    7: ("5", "6", "7", "8"), 8: ("1", "2", "3", "4"),
}

# Keep-out in U4 footprint coordinates (mm): x0, y0, x1, y1.
ANTENNA_KEEPOUT = (-9.0, -13.1, 9.0, -7.0)

R0805 = "jlcpcb:R0805"
C0805 = "jlcpcb:C0805"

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
    # ---- battery
    "J2": ("Connector_Generic:Conn_01x02", "jlcpcb:CONN-TH_P3.50_KF350-3.5-2P", "BATTERY", "C474892"),
    "F1": ("Device:Polyfuse", "jlcpcb:R1206", "0.75A hold", "C269118"),
    "Q1": ("Transistor_FET:AO3401A", "jlcpcb:SOT-23_L2.9-W1.3-P1.90-LS2.4-BR", "AO3401A", "C15127"),
    "C3": ("Device:C", "jlcpcb:C1206", "100uF 6.3V", "C15008"),
    "C4": ("Device:C", C0805, "100nF", "C49678"),
    # ---- 3V3 rail
    "U2": ("jlcpcb:RT9080-33GJ5", "jlcpcb:TSOT-23-5_L2.9-W1.6-P0.95-LS2.8-BL", "RT9080-33", "C841192"),
    "C5": ("Device:C", C0805, "1uF", "C28323"),
    "C6": ("Device:C", C0805, "1uF", "C28323"),
    "U3": ("jlcpcb:TPV803S-3STR", "jlcpcb:SOT-23-3_L2.9-W1.3-P0.95-LS2.4-BR", "TLV803S 2.93V", "C132016"),
    # ---- MCU
    "U4": ("RF_Module:ESP32-C3-WROOM-02", "jlcpcb:BULETM-SMD_ESPRESSIF_ESP32-C3-WROOM-02-N4-4MB",
           "ESP32-C3-WROOM-02-N4", "C2934560"),
    "C7": ("Device:C", C0805, "10uF 25V", "C15850"),
    "C8": ("Device:C", C0805, "100nF", "C49678"),
    "R5": ("Device:R", R0805, "100k", "C149504"),
    "C9": ("Device:C", C0805, "1uF", "C28323"),
    "SW1": ("jlcpcb:TS-1187A-B-A-B", "jlcpcb:SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5", "RESET", "C318884"),
    "SW2": ("jlcpcb:TS-1187A-B-A-B", "jlcpcb:SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5", "BOOT", "C318884"),
    "R6": ("Device:R", R0805, "10k", "C17414"),
    "R7": ("Device:R", R0805, "10k", "C17414"),
    "R8": ("Device:R", R0805, "1k", "C17513"),
    "LED2": ("Device:LED", "jlcpcb:LED0805-RD", "STATUS red", "C84256"),
    "R9": ("Device:R", R0805, "10k", "C17414"),
    # ---- sensor load switch (soft-start per dowsy_boost review M1)
    "Q2": ("Transistor_FET:AO3401A", "jlcpcb:SOT-23_L2.9-W1.3-P1.90-LS2.4-BR", "AO3401A", "C15127"),
    "R10": ("Device:R", R0805, "100k", "C149504"),
    "R11": ("Device:R", R0805, "10k 1%", "C17414"),
    "C10": ("Device:C", C0805, "100nF", "C49678"),
    # ---- 5.1 V boost (dowsy_boost circuit)
    "C11": ("Device:C", C0805, "22uF 25V", "C45783"),
    "U5": ("Regulator_Switching:MT3608", "jlcpcb:SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL", "MT3608", "C84817"),
    "L1": ("Device:L", "jlcpcb:IND-SMD_L4.0-W4.0", "22uH 1A", "C431278"),
    "D2": ("Device:D_Schottky", "jlcpcb:SOD-123_L2.7-W1.6-LS3.7-RD-1", "B5819W", "C8598"),
    "R12": ("Device:R", R0805, "75k 1%", "C17819"),
    "R13": ("Device:R", R0805, "10k 1%", "C17414"),
    "C12": ("Device:C", C0805, "22uF 25V", "C45783"),
    "C13": ("Device:C", C0805, "22uF 25V", "C45783"),
    "JP1": ("Device:R", "jlcpcb:R0805", "0R BYPASS", "C17477"),
    # ---- ultrasonic ports
    # 6P4C modular jacks (RJ11 plug, 4 contacts): latching, strain-relieved
    # probe cables (todo #37). Fitted at the top edge, opening outwards.
    "J3": ("Connector_Generic:Conn_01x04", "dowsy:RJ11_DS1133-S40BPX", "PROBE A", "C77856"),
    "J4": ("Connector_Generic:Conn_01x04", "dowsy:RJ11_DS1133-S40BPX", "PROBE B", "C77856"),
    "R14": ("Device:R", R0805, "1k", "C17513"),
    "R15": ("Device:R", R0805, "1k", "C17513"),
    "R16": ("Device:R", R0805, "10k", "C17414"),
    "R17": ("Device:R", R0805, "15k", "C17475"),
    "R18": ("Device:R", R0805, "10k", "C17414"),
    "R19": ("Device:R", R0805, "15k", "C17475"),
    # ---- sensing
    "J5": ("Connector_Generic:Conn_01x03", "dowsy:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "DS18B20", "C144394"),
    "R20": ("Device:R", R0805, "4.7k", "C17673"),
    "R22": ("Device:R", R0805, "470k", "C17709"),
    "R23": ("Device:R", R0805, "470k", "C17709"),
    "C15": ("Device:C", C0805, "10nF", "C1710"),
    # ---- LoRa radio (rev C)
    "U6": ("dowsy_src:E220-900T22D", "dowsy:EBYTE_E220-900T22D", "E220-900T22D", ""),
    "C16": ("Device:C", C0805, "22uF 25V", "C45783"),
    "C14": ("Device:C", C0805, "100nF", "C49678"),
    # ---- relay output (motor node)
    "J7": ("Connector_Generic:Conn_01x03", "dowsy:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "RELAY", "C144394"),
    "Q3": ("Transistor_FET:AO3400A", "jlcpcb:SOT-23_L2.9-W1.3-P1.90-LS2.4-BR", "AO3400A", "C20917"),
    "D3": ("Device:D_Schottky", "jlcpcb:SOD-123_L2.7-W1.6-LS3.7-RD-1", "B5819W", "C8598"),
    "R21": ("Device:R", R0805, "100k", "C149504"),
    # ---- programming and test
    "J8": ("Connector_Generic:Conn_01x06", "dowsy:PinHeader_1x06_P2.54mm_Vertical", "PROG", "C492405"),
    # ---- AUX: spare GPIOs + switched supply (todo #37)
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
    "C2934560": "ESP32-C3-WROOM-02-N4",
    "C318884": "TS-1187A-B-A-B",
    "C84817": "MT3608",
    "C431278": "CMLW4030S220MST",
    "C8598": "B5819W",
    "C45783": "CL21A226MAQNNNE",
    "C17477": "0805W8F0000T5E",
    "C77856": "DS1133-S40BPX",
    "C20917": "AO3400A",
    "C144394": "B3B-XH-A(LF)(SN)",
    "C492405": "PZ254V-11-06P",
    "C269118": "SMD1206B075TF/16",
    "C132016": "TLV803SDBZR",
}

# Not fitted in the default build (BOM/CPL exclude them).
DNP = {"JP1"}

# Hand-soldered through-hole parts (not in the JLC BOM/CPL; listed in the README).
HAND_FITTED = {"J1", "J2", "J3", "J4", "J5", "J7", "J8", "U6"}

# JLC Extended parts, hand-fitted after JLC places the Basic ones: out of the
# JLC BOM/CPL, bought in India (assembly-options.md). Paste and hotplate for
# U4 and U1's ground pads.
HAND_SMD = {"U1", "U2", "U3", "U4", "U5", "L1", "RT1", "F1", "DZ1"}

# Copper only, nothing to buy.
BOARD_ONLY = set()

# Nets routed in the 0.5 mm "Power" net class.
POWER_NETS = ("PANEL_IN", "VIN_CHG", "BAT_IN", "BAT_F", "VBAT", "VSW", "V5", "3V3", "SW", "GND")


def short_value(ref):
    """The value as printed beside the part: '10uF 25V' -> '10u', '75k 1%' -> '75k'."""
    special = {"RT1": "NTC", "F1": "0.75A", "DZ1": "5V6", "LED1": "CHRG", "LED2": "STAT",
               "JP1": "BYPASS", "U4": "ESP32-C3", "U2": "RT9080", "U3": "TLV803", "D2": "B5819",
               "J1": "SOLAR", "J2": "BAT", "J8": "PROG", "J3": "PROBE A", "J4": "PROBE B", "J7": "RELAY", "U6": "E220", "Q3": "AO3400", "D3": "B5819",
               "Q1": "AO3401", "Q2": "AO3401", "SW1": "RESET", "SW2": "BOOT"}
    if ref in special:
        return special[ref]
    v = PARTS[ref][2].split()[0]
    return v[:-1] if v.endswith("F") and v[-2] in "pnu" else v
