# dowsy — architecture

The decisions, with the reasoning, so they are not re-litigated from general
knowledge. Prices are indicative (India, Nov 2026) and carry ⟨est⟩ where no
quote was taken. Nothing here has been bench-measured yet; numbers marked
⟨calc⟩ are arithmetic from datasheet figures, not measurements.

All dimensions in this file are millimetres unless stated.

---

## 1. What a dowsy is

A **node** is one small board in a weatherproof box near one or more water
tanks. It sleeps. Four times a day (configurable, 15 min to 24 h) it wakes,
measures the distance to the water, joins the house WiFi, posts a few numbers to
`https://dowsy.starstucklab.com/api/v1/readings`, and goes back to sleep. A
5 V solar panel keeps a LiFePO4 cell topped up.

A **site** is one household (or one building). A site has any number of nodes,
and each node has two ultrasonic **ports** (plus a DS18B20 temperature port),
so one node can watch two tanks that sit close together. Tanks are at most
1.5–2 m deep. Tanks far apart get a
node each. Every node of a site lands on one dashboard at
`dowsy.starstucklab.com/tanks/`.

```
 tank ── probe ──┐
                 ├──  node (ESP32-C3, LiFePO4, solar)  ──WiFi──►  Cloudflare Worker + D1
 tank ── probe ──┘                                                     │
                                                             dashboard /tanks/
```

### Rev C: one board, three roles, LoRa between them

