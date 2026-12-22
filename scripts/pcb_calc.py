#!/usr/bin/env python3
"""Deterministic hardware & PCB engineering calculator (pure Python stdlib).

Implements verified formulas from IPC-2221 / IPC-2221B, IPC-2152 (cylindrical via),
Eric Bogatin (via inductance & transmission lines), STMicroelectronics AN2867
(crystal load caps & gain margin), TI SLVA689 (I2C pull-ups), and Hammerstad-Jensen /
Wadell microstrip & differential impedance approximations.

Run `python3 pcb_calc.py <subcommand> --help` for exact flags.
"""

from __future__ import annotations

import argparse
import math
import sys
from typing import List, Optional, Tuple

C_LIGHT = 2.99792458e8  # m/s
RHO_CU_25C = 1.724e-8   # ohm*m at 25 C
ALPHA_CU = 0.00393      # 1/C temperature coefficient of copper
OZ_TO_MIL = 1.378       # 1 oz/ft^2 = 35 um = 1.378 mil
MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM

E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
    3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
]
E96 = [
    1.00, 1.02, 1.05, 1.07, 1.10, 1.13, 1.15, 1.18, 1.21, 1.24, 1.27, 1.30,
    1.33, 1.37, 1.40, 1.43, 1.47, 1.50, 1.54, 1.58, 1.62, 1.65, 1.69, 1.74,
    1.78, 1.82, 1.87, 1.91, 1.96, 2.00, 2.05, 2.10, 2.15, 2.21, 2.26, 2.32,
    2.37, 2.43, 2.49, 2.55, 2.61, 2.67, 2.74, 2.80, 2.87, 2.94, 3.01, 3.09,
    3.16, 3.24, 3.32, 3.40, 3.48, 3.57, 3.65, 3.74, 3.83, 3.92, 4.02, 4.12,
    4.22, 4.32, 4.42, 4.53, 4.64, 4.75, 4.87, 4.99, 5.11, 5.23, 5.36, 5.49,
    5.62, 5.76, 5.90, 6.04, 6.19, 6.34, 6.49, 6.65, 6.81, 6.98, 7.15, 7.32,
    7.50, 7.68, 7.87, 8.06, 8.25, 8.45, 8.66, 8.87, 9.09, 9.31, 9.53, 9.76,
]


def nearest_standard(value: float, series: List[float], direction: str = "nearest") -> float:
    """Return nearest (or ceiling/floor) standard value in a decade series."""
    if value <= 0:
        return 0.0
    exp = math.floor(math.log10(value))
    candidates: List[float] = []
    for e in (exp - 1, exp, exp + 1):
        scale = 10.0 ** e
        for m in series:
            candidates.append(m * scale)
    if direction == "up":
        valid = [c for c in candidates if c >= value * (1.0 - 1e-9)]
        return min(valid) if valid else max(candidates)
    if direction == "down":
        valid = [c for c in candidates if c <= value * (1.0 + 1e-9)]
        return max(valid) if valid else min(candidates)
    return min(candidates, key=lambda c: abs(c - value))


def fmt_ohms(ohms: float) -> str:
    if ohms >= 1e6:
        return f"{ohms / 1e6:.3g} MOhm"
    if ohms >= 1e3:
        return f"{ohms / 1e3:.3g} kOhm"
    return f"{ohms:.3g} Ohm"


# ---------------------------------------------------------------------------
# 1. trace-width (IPC-2221 + DC voltage drop check)
# ---------------------------------------------------------------------------
def cmd_trace_width(args: argparse.Namespace) -> int:
    current = args.current
    delta_t = args.delta_t
    oz = args.oz
    layer = args.layer
    if current <= 0 or delta_t <= 0 or oz <= 0:
        print("Error: current, delta-t, and oz must be > 0.", file=sys.stderr)
        return 2

    k = 0.048 if layer == "external" else 0.024
    b = 0.44
    c = 0.725

    area_mil2 = (current / (k * (delta_t ** b))) ** (1.0 / c)
    t_mil = oz * OZ_TO_MIL
    t_mm = t_mil * MIL_TO_MM
    w_mil = area_mil2 / t_mil
    w_mm = w_mil * MIL_TO_MM

    # Practical fab minimum check
    min_fab_mm = 0.20 if oz >= 2.0 else 0.15
    rec_mm = max(w_mm, min_fab_mm)

    print("=== IPC-2221 Trace Width Calculation ===")
    print(f"Inputs       : I = {current:.3g} A, dT = {delta_t:.3g} C, Cu = {oz:.3g} oz ({t_mm*1000:.1f} um), layer = {layer}")
    print(f"Cross-section: {area_mil2:.2f} mil^2 ({area_mil2 * (MIL_TO_MM**2):.4f} mm^2)")
    print(f"Min width    : {w_mm:.3f} mm ({w_mil:.2f} mil)")
    if w_mm < min_fab_mm:
        print(f"Fab floor    : {min_fab_mm:.2f} mm ({min_fab_mm * MM_TO_MIL:.1f} mil) -> use >= {rec_mm:.2f} mm")

    if args.length is not None and args.length > 0:
        t_op = args.ambient + delta_t
        rho = RHO_CU_25C * (1.0 + ALPHA_CU * (t_op - 25.0))
        length_m = args.length * 1e-3
        width_use_mm = args.width if args.width is not None else rec_mm
        area_m2 = (width_use_mm * 1e-3) * (t_mm * 1e-3)
        r_ohm = rho * length_m / area_m2
        v_drop = current * r_ohm
        p_loss = (current ** 2) * r_ohm
        squares = args.length / width_use_mm
        print(f"DC Drop Check: L = {args.length:.2f} mm, W = {width_use_mm:.3f} mm ({squares:.1f} sq) @ T_trace = {t_op:.1f} C")
        print(f"  Resistance : {r_ohm * 1e3:.2f} mOhm")
        print(f"  V_drop     : {v_drop * 1e3:.2f} mV ({v_drop:.4f} V)")
        print(f"  Power loss : {p_loss * 1e3:.2f} mW")

    if layer == "internal":
        print("Note (IPC-2152): IPC-2221 penalizes internal traces by 2.6x; adjacent solid planes reduce actual dT by up to ~40%.")
    else:
        print("Note (IPC-2152): Routing <= 0.5 mm over a solid plane provides additional thermal margin; always check DC V_drop on low-V rails.")
    return 0


