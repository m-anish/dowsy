# dowsy node rev C: who fits what (5 boards)

Decided 2026-12-02: **JLC places the 49 Basic SMD parts. The nine Extended
parts are bought in India and hand-fitted**, with the 7 connectors and the
E220 radio.

That's `HAND_SMD` in `parts.py`: those parts are out of the JLC BOM and CPL,
so the order carries no Extended fees. Prices were checked on 2026-12-02. USD
converts at ~₹88.

## Cost, landed in India

Import costs are from Anish's last JLC order (a $53 order paid ₹1,500 duty).
That's **~28% duty, a ₹1,150 fixed fee per shipment, and $9 shipping**. They
apply only to the JLC box. Parts from Indian sellers carry GST (in the shelf
price) and domestic shipping.

The table was costed on rev B (46 Basic, 10 Extended). Rev C adds three
Basic parts (Q3, D3, C16: a few cents), drops RT2 (one Extended type less), and
adds the E220, which is bought in India either way. So the comparison stands.

| | All 56 SMD at JLC | Basic-only at JLC + Extended from India |
|---|---|---|
| JLC: PCB ~2, setup ~8, stencil ~1.5, joints, parts | ~$64 | ~$17 |
| + $9 shipping | ₹6,420 | ₹2,290 |
| Duty (~28% of goods) | ₹1,810 | ₹480 |
| Fixed fee | ₹1,150 | ₹1,150 |
| Extended parts from Indian sellers | — | ~₹2,430 + ~₹300 shipping |
| **Total for 5 boards** | **~₹9,380 (₹1,880/board)** | **~₹6,650 (₹1,330/board)** |

That saves ~₹2,700 for ~2-3 h of hand fitting across five boards. The saving
comes from dropping nine $3 Extended fees and the duty on ~$20 of parts.
Indian prices are mostly higher than JLC's.

The fixed fee and shipping are over a third of the smaller JLC bill. Putting
more on one JLC shipment spreads them: the AUX motor board, spare bare PCBs,
other projects.

## Where to buy the hand-fitted parts

| Ref (per board) | Part | India | Each |
|---|---|---|---|
| U4 (1) | ESP32-C3-WROOM-02-N4 | [Evelta](https://evelta.com/esp32-c3-wroom-02-n4-wi-fi-ble-module-4mb-flash-pcb-antenna) | ₹265 + GST |
| U1 (1) | CN3058E, SOP-8-EP | [etstore (ET7746)](https://www.etstore.in/products/g7746) | ₹25.49 incl. GST |
| U2 (1) | RT9080-33GJ5 | [Sharvi](https://sharvielectronics.com/product/rt9080-33gj5-3-3v-600ma-low-dropout-linear-regulator-tsot-23-5-package/) | ₹38.46 + GST (₹199 minimum order) |
| U3 (1) | TLV803SDBZR, 2.93 V | [Evelta](https://evelta.com/tlv803sdbzr-voltage-supervisor-open-drain-reset-1ch-ic-sot23-3/?sku=035-TLV803SDBZR) | ₹22.17 incl. GST |
| U5 (1) | MT3608 | [Hubtronics](https://hubtronics.in/pmic/1970) | ₹14.16 incl. GST |
| L1 (1) | 22 µH, 4×4 mm, ≥ 1 A (CMLW4030S220MST or similar) | not yet sourced | |
| DZ1 (1) | 5.6 V 1.5 W SMA zener (1SMA5919B) | not yet sourced | |
| F1 (1) | 0.75 A hold 1206 PTC (SMD1206B075TF) | not yet sourced | |
| RT1 (1) | 10k B3950 0805 NTC | not yet sourced | |
| U6 (1) | EBYTE E220-900T22D + 868 MHz SMA whip | [Hubtronics](https://hubtronics.in/e220-900t22d) | price not checked (the page refused automated reads) |

The resistors and capacitors all come from JLC's Basic list.

U3 changed from the TPV803S-3STR (not sold in India) to TI's TLV803SDBZR,
LCSC C132016. It has the same 2.93 V open-drain reset and the same SOT-23
pinout (1 GND, 2 RESET#, 3 VDD).

## Hand-fitting skill

1 = an iron and tweezers; 5 = hot air or a hotplate, with practice. Anish has
a mini hotplate.

| Parts | Package | Skill | How |
|---|---|---|---|
| RT1, F1 | 0805, 1206 | 1 | Iron |
| U6 | 2.54 mm header pins (through-hole) | 1 | Iron, after the hotplate parts |
| DZ1 | SMA | 1-2 | Iron; mind the band |
| U3 | SOT-23-3 | 2 | Iron |
| U2, U5 | TSOT-23-5, SOT-23-6 (0.95 mm) | 3 | Paste + hotplate, or drag-solder and check for bridges |
| L1 | 4×4 mm, terminals underneath | 3 | Hotplate or hot air |
| U1 | SOP-8 + exposed pad | 4 → 2 on a hotplate | Hotplate: the pad is the heatsink and GND |
| U4 | 18 castellated + 3×3 GND pads | 4-5 → 2-3 on a hotplate | Hotplate, paste on the ground grid |

Order: hotplate parts first, then iron parts, connectors last (the plastic
housings stay off the hotplate). Heating the board on the hotplate melts JLC's
joints in that area again. Flat and undisturbed, the parts stay put. Let it
cool before handling.

## Not checked

- E220 price and stock in India: not checked.
- No JLC Basic equivalents turned up for the zener, NTC, PTC or 4×4 inductor
  at these ratings. JLC's Basic filter didn't apply on its search page, and
  the community parts database showed none, so this is not exhaustive.
- The Extended fee is assumed at $3 per type. Indian prices and stock change
  often. JLC's cart is authoritative for its side.
