#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════════
  Dynamic Line Rating (DLR) Calculator — IEEE Std 738 (Simplified)
  ─────────────────────────────────────────────────────────────────
  Calculates the real-time thermal ampacity of a high-voltage transmission line
  using the IEEE 738 heat-balance method with live weather data.

  Target Network : 330 kV Australian Transmission (TransGrid / Transgrid-style)
  Conductor      : "Zebra" ACSR  (428-Al1/56-St1A, 54/7 stranding)
  Weather Source : Open-Meteo API — Wagga Wagga, NSW (-35.10, 147.37)

  Author : Power Systems Engineering Team
  Std    : IEEE Std 738-2012 (Simplified thermal model)
═══════════════════════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Dict, Tuple

import requests


# ─────────────────────────────────────────────────────────────────────────────
# 1. CONDUCTOR DATA CLASS — "Zebra" ACSR
# ─────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class ConductorSpec:
    """
    Thermal-electrical specifications for an ACSR overhead conductor.

    The "Zebra" conductor (AS 1531 designation 428-Al1/56-St1A) is one of the
    most widely deployed conductors on 330 kV lines across the Australian
    National Electricity Market (NEM).

    Reference values sourced from:
      • Nexans / Olex conductor datasheets
      • AS/NZS 7000:2016  — Overhead line design
      • IEEE Std 738-2012 — Calculating current–temperature relationship

    Attributes
    ----------
    name            : Human-readable conductor designation.
    outer_diameter_m: Overall outer diameter [m].
    Rtc             : AC resistance at the maximum operating temperature [Ω/m].
    emissivity      : Total hemispherical emissivity ε (weathered surface).
    absorptivity    : Solar absorptivity α (weathered surface).
    Tc_max          : Maximum allowable continuous conductor temperature [°C].
    """

    name: str = "Zebra ACSR (428-Al1/56-St1A)"
    outer_diameter_m: float = 0.02862          # 28.62 mm → metres
    Rtc: float = 8.685e-5                      # AC resistance at 85 °C [Ω/m]
    emissivity: float = 0.50                   # ε — weathered aluminium
    absorptivity: float = 0.50                 # α — weathered aluminium
    Tc_max: float = 85.0                       # Maximum conductor temp [°C]


# ─────────────────────────────────────────────────────────────────────────────
# 2. PHYSICAL CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────
SIGMA = 5.6704e-8       # Stefan–Boltzmann constant [W·m⁻²·K⁻⁴]
K_FILM_45 = 0.0245      # Thermal conductivity of air ~45 °C [W/(m·K)]
NU_FILM_45 = 1.455e-5   # Kinematic viscosity of air   ~45 °C [m²/s]
RHO_AIR_45 = 1.11       # Density of air               ~45 °C [kg/m³]


# ─────────────────────────────────────────────────────────────────────────────
# 3. WEATHER DATA ACQUISITION — Open-Meteo (no API key required)
# ─────────────────────────────────────────────────────────────────────────────
# Wagga Wagga, NSW — a major 330 kV node in TransGrid's southern NSW network.
LATITUDE = -35.10
LONGITUDE = 147.37

FALLBACK_WEATHER: Dict[str, float] = {
    "ambient_temp_C": 25.0,
    "wind_speed_ms": 2.0,
    "solar_radiation_Wm2": 400.0,
    "source": "FALLBACK (hardcoded conservative defaults)",
}


def fetch_live_weather() -> Dict[str, float]:
    """
    Query the Open-Meteo API for current weather at Wagga Wagga, NSW.

    Returns a dict with keys:
        ambient_temp_C      — ambient dry-bulb temperature [°C]
        wind_speed_ms       — 10 m wind speed [m/s]
        solar_radiation_Wm2 — global horizontal irradiance (GHI) [W/m²]
        source              — provenance label

    Falls back to conservative hardcoded defaults on any failure.
    """
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={LATITUDE}&longitude={LONGITUDE}"
        "&current=temperature_2m,wind_speed_10m,direct_normal_irradiance"
        "&timezone=Australia%2FSydney"
    )

    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        current = data["current"]

        weather = {
            "ambient_temp_C": float(current["temperature_2m"]),
            "wind_speed_ms": float(current["wind_speed_10m"]) / 3.6,  # km/h → m/s
            "solar_radiation_Wm2": float(current.get("direct_normal_irradiance", 0.0)),
            "source": "LIVE — Open-Meteo API (Wagga Wagga, NSW)",
        }

        # Sanity-clamp: API occasionally returns negative irradiance at night
        weather["solar_radiation_Wm2"] = max(0.0, weather["solar_radiation_Wm2"])

        return weather

    except (requests.RequestException, KeyError, ValueError) as exc:
        print(f"  ⚠  Weather API unavailable ({exc.__class__.__name__}: {exc})")
        print("  ⚠  Falling back to hardcoded conservative defaults.\n")
        return FALLBACK_WEATHER.copy()


