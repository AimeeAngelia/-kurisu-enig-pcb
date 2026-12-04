"""Exact contour-hierarchy, RS-274X Gerber, Excellon Drill, and KiCad 8 S-expression emitters.

Converts binary PCB artwork masks + vector electronics (NFC spiral coil, SMD footprints,
copper traces, vias, PTH holes, board outline, lanyard slot) into:
1. Verified RS-274X Gerber + Excellon Drill packages (with exact nesting-depth LPD/LPC holes).
2. Standards-compliant KiCad 8 projects (.kicad_pro, .kicad_sch, .kicad_pcb) importable into
   both KiCad 8 and EasyEDA Pro ("File -> Import -> KiCad").
3. Independently rasterized Gerber verification images to prove zero filled holes and zero shorts.
"""
from __future__ import annotations

import math
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
import numpy as np
from PIL import Image, ImageDraw

from mask_svg import contours as extract_pixel_contours

WIDTH_MM = 49.87
HEIGHT_MM = 99.87


def make_uuid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"kurisu-enig-pcb/{seed}"))


def rdp_simplify(pts: List[Tuple[float, float]], eps: float) -> List[Tuple[float, float]]:
    """Ramer-Douglas-Peucker simplification for a closed polygon (keeps closure clean)."""
    if len(pts) <= 4 or eps <= 0:
        return pts

    def _rdp(seq: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        if len(seq) <= 2:
            return seq
        x1, y1 = seq[0]
        x2, y2 = seq[-1]
        dx, dy = x2 - x1, y2 - y1
        denom = math.hypot(dx, dy)
        max_d = -1.0
        idx = 0
        for i in range(1, len(seq) - 1):
            px, py = seq[i]
            if denom < 1e-12:
                d = math.hypot(px - x1, py - y1)
            else:
                d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / denom
            if d > max_d:
                max_d = d
                idx = i
        if max_d > eps:
            left = _rdp(seq[: idx + 1])
            right = _rdp(seq[idx:])
            return left[:-1] + right
        return [seq[0], seq[-1]]

    # Split closed polygon at farthest pair of vertices for symmetric simplification
    p0 = pts[0]
    far_idx = max(range(1, len(pts)), key=lambda i: (pts[i][0] - p0[0]) ** 2 + (pts[i][1] - p0[1]) ** 2)
    a = _rdp(pts[: far_idx + 1])
    b = _rdp(pts[far_idx:] + [pts[0]])
    out = a[:-1] + b[:-1]
    return out if len(out) >= 3 else pts


def point_in_poly(pt: Tuple[float, float], poly: Sequence[Tuple[float, float]]) -> bool:
    """Ray-casting point-in-polygon test."""
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-30) + xi):
            inside = not inside
        j = i
    return inside


def polygon_signed_area(poly: Sequence[Tuple[float, float]]) -> float:
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return 0.5 * s


