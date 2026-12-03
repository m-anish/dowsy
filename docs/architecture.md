# dowsy — architecture

The decisions, with the reasoning, so they are not re-litigated from general
knowledge. Prices are indicative (India, Nov 2026) and carry ⟨est⟩ where no
quote was taken. Nothing here has been bench-measured yet; numbers marked
⟨calc⟩ are arithmetic from datasheet figures, not measurements.

All dimensions in this file are millimetres unless stated.

---

## 1. What a dowsy is

A **node** is one small board in a weatherproof box near one or more water
tanks. It sleeps. Every 15 min to 24 h (configurable) it wakes, measures the
distance to the water in each tank, sends a few numbers over LoRa, and goes
back to sleep. A 5 V solar panel keeps a LiFePO4 cell topped up. One board per
site, the **coordinator**, passes the readings on over WiFi to
`https://dowsy.starstucklab.com/api/v1/readings`.

A **site** is one household (or one building). A site has any number of nodes,
and each node has up to eight ultrasonic **ports** (plus a DS18B20 temperature
port), so one node can watch every tank in one room or on one roof. Tanks are
at most 1.5–2 m deep. Tanks far apart get a node each. Every node of a site
lands on one dashboard at `dowsy.starstucklab.com/tanks/`.

```
 tank ── probe ──┐
 tank ── probe ──┼──  node (ATmega4809, SX1262, LiFePO4, solar) ──LoRa──► coordinator ──WiFi──► Cloudflare Worker + D1
 tank ── probe ──┘    (up to 8 probes)                                    (+ ESP-12F)                    │
                                                                                               dashboard /tanks/
```

### Rev D: one board, three roles, LoRa between them

Rev D (`docs/superpowers/specs/2026-12-02-dowsy-node-rev-d-design.md`)
replaces rev C, which was never ordered. Every board carries an ATmega4809
and an IndieSemiC ISC-SX1262-B LoRa module (SPI, 22 dBm, run in India's
licence-free 865–867 MHz band, antenna on an IPEX pigtail inside the box).
Only the coordinator carries WiFi: an ESP-12F, fitted to the same footprint
on every board. The same PCB takes one of three roles, set by what is
fitted, how it is powered and the firmware's role setting:

| Role | Power | Fitted | Radio |
|---|---|---|---|
| **(A) Tank node** | solar + LiFePO4 | 1–8 probes, DS18B20 | sleeps; wakes, measures, sends one packet |
| **(B) Motor node** | 5 V adapter on J1, cell as backup | relay module on J7 | always listening |
| **(C) Coordinator** | 5 V adapter, cell as backup | ESP-12F (U8) | always listening; bridges to WiFi and the cloud |

Rev C (an ESP32-C3 on every board, an E220 UART radio, two probe jacks) is in
git history at commit `ac2aa4e`.

```
 tank node A ─┐                                   ┌─► motor node B ─► relay ─► pump contactor
 tank node A ─┼── LoRa 865–867 MHz ──► coordinator C ──WiFi──► Cloudflare Worker + D1 ─► dashboard
 tank node A ─┘          ▲                        │
                         └── rules: B listens to A directly ┘
```