# ---------------------------------------------------------------------------
# 2. via (Ampacity, Parallel Via Count, Bogatin Inductance & lambda/20 Stitching)
# ---------------------------------------------------------------------------
def cmd_via(args: argparse.Namespace) -> int:
    drill_mm = args.drill
    plating_um = args.plating
    delta_t = args.delta_t
    thickness_mm = args.thickness
    if drill_mm <= 0 or plating_um <= 0 or delta_t <= 0 or thickness_mm <= 0:
        print("Error: drill, plating, delta-t, and thickness must be > 0.", file=sys.stderr)
        return 2

    plating_mm = plating_um * 1e-3
    # Conservative cylindrical copper cross-section area
    area_mm2 = math.pi * (drill_mm - plating_mm) * plating_mm
    area_mil2 = area_mm2 / (MIL_TO_MM ** 2)

    # IPC-2221 external-equivalent barrel estimate scaled conservatively (0.85 factor for cylindrical confinement ~ IPC-2152)
    i_ipc2221 = 0.048 * (delta_t ** 0.44) * (area_mil2 ** 0.725)
    i_conservative = 0.85 * i_ipc2221
    i_derated = 0.70 * i_conservative  # Engineering design budget (~1.0 A for 0.30 mm drill @ 10C)

    # Via DC resistance at 25C + delta_t
    rho = RHO_CU_25C * (1.0 + ALPHA_CU * delta_t)
    r_via_ohm = rho * (thickness_mm * 1e-3) / (area_mm2 * 1e-6)

    # Eric Bogatin via self-inductance: L_nH = 5.08 * h_in * (ln(4 * h_in / d_in) + 1)
    h_in = thickness_mm / 25.4
    d_in = drill_mm / 25.4
    l_nh = 5.08 * h_in * (math.log(max(4.0 * h_in / d_in, 1.0001)) + 1.0)

    print("=== Via Current, Resistance, Inductance & Stitching ===")
    print(f"Geometry     : finished drill = {drill_mm:.2f} mm ({drill_mm*MM_TO_MIL:.1f} mil), plating = {plating_um:.1f} um, board h = {thickness_mm:.2f} mm")
    print(f"Barrel area  : {area_mm2:.4f} mm^2 ({area_mil2:.2f} mil^2)")
    print(f"Current (dT={delta_t:.3g}C): IPC-2152 est = {i_conservative:.2f} A | Derated budget (70%) = {i_derated:.2f} A/via")
    print(f"DC Resistance: {r_via_ohm * 1e3:.2f} mOhm/via")
    print(f"Inductance   : {l_nh:.2f} nH (Bogatin formula over h={thickness_mm:.2f} mm)")

    if args.current is not None and args.current > 0:
        n_vias = max(1, math.ceil(args.current / i_derated))
        v_drop_mv = (args.current / n_vias) * r_via_ohm * 1e3
        print(f"Load = {args.current:.3g} A  : Need >= {n_vias} parallel vias (at {i_derated:.2f} A/via budget; V_drop = {v_drop_mv:.2f} mV)")

    if args.fmax is not None or args.tr is not None:
        er = args.er
        vp = C_LIGHT / math.sqrt(er)  # m/s
        print(f"--- Stitching Via Spacing (lambda/20, er={er:.2f}, vp={vp/1e8:.3f}e8 m/s) ---")
        if args.fmax is not None and args.fmax > 0:
            f_hz = args.fmax * 1e6
            lam_mm = (vp / f_hz) * 1e3
            print(f"From f_max = {args.fmax:.3g} MHz : lambda = {lam_mm:.2f} mm -> max spacing (lambda/20) = {lam_mm/20.0:.2f} mm")
        if args.tr is not None and args.tr > 0:
            tr_s = args.tr * 1e-9
            fk_35 = 0.35 / tr_s
            fk_50 = 0.50 / tr_s
            s_35 = (vp / fk_35) * 1e3 / 20.0
            s_50 = (vp / fk_50) * 1e3 / 20.0
            print(f"From t_r   = {args.tr:.3g} ns :")
            print(f"  f_knee (0.35/tr) = {fk_35/1e6:.1f} MHz -> max spacing (lambda/20) = {s_35:.2f} mm")
            print(f"  f_knee (0.50/tr) = {fk_50/1e6:.1f} MHz -> conservative spacing      = {s_50:.2f} mm")
    return 0


# ---------------------------------------------------------------------------
# 3. crystal (Load Capacitors + ST AN2867 Gain Margin & Drive Level)
# ---------------------------------------------------------------------------
def cmd_crystal(args: argparse.Namespace) -> int:
    cl = args.cl
    cstray = args.cstray
    if cl <= 0 or cstray < 0:
        print("Error: cl must be > 0 and cstray >= 0.", file=sys.stderr)
        return 2
    if cl <= cstray:
        print("Error: cl must be greater than cstray.", file=sys.stderr)
        return 2

    c_exact = 2.0 * (cl - cstray)
    c_e12 = nearest_standard(c_exact, E12, "nearest")
    c_e24 = nearest_standard(c_exact, E24, "nearest")
    cl_actual_e24 = (c_e24 / 2.0) + cstray

    print("=== Crystal Load Capacitance & ST AN2867 Check ===")
    print(f"Inputs       : C_L = {cl:.2f} pF, C_stray = {cstray:.2f} pF")
    print(f"Exact C1=C2  : {c_exact:.2f} pF")
    print(f"Standard C0G : {c_e24:.1f} pF (E24 -> actual C_L = {cl_actual_e24:.2f} pF) | {c_e12:.1f} pF (E12)")
    print("Dielectric   : MANDATORY C0G/NP0 (5% tolerance, never X5R/X7R)")

    if args.freq is not None and args.esr is not None:
        f_hz = args.freq * 1e6
        c0_f = args.c0 * 1e-12
        cl_f = cl * 1e-12
        # ST AN2867: gm_crit = 4 * ESR * (2*pi*f)^2 * (C0 + CL)^2
        gm_crit_a_v = 4.0 * args.esr * ((2.0 * math.pi * f_hz) ** 2) * ((c0_f + cl_f) ** 2)
        gm_crit_ma_v = gm_crit_a_v * 1e3
        # Suggested starting R_ext if drive level limiting is needed: X_C2 = 1 / (2*pi*f*C2)
        rext_start = 1.0 / (2.0 * math.pi * f_hz * (c_e24 * 1e-12))
        print(f"--- ST AN2867 Gain Margin (f={args.freq:.4g} MHz, ESR={args.esr:.3g} Ohm, C0={args.c0:.2f} pF) ---")
        print(f"gm_crit      : {gm_crit_ma_v:.4f} mA/V")
        if args.gm is not None:
            safety = args.gm / gm_crit_ma_v if gm_crit_ma_v > 0 else float("inf")
            verdict = "PASS (>= 5)" if safety >= 5.0 else "FAIL (< 5 — pick lower C_L or lower ESR crystal!)"
            print(f"MCU g_m      : {args.gm:.3g} mA/V -> Safety Factor = {safety:.2f} [{verdict}]")
        else:
            print(f"Required g_m : >= {5.0 * gm_crit_ma_v:.4f} mA/V (for AN2867 Safety Factor >= 5)")
        print(f"R_ext start  : ~{rext_start:.0f} Ohm (X_C2 at {args.freq:.4g} MHz if drive-level limiting is needed; recheck gm_crit with ESR+R_ext)")
        if args.irms is not None:
            dl_uw = ((args.irms * 1e-3) ** 2) * args.esr * 1e6
            print(f"Drive Level  : {dl_uw:.2f} uW (verify <= crystal DL_max, typically 100-200 uW)")
    return 0


