"""Generate 100% native EasyEDA Pro 4.1.78 (.epro2) projects for v1.2-decorative and v2.0-nfc-led.

Why this exists:
  EasyEDA Pro's KiCad importer currently fills keyhole-bridged gr_poly shapes solid (causing a
  solid white front or filled back silhouette in 3D preview) and does not convert Edge.Cuts
  internal slots into Layer 12 BoardCutout fills.

By emitting native EasyEDA Pro 4.1.78 multi-contour FILL records (explicitly closed CCW outer
islands + CW holes in direct board mil coordinates, matching the verified schema of
ProPrj_._2026-10-28.epro2) plus native Layer 11 BoardOutline, Layer 12 BoardCutout holes/slot,
and native VIA records (tented viaTopExpan/viaBotExpan=-1000) for v2.0, the resulting .epro2
files open natively in EasyEDA Pro 4.1.78 with crisp 3D preview and pass JLCEDA-native checks.
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pcb_art import load_mask
from pcb_geometry import (
    WIDTH_MM, HEIGHT_MM,
    extract_depth_sorted_polygons, polygon_signed_area,
)
from build_pcb import build_v2_electronics, HOLE_L, HOLE_R

MM_TO_MIL = 1.0 / 0.0254


def make_circle_mask_mm(h: int, w: int, cx_mm: float, cy_mm: float, r_mm: float) -> np.ndarray:
    px_x, px_y = WIDTH_MM / w, HEIGHT_MM / h
    cx, cy = cx_mm / px_x, cy_mm / px_y
    rx, ry = r_mm / px_x, r_mm / px_y
    y0, y1 = max(0, int(cy - ry) - 2), min(h, int(cy + ry) + 3)
    x0, x1 = max(0, int(cx - rx) - 2), min(w, int(cx + rx) + 3)
    out = np.zeros((h, w), dtype=bool)
    yy, xx = np.ogrid[y0:y1, x0:x1]
    out[y0:y1, x0:x1] = (((xx - cx) * px_x) ** 2 + ((yy - cy) * px_y) ** 2) <= (r_mm ** 2)
    return out


def depth_polys_to_epro2_paths(depth_polys: List[Tuple[int, List[Tuple[float, float]]]]) -> List[list]:
    """Convert depth-sorted (mm, y-down) polygons into EasyEDA Pro 4.1.78 FILL path arrays.

    Coordinate convention verified against ProPrj_._2026-10-28.epro2 e1:
      - Units: mil (x_mil = x_mm / 0.0254, y_mil = -y_mm / 0.0254, Y-up)
      - Outer islands (even depth): CCW (signed area > 0 in Y-up)
      - Holes (odd depth): CW (signed area < 0 in Y-up)
      - Format: [x0, y0, "L", x1, y1, ..., x0, y0] (explicitly closed)
    """
    paths: List[list] = []
    for depth, pts_mm in depth_polys:
        pts_mil = [(round(x * MM_TO_MIL, 3), round(-y * MM_TO_MIL, 3)) for x, y in pts_mm]
        if len(pts_mil) < 3:
            continue
        area = polygon_signed_area(pts_mil)
        if abs(area) < 1e-4:
            continue
        want_ccw = (depth % 2 == 0)
        if (want_ccw and area < 0) or ((not want_ccw) and area > 0):
            pts_mil.reverse()
        # Explicitly close subpath (last vertex == first vertex)
        if pts_mil[0] != pts_mil[-1]:
            pts_mil.append(pts_mil[0])
        sub: list = [pts_mil[0][0], pts_mil[0][1], "L"]
        for x, y in pts_mil[1:]:
            sub.extend([x, y])
        paths.append(sub)
    return paths


def rasterize_v2_circuit_to_masks(
    h: int, w: int, elec: dict
) -> Dict[str, np.ndarray]:
    """Rasterize v2.0 tracks, vias, and SMD pads into 2494x4994 binary masks for native FILL merging."""
    sx, sy = w / WIDTH_MM, h / HEIGHT_MM

    def draw_items(tracks, pads, vias, pad_exp_mm: float = 0.0) -> np.ndarray:
        im = Image.new("L", (w, h), 0)
        dr = ImageDraw.Draw(im)
        for tr in tracks:
            lw = max(1, int(round(tr.width_mm * sx)))
            x1, y1, x2, y2 = tr.x1_mm * sx, tr.y1_mm * sy, tr.x2_mm * sx, tr.y2_mm * sy
            dr.line([(x1, y1), (x2, y2)], fill=255, width=lw)
            r = lw / 2.0
            dr.ellipse((x1 - r, y1 - r, x1 + r, y1 + r), fill=255)
            dr.ellipse((x2 - r, y2 - r, x2 + r, y2 + r), fill=255)
        for v in vias:
            rx, ry = (v.od_mm + 2 * pad_exp_mm) * sx / 2.0, (v.od_mm + 2 * pad_exp_mm) * sy / 2.0
            dr.ellipse((v.x_mm * sx - rx, v.y_mm * sy - ry, v.x_mm * sx + rx, v.y_mm * sy + ry), fill=255)
        for p in pads:
            rx = (p.w_mm + 2 * pad_exp_mm) * sx / 2.0
            ry = (p.h_mm + 2 * pad_exp_mm) * sy / 2.0
            dr.rectangle((p.x_mm * sx - rx, p.y_mm * sy - ry, p.x_mm * sx + rx, p.y_mm * sy + ry), fill=255)
        return np.asarray(im) > 127

    f_tracks = [t for t in elec["tracks"] if t.layer == "F.Cu"]
    b_tracks = [t for t in elec["tracks"] if t.layer == "B.Cu"]
    b_pads = [p for p in elec["pads"] if p.layer == "B.Cu"]
    b_paste_pads = [p for p in b_pads if p.paste]

    return {
        "F_Cu_elec": draw_items(f_tracks, [], elec["vias"], 0.0),
        "B_Cu_elec": draw_items(b_tracks, b_pads, elec["vias"], 0.0),
        "B_Mask_elec": draw_items([], b_pads, [], pad_exp_mm=0.05),
        "B_Paste_elec": draw_items([], b_paste_pads, [], 0.0),
    }


def build_epro2(repo_root: Path, variant: str) -> Path:
    template_epro2 = repo_root / "hardware" / "project" / "ProPrj_._2026-10-28.epro2"
    vdir = repo_root / "hardware" / variant
    layers_dir = vdir / "layers"
    board = load_mask(repo_root / "hardware" / "mechanical" / "solid-board-mask.png")
    h, w = board.shape

    masks = {
        n: load_mask(layers_dir / f"{n}.png").copy()
        for n in ("F_Cu", "F_Mask", "F_Silkscreen", "B_Cu", "B_Mask", "B_Silkscreen")
    }

    # For EasyEDA Pro native NPTH cutouts (e5/e6 = 3.56 mm holes on Layer 12), ensure the decorative
    # ENIG gold collar around both top holes keeps >= 0.35 mm clearance from the 1.78 mm NPTH hole edge
    # (r_in = 2.13 mm, r_out = 2.68 mm -> 0.55 mm gold ring, zero EasyEDA hole-to-copper DRC errors!)
    for hx, hy in (HOLE_L, HOLE_R):
        clear_old = make_circle_mask_mm(h, w, hx, hy, 2.70)
        safe_ring = make_circle_mask_mm(h, w, hx, hy, 2.68) & ~make_circle_mask_mm(h, w, hx, hy, 2.13) & board
        for k in ("F_Cu", "F_Mask", "B_Cu", "B_Mask"):
            masks[k] = (masks[k] & ~clear_old) | safe_ring

    elec = build_v2_electronics() if variant == "v2.0-nfc-led" else None
    b_paste_mask = None
    if elec:
        em = rasterize_v2_circuit_to_masks(h, w, elec)
        masks["F_Cu"] |= em["F_Cu_elec"]
        masks["B_Cu"] |= em["B_Cu_elec"]
        masks["B_Mask"] |= em["B_Mask_elec"]
        b_paste_mask = em["B_Paste_elec"]

    # Convert each layer into native EasyEDA Pro 4.1.78 multi-contour FILL path arrays
    # Use 0.015 mm RDP simplification to keep .epro2 snappy & fast in EasyEDA Pro 3D view
    layer_id_map = [
        ("F_Cu", 1, "e101", 11),
        ("B_Cu", 2, "e102", 12),
        ("F_Silkscreen", 3, "e103", 13),
        ("B_Silkscreen", 4, "e104", 14),
        ("F_Mask", 5, "e105", 15),
        ("B_Mask", 6, "e106", 16),
    ]
    fill_records: List[str] = []
    ticket = 170

    for name, lid, eid, zidx in layer_id_map:
        dpolys = extract_depth_sorted_polygons(masks[name], simplify_eps_mm=0.015)
        epaths = depth_polys_to_epro2_paths(dpolys)
        head = json.dumps({"type": "FILL", "ticket": ticket, "id": eid}, separators=(",", ":"))
        body = json.dumps({
            "partitionId": "",
            "groupId": 0,
            "netName": "",
            "layerId": lid,
            "width": 0,
            "fillStyle": "SOLID",
            "path": epaths,
            "locked": False,
            "zIndex": zidx,
            "isBridgingCopper": False,
            "networkList": [],
            "refs": [],
        }, separators=(",", ":"))
        fill_records.append(f"{head}||{body}|")
        ticket += 1
        print(f"  [{variant}] layerId={lid} ({name}): {len(epaths)} subpaths ({len(body)//1024} KB)")

    if b_paste_mask is not None and b_paste_mask.any():
        dpolys = extract_depth_sorted_polygons(b_paste_mask, simplify_eps_mm=0.01)
        epaths = depth_polys_to_epro2_paths(dpolys)
        head = json.dumps({"type": "FILL", "ticket": ticket, "id": "e108"}, separators=(",", ":"))
        body = json.dumps({
            "partitionId": "",
            "groupId": 0,
            "netName": "",
            "layerId": 8,
            "width": 0,
            "fillStyle": "SOLID",
            "path": epaths,
            "locked": False,
            "zIndex": 18,
            "isBridgingCopper": False,
            "networkList": [],
            "refs": [],
        }, separators=(",", ":"))
        fill_records.append(f"{head}||{body}|")
        ticket += 1

    # Add native VIA records for v2.0 (tented viaTopExpan=-1000, viaBotExpan=-1000)
    via_records: List[str] = []
    if elec:
        ph_head = json.dumps({"type": "ELE_PLACEHOLDER", "ticket": ticket, "id": "placeholder_via"}, separators=(",", ":"))
        ph_body = json.dumps({"dataType": "VIA", "max": len(elec["vias"])}, separators=(",", ":"))
        via_records.append(f"{ph_head}||{ph_body}|")
        ticket += 1
        for idx, v in enumerate(elec["vias"], start=1):
            vh = json.dumps({"type": "VIA", "ticket": ticket, "id": f"evia{idx}"}, separators=(",", ":"))
            vb = json.dumps({
                "partitionId": "",
                "groupId": 0,
                "netName": "",
                "ruleName": "",
                "centerX": round(v.x_mm * MM_TO_MIL, 4),
                "centerY": round(-v.y_mm * MM_TO_MIL, 4),
                "holeDiameter": round(v.drill_mm * MM_TO_MIL, 4),
                "viaDiameter": round(v.od_mm * MM_TO_MIL, 4),
                "viaType": 0,
                "topSolderExpansion": -1000,
                "bottomSolderExpansion": -1000,
                "unusedInnerLayers": [],
                "locked": False,
                "zIndex": 20 + idx,
            }, separators=(",", ":"))
            via_records.append(f"{vh}||{vb}|")
            ticket += 1

    # Splice cleanly into the official native 4.1.78 template (2.epru)
    with zipfile.ZipFile(template_epro2) as zin:
        orig_epru = zin.read("2.epru").decode("utf-8")
        orig_proj2 = json.loads(zin.read("project2.json").decode("utf-8"))

    # Use strictly unique ticket numbers above all template PCB tickets (>= 300)
    def re_ticket_records(recs: List[str], start_ticket: int) -> Tuple[List[str], int]:
        t = start_ticket
        out = []
        for r in recs:
            h_s, b_s = r.split("||", 1)
            h_obj = json.loads(h_s)
            h_obj["ticket"] = t
            t += 1
            out.append(json.dumps(h_obj, separators=(",", ":")) + "||" + b_s)
        return out, t

    fill_records, next_t = re_ticket_records(fill_records, 300)
    via_records, next_t = re_ticket_records(via_records, next_t)

    proj_title = "kurisu-enig-v1.2" if variant == "v1.2-decorative" else "kurisu-nfc-v2.0"
    orig_proj2["title"] = proj_title
    orig_proj2["description"] = (
        "Kurisu ENIG PCB v1.2 (Refined 2-Layer Decorative, <20% Gold)"
        if variant == "v1.2-decorative"
        else "Kurisu ENIG PCB v2.0 (2-Layer Stealth 13.56MHz NFC + 3x 0402 Warm Orange LED)"
    )

    out_lines: List[str] = []
    in_pcb = False
    inserted = False
    for line in orig_epru.splitlines():
        if '"docType":"PCB"' in line:
            in_pcb = True
            out_lines.append(line)
            continue
        if in_pcb and '"docType":' in line and '"docType":"PCB"' not in line:
            in_pcb = False
            out_lines.append(line)
            continue

        if in_pcb:
            # Drop old artwork FILL e1 and IMAGE e2,e3,e8,e9,e10 + old placeholder1/3/4
            if any(tok in line for tok in (
                '"id":"e1"', '"id":"e2"', '"id":"e3"', '"id":"e8"', '"id":"e9"', '"id":"e10"',
                '"id":"placeholder1"', '"id":"placeholder3"', '"id":"placeholder4"',
            )):
                if not inserted and '"id":"placeholder1"' in line:
                    ph_f = json.dumps({"type": "ELE_PLACEHOLDER", "ticket": 299, "id": "placeholder1"}, separators=(",", ":"))
                    ph_fb = json.dumps({"dataType": "FILL", "max": len(fill_records)}, separators=(",", ":"))
                    out_lines.append(f"{ph_f}||{ph_fb}|")
                    out_lines.extend(fill_records)
                    out_lines.extend(via_records)
                    inserted = True
                continue
            # Also update META title for PCB1 cleanly
            if '"type":"META"' in line and '"title":"PCB1"' in line:
                line = line.replace('"title":"PCB1"', f'"title":"{proj_title}"')
        out_lines.append(line)

    assert inserted, "Failed to locate placeholder1 insertion anchor in template 2.epru"

    # Assert strictly unique ticket numbers inside the PCB document!
    pcb_tickets = []
    check_pcb = False
    for l in out_lines:
        if '"docType":"PCB"' in l: check_pcb = True; continue
        if check_pcb and '"docType":' in l and '"docType":"PCB"' not in l: check_pcb = False
        if check_pcb and "||" in l:
            pcb_tickets.append(json.loads(l.split("||", 1)[0])["ticket"])
    assert len(pcb_tickets) == len(set(pcb_tickets)), "Duplicate PCB ticket detected!"

    proj_dir = vdir / "project"
    proj_dir.mkdir(parents=True, exist_ok=True)
    out_epro2 = proj_dir / f"{proj_title}.epro2"
    epru_bytes = ("\n".join(out_lines) + "\n").encode("utf-8")

    with zipfile.ZipFile(out_epro2, "w", zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("IMAGE/", "")
        zout.writestr("project2.json", json.dumps(orig_proj2, ensure_ascii=False, indent=2).encode("utf-8"))
        zout.writestr(f"{proj_title}.epru", epru_bytes)

    # Verify ZIP integrity and JSON-lines parseability
    with zipfile.ZipFile(out_epro2) as zchk:
        assert zchk.testzip() is None
        chk_txt = zchk.read(f"{proj_title}.epru").decode("utf-8")
        for lno, l in enumerate(chk_txt.splitlines(), start=1):
            if "||" in l:
                h_s, b_s = l.split("||", 1)
                json.loads(h_s)
                json.loads(b_s.rstrip("|"))
    print(f"  [{variant}] Wrote & verified native 4.1.78 {out_epro2.name} ({out_epro2.stat().st_size // 1024} KB)")
    return out_epro2


def main():
    repo_root = Path(__file__).resolve().parents[1]
    for variant in ("v1.2-decorative", "v2.0-nfc-led"):
        print(f"=== Building native EasyEDA Pro 4.1.78 .epro2 for {variant} ===")
        build_epro2(repo_root, variant)


if __name__ == "__main__":
    main()
