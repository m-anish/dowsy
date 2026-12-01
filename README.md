# dowsy

![status](https://img.shields.io/badge/status-dozing-5cc3c9)
![nodes](https://img.shields.io/badge/nodes_installed-000-lightgrey)
![mcu](https://img.shields.io/badge/MCU-ESP32--C3-blue)
![sensing](https://img.shields.io/badge/sensing-ultrasonic-5cc3c9)
![power](https://img.shields.io/badge/power-solar_or_primary_cell-e3a857)
![board](https://img.shields.io/badge/board-being_redrawn-lightgrey)
![license](https://img.shields.io/badge/license-MIT-blue)

*It finds the water four times a day, then goes back to sleep.*

**Node 000 · Dozing** — [dowsy.starstucklab.com](https://dowsy.starstucklab.com)

dowsy is a **water tank level sensor** for the rooftop tanks and underground
sumps most Indian homes run on. A small node sits on the tank lid and sleeps.
A few times a day it wakes, pings the water with a sealed ultrasonic probe,
joins the house WiFi, posts the raw distance and its battery voltage, and goes
back to sleep. Every tank of a household lands on one dashboard.

The node sends **raw physics**, not opinions: millimetres and millivolts. What
"full" means, how many litres that is, and when to call it low all live in the
cloud, so a tank is recalibrated from the dashboard, never by reflashing.

A [starstucklab](https://starstucklab.com) project.

## What it does

- **Measures**: seven ultrasonic pings, median kept, the spread reported so a
  wet probe on a sweating lid is flagged rather than believed. The speed of
  sound is corrected for air temperature.
- **Reports**: over the house WiFi, four times a day by default, anywhere from
  every 15 minutes to once a day. The server's reply sets the next interval.
- **Sleeps**: everything that can be switched off is, between reports.
- **Two ways to keep it fed**: a small solar panel topping up a rechargeable
  cell, or no panel and one primary lithium thionyl chloride cell with sparser
  reports, for sumps and shaded tanks.

## Status

**Node 000 · Dozing.** Nothing is built. There is a design study, firmware that
compiles, and a first board that was drawn and is **now being redrawn**: fewer
parts, tanks up to about 1.5–2 m deep, and the choice of solar charging or a
single primary cell. Specs that depend on the new board (sleep current, battery
life, the exact sensor ports) are not settled, and this README does not
pretend otherwise. The cloud half is not written yet.

## Where things live

| Path | What |
|---|---|
| [`docs/`](docs/) | Design study and decisions ([`architecture.md`](docs/architecture.md)) |
| [`hardware/`](hardware/) | The node board, mid-redesign |
| [`firmware/`](firmware/) | Node firmware — ESP32-C3, Arduino core on PlatformIO |
| [`cloud/`](cloud/) | Ingest API and dashboard — not started |
| [`site/`](site/) | Marketing site, served by the `dowsy` Cloudflare Worker ([`wrangler.toml`](wrangler.toml)) at dowsy.starstucklab.com; pushing `main` deploys it |

## Family

Part of [starstucklab](https://starstucklab.com) — building small machines for an
indifferent universe. Sibling machines:
[forsyth](https://github.com/m-anish/forsyth) (knew it would rain),
[jigawatt](https://github.com/m-anish/jigawatt) (disagrees with lightning),
[boreth](https://github.com/m-anish/boreth) (keeps the hour),
[gliim](https://github.com/m-anish/gliim) (the gnome that tries),
[kuhu](https://github.com/m-anish/kuhu) (a soft call before the power turns),
[Sirious](https://github.com/m-anish/sirious) (opinions about your aim).