# ---------------------------------------------------------------------------
# 4. i2c (TI SLVA689 / NXP UM10204 Pull-Up Resistor Bounds)
# ---------------------------------------------------------------------------
I2C_MODES = {
    "sm":  ("Standard-mode (100 kHz)", 1000.0, 3.0, 400.0),
    "fm":  ("Fast-mode (400 kHz)",      300.0, 3.0, 400.0),
    "fm+": ("Fast-mode Plus (1 MHz)",   120.0, 20.0, 550.0),
}


def cmd_i2c(args: argparse.Namespace) -> int:
    label, default_tr_ns, default_iol_ma, max_cb_pf = I2C_MODES[args.mode]
    vdd = args.vdd
    vol = args.vol
    iol_ma = args.iol if args.iol is not None else default_iol_ma
    tr_ns = args.tr if args.tr is not None else default_tr_ns
    cb_pf = args.cbus

    if vdd <= vol or iol_ma <= 0 or tr_ns <= 0 or cb_pf <= 0:
        print("Error: invalid I2C electrical inputs (require vdd > vol, iol > 0, tr > 0, cbus > 0).", file=sys.stderr)
        return 2

    r_min = (vdd - vol) / (iol_ma * 1e-3)
    r_max = (tr_ns * 1e-9) / (0.8473 * (cb_pf * 1e-12))

    print(f"=== I2C Pull-Up Calculation (TI SLVA689 / NXP UM10204) ===")
    print(f"Mode         : {label}")
    print(f"Inputs       : VDD={vdd:.2f} V, VOL={vol:.2f} V, IOL={iol_ma:.1f} mA, t_r(max)={tr_ns:.0f} ns, C_bus={cb_pf:.1f} pF")
    if cb_pf > max_cb_pf:
        print(f"WARNING      : C_bus ({cb_pf:.0f} pF) exceeds NXP UM10204 limit ({max_cb_pf:.0f} pF) — use an I2C buffer/accelerator!")
    print(f"R_p(min)     : {fmt_ohms(r_min)} ({r_min:.1f} Ohm)")
    print(f"R_p(max)     : {fmt_ohms(r_max)} ({r_max:.1f} Ohm)")

    if r_min > r_max:
        print("STATUS       : IMPOSSIBLE WINDOW (R_min > R_max)! Reduce C_bus, lower speed mode, or add active pull-up/buffer.")
        return 1

    # Pick geometric mean inside valid window, snapped to E24
    r_target = math.sqrt(r_min * r_max)
    r_rec = nearest_standard(r_target, E24, "nearest")
    if r_rec < r_min:
        r_rec = nearest_standard(r_min, E24, "up")
    if r_rec > r_max:
        r_rec = nearest_standard(r_max, E24, "down")
    if not r_min <= r_rec <= r_max:
        print("STATUS       : No E24 resistor is within the calculated window. Check a finer series and its tolerance.")
        return 1
    i_sink_ma = ((vdd - vol) / r_rec) * 1e3
    tr_est_ns = 0.8473 * r_rec * (cb_pf * 1e-12) * 1e9
    print(f"Recommended  : {fmt_ohms(r_rec)} (E24) -> I_sink = {i_sink_ma:.2f} mA, est t_r = {tr_est_ns:.1f} ns")
    print("Note         : Use ONLY ONE set of pull-ups per I2C bus segment (check breakout boards!).")
    return 0


# ---------------------------------------------------------------------------
# 5. clearance (IPC-2221B Table 6-1 + IEC 62368-1 Guidance)
# ---------------------------------------------------------------------------
# Rows: (v_max, B1_internal, B2_ext_uncoated, B4_ext_soldermask, A6_leads_uncoated, A7_leads_coated) in mm
IPC2221_TABLE: List[Tuple[float, float, float, float, float, float]] = [
    (15.0,  0.05, 0.10, 0.05, 0.13, 0.13),
    (30.0,  0.05, 0.10, 0.05, 0.13, 0.13),
    (50.0,  0.10, 0.60, 0.13, 0.13, 0.13),
    (100.0, 0.10, 0.60, 0.13, 0.13, 0.13),
    (150.0, 0.20, 0.60, 0.40, 0.40, 0.40),
    (300.0, 0.20, 1.25, 0.40, 0.80, 0.40),
    (500.0, 0.25, 2.50, 0.80, 1.50, 0.80),
]