**(D) Orchestration** ("ground tank has water and the roof tank is low: run the
pump until the roof tank is full, or for at most N minutes") runs on the
motor node, which hears the tank nodes' packets directly. The pump then never
depends on WiFi or the cloud. The coordinator and dashboard show state and
edit the rules. WiFi on a tank node is only a fallback (setup, or no
coordinator in range). A small site can make one adapter-powered board both B
and C.

The node sends **raw physics** (millimetres, microamps, millivolts). All
geometry — what "full" means, litres, percent — lives in the cloud, so a tank
is recalibrated from the dashboard, never by reflashing.

---

## 2. Sensing: how the water level is measured

| Method | Verdict | Why |
|---|---|---|
| **Waterproof ultrasonic (AJ-SR04M / JSN-SR04T)** | **Primary** | ₹350–600 at Robu, Robocraze, Zbotic. Sealed probe, 2.5 m lead, 0.2–4.5 m range. Non-contact, so nothing corrodes. Works on the black Sintex/plastic rooftop tanks most Indian homes have. |
| **Submersible hydrostatic 4–20 mA (TL-136 class)** | **Removed in rev B** (tanks ≤ 2 m; ultrasonic covers them) | ₹1,000–5,000. Immune to condensation, foam, narrow necks and dead zones; reads to the very top. Needs a 12–32 V loop supply (board boosts to 15 V for ~0.5 s). Best for underground sumps and deep or narrow tanks. |
| Laser ToF (VL53L1X) | Rejected | Water surfaces and condensation scatter IR; readings jump. |
| Capacitive / resistive ladders | Rejected | Electrodes in water corrode; discrete steps only. |
| Float switches | Rejected | Two or three levels is not a level. |
| 24/60/80 GHz radar | Rejected for v1 | Excellent, but ₹8,000+ and not stocked locally. |

### Ultrasonic, done carefully

- **Dead zone.** ~200 mm. The probe must sit at least 200–250 mm above the
  highest water (the overflow pipe). On a tank whose lid is closer than that to
  the overflow, mount the probe on a short PVC riser (guide §mounting).
- **Condensation.** Rooftop tanks sweat. A drop on the transducer gives a short,
  false echo. Mitigation: 7 pings, median, reject spread > 30 mm, report
  `spread_mm` so the dashboard can flag a wet probe; probe angled into the
  shade under the lid.
- **Speed of sound.** 331.3 + 0.606·T m/s. Over a 1.5 m air column a ±15 °C
  error is ±40 mm. The firmware compensates with the tank-air temperature from
  an optional DS18B20 on port T, else the ATmega4809's internal temperature
  sensor (die temperature, close to enclosure air after sleep; worse).
- **Supply.** The modules are specified 3.0–5.5 V but range falls at 3.3 V, so
  the board makes 5 V (an SRBI-S09 buck-boost) only while measuring.
- **Eight ports, one at a time.** The probes share the 5 V rail and fire in
  turn, ~60 ms apart, so one port's echo never reaches another's probe.
  Each ECHO comes back through a 10k/15k divider (5 V → 3.0 V), whose bottom
  leg also holds an empty port at 0: no probe reads as "no echo".

### 4–20 mA (rev A only; removed in rev B)

Kept for the record, in case a sump or deep-tank variant comes back.

- 15 V boost → sensor → 100 Ω shunt → ground. 4 mA = 0.4 V, 20 mA = 2.0 V,
  inside the ESP32-C3 ADC's 11 dB range.
- 15 V − 2 V shunt drop leaves 13 V across the sensor; TL-136 class wants ≥ 12 V.
- The loop port is **not current-limited in hardware**. Firmware reads the
  shunt within 50 ms of power-up and cuts the boost if it sees > 22 mA. A
  shorted sensor cable is a firmware-handled fault, not a hardware-protected one.
  Noted, deliberately.

---

## 3. Battery chemistry: LiFePO4, one cell

| | LiFePO4 (IFR18650/26650) | Li-ion NMC (18650) | NiMH | Lead-acid |
|---|---|---|---|---|
| Voltage | 3.2 V flat, 3.65 max | 3.7 V, 4.2 max | 1.2 V × 3 | 6/12 V |
| Heat tolerance (sealed box on a roof, 60 °C+) | Good | Poor — ages fast, thermal-runaway risk | OK | OK |
| Cycle life | 2,000+ | 500–800 | 500 | 300 |
| Fits a 3.3 V logic rail | ~directly (LDO in dropout most of the time) | needs regulator | needs boost | needs buck |
| India availability | IFR18650 1500 mAh ₹250–350, IFR26650 3300 mAh ₹450–600 ⟨est⟩ | everywhere | yes | yes |

**LiFePO4.** A sealed box on an Indian rooftop is the reason. The cell's flat
3.2–3.3 V plateau sits just under the 3.6 V maximum of the SX1262 and ESP-12F.

Two caveats that shape the circuit:

1. **Charge voltage is 3.6 V (CN3058E: 3.55–3.65 V), right at the SX1262's
   and ESP-12F's 3.6 V maximum.** So everything logic is fed through an
   RT9080-33 LDO (2 µA quiescent, 600 mA). Most of the time the cell sits below 3.35 V and the LDO
   simply passes it through.
2. **Never charge LiFePO4 below 0 °C.** Winter mornings in the hills go below
   freezing. The CN3058E pauses charging whenever its TEMP pin leaves 45–80 %
   of VIN; a 3.9 k / 30 k divider with a 10 k B3950 NTC beside the battery
   terminal puts that window at ≈ 0 °C … 50 °C. This is hardware, ratiometric to
   the panel voltage, and needs no firmware. (Checked against the CN3058E
   datasheet rev 1.2: TEMP thresholds 42.5–47.5 % and 77.5–82.5 % of VIN.)

Sizing: **IFR18650 1500 mAh** is plenty (see §5). IFR26650 if you want to
forget about it for a decade.

---

## 4. Power path and the board

Deliberately "dumb": the load is under 1 mAh/day, so a switching MPPT charger
(the CN3801 of the first draft) buys nothing but parts.

Rev D board: `hardware/kicad/dowsy_node/` (scripted KiCad 10 project). Rev A
(`hardware/atopile-prompt.md`) was never built; revs B and C were never
ordered.

```
 5 V 0.5 W panel ───► SS34 ─┬─► CN3058E linear charger ─► VBAT ─┬─► RT9080 LDO ─► 3V3 ─┬─► ATmega4809
 (or 5 V adapter)           │   (3.6 V CV, 81 mA, TEMP          │                      ├─► SX1262 LoRa (sleeps)
                            │    window 0–50 °C)                │                      ├─► DS18B20 (port T)
                       5.6 V zener                              │                      └─► ESP-12F (coordinator; EN low = off)
                       (VIN ≤ 6.5 V abs)                        │
                            └─► J7 VIN ─► relay coil ─► Q3 (PB4) ─► GND
                                                                ├─► JP1 0R (or Q2, not fitted) ─► VSW ─► SRBI-S09 (EN = PE3) ─► 5 V ─► probe ports 1–8
 LiFePO4 ─► PTC 0.75 A ─► P-FET (reverse polarity) ─────────────┤
                                                                └─► 470k/470k divider, cut off by Q4 (PE1) ─► PE0 ADC
```

- **Charger: CN3058E** (LCSC C112011). Linear, one LiFePO4 cell, 3.8–6 V in
  (6.5 V absolute maximum), I_CH = 1011 × 1.205 V / R_ISET → 15 kΩ ≈ 81 mA.
  Sleeps below 3 µA on the battery side when the panel is dark; no blocking
  diode needed (the SS34 is there for panel reverse-polarity only). Its CHRG#
  reaches the 4809 (PF3) through 100k: low = charging.
- **Panel: 5 V, 0.5 W.** (Rev B review H1: a 1 W panel would put ~1.2 W into the
  zener with a full cell in full sun.) A "6 V" panel's open-circuit voltage on a cold
  morning exceeds 6.5 V; the 1SMA5919 5.6 V zener clamps VIN regardless, but
  with a 5 V panel it rarely has to. With a full battery in full sun the zener
  carries the panel's short-circuit current (≈ 0.6 W for a 0.5 W panel).
- **Charge current is set below the panel's short-circuit current**, so the
  panel never collapses under the charger and the CN3058E never hiccups at UVLO.
- **Nothing that matters draws current in sleep.** The probes' 5 V comes from
  an SRBI-S09 buck-boost module switched by its EN pin. It is a SEPIC, so
  disabled its output really is 0 V. Its off-state input current is not
  published: if the bench check finds it too high, fit Q2 (AO3401A) and R10,
  remove JP1, and drive Q2's gate from PF5. The battery divider is cut off by
  Q4 between readings.
- **S09 EN polarity is not published either.** R13 pulls EN low (assumed
  active-high, so the rail is off through reset); fit R12 instead if the
  bench check finds it active-low.
- **No supervisor.** The 4809's brown-out detector holds it in reset on a flat
  cell, once BODCFG turns it on (2.6 V, sampled in sleep). That, RSTPINCFG for
  SW1, and the no-floating-inputs and TRIG-low rules are in the board
  README's firmware notes.
- **Radio from 3V3.** The SX1262 takes 2.7–3.6 V and peaks above 200 mA at
  +22 dBm (22 µF + 100 nF at its VDD). TXEN and RXEN for its RF switch come
  from the 4809. Its NSS has a 10k pull-up, so it stays deselected while the
  4809 is in reset.
- **Coordinator WiFi: ESP-12F (U8)**, fitted only on the coordinator. Its EN
  is held low by R5 (10k), so it stays off until the 4809 (PB2, through 1k)
  or J8 lifts it; unfitted, its pads float harmlessly, and nothing on a tank
  or motor node depends on it. It talks to the 4809's USART3; the 4809's TX
  reaches it through 1k, so a USB-serial adapter on J8 wins while flashing.
  Straps: RST, GPIO0, GPIO2 up, GPIO15 down. WiFi peaks (~300 mA) come from
  the LDO, with 22 µF + 100 nF at the module.
- **Relay output (J7):** VIN, RELAY-, GND. Q3 (AO3400A) is a low-side switch
  driven by PB4, with a 100 k gate pull-down and a B5819W flyback to VIN. On
  an adapter-powered node VIN is the regulated 5 V, for a 5 V relay module or
  coil. Mains never comes onto the board.
- **Adapter-powered nodes:** R1 = 6.8 k gives ~180 mA charge. The cell rides
  through power cuts, and the motor node keeps its rules running.
- **No USB.** The 4809 is programmed over UPDI (J9: GND, UPDI, 3V3; a
  SerialUPDI adapter). The ESP-12F has its own 6-pin header J8 (GND, 3V3, TX,
  RX, EN, IO0): hold BOOT (SW2), lift EN. The battery must be fitted.

### Pin map (ATmega4809, TQFP-48)

| Pad | Pin | Net | Notes |
|---|---|---|---|
| 44–48, 1–3 | PA0–PA7 | RF_RESET, RF_TXEN, RF_BUSY, RF_DIO1, RF_MOSI, RF_MISO, RF_SCK, RF_NSS | SPI0 on its default pins (PA4–PA7) to the SX1262 |
| 4 / 5 | PB0 / PB1 | AVR_TXD / ESP_TXD | USART3 to the ESP-12F (TX through 1k R26) |
| 6 | PB2 | ESP_EN_IO | ESP-12F EN through 1k R27; R5 10k holds EN low |
| 7 | PB3 | RF_RXEN | SX1262 RF switch, receive |
| 8 | PB4 | RELAY_EN | Q3 gate, 100k pull-down; high = relay on |
| 9–12 | PB5, PC0–PC2 | ECHO4_IO, TRIG4, ECHO8_IO, TRIG8 | ECHO/TRIG pairs in the probe columns' order (ports 4/8 nearest the right side) |
| 13 | PC3 | — | spare: left free so VCC pad 14's track reaches C7 |
| 16–19 | PC4–PC7 | ECHO3_IO, TRIG3, ECHO7_IO, TRIG7 | |
| 20–27 | PD0–PD7 | ECHO2_IO, TRIG2, ECHO6_IO, TRIG6, ECHO1_IO, TRIG1, ECHO5_IO, TRIG5 | TRIGn through 1k (R3n); ECHOn_IO from the 10k/15k divider (R4n/R5n). One probe at a time: pin-change timing, or the event system (re-pointed per port) into a TCB |
| 30 | PE0 (AIN8) | VBAT_ADC | VBAT/2, 470k/470k, 10 nF |
| 31 | PE1 | VBAT_MEAS | Q4 gate: high closes the divider; R29 holds it open |
| 32 | PE2 | ONEWIRE | DS18B20, 4.7k to 3V3 |
| 33 | PE3 | PROBE_EN | S09 EN; R13 100k pull-down (R12 pull-up not fitted) |
| 34–36 | PF0–PF2 | — | spare |
| 37 | PF3 | CHRG_IO | CN3058E CHRG# through 100k, low = charging |
| 38 | PF4 | LED_N | LED2 STAT, active low |
| 39 | PF5 | PROBE_PWR_N | Q2 gate, fallback only (R11; Q2/R10 not fitted) |
| 40 | PF6/RESET | RESET_N | SW1 to GND (internal pull-up) |
| 41 | UPDI | UPDI | J9 |

---

## 5. Power budget ⟨calc⟩

**Asleep (rev D tank node, no ESP-12F):** ATmega4809 power-down with the
RTC ~1 µA + SX1262 sleep < 1 µA + RT9080 2 µA + CN3058E battery-side sleep
current < 3 µA (datasheet max) + DS18B20 standby ~1 µA + S09 off (not
published: measure) ≈ **8 µA plus the S09 → ~0.2 mAh/day.**

**Each LoRa report (rev D tank node):** S09 on, the probes boot (~0.5 s),
seven pings per port ~60 ms apart, S09 off; then one ~30-byte packet at
+22 dBm (~0.2 s at ~120 mA ≈ 25 mAs). One probe: ~1 s at ~100 mA from the
cell ≈ 100 mAs per report. Eight probes: ~3.5 s ≈ 350 mAs ≈ **0.1 mAh**. At
every 15 min with eight probes: 0.2 + 96 × 0.1 ≈ **10 mAh/day**; the 5 V
0.5 W panel's ~40 mAh on a bad day covers it four times over. The
always-listening roles (B, C) draw ~5 mA RX, plus WiFi on C, so they run on
an adapter.

**Each WiFi report** (rev B's ESP32-C3, kept for comparison):

(one ultrasonic tank, DHCP, HTTPS):

| Phase | Current | Time | Charge |
|---|---|---|---|
| Boot, boost on, 7 pings, temperature | ~80 mA | 0.7 s | 56 mAs |
| WiFi associate (cached channel/BSSID) | ~110 mA | 1.5 s | 165 mAs |
| TLS + POST + response | ~90 mA | 1.2 s | 108 mAs |
| **Per report** | | ~3.4 s | **~330 mAs ≈ 0.09 mAh** |

**At every 6 h:** 0.26 + 4 × 0.09 ≈ **0.6 mAh/day**. A 1500 mAh cell would run ~5 years with no sun at all, if
self-discharge (~2–3 %/month) didn't get there first. Hourly reports: ~2.5 mAh/day.

**Panel:** a 5 V 0.5 W panel on a bad monsoon day (~0.5 peak-sun-hours) still
pushes ~40 mAh into the cell through the linear charger — sixty times the need.
The panel is sized for mechanical availability, not energy. 5 V 0.5–1 W "mini
solar panels" are ₹100–250 ⟨est⟩.

---

## 6. Firmware (summary — see `firmware/`)

Rev D firmware is a follow-up (the spec's non-goal). The plan:

- **ATmega4809** (every board): RadioLib for the SX1262 (NSS PA7, DIO1 PA3,
  RESET PA0, BUSY PA2, RF switch on PA1/PB3); the 20 MHz oscillator prescaled
  to ≤ 10 MHz at 3.3 V. One pass per wake:
  1. **Wake** → S09 on, wait for the probes to boot, range each enabled port
     in turn (7 pings, median, reject spread > 30 mm), S09 off; read battery
     and temperature.
  2. **Report** → one LoRa packet; sleep until the next interval.
  3. **Battery < 3.10 V** → skip the radio and sleep 24 h.
- **Motor node:** listens continuously and runs the site's rules on the relay.
- **Coordinator:** the 4809 lifts ESP_EN when it has readings to pass on;
  the ESP-12F joins WiFi, POSTs JSON over HTTPS, hands back the next
  interval, and is switched off again.

---

## 7. Cloud (summary — see `cloud/`)

Cloudflare Worker + D1 on `dowsy.starstucklab.com`, serving the static site
from `site/` and the API from `/api/*` (the same pattern as kuhu's service).

- `POST /api/v1/readings` — node → cloud, `Authorization: Bearer <ingest key>`.
  Unknown nodes and ports auto-register. Reply carries `sleep_s`.
- `GET /api/v1/site` — dashboard data (view key).
- `GET /api/v1/tanks/:id/history` — series for charts (view key).
- `PATCH /api/v1/tanks/:id`, `PATCH /api/v1/nodes/:id` — geometry, names,
  interval (admin key).

Keys are random 32-byte tokens; only SHA-256 hashes are stored. A site is created with
`cloud/tools/new-site.mjs`, which prints the keys once.

---

## 8. Open items (honest list)

- Nothing is built. Rev D is fab-ready (`hardware/kicad/dowsy_node/`), not ordered; no bench current measured.
- Before ordering rev D: check the S09 footprint against a real module (drawn from photos), and
  measure its EN polarity and off-state current; check the SX1262's IPEX position (README
  "Before ordering").
- RJ11 block pin numbering is not in its datasheet: meter every port before plugging a probe in.
- LoRa: confirm 865–867 MHz use at 22 dBm against India's current WPC licence-exemption
  notification before deploying. Range with the pigtail inside the box: test.
- Firmware for rev D (4809 + RadioLib, ESP-12F bridge, the tank → motor rules engine).
- CN3058E TEMP window with the chosen divider: bench-verify at 0 °C (freezer) and 50 °C.
- Actual sleep current: measure.
- Zener dissipation with a full battery in full sun: use a 0.5 W panel and measure DZ1's temperature (rev B review H1).
- A new enclosure for rev D: room for the 28.2 mm block (or the lower one-jack build), the pigtail inside.
- Low-level alerts (Telegram / push) are not in v1; the data model allows them.
- OTA firmware update is not in v1.
