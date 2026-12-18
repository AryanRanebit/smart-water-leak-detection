# Smart Water Leakage Detection

An operator dashboard over a simulated multi-building water network. It reads hourly flow and tank level from virtual meters, finds leaks, bursts and tank overflow, raises alerts with a plain-language reason, forecasts demand and recommends what to fix.

Built for **Srujan 2026 Grand Finale, problem statement PS03 - Smart Water Management and Leakage Detection System**, by team Sticky Notes.

The problem statement is explicit that no physical sensors are required. Everything here is a software simulation.

## Status

Under construction. This repository is the working area for the 24-hour finale.

- `docs/PRD.md` - product requirements and the phased build plan
- `PROMPTS.md` - the ordered build prompts used with the coding agent
- `.agents/skills/ps03-water-network/SKILL.md` - project conventions the coding agent follows
- `simulator.py` - generates the meter data and the reference detector
- `SIMULATOR.md` - how the simulator and detector work
- `data/readings.csv` - the seeded 30-day dataset

## How detection works

For every hour, a reading is compared with the median of the same hour on each of the previous seven days. That removes the daily and weekly rhythm, so what is left is genuinely unusual.

- **Leak** - between 01:00 and 05:00, flow more than 25% of base demand above the norm for three or more consecutive hours. Minimum night flow is the method real water utilities use: at night legitimate demand is near zero, so any sustained draw is water leaving the system.
- **Burst** - flow more than twice base demand above the norm, at any hour.
- **Tank overflow** - tank at 99% or more for two hours.

Run `python3 simulator.py` to see the detector score against four planted faults.

## Honest limits

The data is simulated. The detector is not tuned on real meter data. The seven-day baseline can hide a leak that builds slowly over weeks. Flow alone cannot separate a leak from genuine extra use; that needs pressure data. There is no seasonality beyond weekday and weekend.

## UI credit

The dashboard shell is adapted from **BlueMonitor**, an earlier water-quality project by Aryan Rane and Bhavesh. The detection and simulation logic in this repository is new.
