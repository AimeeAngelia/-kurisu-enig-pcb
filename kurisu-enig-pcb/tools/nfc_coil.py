"""13.56 MHz planar rectangular NFC spiral coil calculator & geometry generator.

Uses the Grover / bundle-GMD rectangular multi-turn inductance model suitable for
planar PCB antennas paired with NXP NT3H2111 (Cin = 50 pF, VOUT energy harvesting).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Tuple

MU0 = 4.0 * math.pi * 1e-7


@dataclass
class CoilSpec:
    x0_mm: float          # outer left X (mm, top-view y-down)
    y0_mm: float          # outer top Y (mm, top-view y-down)
    width_mm: float       # outer width (mm)
    height_mm: float      # outer height (mm)
    turns: float          # number of turns (e.g. 6.5)
    trace_w_mm: float     # copper trace width (mm)
    trace_s_mm: float     # edge-to-edge spacing (mm)
    copper_t_mm: float = 0.035  # 1 oz copper


def estimate_inductance_uH(spec: CoilSpec) -> dict:
    """Estimate planar rectangular spiral inductance (uH) and resonance for 13.56 MHz."""
    p = spec.trace_w_mm + spec.trace_s_mm
    n = spec.turns
    a_avg_mm = spec.width_mm - (n - 1.0) * p - spec.trace_w_mm
    b_avg_mm = spec.height_mm - (n - 1.0) * p - spec.trace_w_mm
    if a_avg_mm <= 0 or b_avg_mm <= 0:
        raise ValueError("Coil turns do not fit inside outer dimensions")

    a = a_avg_mm * 1e-3
    b = b_avg_mm * 1e-3
    d_diag = math.hypot(a, b)
    wb = (n * p - spec.trace_s_mm) * 1e-3
    g_bundle = 0.2235 * (wb + spec.copper_t_mm * 1e-3)

    l_henry = (n ** 2) * (MU0 / math.pi) * (
        a * math.log(2.0 * a * b / (g_bundle * (a + d_diag)))
        + b * math.log(2.0 * a * b / (g_bundle * (b + d_diag)))
        - 2.0 * (a + b - d_diag)
        + 0.25 * (a + b)
    )
    l_uH = l_henry * 1e6

    # Approximate total trace length and DC resistance (1 oz Cu, rho = 1.72e-8 Ohm*m)
    length_m = 2.0 * n * (a + b)
    r_dc_ohm = 1.72e-8 * length_m / ((spec.trace_w_mm * 1e-3) * (spec.copper_t_mm * 1e-3))

    # Parasitic turn-to-turn + substrate capacitance rough estimate (~3.5 pF typical on 1.6mm FR-4)
    c_stray_pF = 3.5
    c_chip_pF = 50.0  # NXP NT3H2111 internal Cin
    c_total_pF = c_chip_pF + c_stray_pF
    f_res_MHz = 1.0 / (2.0 * math.pi * math.sqrt(l_henry * (c_total_pF * 1e-12))) / 1e6
    c_req_pF = (1.0 / ((2.0 * math.pi * 13.56e6) ** 2 * l_henry)) * 1e12
    c_tune_pF = c_req_pF - c_total_pF

    return {
        "outer_mm": [spec.width_mm, spec.height_mm],
        "inner_clear_mm": [
            round(spec.width_mm - 2.0 * (n * p - spec.trace_s_mm), 3),
            round(spec.height_mm - 2.0 * (n * p - spec.trace_s_mm), 3),
        ],
        "turns": spec.turns,
        "trace_w_mm": spec.trace_w_mm,
        "trace_s_mm": spec.trace_s_mm,
        "inductance_uH": round(l_uH, 3),
        "trace_length_mm": round(length_m * 1e3, 1),
        "r_dc_ohm": round(r_dc_ohm, 2),
        "chip_cin_pF": c_chip_pF,
        "est_stray_pF": c_stray_pF,
        "est_resonance_MHz_without_ctune": round(f_res_MHz, 3),
        "recommended_ctune_pF": round(c_tune_pF, 1),
    }


def generate_spiral_segments(spec: CoilSpec) -> Tuple[List[Tuple[Tuple[float, float], Tuple[float, float]]], Tuple[float, float], Tuple[float, float]]:
    """Generate non-overlapping rectangular spiral segments (top-view mm, y-down).

    Starts at outer top-center entry (outer_end) and spirals clockwise inward to
    inner_end, leaving a clean gap at top-center for the feed/return connection.
    Returns (segments, outer_end_xy, inner_end_xy).
    """
    p = spec.trace_w_mm + spec.trace_s_mm
    half_w = spec.trace_w_mm / 2.0

    # Centerline bounds of outermost turn
    left = spec.x0_mm + half_w
    right = spec.x0_mm + spec.width_mm - half_w
    top = spec.y0_mm + half_w
    bottom = spec.y0_mm + spec.height_mm - half_w

    cx = (left + right) / 2.0
    gap_half = 0.75  # 1.5 mm gap at top center for lead-in / lead-out

    pts: List[Tuple[float, float]] = []
    full_turns = int(math.floor(spec.turns))
    frac = spec.turns - full_turns

    # Start at top-center right of gap, spiral clockwise
    pts.append((cx + gap_half, top))
    for i in range(full_turns):
        l_i = left + i * p
        r_i = right - i * p
        t_i = top + i * p
        b_i = bottom - i * p
        t_next = top + (i + 1) * p

        pts.append((r_i, t_i))      # top-right
        pts.append((r_i, b_i))      # bottom-right
        pts.append((l_i, b_i))      # bottom-left
        if i < full_turns - 1 or frac > 1e-6:
            pts.append((l_i, t_next))  # up left side to next inner turn's top
        else:
            pts.append((l_i, t_i))
            pts.append((cx - gap_half, t_i))

    if frac > 1e-6:
        i = full_turns
        l_i = left + i * p
        r_i = right - i * p
        t_i = top + i * p
        b_i = bottom - i * p
        if frac >= 0.25:
            pts.append((r_i, t_i))
        else:
            pts.append((l_i + (r_i - l_i) * (frac / 0.25), t_i))
        if frac >= 0.5:
            pts.append((r_i, b_i))
        elif frac > 0.25:
            pts.append((r_i, t_i + (b_i - t_i) * ((frac - 0.25) / 0.25)))
        if frac >= 0.75:
            pts.append((l_i, b_i))
        elif frac > 0.5:
            pts.append((r_i - (r_i - l_i) * ((frac - 0.5) / 0.25), b_i))
        if frac > 0.75:
            pts.append((l_i, b_i - (b_i - t_i) * ((frac - 0.75) / 0.25)))

    segs = [(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
    return segs, pts[0], pts[-1]


if __name__ == "__main__":
    import json
    spec = CoilSpec(x0_mm=2.5, y0_mm=83.3, width_mm=44.8, height_mm=14.0, turns=6.5, trace_w_mm=0.25, trace_s_mm=0.20)
    print(json.dumps(estimate_inductance_uH(spec), indent=2))