def extract_depth_sorted_polygons(mask: np.ndarray, simplify_eps_mm: float = 0.015) -> List[Tuple[int, List[Tuple[float, float]]]]:
    """Extract all contours in mm (top-view y-down) tagged with exact nesting depth (0=island, 1=hole, ...)."""
    h, w = mask.shape
    sx = WIDTH_MM / w
    sy = HEIGHT_MM / h
    raw_loops = extract_pixel_contours(mask)
    if not raw_loops:
        return []

    polys_px = []
    bboxes = []
    areas = []
    for lp in raw_loops:
        xs = [p[0] for p in lp]
        ys = [p[1] for p in lp]
        bboxes.append((min(xs), min(ys), max(xs), max(ys)))
        areas.append(abs(polygon_signed_area(lp)))
        polys_px.append(lp)

    n = len(polys_px)
    depths = [0] * n
    # Sort indices descending by area so only larger contours can enclose smaller ones
    order = sorted(range(n), key=lambda i: areas[i], reverse=True)
    for idx_pos, i in enumerate(order):
        minx_i, miny_i, maxx_i, maxy_i = bboxes[i]
        # Pick an interior/boundary test point slightly offset along first edge normal or vertex + epsilon
        # On integer pixel-edge loops, shifting a vertex by (1e-4, 1e-4) avoids collinearity with edges
        px0, py0 = polys_px[i][0]
        # Better: use midpoint of first edge nudged inside or test any vertex shifted by tiny irrational offset
        test_pt = (px0 + 1.37e-4, py0 + 2.71e-4)
        # Ensure test_pt is actually on/inside loop i? For containment by a strictly larger loop j,
        # EVERY vertex of loop i is strictly inside (or at most touching a corner of) loop j.
        # Compute centroid of a small triangle / average of first 3 vertices for safer interior test when possible,
        # or test vertex 0 with strict bbox check.
        # Actually, for pixel-grid loops that never share edges (only possible diagonal vertex touch),
        # the midpoint of edge 0 is strictly inside any enclosing loop j!
        p1 = polys_px[i][1]
        mid_pt = ((px0 + p1[0]) * 0.5 + 1.13e-5, (py0 + p1[1]) * 0.5 + 1.73e-5)
        d = 0
        for j in order[:idx_pos]:
            bx0, by0, bx1, by1 = bboxes[j]
            if minx_i >= bx0 and maxx_i <= bx1 and miny_i >= by0 and maxy_i <= by1:
                if point_in_poly(mid_pt, polys_px[j]):
                    d += 1
        depths[i] = d

    result: List[Tuple[int, List[Tuple[float, float]]]] = []
    for i in range(n):
        pts_mm = [(x * sx, y * sy) for x, y in polys_px[i]]
        if simplify_eps_mm > 0:
            pts_mm = rdp_simplify(pts_mm, simplify_eps_mm)
        if len(pts_mm) >= 3:
            result.append((depths[i], pts_mm))
    result.sort(key=lambda item: item[0])
    return result


# ---------------------------------------------------------------------------
# RS-274X Gerber & Excellon Drill Writers
# ---------------------------------------------------------------------------

def _gcoord(val_mm: float) -> int:
    return int(round(val_mm * 100000.0))


@dataclass
class PadSpec:
    x_mm: float
    y_mm: float
    w_mm: float
    h_mm: float
    shape: str = "R"  # "C" circle, "R" rect
    layer: str = "B.Cu"
    drill_mm: float = 0.0
    net: str = ""
    pad_num: str = "1"
    paste: bool = True
    mask_exp_mm: float = 0.05


@dataclass
class TrackSpec:
    x1_mm: float
    y1_mm: float
    x2_mm: float
    y2_mm: float
    width_mm: float
    layer: str = "F.Cu"
    net: str = ""


@dataclass
class ViaSpec:
    x_mm: float
    y_mm: float
    od_mm: float = 0.60
    drill_mm: float = 0.30
    net: str = ""