# ─────────────────────────────────────────────────────────────────────────────
# 4. IEEE 738 HEAT-BALANCE COMPONENT FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def calc_solar_heat_gain(
    alpha: float,
    Q_se: float,
    D: float,
) -> float:
    """
    Solar heat gain per unit length of conductor [W/m].

    Per IEEE 738 §4.4.1 (simplified — assumes conductor projected area only):

        q_s = α · Q_se · D

    Parameters
    ----------
    alpha : Solar absorptivity of the conductor surface (dimensionless, 0–1).
    Q_se  : Total solar & sky radiated heat intensity on the conductor [W/m²].
            This is the Direct Normal Irradiance (DNI) corrected for angle
            of incidence; here we use the measured/forecast value directly.
    D     : Outer diameter of the conductor [m].

    Returns
    -------
    q_s : Solar heat gain [W/m].
    """
    q_s = alpha * Q_se * D
    return q_s


def calc_radiative_heat_loss(
    epsilon: float,
    D: float,
    Tc: float,
    Ta: float,
) -> float:
    """
    Radiative heat loss per unit length of conductor [W/m].

    Per IEEE 738 §4.4.3:

        q_r = π · D · ε · σ · [(T_c + 273)⁴ − (T_a + 273)⁴]

    Parameters
    ----------
    epsilon : Total hemispherical emissivity (dimensionless, 0–1).
    D       : Outer diameter of the conductor [m].
    Tc      : Conductor surface temperature [°C].
    Ta      : Ambient air temperature [°C].

    Returns
    -------
    q_r : Radiative heat loss [W/m].
    """
    Tc_K = Tc + 273.15
    Ta_K = Ta + 273.15
    q_r = math.pi * D * epsilon * SIGMA * (Tc_K**4 - Ta_K**4)
    return q_r


def calc_convective_heat_loss(
    D: float,
    Tc: float,
    Ta: float,
    V_w: float,
) -> float:
    """
    Convective heat loss per unit length of conductor [W/m].

    Uses the IEEE 738 forced-convection correlation (simplified McAdams form).
    At low wind speeds, natural convection may dominate; we take the greater
    of forced and natural convection to be conservative.

    Forced convection (perpendicular wind):

        Re = ρ · V_w · D / μ    (Reynolds number at film temperature)
        Nu = 0.32 + 0.43 · Re^0.52           for   Re < 2,650
        Nu = 0.0239 · Re^0.81                 for   Re ≥ 2,650
        q_c_forced = Nu · k_f · (T_c − T_a)

    Natural convection (quiescent air):

        q_c_natural = 3.645 · ρ^0.5 · D^0.75 · (T_c − T_a)^1.25

    Parameters
    ----------
    D    : Outer diameter of the conductor [m].
    Tc   : Conductor surface temperature [°C].
    Ta   : Ambient air temperature [°C].
    V_w  : Wind speed at conductor height [m/s].

    Returns
    -------
    q_c : Convective heat loss [W/m] — max(forced, natural).
    """
    delta_T = Tc - Ta
    if delta_T <= 0:
        return 0.0

    # ── Reynolds number (film-temperature properties) ──
    Re = (RHO_AIR_45 * V_w * D) / NU_FILM_45 if V_w > 0 else 0.0

    # ── Forced convection (Nusselt number) ──
    if Re > 0:
        if Re < 2650:
            Nu = 0.32 + 0.43 * Re**0.52
        else:
            Nu = 0.0239 * Re**0.81
        q_c_forced = Nu * K_FILM_45 * delta_T
    else:
        q_c_forced = 0.0

    # ── Natural convection (IEEE 738 §4.4.2.2) ──
    q_c_natural = 3.645 * (RHO_AIR_45**0.5) * (D**0.75) * (delta_T**1.25)

    return max(q_c_forced, q_c_natural)


# ─────────────────────────────────────────────────────────────────────────────
# 5. AMPACITY (THERMAL RATING) SOLVER
# ─────────────────────────────────────────────────────────────────────────────