def lookup_ipc2221(v_peak: float) -> Tuple[float, float, float, float, float]:
    for vmax, b1, b2, b4, a6, a7 in IPC2221_TABLE:
        if v_peak <= vmax:
            return (b1, b2, b4, a6, a7)
    dv = v_peak - 500.0
    return (
        0.25 + 0.0025 * dv,
        2.50 + 0.0050 * dv,
        0.80 + 0.00305 * dv,
        1.50 + 0.0050 * dv,
        0.80 + 0.00305 * dv,
    )


def cmd_clearance(args: argparse.Namespace) -> int:
    v_nom = args.voltage
    if v_nom < 0:
        print("Error: voltage must be >= 0.", file=sys.stderr)
        return 2

    v_peak = v_nom * math.sqrt(2.0) if args.ac_rms else v_nom
    basis = f"{v_nom:.1f} V RMS AC -> {v_peak:.1f} V peak" if args.ac_rms else f"{v_nom:.1f} V DC/peak"
    if args.vclamp is not None and args.vclamp > v_peak:
        v_peak = args.vclamp
        basis += f" (governed by TVS/transient clamp {args.vclamp:.1f} V peak!)"

    b1, b2, b4, a6, a7 = lookup_ipc2221(v_peak)

    print("=== IPC-2221B Table 6-1 Minimum Electrical Clearance ===")
    print(f"Voltage basis: {basis}")
    print(f"  B1 (Internal conductors)              : {b1:.3f} mm ({b1*MM_TO_MIL:.1f} mil)")
    print(f"  B2 (External uncoated, <=3050 m)      : {b2:.3f} mm ({b2*MM_TO_MIL:.1f} mil)  <-- exposed pads/vias!")
    print(f"  B4 (External w/ permanent soldermask) : {b4:.3f} mm ({b4*MM_TO_MIL:.1f} mil)")
    print(f"  A6 (External component leads uncoated): {a6:.3f} mm ({a6*MM_TO_MIL:.1f} mil)")
    print(f"  A7 (External component leads coated)  : {a7:.3f} mm ({a7*MM_TO_MIL:.1f} mil)")

    if not args.ac_rms and args.vclamp is None and 16.0 <= v_nom <= 30.0:
        print("CRITICAL NOTE: For a 24V industrial rail with a 28V/30V TVS (V_C ~ 45-48 V), re-run with --vclamp 48 -> B2 jumps from 0.10 mm to 0.60 mm!")

    if v_peak >= 60.0 or args.ac_rms:
        print("--- Product Safety (IEC 62368-1 / IEC 60664-1, FR-4 Group IIIa, PD2, OVC II) ---")
        print("IPC-2221 is NOT sufficient for UL/CE mains safety certification!")
        if v_peak >= 150.0:
            print("  230 V AC Mains Functional (L-N after fuse)   : Clearance >= 1.5 mm | Creepage >= 2.5 mm (target >= 3.0 mm)")
            print("  230 V AC Mains Basic (Mains to PE)           : Clearance >= 1.5 mm | Creepage >= 2.5-3.2 mm (target >= 3.2 mm)")
            print("  230 V AC Mains Reinforced (Mains to SELV/USB): Clearance >= 3.0 mm | Creepage >= 5.0-6.4 mm (target >= 6.4-8.0 mm)")
        print("  Milled Air Slots: Increase CREEPAGE only (not air clearance). Min slot width: PD1 >= 0.25 mm, PD2 >= 1.0 mm (rec 1.5-2.0 mm), PD3 >= 1.5 mm.")
    return 0


