# dowsy node rev D: who fits what (5 boards)

Decided 2026-12-02 (rev C), kept for rev D: **JLC places the Basic SMD
parts. The Extended SMD parts are bought in India and hand-fitted**, with the
connectors and the three modules (S09, SX1262, ESP-12F).

**One exception in rev D: JLC places the ATmega4809 (U7, TQFP-48, 0.5 mm
pitch)**, an Extended part with a $3 fee. Fitting it by hand is the riskiest
joint on the board, and $3 a board-set is cheap insurance.

That's `HAND_SMD` in `parts.py`: those parts are out of the JLC BOM and CPL.
Prices were checked on 2026-12-02. USD converts at ~₹88.

## Cost, landed in India

Import costs are from Anish's last JLC order (a $53 order paid ₹1,500 duty).
That's **~28% duty, a ₹1,150 fixed fee per shipment, and $9 shipping**. They
apply only to the JLC box. Parts from Indian sellers carry GST (in the shelf
price) and domestic shipping.

The table was costed on rev B (46 Basic, 10 Extended). Rev D adds the
4809's $3 fee and ~$2.50 a part (~$20 for five with spares) to the JLC side,
plus ~₹600 more duty; it drops the boost converter, inductor and supervisor
from the India side. The comparison's direction stands.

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
| U6 (1) | IndieSemiC ISC-SX1262-B LoRa module | Evelta | ₹459 |
| — (1) | IPEX (U.FL) to SMA pigtail + 868 MHz whip, inside the box | not yet sourced | |
| U5 (1) | SRBI-S09 buck-boost, set to 5 V | ifuturetech | ₹99 |
| U8 (coordinator only) | ESP-12F | not yet sourced | |
| U1 (1) | CN3058E, SOP-8-EP | [etstore (ET7746)](https://www.etstore.in/products/g7746) | ₹25.49 incl. GST |
| U2 (1) | RT9080-33GJ5 | [Sharvi](https://sharvielectronics.com/product/rt9080-33gj5-3-3v-600ma-low-dropout-linear-regulator-tsot-23-5-package/) | ₹38.46 + GST (₹199 minimum order) |
| DZ1 (1) | 5.6 V 1.5 W SMA zener (1SMA5919B) | not yet sourced | |
| F1 (1) | 0.75 A hold 1206 PTC (SMD1206B075TF) | not yet sourced | |
| RT1 (1) | 10k B3950 0805 NTC | not yet sourced | |
| J3 (1) | 8-port RJ11 block, LCSC C19943793 | LCSC, as loose parts on the JLC shipment | $1.55 |
| J4 (single-probe build) | one 6P4C jack, in place of J3 | as rev C | |

The resistors and capacitors all come from JLC's Basic list. Rev C's U3
supervisor, MT3608 boost and inductor are gone (the 4809's brown-out detector
and the S09 replace them), and so is the E220.

## Hand-fitting skill

1 = an iron and tweezers; 5 = hot air or a hotplate, with practice. Anish has
a mini hotplate.

| Parts | Package | Skill | How |
|---|---|---|---|
| RT1, F1 | 0805, 1206 | 1 | Iron |
| DZ1 | SMA | 1-2 | Iron; mind the band |
| U5 | 5 castellated pads, 2.54 mm-class | 2 | Iron; tack one corner, check it sits square |
| U6 | 16 castellated pads at 2.0 mm | 2-3 | Iron along the edges; IPEX socket faces the board's interior |
| U8 | 22 castellated pads at 2.0 mm | 2-3 | Iron; coordinator only |
| U2 | TSOT-23-5 (0.95 mm) | 3 | Paste + hotplate, or drag-solder and check for bridges |
| U1 | SOP-8 + exposed pad | 4 → 2 on a hotplate | Hotplate: the pad is the heatsink and GND |
| J3 | 8-port block, THT | 1 | Iron, last; check the pegs seat flush |

Order: hotplate parts first, then iron parts, connectors last (the plastic
housings stay off the hotplate). Heating the board on the hotplate melts JLC's
joints in that area again. Flat and undisturbed, the parts stay put. Let it
cool before handling.

## Not checked

- ESP-12F and IPEX pigtail prices in India: not checked.
- The S09 footprint is drawn from photos: check it against a real module
  before ordering.
- No JLC Basic equivalents turned up for the zener, NTC or PTC
  at these ratings. JLC's Basic filter didn't apply on its search page, and
  the community parts database showed none, so this is not exhaustive.
- The Extended fee is assumed at $3 per type. Indian prices and stock change
  often. JLC's cart is authoritative for its side.
