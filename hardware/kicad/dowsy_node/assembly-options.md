# dowsy node rev B: JLC assembly vs hand soldering (5 boards)

Prices checked 2026-12-02. JLC part prices are live from JLC's catalogue
(`kifab component check --boards 5`). Indian prices come from seller pages
found that day; stock changes often. USD unless marked ₹.

## The two routes

| | A. JLC Economic PCBA | B. Bare PCBs + parts, solder all 56 SMD yourself |
|---|---|---|
| PCBs (5) | ~2 | ~2 |
| Assembly setup | ~8 | — |
| Stencil | ~1.5 | ~1.5–7 (add to the PCB order; it makes hot-plate or hot-air reflow practical) |
| Solder joints (158/board) | ~1.3 | — |
| Extended-part fees (9 types, assumed $3 each) | ~27 | — |
| SMD parts | ~24.5 (JLC prices) | ~25–30 from LCSC (minimum quantities on passives) |
| Shipping for the parts | in the PCB box | a separate LCSC/DigiKey order, ~$20 courier, unless combined with the JLC box |
| Indian duty + IGST | on the PCBA box | on the PCBs and separately on the parts |
| **Total before duty** | **~64** | **~30–40 + a second shipment** |
| Your time | ~30 min (7 through-hole connectors per board) | ~8–12 h for 5 boards, plus rework |

The hand route saves roughly **$37** in assembly fees (setup, joints and
Extended fees). After a second courier shipment and duty on it, the real
saving is about **$15–20 (₹1,300–1,800)** for all five boards.

## Parts in India

Only some parts are on Indian shelves, and those cost more than JLC's prices:

| Part | Per board | JLC unit | India | Source |
|---|---|---|---|---|
| U4 ESP32-C3-WROOM-02-N4 | 1 | $3.04 | ₹265 + GST (1–9 pcs) | [Evelta](https://evelta.com/esp32-c3-wroom-02-n4-wi-fi-ble-module-4mb-flash-pcb-antenna) |
| U5 MT3608 | 1 | $0.055 | ₹12 + GST | [Hubtronics](https://hubtronics.in/pmic/1970) |
| Q1, Q2 AO3401A | 2 | $0.082 | ₹30–44 | [DigiKey India](https://www.digikey.in/en/products/detail/umw/AO3401A/16842265), [Lioncircuits](https://lioncircuits.com/parts/AO3401A) |
| U2 RT9080-33GJ5 | 1 | $0.12 | out of stock | [Robu](https://aws.robu.in/product/rt9080-33gj5-richtek-ldo-voltage-regulator-fixed-1-2-v-to-5-5-v-in-3-3-v-600-ma-out-310-mv-drop-tsot-23-5), [DNA Tech](https://www.dnatechindia.com/rt9080_33gj5_low_dropout_regulator.html) |
| U1 CN3058E | 1 | $0.24 | not sold in India; LCSC only | [LCSC C112011](https://www.lcsc.com/product-detail/C112011.html) |
| U3 TPV803S | 1 | $0.066 | not found; APX803/MCP1319 equivalents at DigiKey/Mouser India | [DigiKey India](https://www.digikey.in/en/products/detail/diodes-incorporated/APX803S-29SA-7/9645279) |
| 0805 R/C kits | — | ~$4.50 all basics | ₹125 resistor box (out of stock), ₹465 capacitor pack; neither has every value (75k 1%, 3.9k, 470k, 22 µF 25 V) | [Probots](https://probots.co.in/smd-resistor-box-assorted-0805-220-pcs-set-5-pcs-each-value.html), [Indian Hobby Center](https://www.indianhobbycenter.com/products/elepak-smd-0805-capacitor-pak-10pf-to-22%c2%b5f-280-pcs-16-values) |

So route B still needs an import order (LCSC or DigiKey) for the charger,
LDO and supervisor. Since you're importing anyway, LCSC for everything is
cheaper than buying in India.

## Hand-soldering skill, by part

1 = an iron and tweezers, anyone; 5 = hot air or a hot plate, with practice.

| Parts | Package | Skill | Notes |
|---|---|---|---|
| 38 resistors and capacitors, RT1/RT2 NTC, JP1 | 0805 | 1 | Big enough for an iron |
| C3, F1 | 1206 | 1 | |
| D1, DZ1 | SMA | 1–2 | Big pads; mind polarity |
| D2 | SOD-123 | 2 | |
| SW1, SW2 | 5.1 mm tact | 1 | |
| LED1, LED2 | 0805 LED | 2 | Polarity; heat-sensitive |
| Q1, Q2 (AO3401), U3 (TPV803S) | SOT-23-3 | 2 | |
| U2 RT9080 | TSOT-23-5, 0.95 mm | 3 | Drag-solder, then check for bridges |
| U5 MT3608 | SOT-23-6, 0.95 mm | 3 | Same; it sits in the boost hot loop |
| L1 22 µH | 4.0 × 4.0 mm, terminals underneath | 3–4 | Pads barely visible: hot air or a lot of flux |
| U1 CN3058E | SOP-8 with exposed pad | 4 | The pad is the charger's heatsink and GND: hot air, or solder it through the 6 vias from the back. A poor joint here means a hot charger |
| U4 ESP32-C3-WROOM-02 | 18 castellated pads + 3 × 3 GND pads underneath | 4–5 | The edge pads take an iron; the GND grid underneath needs hot air or a hot plate. It's ~$3 and the board's brain, so it's the one part you don't want to rework |

## Assessment

**Let JLC assemble all 56 SMD parts (route A).** Hand soldering five boards
saves about $15–20 net. It costs a day of careful work, and two of the parts
(U4's ground grid, U1's thermal pad) need hot air to get right, which is the
yield risk. A bad first build also muddies the first bench tests: you couldn't
tell a design problem from a joint problem.

**One middle path does pay** if the Extended fee is really $3 a type. Take the
easy Extended parts out of the JLC BOM and fit them yourself, with the
connectors:

| Hand-fit instead | Skill | Fee saved |
|---|---|---|
| RT1, RT2 NTC (0805) | 1 | $3 |
| F1 polyfuse (1206) | 1 | $3 |
| DZ1 zener (SMA) | 1–2 | $3 |
| U3 TPV803S (SOT-23-3) | 2 | $3 |

That saves ~$12 (~₹1,000) for about 20 extra joints per board, roughly 30 min
across five boards. You'd be soldering the connectors anyway. Order those
parts from LCSC in the same shipment as the boards (JLC/LCSC combined
shipping), so there's no second courier fee. Keep U1, U2, U4, U5 and L1 with
JLC.

At 10+ boards it's not close: the fixed ~$38.50 is spread thinner, and hand
assembly time scales linearly.

## Not counted

- Shipping (JLC to India, typically ~$20–30 by DHL/FedEx for a small box) and
  Indian duty + IGST, which apply to either route. India has no de minimis
  threshold, so even a small box pays duty.
- The Extended fee is assumed at $3 per type; JLC's pages don't agree on all
  fees. The cart is authoritative.