def write_gerber_layer(
    layer_title: str,
    depth_polys: List[Tuple[int, List[Tuple[float, float]]]],
    tracks: Sequence[TrackSpec] = (),
    pads: Sequence[PadSpec] = (),
    vias: Sequence[ViaSpec] = (),
    pad_expansion_mm: float = 0.0,
) -> str:
    """Emit standard RS-274X Gerber (mm, FSLAX45Y45, Y-up = -y_mm)."""
    lines: List[str] = [
        f"G04 Layer: {layer_title}*",
        "G04 Generated by kurisu-enig-pcb/tools/pcb_geometry.py*",
        "G04 Dimensions in millimeters, Y-up (top-view y_gerber = -y_mm)*",
        "%FSLAX45Y45*%",
        "%MOMM*%",
    ]

    # Collect unique apertures
    apertures: Dict[Tuple, int] = {}
    next_d = 10

    def get_ap(key: Tuple) -> int:
        nonlocal next_d
        if key not in apertures:
            apertures[key] = next_d
            next_d += 1
        return apertures[key]

    get_ap(("C", 0.05))  # default tiny aperture for G36 regions
    for tr in tracks:
        get_ap(("C", round(tr.width_mm, 4)))
    for v in vias:
        get_ap(("C", round(v.od_mm + 2.0 * pad_expansion_mm, 4)))
    for p in pads:
        if p.shape == "C":
            get_ap(("C", round(p.w_mm + 2.0 * pad_expansion_mm, 4)))
        else:
            get_ap(("R", round(p.w_mm + 2.0 * pad_expansion_mm, 4), round(p.h_mm + 2.0 * pad_expansion_mm, 4)))

    for key, dcode in apertures.items():
        if key[0] == "C":
            lines.append(f"%ADD{dcode}C,{key[1]:.4f}*%")
        else:
            lines.append(f"%ADD{dcode}R,{key[1]:.4f}X{key[2]:.4f}*%")

    lines.append("G75*")
    lines.append("G01*")

    # 1. Emit depth-sorted artwork polygons with exact %LPD*% (even) / %LPC*% (odd) polarity
    cur_pol = None
    lines.append("D10*")
    for depth, poly in depth_polys:
        pol = "D" if (depth % 2 == 0) else "C"
        if pol != cur_pol:
            lines.append(f"%LP{pol}*%")
            cur_pol = pol
        lines.append("G36*")
        x0, y0 = poly[0]
        lines.append(f"X{_gcoord(x0)}Y{_gcoord(-y0)}D02*")
        for x, y in poly[1:]:
            lines.append(f"X{_gcoord(x)}Y{_gcoord(-y)}D01*")
        lines.append(f"X{_gcoord(x0)}Y{_gcoord(-y0)}D01*")
        lines.append("G37*")

    # 2. Switch back to Dark polarity for circuit tracks, vias, and SMD/PTH pads
    if cur_pol != "D":
        lines.append("%LPD*%")

    cur_d = 10
    for tr in tracks:
        d = apertures[("C", round(tr.width_mm, 4))]
        if d != cur_d:
            lines.append(f"D{d}*")
            cur_d = d
        lines.append(f"X{_gcoord(tr.x1_mm)}Y{_gcoord(-tr.y1_mm)}D02*")
        lines.append(f"X{_gcoord(tr.x2_mm)}Y{_gcoord(-tr.y2_mm)}D01*")

    for v in vias:
        d = apertures[("C", round(v.od_mm + 2.0 * pad_expansion_mm, 4))]
        if d != cur_d:
            lines.append(f"D{d}*")
            cur_d = d
        lines.append(f"X{_gcoord(v.x_mm)}Y{_gcoord(-v.y_mm)}D03*")

    for p in pads:
        key = ("C", round(p.w_mm + 2.0 * pad_expansion_mm, 4)) if p.shape == "C" else (
            "R", round(p.w_mm + 2.0 * pad_expansion_mm, 4), round(p.h_mm + 2.0 * pad_expansion_mm, 4)
        )
        d = apertures[key]
        if d != cur_d:
            lines.append(f"D{d}*")
            cur_d = d
        lines.append(f"X{_gcoord(p.x_mm)}Y{_gcoord(-p.y_mm)}D03*")

    lines.append("M02*")
    return "\n".join(lines) + "\n"


def write_board_outline_gko() -> str:
    """Emit exact Kurisu board outline + lanyard slot GKO matching canonical DXF/v1.1 GKO."""
    return "\n".join([
        "G04 Layer: BoardOutlineLayer*",
        "G04 Board 49.87 x 99.87 mm with 1.05 mm corners, right notch, and 24.13 x 2.832 mm lanyard slot*",
        "%FSLAX45Y45*%",
        "%MOMM*%",
        "%ADD10C,0.1000*%",
        "G75*",
        "%LPD*%",
        "D10*",
        # Outer contour (clockwise)
        "G01X105000Y0D02*",
        "G01X4882000Y0D01*",
        "G02X4987000Y-105000I0J-105000D01*",
        "G01X4987000Y-922000D01*",
        "G01X4805000Y-1104000D01*",
        "G01X4805000Y-5620000D01*",
        "G01X4987000Y-5805000D01*",
        "G01X4987000Y-9882000D01*",
        "G02X4882000Y-9987000I-105000J0D01*",
        "G01X105000Y-9987000D01*",
        "G02X0Y-9882000I0J105000D01*",
        "G01X0Y-105000D01*",
        "G02X105000Y0I105000J0D01*",
        # Lanyard slot (rounded-end oblong, 24.13 x 2.832 mm, r=1.416 mm)
        "G01X1424300Y-249900D02*",
        "G01X3554100Y-249900D01*",
        "G02X3554100Y-533100I0J-141600D01*",
        "G01X1424300Y-533100D01*",
        "G02X1424300Y-249900I0J141600D01*",
        "M02*",
    ]) + "\n"