# ---------------------------------------------------------------------------
# 6. power (LDO Thermal, Buck L/Ripple/Ipeak/Thermal/UVLO, Divider, LED)
# ---------------------------------------------------------------------------
def cmd_power(args: argparse.Namespace) -> int:
    mode = args.mode
    if mode == "ldo":
        vin, vout, iout = args.vin, args.vout, args.iout
        if None in (vin, vout, iout) or vin <= vout or iout < 0:
            print("Error: --mode ldo requires --vin > --vout and --iout >= 0.", file=sys.stderr)
            return 2
        iq = args.iq * 1e-3
        pd = (vin - vout) * iout + vin * iq
        tj = args.ambient + pd * args.theta_ja
        eff = (vout * iout) / (vin * (iout + iq)) * 100.0 if (iout + iq) > 0 else 0.0
        status = "PASS" if tj <= 105.0 else ("WARN (marginal >105C)" if tj <= args.tj_max else "FAIL (EXCEEDS Tj_max — switch to Buck!)")
        print("=== LDO Thermal & Efficiency Analysis ===")
        print(f"Inputs       : Vin={vin:.2f} V, Vout={vout:.2f} V, Iout={iout:.3g} A, Iq={args.iq:.2f} mA, Ta={args.ambient:.1f} C, RthJA={args.theta_ja:.1f} C/W")
        print(f"Dissipation  : P_D = {pd:.3f} W (Efficiency = {eff:.1f}%)")
        print(f"Junction Temp: T_J = {tj:.1f} C (target <= 105 C, max {args.tj_max:.0f} C) -> [{status}]")
        if args.vdo is not None:
            headroom = vin - (vout + args.vdo)
            h_stat = "PASS" if headroom > 0 else "FAIL (IN DROPOUT!)"
            print(f"Dropout Check: Vout + Vdo = {vout + args.vdo:.2f} V -> headroom = {headroom:.2f} V [{h_stat}]")
        return 0 if tj <= args.tj_max else 1

    if mode == "buck":
        vin, vout, iout = args.vin, args.vout, args.iout
        if None in (vin, vout, iout) or vin <= vout or iout <= 0:
            print("Error: --mode buck requires --vin > --vout and --iout > 0.", file=sys.stderr)
            return 2
        fsw_hz = args.fsw * 1e3  # kHz -> Hz
        r_ratio = args.ripple_ratio
        eta = args.efficiency
        if fsw_hz <= 0 or not (0.05 <= r_ratio <= 1.0) or not (0.1 <= eta <= 0.99):
            print("Error: invalid fsw, ripple-ratio, or efficiency.", file=sys.stderr)
            return 2

        duty = vout / vin
        delta_il = r_ratio * iout
        l_h = (vout * (vin - vout)) / (vin * fsw_hz * delta_il)
        l_uh = l_h * 1e6
        l_std_uh = nearest_standard(l_uh, E12, "up")
        delta_il_std = (vout * (vin - vout)) / (vin * fsw_hz * (l_std_uh * 1e-6))
        il_peak = iout + delta_il_std / 2.0
        il_rms = math.sqrt(iout ** 2 + (delta_il_std ** 2) / 12.0)
        isat_min = 1.4 * il_peak
        irms_min = 1.25 * il_rms
        i_in_avg = (vout * iout) / (vin * eta)
        i_in_rms = iout * math.sqrt(duty * (1.0 - duty))
        p_out = vout * iout
        p_loss = p_out * (1.0 - eta) / eta
        tj = args.ambient + p_loss * args.theta_ja

        print("=== Synchronous Buck Converter Sizing ===")
        print(f"Inputs       : Vin={vin:.2f} V, Vout={vout:.2f} V, Iout={iout:.3g} A, f_sw={args.fsw:.0f} kHz, target ripple={r_ratio*100:.0f}%, eta={eta*100:.0f}%")
        print(f"Duty / Input : D = {duty*100:.1f}%, I_in(avg) = {i_in_avg:.3f} A, I_in(RMS) = {i_in_rms:.3f} A")
        print(f"Inductor L   : exact = {l_uh:.2f} uH -> nearest std (up) = {l_std_uh:.2g} uH (actual dI_L = {delta_il_std:.3f} A, {delta_il_std/iout*100:.1f}%)")
        print(f"Currents     : I_L(peak) = {il_peak:.3f} A, I_L(RMS) = {il_rms:.3f} A")
        print(f"Derated Spec : Select shielded inductor with I_sat >= {isat_min:.2f} A (1.4x I_peak) and I_rms >= {irms_min:.2f} A (1.25x I_rms)")
        print(f"Thermal Est  : P_out = {p_out:.2f} W, P_loss = {p_loss:.3f} W -> T_J = {tj:.1f} C (at Ta={args.ambient:.0f} C, RthJA={args.theta_ja:.0f} C/W)")

        if args.vin_min is not None:
            v_eff = args.vin_min - args.diode_drop
            v_req = args.uvlo if args.uvlo is not None else (vout + 0.5)
            uvlo_ok = v_eff >= v_req
            print(f"Dual-Path Min: Vin_min ({args.vin_min:.2f} V) - drop ({args.diode_drop:.2f} V) = {v_eff:.2f} V vs req {v_req:.2f} V -> [{'PASS' if uvlo_ok else 'FAIL (WILL NOT BOOT ON THIS SUPPLY PATH!)'}]")
            if not uvlo_ok:
                return 1
        return 0

    if mode == "divider":
        if args.vref is not None and args.vout is not None:
            rbot = args.rbot
            if args.vout <= args.vref or rbot <= 0:
                print("Error: --vout must be > --vref and --rbot > 0.", file=sys.stderr)
                return 2
            rtop_exact = rbot * (args.vout / args.vref - 1.0)
            rtop_std = nearest_standard(rtop_exact, E96, "nearest")
            vout_actual = args.vref * (1.0 + rtop_std / rbot)
            err_pct = (vout_actual - args.vout) / args.vout * 100.0
            i_div_ua = (vout_actual / (rtop_std + rbot)) * 1e6
            print("=== Feedback / Voltage Divider Synthesis (1% E96) ===")
            print(f"Inputs       : V_ref = {args.vref:.4g} V, target V_out = {args.vout:.4g} V, R_bot = {fmt_ohms(rbot)}")
            print(f"Exact R_top  : {fmt_ohms(rtop_exact)} ({rtop_exact:.1f} Ohm)")
            print(f"E96 R_top    : {fmt_ohms(rtop_std)} -> V_out = {vout_actual:.4f} V (error {err_pct:+.2f}%, I_div = {i_div_ua:.1f} uA)")
            return 0
        if args.vin is not None and args.rtop is not None and args.rbot > 0:
            vout_val = args.vin * (args.rbot / (args.rtop + args.rbot))
            i_ma = args.vin / (args.rtop + args.rbot) * 1e3
            p_top_mw = ((args.vin - vout_val) ** 2) / args.rtop * 1e3
            p_bot_mw = (vout_val ** 2) / args.rbot * 1e3
            print("=== Voltage Divider Analysis ===")
            print(f"Inputs       : Vin={args.vin:.3g} V, R_top={fmt_ohms(args.rtop)}, R_bot={fmt_ohms(args.rbot)}")
            print(f"Output       : V_out = {vout_val:.4f} V, I_div = {i_ma:.3f} mA")
            print(f"Dissipation  : P(R_top) = {p_top_mw:.2f} mW, P(R_bot) = {p_bot_mw:.2f} mW")
            return 0
        print("Error: --mode divider needs either (--vref and --vout) or (--vin and --rtop and --rbot).", file=sys.stderr)
        return 2

    if mode == "led":
        vs, vf, if_ma = args.vin, args.vf, args.if_ma
        if None in (vs, vf, if_ma) or vs <= vf or if_ma <= 0:
            print("Error: --mode led requires --vin > --vf and --if-ma > 0.", file=sys.stderr)
            return 2
        i_a = if_ma * 1e-3
        r_exact = (vs - vf) / i_a
        r_std = nearest_standard(r_exact, E24, "up")
        i_actual_ma = ((vs - vf) / r_std) * 1e3
        p_mw = ((vs - vf) ** 2) / r_std * 1e3
        pkg = "0402/0603 (<=1/16W)" if p_mw <= 31.0 else ("0603 (<=1/10W)" if p_mw <= 50.0 else ("0805 (<=1/8W)" if p_mw <= 62.5 else "1206 (<=1/4W) or higher"))
        print("=== LED Current-Limiting Resistor ===")
        print(f"Inputs       : Vs={vs:.2f} V, Vf={vf:.2f} V, target If={if_ma:.2f} mA")
        print(f"Exact R      : {fmt_ohms(r_exact)} -> E24 (up): {fmt_ohms(r_std)}")
        print(f"Actual       : If = {i_actual_ma:.2f} mA, P_R = {p_mw:.2f} mW -> Package (50% derated): {pkg}")
        return 0

    return 2


