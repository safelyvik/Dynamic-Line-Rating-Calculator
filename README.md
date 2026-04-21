# ⚡ Dynamic Line Rating (DLR) Calculator — IEEE Std 738

A Python-based **real-time thermal ampacity calculator** for high-voltage overhead transmission lines, implementing the **IEEE Standard 738-2012** heat-balance method with live weather data integration.

> Developed for a 330 kV Australian transmission network, modelling the widely-deployed **"Zebra" ACSR** conductor on the TransGrid southern NSW network.

---

## 📋 Overview

Traditional **Static Line Rating (SLR)** assumes worst-case weather conditions (high temperature, low wind, full solar), which is highly conservative and leaves significant transmission capacity unused. **Dynamic Line Rating (DLR)** uses real-time atmospheric data to determine the *actual* maximum current a conductor can safely carry without exceeding its thermal limit.

This tool:
- Fetches **live weather** (temperature, wind speed, solar irradiance) from the [Open-Meteo API](https://open-meteo.com/) for **Wagga Wagga, NSW** — a key 330 kV node in the Australian NEM
- Solves the **IEEE 738 steady-state heat balance equation** for maximum permissible current (ampacity)
- Compares dynamic capacity against the static summer rating
- Reports the **unlocked (or constrained) capacity** in both Amps and MVA

---

## ⚙️ Physics Model — IEEE Std 738-2012

The thermal model is governed by the heat balance equation:

```
I²·R(Tc) + q_s  =  q_c + q_r
```

| Term | Description |
|------|-------------|
| `I²·R(Tc)` | Joule (resistive) heating |
| `q_s` | Solar heat gain |
| `q_c` | Convective heat loss (forced + natural) |
| `q_r` | Radiative heat loss (Stefan–Boltzmann) |

Re-arranged to solve for maximum current:

```
I_max = √[ (q_c + q_r − q_s) / R(Tc) ]
```

### Heat Component Functions

| Function | Standard Reference | Description |
|---|---|---|
| `calc_solar_heat_gain()` | IEEE 738 §4.4.1 | `q_s = α · Q_se · D` |
| `calc_radiative_heat_loss()` | IEEE 738 §4.4.3 | Stefan–Boltzmann radiation model |
| `calc_convective_heat_loss()` | IEEE 738 §4.4.2 | McAdams forced + natural convection (max of both) |

---

## 🔌 Conductor Specifications — "Zebra" ACSR

| Parameter | Value |
|---|---|
| Designation | `428-Al1/56-St1A` (AS 1531) |
| Stranding | 54/7 (Aluminium/Steel) |
| Outer Diameter | 28.62 mm |
| AC Resistance at 85°C | 86.85 μΩ/m |
| Emissivity (ε) | 0.50 (weathered Al) |
| Solar Absorptivity (α) | 0.50 (weathered Al) |
| Max Operating Temp | 85 °C |

---

## 🌤️ Weather Data

- **Source**: [Open-Meteo API](https://open-meteo.com/) (no API key required)
- **Location**: Wagga Wagga, NSW, Australia (`-35.10°, 147.37°`)
- **Parameters fetched**: `temperature_2m`, `wind_speed_10m`, `direct_normal_irradiance`
- **Fallback**: If the API is unavailable, the tool falls back to conservative hardcoded defaults (`Ta=25°C`, `Vw=2 m/s`, `Qs=400 W/m²`)

---

## 🚀 Getting Started

### Prerequisites

- Python 3.8+
- `requests` library

### Installation

```bash
git clone https://github.com/safelyvik/dynamic-line-rating.git
cd dynamic-line-rating

# Create a virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install requests
```

### Run

```bash
python dlr_ieee738.py
```

---

## 📊 Sample Output

```
┌──────────────────────────────────────────────────────────────────────┐
│       ⚡  DYNAMIC  LINE  RATING  —  IEEE Std 738  ⚡                 │
│              Real-Time Thermal Ampacity Calculator                   │
├──────────────────────────────────────────────────────────────────────┤
│ Timestamp       : 2026-04-21  10:00:00  AEST                         │
│ Location        : Wagga Wagga, NSW  (-35.1°, 147.37°)                │
│ Network Voltage : 330 kV (HV Transmission)                           │
│ Conductor       : Zebra ACSR (428-Al1/56-St1A)                       │
├── WEATHER CONDITIONS ─────────────────────────────────────────────── ┤
│ Data Source     : LIVE — Open-Meteo API (Wagga Wagga, NSW)           │
│ Ambient Temp    :     18.5  °C                                        │
│ Wind Speed      :     3.20  m/s                                       │
│ Solar (DNI)     :    620.0  W/m²                                      │
├── STATIC SUMMER RATING (worst-case design) ───────────────────────── ┤
│   STATIC RATING :     876.4  A                                        │
├── DYNAMIC RATING  (live weather) ─────────────────────────────────── ┤
│   DYNAMIC RATING:    1143.2  A                                        │
├── CAPACITY COMPARISON ────────────────────────────────────────────── ┤
│   Static  │████████████████████████████░░░░░░░░░░░░│   876.4 A       │
│   Dynamic │████████████████████████████████████████│  1143.2 A       │
│                                                                       │
│   ▲  UNLOCKED CAPACITY: +30.4%  (+266 A)                             │
│   330 kV MVA capacity:                                                │
│     Static   →    501.2 MVA                                           │
│     Dynamic  →    653.8 MVA                                           │
│     Delta    →   +152.6 MVA                                           │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 📁 Project Structure

```
dynamic-line-rating/
│
├── dlr_ieee738.py      # Main calculator — all physics, API, and reporting logic
├── .gitignore          # Excludes .venv, __pycache__, .DS_Store, etc.
└── README.md           # This file
```

---

## 📐 Static Rating Assumptions (AS/NZS 7000 Conservative)

| Parameter | Value | Rationale |
|---|---|---|
| Ambient Temperature | 40 °C | Peak summer design condition |
| Wind Speed | 0.6 m/s | Near-still air (worst case) |
| Solar Irradiance | 1000 W/m² | Full midday solar load |

---

## 🛠️ Standards & References

- **IEEE Std 738-2012** — *Standard for Calculating the Current-Temperature Relationship of Bare Overhead Conductors*
- **AS/NZS 7000:2016** — *Overhead line design — Detailed procedures*
- **AS 1531** — ACSR conductor designations (Australian standard)
- Nexans / Olex "Zebra" ACSR conductor datasheets

---

## 👤 Author

**Vikramaditya N Singh**
- GitHub: [@safelyvik](https://github.com/safelyvik)

---

## 📄 Licence

This project is open-source. Feel free to use, modify, and distribute with attribution.