def write_excellon_drill(holes: List[Tuple[float, float, float]], plated: bool = True) -> str:
    """Emit standard metric Excellon drill file (X, Y in mm, Y-up = -y_mm)."""
    by_dia: Dict[float, List[Tuple[float, float]]] = {}
    for x, y, d in holes:
        by_dia.setdefault(round(d, 4), []).append((x, y))

    lines = [
        f";TYPE={'PLATED' if plated else 'NON_PLATED'}",
        f";Layer: {'PTH_Through' if plated else 'NPTH_Through'}",
        "M48",
        "METRIC,TZ",
    ]
    tool_map: Dict[float, str] = {}
    for idx, dia in enumerate(sorted(by_dia.keys()), start=1):
        t = f"T{idx:02d}"
        tool_map[dia] = t
        lines.append(f"{t}C{dia:.4f}")
    lines.extend(["%", "G05", "G90"])
    for dia, pts in sorted(by_dia.items()):
        lines.append(tool_map[dia])
        for x, y in pts:
            lines.append(f"X{x:.4f}Y{-y:.4f}")
    lines.append("M30")
    return "\n".join(lines) + "\n"


def rasterize_gerber_verify(gerber_text: str, w: int = 2494, h: int = 4994) -> np.ndarray:
    """Independent RS-274X rasterizer to verify generated Gerber polygons, tracks, pads, and LPD/LPC polarity."""
    im = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(im)
    sx = w / WIDTH_MM
    sy = h / HEIGHT_MM

    import re
    apertures: Dict[int, Tuple] = {}
    cur_d = 10
    pol = 255  # 255 = Dark, 0 = Clear
    in_region = False
    poly_pts: List[Tuple[float, float]] = []
    cx, cy = 0.0, 0.0

    for raw in gerber_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("G04"):
            continue
        m_ap = re.match(r"%ADD(\d+)([CR]),([0-9.]+)(?:X([0-9.]+))?\*%", line)
        if m_ap:
            dcode = int(m_ap.group(1))
            shape = m_ap.group(2)
            v1 = float(m_ap.group(3))
            v2 = float(m_ap.group(4)) if m_ap.group(4) else v1
            apertures[dcode] = (shape, v1, v2)
            continue
        if line == "%LPD*%":
            pol = 255
            continue
        if line == "%LPC*%":
            pol = 0
            continue
        if line == "G36*":
            in_region = True
            poly_pts = []
            continue
        if line == "G37*":
            in_region = False
            if len(poly_pts) >= 3:
                draw.polygon(poly_pts, fill=pol)
            poly_pts = []
            continue
        m_d = re.match(r"D(\d+)\*", line)
        if m_d:
            cur_d = int(m_d.group(1))
            continue
        m_xy = re.match(r"(?:G01)?X(-?\d+)Y(-?\d+)D0([123])\*", line)
        if m_xy:
            nx = int(m_xy.group(1)) / 1e5 * sx
            ny = -int(m_xy.group(2)) / 1e5 * sy  # invert Gerber Y-up back to image Y-down
            op = m_xy.group(3)
            if in_region:
                poly_pts.append((nx, ny))
            else:
                ap = apertures.get(cur_d, ("C", 0.1, 0.1))
                if op == "1":
                    lw = max(1, int(round(ap[1] * sx)))
                    draw.line([(cx, cy), (nx, ny)], fill=pol, width=lw)
                    r = lw / 2.0
                    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=pol)
                    draw.ellipse((nx - r, ny - r, nx + r, ny + r), fill=pol)
                elif op == "3":
                    if ap[0] == "C":
                        rx, ry = ap[1] * sx / 2.0, ap[1] * sy / 2.0
                        draw.ellipse((nx - rx, ny - ry, nx + rx, ny + ry), fill=pol)
                    else:
                        rx, ry = ap[1] * sx / 2.0, ap[2] * sy / 2.0
                        draw.rectangle((nx - rx, ny - ry, nx + rx, ny + ry), fill=pol)
            cx, cy = nx, ny
    return np.asarray(im) > 127