# ---------------------------------------------------------------------------
# 7. impedance (Microstrip & Differential Pair Impedance + JLCPCB Presets)
# ---------------------------------------------------------------------------
# Presets: (h_mm, er_prepreg, t_mm, label)
STACKUP_PRESETS = {
    "jlc-7628": (0.2104, 4.4, 0.035, "JLCPCB JLC04161H-7628 (4L, 1oz outer)"),
    "jlc-3313": (0.0994, 4.1, 0.035, "JLCPCB JLC04161H-3313 (4L, 1oz outer)"),
    "jlc-6l-3313": (0.0994, 4.1, 0.035, "JLCPCB JLC06161H-3313 (6L, 1oz outer)"),
    "2l-1.6mm": (1.53, 4.5, 0.035, "Standard 2-Layer 1.6mm FR-4 (1oz)"),
}

JLC_SOLVER_REFS = {
    "jlc-7628": "50R SE: W=0.35mm | 90R diff: W=0.25mm, S=0.24mm | 100R diff: W=0.18mm, S=0.18mm",
    "jlc-3313": "50R SE: W=0.18-0.19mm | 90R diff: W=0.13-0.14mm, S=0.13-0.15mm | 100R diff: W=0.10-0.11mm, S=0.15-0.18mm",
    "jlc-6l-3313": "50R SE: W=0.18-0.19mm | 90R diff: W=0.13-0.14mm, S=0.13-0.15mm | 100R diff: W=0.10-0.11mm, S=0.15-0.18mm",
}


def microstrip_z0(w: float, h: float, t: float, er: float, soldermask: bool = True) -> Tuple[float, float]:
    """Hammerstad-Jensen microstrip impedance with thickness & optional solder-mask correction."""
    # Effective width for finite copper thickness t
    if t > 0:
        w_eff = w + (t / math.pi) * (1.0 + math.log(2.0 * h / t)) if (w / h) >= (1.0 / (2.0 * math.pi)) else w + (t / math.pi) * (1.0 + math.log(4.0 * math.pi * w / t))
    else:
        w_eff = w
    u = max(w_eff / h, 1e-4)
    a = 1.0 + (1.0 / 49.0) * math.log((u**4 + (u / 52.0)**2) / (u**4 + 0.432)) + (1.0 / 18.7) * math.log(1.0 + (u / 18.1)**3)
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    er_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) * ((1.0 + 10.0 / u) ** (-a * b))
    f_u = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    z0_bare = (60.0 / math.sqrt(er_eff)) * math.log(f_u / u + math.sqrt(1.0 + (2.0 / u) ** 2))
    # Solder mask (~0.5-0.8 mil, er~3.8) lowers outer microstrip Z0 by ~3-5%
    if soldermask:
        z0 = z0_bare * 0.96
        er_eff_sm = er_eff * 1.06
        return z0, er_eff_sm
    return z0_bare, er_eff


def diff_microstrip_zdiff(w: float, s: float, h: float, t: float, er: float, soldermask: bool = True) -> Tuple[float, float, float]:
    """IPC-2141 / Wadell edge-coupled microstrip differential impedance approximation."""
    z0, er_eff = microstrip_z0(w, h, t, er, soldermask=soldermask)
    # Standard coupled-microstrip correction factor
    coupling = 0.48 * math.exp(-0.96 * (s / h))
    z_diff = 2.0 * z0 * (1.0 - coupling)
    return z_diff, z0, er_eff


def cmd_impedance(args: argparse.Namespace) -> int:
    if args.stackup:
        h, er, t, preset_label = STACKUP_PRESETS[args.stackup]
        if args.h is not None:
            h = args.h
        if args.er is not None:
            er = args.er
        if args.oz is not None:
            t = args.oz * OZ_TO_MIL * MIL_TO_MM
    else:
        if args.h is None:
            print("Error: specify either --stackup or --h (dielectric height in mm).", file=sys.stderr)
            return 2
        h = args.h
        er = args.er if args.er is not None else 4.4
        t = (args.oz if args.oz is not None else 1.0) * OZ_TO_MIL * MIL_TO_MM
        preset_label = f"Custom microstrip (h={h:.4f} mm, er={er:.2f}, t={t*1000:.1f} um)"

    sm = not args.no_soldermask
    print("=== Microstrip / Differential Pair Impedance ===")
    print(f"Stackup      : {preset_label} | solder mask={'yes' if sm else 'no'}")
    if args.stackup in JLC_SOLVER_REFS:
        print(f"Fab 2D Ref   : {JLC_SOLVER_REFS[args.stackup]}")

    if args.target_z is not None:
        target = args.target_z
        is_diff = args.spacing is not None
        s = args.spacing if is_diff else 0.0
        # Binary search for w in [0.05 mm, 10.0 mm]
        lo, hi = 0.05, 10.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            z_val = diff_microstrip_zdiff(mid, s, h, t, er, sm)[0] if is_diff else microstrip_z0(mid, h, t, er, sm)[0]
            if z_val > target:
                lo = mid
            else:
                hi = mid
        w_sol = 0.5 * (lo + hi)
        if is_diff:
            zd, z0, er_eff = diff_microstrip_zdiff(w_sol, s, h, t, er, sm)
            print(f"Solved Diff  : Target Z_diff = {target:.1f} Ohm (with S = {s:.3f} mm / {s*MM_TO_MIL:.2f} mil)")
            print(f"  Trace W    : {w_sol:.3f} mm ({w_sol*MM_TO_MIL:.2f} mil) -> Z_diff = {zd:.2f} Ohm (Z0_se = {z0:.2f} Ohm, er_eff = {er_eff:.2f})")
        else:
            z0, er_eff = microstrip_z0(w_sol, h, t, er, sm)
            print(f"Solved SE    : Target Z0 = {target:.1f} Ohm")
            print(f"  Trace W    : {w_sol:.3f} mm ({w_sol*MM_TO_MIL:.2f} mil) -> Z0 = {z0:.2f} Ohm (er_eff = {er_eff:.2f})")
        print("Fab Check    : Confirm final W/S in your fab's field-solver impedance calculator (+/-10% std tolerance).")
        return 0

    if args.width is None:
        print("Error: specify either --width (to compute Z) or --target-z (to solve for W).", file=sys.stderr)
        return 2

    w = args.width
    if args.spacing is not None:
        zd, z0, er_eff = diff_microstrip_zdiff(w, args.spacing, h, t, er, sm)
        print(f"Geometry     : W = {w:.3f} mm ({w*MM_TO_MIL:.2f} mil), S = {args.spacing:.3f} mm ({args.spacing*MM_TO_MIL:.2f} mil)")
        print(f"Result       : Z_diff = {zd:.2f} Ohm | Z0 (single-ended) = {z0:.2f} Ohm | er_eff = {er_eff:.2f}")
    else:
        z0, er_eff = microstrip_z0(w, h, t, er, sm)
        print(f"Geometry     : W = {w:.3f} mm ({w*MM_TO_MIL:.2f} mil)")
        print(f"Result       : Z0 = {z0:.2f} Ohm | er_eff = {er_eff:.2f}")
    print("Fab Check    : Analytical approximation (~5-8%); lock final geometry in fab impedance calculator.")
    return 0