From rev C every board carries an EBYTE E220-900T22D LoRa radio (UART,
22 dBm, run in India's licence-free 865–867 MHz band). The same PCB takes
one of three roles, set by what is fitted, how it is powered and the
firmware's role setting:

| Role | Power | Fitted | Radio |
|---|---|---|---|
| **(A) Tank node** | solar + LiFePO4 | probes, DS18B20 | sleeps; wakes, measures, sends one packet |
| **(B) Motor node** | 5 V adapter on J1, cell as backup | relay module on J7 | always listening |
| **(C) Coordinator** | 5 V adapter, cell as backup | nothing extra | always listening; bridges to WiFi and the cloud |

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
  an optional DS18B20 on port T, else the ESP32-C3's internal temperature
  sensor (die temperature, close to enclosure air after deep sleep; worse).
  Rev C dropped the board NTC.
- **Supply.** The modules are specified 3.0–5.5 V but range falls at 3.3 V, so
  the board boosts to 5.1 V only while measuring.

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
| Fits ESP32 rail | ~directly (LDO in dropout most of the time) | needs regulator | needs boost | needs buck |
| India availability | IFR18650 1500 mAh ₹250–350, IFR26650 3300 mAh ₹450–600 ⟨est⟩ | everywhere | yes | yes |

**LiFePO4.** A sealed box on an Indian rooftop is the reason. The cell's flat
3.2–3.3 V plateau sits just under the ESP32-C3's 3.0–3.6 V window.

Two caveats that shape the circuit:

1. **Charge voltage is 3.6 V (CN3058E: 3.55–3.65 V), right at the ESP32-C3's
   3.6 V absolute maximum.** So the MCU is fed through an RT9080-33 LDO (2 µA
   quiescent, 600 mA). Most of the time the cell sits below 3.35 V and the LDO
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

Rev C board: `hardware/kicad/dowsy_node/` (scripted KiCad 10 project, rev B
review in `reviews/2026-12-01-kicad-happy.md`). Rev A (`hardware/atopile-prompt.md`)
was never built, and rev B was never ordered.

```
 5 V 0.5 W panel ───► SS34 ─┬─► CN3058E linear charger ─► VBAT ─┬─► RT9080 LDO ─► 3V3 ─┬─► ESP32-C3-WROOM-02
 (or 5 V adapter)           │                                   │                      └─► E220 LoRa (sleeps with M0/M1 high)
                            └─► J7 VIN ─► relay coil ─► Q3 (IO4) ─► GND
                            │   (3.6 V CV, 81 mA, TEMP          │
                       5.6 V zener   window 0–50 °C)            ├─► P-FET ─► VSW ─┬─► MT3608 ─► 5.1 V ─► ultrasonic A, B
                       (VIN ≤ 6.5 V abs)                        │  (SENSE_EN#)    ├─► DS18B20 (port T)
                                                                │   soft-start    │
 LiFePO4 ─► PTC 0.75 A ─► P-FET (reverse polarity) ─────────────┘                 ├─► VBAT/2 divider
                                                                                  └─► 0 R bypass (JP1, not fitted) ─► probes
```

- **Charger: CN3058E** (LCSC C112011). Linear, one LiFePO4 cell, 3.8–6 V in
  (6.5 V absolute maximum), I_CH = 1011 × 1.205 V / R_ISET → 15 kΩ ≈ 81 mA.
  Sleeps below 3 µA on the battery side when the panel is dark; no blocking
  diode needed (the SS34 is there for panel reverse-polarity only).
- **Panel: 5 V, 0.5 W.** (Rev B review H1: a 1 W panel would put ~1.2 W into the
  zener with a full cell in full sun.) A "6 V" panel's open-circuit voltage on a cold
  morning exceeds 6.5 V; the 1SMA5919 5.6 V zener clamps VIN regardless, but
  with a 5 V panel it rarely has to. With a full battery in full sun the zener
  carries the panel's short-circuit current (≈ 0.6 W for a 0.5 W panel).
- **Charge current is set below the panel's short-circuit current**, so the
  panel never collapses under the charger and the CN3058E never hiccups at UVLO.
- **Nothing that matters draws current in sleep.** The 5.1 V boost sits behind
  a P-FET load switch (a boost in shutdown still passes its input through the
  inductor and diode). Both dividers hang off the switched rail. The switch
  has a 10 k / 100 nF soft-start (from the dowsy_boost review), so it turns off
  over ~10 ms: firmware stops the probes before releasing SENSE_EN#.
- **Bypass:** if the probes reach 2.3 m at battery voltage, a board can skip
  the boost (fit JP1, leave off U5/L1/D2, adjust the echo dividers; see the
  board README).
- **Supervisor TLV803SDBZR** (2.93 V, open-drain) watches the cell and holds EN
  low while VBAT < 2.93 V. It replaced the APX803L-29, which JLC no longer
  stocks, by way of the TPV803S-3STR (not sold in India). It watches VBAT rather than 3V3: during a WiFi burst, 3V3 sits about
  0.3 V under the cell (LDO dropout, PTC, FET), which would trip a 2.93 V
  monitor with the cell still on its plateau.
- **Radio from 3V3.** The E220 takes 2.3–5.5 V. On 3V3 its UART levels match
  the ESP32, and nothing back-feeds an unpowered module. TX peaks at ~110 mA;
  the RT9080 gives 600 mA.
- **Relay output (J7):** VIN, RELAY-, GND. Q3 (AO3400A) is a low-side switch
  driven by IO4, with a 100 k gate pull-down and a B5819W flyback to VIN. On
  an adapter-powered node VIN is the regulated 5 V, for a 5 V relay module or
  coil. Mains never comes onto the board.
- **Adapter-powered nodes:** R1 = 6.8 k gives ~180 mA charge. The cell rides
  through power cuts, and the motor node keeps its rules running.
- **No USB.** A 6-pin header (GND, 3V3, TX, RX, EN, BOOT) takes any USB-UART
  dongle. Flash: hold BOOT, tap RESET. The battery must be fitted.

### Pin map (ESP32-C3-WROOM-02)

| GPIO | Net | Notes |
|---|---|---|
| 0 | VBAT_ADC | VSW/2, 470 k/470 k, 10 nF |
| 1 | ONEWIRE | DS18B20, 4.7 k to VSW |
| 2 | RF_M | E220 M0 + M1. Strapping pin: R9 10 k pull-up keeps it high at boot ✓. High (released) = mode 3 sleep; low = mode 0 normal |
| 3 | RF_TXD | E220 TXD → ESP32 UART1 RX |
| 4 | RELAY_EN | Q3 gate, 100 k pull-down; high = relay on |
| 5 | SENSE_EN# | open-drain; 100 k pull-up on Q2's gate, 10 k series |
| 6 / 7 | TRIG_A / ECHO_A | echo via 10 k/15 k divider (5.1 V → 3.06 V, under VIH max even with 3V3 in dropout) |
| 8 | STATUS LED (active low) | strapping pin — 10 k pull-up ✓ |
| 9 | BOOT button | strapping, 10 k pull-up, also on J8 |
| 10 | RF_RXD | ESP32 UART1 TX → E220 RXD. The E220's AUX pin is not wired (held low at power-up it forces the module's bootloader) |
| 18 / 19 | TRIG_B / ECHO_B | former USB pads; firmware releases them from USB-Serial-JTAG |
| 20 / 21 | U0RXD / U0TXD | J8 programming header |

