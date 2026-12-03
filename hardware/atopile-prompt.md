> **Superseded.** This is the rev A brief (never built). Rev B is the scripted KiCad
> project in `hardware/kicad/dowsy_node/`.

# dowsy node — design brief for atopile

Paste everything inside the fence into the atopile web UI. Values were checked
against the CN3058E datasheet (Consonance, rev 1.2) on 2026-11-23; LCSC numbers
are JLCPCB-assembly parts.

```text
Design a 2-layer PCB, "dowsy-node rev A": a solar-charged, battery-powered water-tank
level sensor node. It sleeps almost all the time (~10 µA), wakes 4x/day, powers a
sensor, measures, sends one HTTPS POST over WiFi, sleeps. Fab + assembly at JLCPCB;
prefer JLC Basic parts; 0603 passives unless stated. Every part below has an LCSC
number — use exactly these.

=== POWER ===
Battery: 1x LiFePO4 cell (IFR18650 1500 mAh), 3.0–3.6 V. NOT Li-ion.

1. Solar input
   - J1: 2-pin 3.5 mm screw terminal KF350-3.5-2P (LCSC C474892): pin1 PANEL+, pin2 GND.
     Panel is a "5 V 0.5–1 W" mini panel (Voc ≤ 6.5 V).
   - D1: SS34 Schottky (C8678), anode PANEL+, cathode VIN_CHG (reverse-polarity block).
   - DZ1: 5.6 V 1.5 W zener 1SMA5919BT3G (C20555), cathode VIN_CHG, anode GND
     (clamps VIN_CHG; CN3058E abs-max VIN is 6.5 V).
   - C: 10 µF 25 V 0805 (C15850) VIN_CHG→GND.

2. Charger U1: CN3058E (C112011), SOP-8 with exposed pad (EP → GND, thermal vias).
   Pinout: 1 TEMP, 2 ISET, 3 GND, 4 VIN, 5 BAT, 6 DONE# (open drain), 7 CHRG# (open drain), 8 FB.
   - VIN(4) = VIN_CHG.  BAT(5) = VBAT.  FB(8) = VBAT (route FB as a separate Kelvin
     trace to the battery-terminal side of VBAT).  GND(3) = GND.
   - ISET(2): 15 kΩ to GND (C22809) → I_CH = 1011 × 1.205 V / R ≈ 81 mA.
   - TEMP(1): charging pauses when V(TEMP) < 45 % or > 80 % of VIN. Divider for a
     0 °C … 50 °C charge window with a 10 kΩ B3950 NTC:
       R_T1 3.9 kΩ (C23018) VIN_CHG→TEMP; R_T2 30 kΩ (C22984) TEMP→GND;
       RT_CHG NTC 10 kΩ B3950 0603 CMFB103F3950FANT (C51597) TEMP→GND.
     Place RT_CHG next to the battery terminal J2 (it must sense the cell).
   - Status LEDs fed from VIN_CHG (panel power only, costs nothing from the battery):
     R 1 kΩ (C21190) VIN_CHG→LED_A; red LED KT-0603R (C2286) LED_A→CHRG#(7);
     green LED 19-217/GHC (C72043) LED_A→DONE#(6).
   - C 10 µF (C15850) VBAT→GND close to pin 5.

3. Battery input
   - J2: KF350-3.5-2P (C474892): pin1 BAT_IN, pin2 GND.
   - F1: PTC SMD1206P075TF (C146253) BAT_IN→BAT_F.
   - Q1: AO3401A P-MOSFET (C15127) reverse-polarity protection: D=BAT_F, S=VBAT, G=GND.
   - Bulk: 100 µF 6.3 V 1206 (C15008) + 100 nF on VBAT (WiFi TX peaks ~350 mA).

4. MCU rail (charger tops out at 3.65 V, ESP32-C3 abs-max is 3.6 V)
   - U2: RT9080-33GJ5 LDO (C841192), 2 µA Iq: VIN=VBAT, EN=VBAT, VOUT=3V3, pin4 NC.
     1 µF (C15849) in and out.
   - U3: APX803L-29SA-7 supervisor (C2066862): VCC=3V3, GND, RESET# (open drain) → EN.

=== MCU ===
U4: ESP32-C3-WROOM-02-N4 (C2934560), PCB antenna. Antenna end must overhang or sit
at the board edge with NO copper (any layer) under/around the antenna keep-out.
3V3 decoupling 10 µF + 100 nF at pin 1. EN: 10 kΩ to 3V3, 1 µF to GND, reset button
SW1 TS-1187A-B-A-B (C318884) EN→GND. BOOT: IO9 10 kΩ to 3V3, button SW2 IO9→GND.
IO8 (strapping, must be high at boot): 10 kΩ to 3V3; status LED: 3V3 → 1 kΩ → red LED → IO8 (active low).

GPIO map:
  IO0  VBAT_ADC   (VSW/2 via 470k/470k, 10 nF to GND)
  IO1  ONEWIRE    (DS18B20 on J5, 4.7 kΩ to VSW)
  IO2  LOOP_EN#   (strapping; 100 kΩ pull-up to VBAT keeps it high)
  IO3  LOOP_ADC   (from 4–20 mA shunt via 10 kΩ, 100 nF to GND)
  IO4  NTC_ADC    (10 kΩ from VSW, NTC 10k B3950 to GND, 10 nF to GND)
  IO5  SENSE_EN#  (100 kΩ pull-up to VBAT)
  IO6  TRIG_A     IO7 ECHO_A
  IO18 TRIG_B     IO19 ECHO_B
  IO20 U0RXD      IO21 U0TXD  (programming header only)
  IO8  LED (above), IO9 BOOT (above), IO10 spare → test pad.

Programming header J8: 1x6 2.54 mm PZ254V-11-06P (C492405), pin order:
  1 GND, 2 3V3, 3 TXD(IO21), 4 RXD(IO20), 5 EN, 6 IO9/BOOT.
(Flashing with a USB-UART dongle: hold BOOT, tap RESET. No USB connector on the board.)

=== SENSOR POWER (all off in sleep) ===
- Q2 AO3401A load switch: S=VBAT, D=VSW, G=SENSE_EN#; 100 kΩ VBAT→SENSE_EN#; 10 µF on VSW.
- 5 V boost U5 MT3608 (C84817), SOT-23-6 pinout 1 SW, 2 GND, 3 FB, 4 EN, 5 IN, 6 NC:
  IN=EN=VSW; L 22 µH SWPA4030S220MT (C83472) VSW→SW; SS34 SW→V5; FB divider
  75 kΩ (C23242) V5→FB, 10 kΩ FB→GND (→ 5.1 V); 22 µF 25 V 0805 (C45783) on V5.
- Ultrasonic ports J3 (port A) and J4 (port B): JST-XH 4-pin B4B-XH-A(LF)(SN) (C144395),
  pinout 1 V5, 2 TRIG, 3 ECHO, 4 GND. For each port: TRIG via 1 kΩ series from the GPIO;
  ECHO via 10 kΩ series into the GPIO with 20 kΩ GPIO→GND (5 V → 3.3 V divider).
  Sensors are AJ-SR04M / JSN-SR04T waterproof modules.
- J5 DS18B20 port: JST-XH 3-pin B3B-XH-A(LF)(SN) (C144394): 1 VSW, 2 ONEWIRE, 3 GND.
- Board temperature: R 10 kΩ VSW→NTC_ADC, NTC 10k B3950 NTC_ADC→GND, 10 nF.
- Battery sense: 470 kΩ (C23178) VSW→VBAT_ADC, 470 kΩ VBAT_ADC→GND, 10 nF.

=== 4–20 mA LOOP PORT (variant P, may be DNP) ===
- Q3 AO3401A: S=VBAT, D=VLOOP_IN, G=LOOP_EN#; 100 kΩ VBAT→LOOP_EN#; 10 µF on VLOOP_IN.
- U6 MT3608: IN=EN=VLOOP_IN; 22 µH; SS34 → V15; FB 240 kΩ (C4197) V15→FB, 10 kΩ FB→GND
  (→ 15.0 V); 22 µF 25 V on V15.
- J6 KF350-3.5-2P: 1 V15 (LOOP+), 2 LOOP_RET. Shunt 100 Ω 0.1 % (or 1 %) LOOP_RET→GND;
  10 kΩ LOOP_RET→LOOP_ADC; 100 nF LOOP_ADC→GND.

=== BOARD ===
- Outline 80 × 50 mm, 1.6 mm FR-4, 2 layers, 1 oz. Four M3 mounting holes (3.2 mm,
  3.5 mm from each corner) to fit a 100×68×50 mm IP65 ABS junction box.
- One long edge: J1 (solar), J2 (battery), J6 (loop) screw terminals. Opposite long
  edge: J3, J4, J5 JST-XH. ESP32 antenna on a short edge, overhanging/at the edge.
  J8 header and SW1/SW2 reachable with the lid off.
- Solid GND pour both layers, stitched; keep switch-node loops (MT3608 SW/L/diode/caps)
  tight; CN3058E exposed pad to a GND copper area with ≥6 vias (it dissipates up to ~0.2 W).
- Silkscreen: "dowsy · rev A · starstucklab", connector pin labels (PANEL+/−, BAT+/−,
  TRIG/ECHO/5V/GND, TX/RX), polarity marks on J1/J2.
- Outputs: schematic PDF, Gerbers, JLCPCB BOM + CPL.

Acceptance: ERC/DRC clean; every net above present; no copper in the antenna keep-out;
sleep-path check — nothing but the RT9080, APX803L, ESP32 and CN3058E BAT pin may draw
from VBAT when SENSE_EN# and LOOP_EN# are high.
```
