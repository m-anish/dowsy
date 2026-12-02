"""dowsy node rev B: hand power/thermal checks the analyzers don't model.

Inputs are datasheet figures (cited inline) and the rev B design values.
"""
# CN3058E (datasheet: I_CH = 1011 x 1.205 V / R_ISET; VIN clamp by DZ1 5.6 V)
R_ISET = 15e3
I_CH = 1011 * 1.205 / R_ISET
for vbat in (2.8, 3.2, 3.6):
    p = (5.6 - vbat) * I_CH
    print(f"CN3058E: VIN 5.6 V, VBAT {vbat} V, I_CH {I_CH*1e3:.1f} mA -> P {p*1e3:.0f} mW")

# DZ1 1SMA5919 (5.6 V, 1.5 W rated with large copper): full cell, full sun,
# charger idle -> the whole panel short-circuit current goes into the zener.
for panel_w, isc in ((0.5, 0.11), (1.0, 0.22)):   # 5 V mini panels, Isc ~ Pmax/Vmp x 1.1
    p = 5.6 * isc
    for rth in (100, 60):                          # SMA on minimal pad / with some copper, degC/W (typ.)
        print(f"DZ1: {panel_w} W panel, Isc {isc*1e3:.0f} mA -> {p:.2f} W, rise ~{p*rth:.0f} C at {rth} C/W")

# Sleep budget (typ, datasheets): ESP32-C3 deep sleep 5 uA, RT9080 2 uA,
# TPV803S ~4 uA at 3.3 V (2.2 uA spec at 1.8 V, 6 uA at 5 V), CN3058E BAT pin
# < 3 uA (panel dark), AO3401A off-leakage ~0
sleep_ua = 5 + 2 + 4 + 3
print(f"sleep: {sleep_ua:.1f} uA -> {sleep_ua*24/1000:.2f} mAh/day")

# Boost input current while measuring: 2 probes x ~30 mA at 5.1 V, eta ~85 %
for vin in (3.0, 3.3, 3.6):
    iin = 2 * 0.030 * 5.1 / (0.85 * vin)
    print(f"MT3608 input at VSW {vin} V, two probes: {iin*1e3:.0f} mA")

# Q1/Q2 AO3401A conduction (Rds(on) < 120 mOhm at Vgs -2.5 V): WiFi peak 350 mA
print(f"Q1 drop at 350 mA, 120 mOhm: {0.35*0.120*1e3:.0f} mV")