---

## 5. Power budget ⟨calc⟩

**Asleep:** ESP32-C3 deep sleep 5 µA + RT9080 2 µA + TLV803S < 1 µA + CN3058E
battery-side sleep current < 3 µA (datasheet max) + E220 in mode 3 ~5 µA
≈ **16 µA → 0.4 mAh/day.**

**Each LoRa report (rev C tank node):** boot, measure (as below, 56 mAs), then
one packet: the E220 wakes (~10 ms), sends ~30 bytes at 2.4 kbps air rate
(~0.3 s at ~110 mA ≈ 35 mAs) and sleeps. Per report ≈ **~100 mAs ≈ 0.03 mAh**,
a third of a WiFi report. At every 15 min: 0.4 + 96 × 0.03 ≈ **3.3 mAh/day**;
the 5 V 0.5 W panel's ~40 mAh on a bad day still covers it twelve times over.
The always-listening roles (B, C) draw ~17 mA RX plus the ESP32, so they run on
an adapter.

**Each WiFi report** (rev B, or a rev C node with no coordinator):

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

ESP32-C3, Arduino core on PlatformIO. One pass per wake:

1. **Wake** → power the sensor rail, read battery and temperature, measure every
   enabled port with temperature compensation.
2. **Report** → connect WiFi (cached BSSID and channel first, full scan as
   fallback), POST JSON over HTTPS, take the next interval from the server's
   reply, sleep.
3. **Battery < 3.10 V** → skip the radio and sleep 24 h.
4. **Failure** → back off (interval × 2, cap 24 h); readings are not buffered in v1.
5. **Setup:** press BOOT within 3 s of a manual reset (LED lit) → WiFi access
   point `dowsy-XXXXXX` with a captive portal for WiFi credentials and the
   site's ingest key.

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

- Nothing is built. Rev C is fab-ready (`hardware/kicad/dowsy_node/`), not ordered; no bench current measured.
- LoRa: confirm the E220's 865–867 MHz use (channel 15/16, 22 dBm) against India's current WPC
  licence-exemption notification before deploying. Range through the enclosure with the whip
  lying flat: test.
- Firmware for rev C: LoRa packet format, the tank → motor rules engine, coordinator bridge.
- CN3058E TEMP window with the chosen divider: bench-verify at 0 °C (freezer) and 50 °C.
- Actual sleep current: measure.
- Zener dissipation with a full battery in full sun: use a 0.5 W panel and measure DZ1's temperature (rev B review H1).
- AJ-SR04M / JSN-SR04T range at 3.3 V vs 5.1 V at 2.3 m: bench-test; decides whether boards can use the boost bypass.
- Firmware for rev B: drop the 4–20 mA code; release SENSE_EN# only after the probes stop.
- Low-level alerts (Telegram / push) are not in v1; the data model allows them.
- OTA firmware update is not in v1.