# ---------------------------------------------------------------------------
# KiCad 8 S-Expression Helpers
# ---------------------------------------------------------------------------

def kicad_board_outline_sexpr() -> List[str]:
    """Emit exact Edge.Cuts segments & arcs in KiCad 8 S-expression format (top-view y-down)."""
    out: List[str] = []

    def seg(x1, y1, x2, y2, tag):
        out.append(
            f'  (gr_line (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) '
            f'(stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{make_uuid(tag)}"))'
        )

    def arc(x1, y1, xm, ym, x2, y2, tag):
        out.append(
            f'  (gr_arc (start {x1:.4f} {y1:.4f}) (mid {xm:.4f} {ym:.4f}) (end {x2:.4f} {y2:.4f}) '
            f'(stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{make_uuid(tag)}"))'
        )

    r = 1.05
    d45 = r * (1.0 - math.sqrt(0.5))
    # Outer perimeter
    seg(1.05, 0.0, 48.82, 0.0, "out_top")
    arc(48.82, 0.0, 49.87 - d45, d45, 49.87, 1.05, "out_tr")
    seg(49.87, 1.05, 49.87, 9.22, "out_r1")
    seg(49.87, 9.22, 48.05, 11.04, "out_n1")
    seg(48.05, 11.04, 48.05, 56.20, "out_n2")
    seg(48.05, 56.20, 49.87, 58.05, "out_n3")
    seg(49.87, 58.05, 49.87, 98.82, "out_r2")
    arc(49.87, 98.82, 49.87 - d45, 99.87 - d45, 48.82, 99.87, "out_br")
    seg(48.82, 99.87, 1.05, 99.87, "out_bot")
    arc(1.05, 99.87, d45, 99.87 - d45, 0.0, 98.82, "out_bl")
    seg(0.0, 98.82, 0.0, 1.05, "out_left")
    arc(0.0, 1.05, d45, d45, 1.05, 0.0, "out_tl")

    # Lanyard slot (24.13 x 2.832 mm, r=1.416 mm)
    seg(14.243, 2.499, 35.541, 2.499, "slot_top")
    arc(35.541, 2.499, 35.541 + 1.416, 3.915, 35.541, 5.331, "slot_r")
    seg(35.541, 5.331, 14.243, 5.331, "slot_bot")
    arc(14.243, 5.331, 14.243 - 1.416, 3.915, 14.243, 2.499, "slot_l")
    return out


def kicad_pth_hole_footprint(ref: str, x_mm: float, y_mm: float, drill_mm: float = 3.56, od_mm: float = 4.66) -> str:
    return "\n".join([
        f'  (footprint "MountingHole:MountingHole_{drill_mm:.2f}mm_Pad_ENIG"',
        f'    (layer "F.Cu")',
        f'    (uuid "{make_uuid(f"fp_{ref}")}")',
        f'    (at {x_mm:.4f} {y_mm:.4f})',
        f'    (property "Reference" "{ref}" (at 0 -3.2 0) (layer "F.Fab") (hide yes) (uuid "{make_uuid(f"ref_{ref}")}") (effects (font (size 1 1) (thickness 0.15))))',
        f'    (property "Value" "PTH_{drill_mm:.2f}mm" (at 0 3.2 0) (layer "F.Fab") (hide yes) (uuid "{make_uuid(f"val_{ref}")}") (effects (font (size 1 1) (thickness 0.15))))',
        f'    (pad "1" thru_hole circle (at 0 0) (size {od_mm:.3f} {od_mm:.3f}) (drill {drill_mm:.3f}) (layers "*.Cu" "*.Mask") (solder_mask_margin 0.0) (uuid "{make_uuid(f"pad_{ref}")}"))',
        '  )',
    ])