def calc_ampacity(
    conductor: ConductorSpec,
    Ta: float,
    V_w: float,
    Q_se: float,
) -> Tuple[float, Dict[str, float]]:
    """
    Solve the IEEE 738 steady-state heat balance for maximum current (ampacity).

    Heat balance:   I²·R(T_c) + q_s  =  q_c + q_r

    Re-arranged:    I = √[ (q_c + q_r − q_s) / R(T_c) ]

    Parameters
    ----------
    conductor : ConductorSpec instance with material/geometric data.
    Ta        : Ambient air temperature [°C].
    V_w       : Wind speed [m/s].
    Q_se      : Solar / direct-normal irradiance [W/m²].

    Returns
    -------
    I_max      : Maximum permissible current [A].
    components : Dict of individual heat-balance terms [W/m] for reporting.
    """
    D = conductor.outer_diameter_m
    Tc = conductor.Tc_max

    q_s = calc_solar_heat_gain(conductor.absorptivity, Q_se, D)
    q_r = calc_radiative_heat_loss(conductor.emissivity, D, Tc, Ta)
    q_c = calc_convective_heat_loss(D, Tc, Ta, V_w)

    net_cooling = q_c + q_r - q_s

    if net_cooling <= 0:
        # Extremely rare: solar gain exceeds all cooling — conductor cannot
        # carry ANY current without overheating.  Flag as zero rating.
        I_max = 0.0
    else:
        I_max = math.sqrt(net_cooling / conductor.Rtc)

    components = {
        "q_c": q_c,
        "q_r": q_r,
        "q_s": q_s,
        "net_cooling": net_cooling,
    }

    return I_max, components


# ─────────────────────────────────────────────────────────────────────────────
# 6. CONSOLE REPORT FORMATTER
# ─────────────────────────────────────────────────────────────────────────────