# ---------------------------------------------------------------------------
# 8. critical-length (Transmission-Line Threshold & Series Termination Check)
# ---------------------------------------------------------------------------
def cmd_critical_length(args: argparse.Namespace) -> int:
    tr_ns = args.tr
    er_eff = args.er_eff
    if tr_ns <= 0 or er_eff < 1.0:
        print("Error: --tr must be > 0 and --er-eff >= 1.0.", file=sys.stderr)
        return 2

    vp_mm_ns = (C_LIGHT / math.sqrt(er_eff)) * 1e-6  # mm/ns
    tpd_ps_mm = 1000.0 / vp_mm_ns
    fk_35_mhz = 350.0 / tr_ns
    fk_50_mhz = 500.0 / tr_ns
    l_crit_6 = (vp_mm_ns * tr_ns) / 6.0  # Conservative (Bogatin 1/6 rule)
    l_crit_4 = (vp_mm_ns * tr_ns) / 4.0  # Relaxed (1/4 rule)

    print("=== High-Speed Critical Trace Length (Transmission-Line Gate) ===")
    print(f"Inputs       : t_r = {tr_ns:.3g} ns, er_eff = {er_eff:.2f} (microstrip ~3.2-3.5, stripline ~4.4)")
    print(f"Propagation  : v_p = {vp_mm_ns:.1f} mm/ns (t_pd = {tpd_ps_mm:.2f} ps/mm)")
    print(f"Knee Freq    : f_knee = {fk_35_mhz:.1f} MHz (0.35/tr) | {fk_50_mhz:.1f} MHz (0.50/tr conservative)")
    print(f"l_crit (1/6) : {l_crit_6:.1f} mm ({l_crit_6*MM_TO_MIL:.0f} mil)  <-- conservative series-termination threshold")
    print(f"l_crit (1/4) : {l_crit_4:.1f} mm ({l_crit_4*MM_TO_MIL:.0f} mil)")

    if args.length is not None and args.length > 0:
        if args.length >= l_crit_6:
            print(f"Trace {args.length:.1f} mm : TRANSMISSION LINE! Add 22-33 Ohm series source termination at driver + control impedance.")
        else:
            print(f"Trace {args.length:.1f} mm : Electrically short (< l_crit/6 = {l_crit_6:.1f} mm); still maintain unbroken GND return path.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pcb_calc.py",
        description="Deterministic hardware & PCB engineering calculator (IPC-2221/2152, AN2867, SLVA689).",
    )
    sub = p.add_subparsers(dest="subcmd", required=True)

    # trace-width
    p_tw = sub.add_parser("trace-width", help="IPC-2221 trace width & DC voltage-drop calculator")
    p_tw.add_argument("--current", "-i", type=float, required=True, help="Continuous current in Amps")
    p_tw.add_argument("--delta-t", "-dt", type=float, default=10.0, help="Allowed temp rise in C (default: 10)")
    p_tw.add_argument("--oz", type=float, default=1.0, help="Copper weight in oz/ft^2 (default: 1.0)")
    p_tw.add_argument("--layer", choices=["external", "internal"], default="external", help="Copper layer type")
    p_tw.add_argument("--length", "-l", type=float, help="Optional trace length in mm for DC R / V_drop check")
    p_tw.add_argument("--width", "-w", type=float, help="Optional actual trace width in mm for DC R / V_drop check")
    p_tw.add_argument("--ambient", type=float, default=25.0, help="Ambient temp in C for DC R check (default: 25)")
    p_tw.set_defaults(func=cmd_trace_width)

    # via
    p_via = sub.add_parser("via", help="Via current capacity, parallel count, Bogatin inductance & lambda/20 stitching")
    p_via.add_argument("--drill", "-d", type=float, default=0.30, help="Finished drill diameter in mm (default: 0.30)")
    p_via.add_argument("--plating", type=float, default=25.0, help="Barrel copper plating in um (default: 25)")
    p_via.add_argument("--delta-t", "-dt", type=float, default=10.0, help="Allowed temp rise in C (default: 10)")
    p_via.add_argument("--thickness", type=float, default=1.6, help="PCB or via span thickness in mm (default: 1.6)")
    p_via.add_argument("--current", "-i", type=float, help="Optional load current in A to compute parallel via count")
    p_via.add_argument("--fmax", type=float, help="Max signal frequency in MHz for lambda/20 stitching spacing")
    p_via.add_argument("--tr", type=float, help="Signal rise time in ns for lambda/20 stitching spacing")
    p_via.add_argument("--er", type=float, default=4.4, help="Dielectric constant er (default: 4.4)")
    p_via.set_defaults(func=cmd_via)

    # crystal
    p_xtal = sub.add_parser("crystal", help="Crystal load caps C1/C2 & ST AN2867 gain margin / drive level")
    p_xtal.add_argument("--cl", type=float, required=True, help="Crystal specified load capacitance C_L in pF")
    p_xtal.add_argument("--cstray", type=float, default=4.0, help="Estimated PCB + pin stray capacitance in pF (default: 4.0)")
    p_xtal.add_argument("--freq", type=float, help="Crystal frequency in MHz (enables AN2867 gm_crit check)")
    p_xtal.add_argument("--esr", type=float, help="Crystal max ESR in Ohms (enables AN2867 gm_crit check)")
    p_xtal.add_argument("--c0", type=float, default=5.0, help="Crystal shunt capacitance C0 in pF (default: 5.0)")
    p_xtal.add_argument("--gm", type=float, help="MCU oscillator transconductance g_m in mA/V")
    p_xtal.add_argument("--irms", type=float, help="Optional RMS crystal current in mA for drive level (uW)")
    p_xtal.set_defaults(func=cmd_crystal)

    # i2c
    p_i2c = sub.add_parser("i2c", help="I2C pull-up resistor R_min/R_max bounds (TI SLVA689 / NXP UM10204)")
    p_i2c.add_argument("--vdd", type=float, default=3.3, help="Bus supply voltage VDD in V (default: 3.3)")
    p_i2c.add_argument("--vol", type=float, default=0.4, help="Max low-level voltage VOL in V (default: 0.4)")
    p_i2c.add_argument("--iol", type=float, help="Min sink current IOL in mA (default: 3 mA sm/fm, 20 mA fm+)")
    p_i2c.add_argument("--cbus", type=float, required=True, help="Total bus capacitance C_bus in pF")
    p_i2c.add_argument("--mode", choices=["sm", "fm", "fm+"], default="fm", help="I2C speed mode: sm (100k), fm (400k), fm+ (1M)")
    p_i2c.add_argument("--tr", type=float, help="Override max rise time t_r in ns")
    p_i2c.set_defaults(func=cmd_i2c)

    # clearance
    p_clr = sub.add_parser("clearance", help="IPC-2221B voltage clearance lookup & IEC 62368-1 creepage guidance")
    p_clr.add_argument("--voltage", "-v", type=float, required=True, help="Nominal DC/peak voltage (or AC RMS if --ac-rms)")
    p_clr.add_argument("--ac-rms", action="store_true", help="Treat --voltage as AC RMS (multiplies by sqrt(2))")
    p_clr.add_argument("--vclamp", type=float, help="Peak transient/TVS clamping voltage in V (overrides if higher)")
    p_clr.set_defaults(func=cmd_clearance)

    # power
    p_pwr = sub.add_parser("power", help="LDO thermal, buck inductor/Ipeak/UVLO, feedback divider & LED resistor")
    p_pwr.add_argument("--mode", choices=["ldo", "buck", "divider", "led"], required=True, help="Power calculation mode")
    p_pwr.add_argument("--vin", type=float, help="Input/source voltage in V")
    p_pwr.add_argument("--vout", type=float, help="Output voltage in V")
    p_pwr.add_argument("--iout", type=float, help="Output load current in A")
    p_pwr.add_argument("--iq", type=float, default=0.5, help="LDO quiescent current in mA (default: 0.5)")
    p_pwr.add_argument("--vdo", type=float, help="Optional LDO dropout voltage in V")
    p_pwr.add_argument("--ambient", type=float, default=50.0, help="Max ambient temp in C (default: 50)")
    p_pwr.add_argument("--theta-ja", type=float, default=50.0, help="Junction-to-ambient thermal resistance C/W (default: 50)")
    p_pwr.add_argument("--tj-max", type=float, default=125.0, help="Absolute max junction temp C (default: 125)")
    p_pwr.add_argument("--fsw", type=float, default=500.0, help="Buck switching frequency in kHz (default: 500)")
    p_pwr.add_argument("--ripple-ratio", type=float, default=0.30, help="Target inductor ripple ratio dIL/Iout (default: 0.30)")
    p_pwr.add_argument("--efficiency", type=float, default=0.88, help="Estimated buck efficiency 0..1 (default: 0.88)")
    p_pwr.add_argument("--vin-min", type=float, help="Lowest alternate input supply V (e.g., 4.75V USB) for dual-supply UVLO check")
    p_pwr.add_argument("--diode-drop", type=float, default=0.45, help="OR-ing diode voltage drop in V (default: 0.45)")
    p_pwr.add_argument("--uvlo", type=float, help="Buck IC minimum Vin / UVLO rising threshold in V")
    p_pwr.add_argument("--vref", type=float, help="Feedback reference voltage V_FB in V (for divider synthesis)")
    p_pwr.add_argument("--rbot", type=float, default=10000.0, help="Bottom divider resistor in Ohms (default: 10000)")
    p_pwr.add_argument("--rtop", type=float, help="Top divider resistor in Ohms (for divider analysis)")
    p_pwr.add_argument("--vf", type=float, help="LED forward voltage in V (for --mode led)")
    p_pwr.add_argument("--if-ma", type=float, help="Target LED forward current in mA (for --mode led)")
    p_pwr.set_defaults(func=cmd_power)

    # impedance
    p_imp = sub.add_parser("impedance", help="Microstrip & diff-pair impedance (with JLCPCB stackup presets)")
    p_imp.add_argument("--stackup", choices=list(STACKUP_PRESETS.keys()), help="Built-in fab stackup preset")
    p_imp.add_argument("--h", type=float, help="Dielectric height above reference plane in mm")
    p_imp.add_argument("--er", type=float, help="Dielectric constant er")
    p_imp.add_argument("--oz", type=float, help="Copper weight in oz/ft^2 (default: 1.0)")
    p_imp.add_argument("--width", "-w", type=float, help="Trace width in mm (computes Z)")
    p_imp.add_argument("--spacing", "-s", type=float, help="Edge-to-edge diff-pair spacing in mm (enables Z_diff)")
    p_imp.add_argument("--target-z", "-z", type=float, help="Solve for trace width W to hit target Z0 or Z_diff (Ohms)")
    p_imp.add_argument("--no-soldermask", action="store_true", help="Omit solder-mask impedance loading (~4%%)")
    p_imp.set_defaults(func=cmd_impedance)

    # critical-length
    p_cl = sub.add_parser("critical-length", help="High-speed critical trace length l_crit & termination check")
    p_cl.add_argument("--tr", type=float, required=True, help="Signal rise time in ns")
    p_cl.add_argument("--er-eff", type=float, default=3.4, help="Effective dielectric constant (microstrip ~3.4, stripline ~4.4)")
    p_cl.add_argument("--length", "-l", type=float, help="Optional actual trace length in mm to evaluate")
    p_cl.set_defaults(func=cmd_critical_length)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