def kicad_art_polygons_sexpr(
    layer_name: str,
    depth_polys: List[Tuple[int, List[Tuple[float, float]]]],
    prefix: str,
) -> List[str]:
    """Emit simplified artwork polygons into KiCad .kicad_pcb.

    Note: KiCad gr_poly supports simple polygons. Outer islands (depth=0,2,...) are emitted as filled gr_poly;
    for full hole fidelity in KiCad copper/silk, we also ship exact RS-274X Gerbers & pixel-exact SVGs.
    Wait: for any island with depth-1 holes, we keyhole-merge the holes into the enclosing island so KiCad
    renders EVERY hole (letters O/0/8/6/9, Kurisu hair/eyes, etc.) accurately!
    """
    # Group depth-1 holes into their smallest enclosing depth-0 island and bridge via horizontal keyhole!
    islands: List[Tuple[List[Tuple[float, float]], List[List[Tuple[float, float]]]]] = []
    island_bboxes = []
    island_areas = []
    deep_polys: List[Tuple[int, List[Tuple[float, float]]]] = []

    for depth, poly in depth_polys:
        if depth == 0:
            # Ensure CCW in y-down (positive signed area) or consistent orientation
            p = list(poly)
            if polygon_signed_area(p) < 0:
                p.reverse()
            xs = [v[0] for v in p]; ys = [v[1] for v in p]
            islands.append((p, []))
            island_bboxes.append((min(xs), min(ys), max(xs), max(ys)))
            island_areas.append(abs(polygon_signed_area(p)))
        elif depth == 1:
            p = list(poly)
            if polygon_signed_area(p) > 0:
                p.reverse()
            # Find smallest enclosing depth-0 island
            mid = ((p[0][0] + p[1][0]) * 0.5, (p[0][1] + p[1][1]) * 0.5)
            best_idx = None
            best_area = float("inf")
            for idx, (bx0, by0, bx1, by1) in enumerate(island_bboxes):
                if bx0 <= mid[0] <= bx1 and by0 <= mid[1] <= by1 and island_areas[idx] < best_area:
                    if point_in_poly(mid, islands[idx][0]):
                        best_area = island_areas[idx]
                        best_idx = idx
            if best_idx is not None:
                islands[best_idx][1].append(p)
        else:
            deep_polys.append((depth, poly))

    def merge_holes_keyhole(outer: List[Tuple[float, float]], holes: List[List[Tuple[float, float]]]) -> List[Tuple[float, float]]:
        if not holes:
            return outer
        # Sort holes descending by their rightmost X coordinate so horizontal bridges never cross earlier holes!
        holes_sorted = sorted(holes, key=lambda h: max(v[0] for v in h), reverse=True)
        poly = list(outer)
        for hole in holes_sorted:
            # Find rightmost vertex of hole
            hi = max(range(len(hole)), key=lambda i: (hole[i][0], -hole[i][1]))
            hx, hy = hole[hi]
            # Cast ray +X from (hx, hy) to find nearest intersection with poly edges
            best_x = float("inf")
            best_edge = -1
            n = len(poly)
            for i in range(n):
                x1, y1 = poly[i]
                x2, y2 = poly[(i + 1) % n]
                if (y1 <= hy < y2) or (y2 <= hy < y1):
                    t = (hy - y1) / (y2 - y1)
                    ix = x1 + t * (x2 - x1)
                    if ix >= hx - 1e-6 and ix < best_x:
                        best_x = ix
                        best_edge = i
            if best_edge == -1:
                continue
            # Splice hole into poly at best_edge via exact zero-width horizontal bridge
            bridge_pt = (best_x, hy)
            rotated_hole = hole[hi:] + hole[:hi] + [hole[hi]]
            poly = poly[: best_edge + 1] + [bridge_pt] + rotated_hole + [bridge_pt] + poly[best_edge + 1 :]
        return poly

    out: List[str] = []
    poly_idx = 0

    def emit_poly(pts: List[Tuple[float, float]]):
        nonlocal poly_idx
        poly_idx += 1
        pts_str = " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in pts)
        out.append(
            f'  (gr_poly (pts {pts_str}) (stroke (width 0) (type solid)) (fill solid) '
            f'(layer "{layer_name}") (uuid "{make_uuid(f"{prefix}_{poly_idx}")}"))'
        )

    for outer, holes in islands:
        merged = merge_holes_keyhole(outer, holes)
        emit_poly(merged)

    # Emit depth=2 islands (islands inside holes, e.g., center dot inside 'O' or eye pupil)
    for depth, poly in deep_polys:
        if depth % 2 == 0:
            emit_poly(poly)

    return out