def print_report(
    conductor: ConductorSpec,
    weather: Dict[str, float],
    static_amps: float,
    static_comp: Dict[str, float],
    dynamic_amps: float,
    dynamic_comp: Dict[str, float],
) -> None:
    """Print a beautifully formatted console report of the DLR analysis."""

    now_aest = datetime.now(timezone(timedelta(hours=10)))
    ts = now_aest.strftime("%Y-%m-%d  %H:%M:%S  AEST")

    W = 72  # report width

    c = "│"
    tl, tr = "┌", "┐"
    bl, br = "└", "┘"
    h = "─"
    ml, mr = "├", "┤"

    def border(left, right):
        return f"{left}{h * (W - 2)}{right}"

    def row(text="", align="<"):
        inner = W - 4
        if align == "^":
            return f"{c} {text:^{inner}} {c}"
        return f"{c} {text:<{inner}} {c}"

    def section_header(title):
        pad = W - 4 - len(title) - 2
        return f"{ml}{'─' * 2} {title} {'─' * max(0, pad)}{mr}"

    # ── Capacity delta ──
    if static_amps > 0:
        pct_change = ((dynamic_amps - static_amps) / static_amps) * 100.0
    else:
        pct_change = 0.0

    # ── Static weather assumptions ──
    STATIC_TA = 40.0
    STATIC_VW = 0.6
    STATIC_QS = 1000.0

    print()
    print(border(tl, tr))
    print(row("⚡  DYNAMIC  LINE  RATING  —  IEEE Std 738  ⚡", "^"))
    print(row("Real-Time Thermal Ampacity Calculator", "^"))
    print(border(ml, mr))
    print(row(f"Timestamp       : {ts}"))
    print(row(f"Location        : Wagga Wagga, NSW  ({LATITUDE}°, {LONGITUDE}°)"))
    print(row(f"Network Voltage : 330 kV (HV Transmission)"))
    print(row(f"Conductor       : {conductor.name}"))
    print(row(f"Max Temp (T_c)  : {conductor.Tc_max} °C"))
    print(row(f"R(T_c)          : {conductor.Rtc * 1e6:.2f}  μΩ/m"))
    print(row(f"Diameter        : {conductor.outer_diameter_m * 1000:.2f} mm"))
    print(row(f"ε / α           : {conductor.emissivity} / {conductor.absorptivity}"))
    print(row())

    # ── Weather ──
    print(section_header("WEATHER CONDITIONS"))
    print(row(f"Data Source     : {weather['source']}"))
    print(row(f"Ambient Temp    : {weather['ambient_temp_C']:>8.1f}  °C"))
    print(row(f"Wind Speed      : {weather['wind_speed_ms']:>8.2f}  m/s"))
    print(row(f"Solar (DNI)     : {weather['solar_radiation_Wm2']:>8.1f}  W/m²"))
    print(row())

    # ── Static rating ──
    print(section_header("STATIC SUMMER RATING (worst-case design)"))
    print(row(f"Assumptions     : Ta = {STATIC_TA}°C,  V_w = {STATIC_VW} m/s,  Qs = {STATIC_QS} W/m²"))
    print(row(f"  q_c (conv.)   : {static_comp['q_c']:>10.3f}  W/m"))
    print(row(f"  q_r (rad.)    : {static_comp['q_r']:>10.3f}  W/m"))
    print(row(f"  q_s (solar)   : {static_comp['q_s']:>10.3f}  W/m"))
    print(row(f"  Net cooling   : {static_comp['net_cooling']:>10.3f}  W/m"))
    print(row(f"  ─────────────────────────────────"))
    print(row(f"  STATIC RATING : {static_amps:>10.1f}  A"))
    print(row())

    # ── Dynamic rating ──
    print(section_header("DYNAMIC RATING  (live weather)"))
    print(row(f"  q_c (conv.)   : {dynamic_comp['q_c']:>10.3f}  W/m"))
    print(row(f"  q_r (rad.)    : {dynamic_comp['q_r']:>10.3f}  W/m"))
    print(row(f"  q_s (solar)   : {dynamic_comp['q_s']:>10.3f}  W/m"))
    print(row(f"  Net cooling   : {dynamic_comp['net_cooling']:>10.3f}  W/m"))
    print(row(f"  ─────────────────────────────────"))
    print(row(f"  DYNAMIC RATING: {dynamic_amps:>10.1f}  A"))
    print(row())

    # ── Comparison ──
    print(section_header("CAPACITY COMPARISON"))
    bar_len = 40
    if dynamic_amps > 0 and static_amps > 0:
        s_bar = int(bar_len * (static_amps / max(static_amps, dynamic_amps)))
        d_bar = int(bar_len * (dynamic_amps / max(static_amps, dynamic_amps)))
    else:
        s_bar, d_bar = 0, 0

    print(row(f"  Static  │{'█' * s_bar}{'░' * (bar_len - s_bar)}│ {static_amps:>7.1f} A"))
    print(row(f"  Dynamic │{'█' * d_bar}{'░' * (bar_len - d_bar)}│ {dynamic_amps:>7.1f} A"))
    print(row())

    if pct_change >= 0:
        indicator = "▲"
        unlock_msg = f"UNLOCKED CAPACITY: +{pct_change:.1f}%  ({dynamic_amps - static_amps:+.0f} A)"
    else:
        indicator = "▼"
        unlock_msg = f"REDUCED CAPACITY : {pct_change:.1f}%  ({dynamic_amps - static_amps:+.0f} A)"

    print(row(f"  {indicator}  {unlock_msg}"))

    # MVA capacity at 330 kV (three-phase)
    mva_static = math.sqrt(3) * 330e3 * static_amps / 1e6
    mva_dynamic = math.sqrt(3) * 330e3 * dynamic_amps / 1e6
    print(row())
    print(row(f"  330 kV MVA capacity:"))
    print(row(f"    Static   → {mva_static:>8.1f} MVA"))
    print(row(f"    Dynamic  → {mva_dynamic:>8.1f} MVA"))
    print(row(f"    Delta    → {mva_dynamic - mva_static:>+8.1f} MVA"))

    print(row())
    print(border(bl, br))
    print()


# ─────────────────────────────────────────────────────────────────────────────
# 7. MAIN ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """Orchestrate the full DLR calculation and reporting pipeline."""

    conductor = ConductorSpec()

    # ── Fetch live weather ──
    print("\n  🌤  Fetching live weather for Wagga Wagga, NSW …")
    weather = fetch_live_weather()
    print(f"  ✔  Weather data acquired ({weather['source'].split('—')[0].strip()})\n")

    # ── Static Summer Rating (worst-case design conditions) ──
    STATIC_TA = 40.0      # °C  — peak summer ambient
    STATIC_VW = 0.6       # m/s — near-still air (AS/NZS 7000 conservative)
    STATIC_QS = 1000.0    # W/m² — full midday solar

    static_amps, static_comp = calc_ampacity(
        conductor, Ta=STATIC_TA, V_w=STATIC_VW, Q_se=STATIC_QS,
    )

    # ── Dynamic Rating (real-time weather) ──
    dynamic_amps, dynamic_comp = calc_ampacity(
        conductor,
        Ta=weather["ambient_temp_C"],
        V_w=weather["wind_speed_ms"],
        Q_se=weather["solar_radiation_Wm2"],
    )

    # ── Report ──
    print_report(
        conductor, weather,
        static_amps, static_comp,
        dynamic_amps, dynamic_comp,
    )


if __name__ == "__main__":
    main()
