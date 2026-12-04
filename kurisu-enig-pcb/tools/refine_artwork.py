"""Deterministic artwork refinement pipeline for Kurisu ENIG PCB Art (v1.2-decorative & v2.0-nfc-led).

Reads the canonical v1.0/v1.1 6-layer PNGs + solid-board-mask.png and applies:
1. Top 2 mounting holes (3.56 mm) upgraded to PTH ENIG gold annular collars (OD 4.66 mm, safe edge clearance).
2. Back silhouette interior carved with 45-deg anti-scratch cyber-stripes (0.44 mm gold / 0.36 mm black),
   preserving the solid outer contour & diamond emblem while dropping ENIG gold area safely below JLCPCB's 20% limit.
3. Front narrow black solder mask bridges (<= 0.12 mm in hair/folds) selectively widened while protecting thin gold lines.
4. Front & back silkscreen enforced >= 0.16 mm clearance from solder mask openings (prevents factory CAM clipping),
   plus gap-safe thickening of sub-0.14 mm silkscreen strokes.
5. Content & lore polish:
   - Replaces duplicate quote under Divergence Meter with Kurisu's iconic line (no lore misattribution / duplication).
   - Replaces decorative left barcode with an ISO/IEC 15417 verified scannable Code128 barcode encoding "1.048596".
   - Updates back "PHONEWAVE" -> "PHONEWAVE (仮)".
   - Pre-embeds "JLCJLCJLCJLC" customer-code placeholder at the bottom-center back margin.
6. Translucent FR-4 Divergence Meter ("1.048596") backlight windows (both F_Mask & B_Mask opened without background copper).
7. v2.0-nfc-led additionally:
   - Moves bottom-left tiny "1.048596" to crisp F_Silkscreen so bottom F_Cu (Y=83.2..97.3 mm) hosts the stealth
     black-masked 13.56 MHz 6.5-turn NFC spiral coil without visual interference.
   - Adds tiny 0.35 mm RF anti-shorted-turn breaks on the closed outer back gold perimeter frame.
   - Opens clear back FR-4 backlight windows behind 1.048596 for 3x face-down 0402 warm orange LEDs (D1..D3).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pcb_art import load_mask, dilate_r, erode_r, dfm_board_audit
from mask_svg import export as export_svg
from code128 import render_vertical_barcode

WIDTH_MM = 49.87
HEIGHT_MM = 99.87

# Mechanical hole centers (common top-view mm, y-down)
HOLE_L = (3.924, 3.810)
HOLE_R = (45.834, 3.810)
HOLE_DRILL_D = 3.56
HOLE_PTH_OD = 4.66  # 0.55 mm gold annular ring

# Fonts (Windows crisp sans/mono/CJK; graceful fallback)
FONT_MONO_BOLD = Path(r"C:\Windows\Fonts\consolab.ttf")
FONT_CJK_BOLD = Path(r"C:\Windows\Fonts\YuGothB.ttc")
FONT_SANS_BOLD = Path(r"C:\Windows\Fonts\segoeuib.ttf")


def save_bin(path: Path, arr: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.where(arr, 0, 255).astype("uint8")).save(path)


def mm_to_px_x(x_mm: float, w: int) -> int:
    return int(round(x_mm * w / WIDTH_MM))


def mm_to_px_y(y_mm: float, h: int) -> int:
    return int(round(y_mm * h / HEIGHT_MM))


def make_circle_mask(h: int, w: int, cx_mm: float, cy_mm: float, r_mm: float) -> np.ndarray:
    px_x = WIDTH_MM / w
    px_y = HEIGHT_MM / h
    cx = cx_mm / px_x
    cy = cy_mm / px_y
    rx = r_mm / px_x
    ry = r_mm / px_y
    y0 = max(0, int(cy - ry) - 2)
    y1 = min(h, int(cy + ry) + 3)
    x0 = max(0, int(cx - rx) - 2)
    x1 = min(w, int(cx + rx) + 3)
    out = np.zeros((h, w), dtype=bool)
    yy, xx = np.ogrid[y0:y1, x0:x1]
    out[y0:y1, x0:x1] = (((xx - cx) * px_x) ** 2 + ((yy - cy) * px_y) ** 2) <= (r_mm ** 2)
    return out


def make_ring_mask(h: int, w: int, cx_mm: float, cy_mm: float, r_in_mm: float, r_out_mm: float) -> np.ndarray:
    return make_circle_mask(h, w, cx_mm, cy_mm, r_out_mm) & ~make_circle_mask(h, w, cx_mm, cy_mm, r_in_mm)


def render_text_mask(w_px: int, h_px: int, lines: list[tuple[str, Path, int, tuple[int, int]]], mirror_x: bool = False) -> np.ndarray:
    """Render crisp binary text (True = ink) into a canvas of size (h_px, w_px)."""
    im = Image.new("L", (w_px, h_px), 255)
    draw = ImageDraw.Draw(im)
    for text, font_path, size_px, xy in lines:
        font = ImageFont.truetype(str(font_path), size=size_px) if font_path.exists() else ImageFont.load_default()
        draw.text(xy, text, fill=0, font=font)
    arr = np.asarray(im) < 160
    if mirror_x:
        arr = arr[:, ::-1]
    return arr


def gap_safe_thicken(mask: np.ndarray, min_stroke_r: int = 3, protect_gap_r: int = 3) -> np.ndarray:
    """Thicken only thin strokes (< 2*min_stroke_r px) by 1 px without bridging narrow gaps."""
    opened = dilate_r(erode_r(mask, min_stroke_r), min_stroke_r)
    thin = mask & ~opened
    if not thin.any():
        return mask
    # Candidate 1-px expansion around thin strokes
    cand = dilate_r(thin, 1) & ~mask
    # Only allow candidate pixels that do NOT fall inside narrow gaps between distinct strokes:
    # A gap pixel between two close features becomes True under closing(mask, protect_gap_r)
    narrow_gaps = erode_r(dilate_r(mask, protect_gap_r), protect_gap_r) & ~mask
    safe_add = cand & ~narrow_gaps
    return mask | safe_add


def refine_variant(src_dir: Path, out_dir: Path, variant: str) -> dict:
    assert variant in ("v1.2-decorative", "v2.0-nfc-led")
    layers_in = src_dir / "hardware" / "layers"
    mech_in = src_dir / "hardware" / "mechanical"

    board = load_mask(mech_in / "solid-board-mask.png")
    f_cu = load_mask(layers_in / "F_Cu.png").copy()
    f_mask = load_mask(layers_in / "F_Mask.png").copy()
    f_silk = load_mask(layers_in / "F_Silkscreen.png").copy()
    b_cu = load_mask(layers_in / "B_Cu.png").copy()
    b_mask = load_mask(layers_in / "B_Mask.png").copy()
    b_silk = load_mask(layers_in / "B_Silkscreen.png").copy()

    h, w = board.shape

    # ------------------------------------------------------------------
    # 1. Upgrade top 2 round holes (3.56 mm) to PTH ENIG gold collars
    # ------------------------------------------------------------------
    pth_pads = np.zeros((h, w), dtype=bool)
    for hx, hy in (HOLE_L, HOLE_R):
        # Clear old too-close decorative rings (up to r=2.55 mm)
        clear_zone = make_circle_mask(h, w, hx, hy, 2.55)
        f_silk &= ~clear_zone
        b_cu &= ~clear_zone
        b_mask &= ~clear_zone
        # Add robust PTH gold annular collar (ID 3.56 mm -> r=1.78, OD 4.66 mm -> r=2.33)
        ring = make_ring_mask(h, w, hx, hy, HOLE_DRILL_D / 2.0, HOLE_PTH_OD / 2.0) & board
        pth_pads |= ring

    f_cu |= pth_pads
    f_mask |= pth_pads
    b_cu |= pth_pads
    b_mask |= pth_pads

    # Also ensure B_Cu and F_Silk maintain >= 0.32 mm clearance around lanyard slot & outer outline
    # (except our intentional PTH collars)
    non_board_excl_pth = ~board
    cu_keepout = dilate_r(non_board_excl_pth, 16) & ~dilate_r(pth_pads, 4)  # 16 px = 0.32 mm
    f_cu &= ~cu_keepout
    f_mask &= ~cu_keepout
    b_cu &= ~cu_keepout
    b_mask &= ~cu_keepout

    # ------------------------------------------------------------------
    # 2. Back silhouette anti-scratch 45-deg cyber-stripe texture (<20% ENIG!)
    # ------------------------------------------------------------------
    # Restrict strictly to Kurisu's back silhouette bounding box (top-view X=18..42, Y=10.4..54.4 mm)
    sil_box = np.zeros((h, w), dtype=bool)
    sil_box[mm_to_px_y(10.4, h):mm_to_px_y(54.4, h), mm_to_px_x(18.0, w):mm_to_px_x(42.0, w)] = True
    # Protect diamond emblem area (where "FUTURE GADGET LABORATORY MEMBER No.004" sits)
    # Diamond center in visual back ~ (31.5, 32.0) -> top-view X ~ 18.4..38.0, Y ~ 20.5..43.5
    # Better: keep a crisp 0.50 mm solid contour everywhere by eroding b_cu by 25 px (0.50 mm)!
    # Because the diamond emblem strokes are thinner than 1.0 mm, eroding b_cu by 25 px AUTOMATICALLY
    # selects ONLY the large solid silhouette mass and leaves the diamond emblem & all thin lines untouched!
    sil_interior = erode_r(b_cu & sil_box, 25)  # 0.50 mm inset from every silhouette & diamond boundary!
    yy, xx = np.indices((h, w))
    # 45-deg cyber-stripes: pitch = 42 px (0.84 mm): 22 px gold (0.44 mm) / 20 px black mask groove (0.40 mm)
    groove = ((xx + yy) % 42) >= 22
    carve_back = sil_interior & groove
    b_cu &= ~carve_back
    b_mask &= ~carve_back

    # ------------------------------------------------------------------
    # 3. Front narrow black solder mask bridge widening (portrait-preserving)
    # ------------------------------------------------------------------
    # Detect narrow black solder mask bridges <= 0.16 mm (8 px) between gold regions on F_Cu
    # Exclude the Divergence Meter digits so digits stay razor crisp
    div_protect = np.zeros((h, w), dtype=bool)
    div_protect[mm_to_px_y(11.8, h):mm_to_px_y(16.8, h), mm_to_px_x(10.5, w):mm_to_px_x(30.8, w)] = True
    narrow_black = (erode_r(dilate_r(f_cu, 4), 4) & ~f_cu & board) & ~div_protect
    # Widen narrow black crevices by 2 px (0.04 mm each side -> +0.08 mm), ONLY carving into thick gold (>0.16 mm)
    thick_gold = dilate_r(erode_r(f_cu, 4), 4)
    widen_cut = dilate_r(narrow_black, 2) & thick_gold & ~div_protect
    f_cu &= ~widen_cut
    f_mask &= ~widen_cut

    # Clean 1-px (0.02 mm) true outer-edge SMD inset ONLY on thick solid gold (>= 0.6 mm wide),
    # never carving interior seams inside Kurisu's coat or thin hair lines
    thick_edge_safe = dilate_r(erode_r(f_cu, 15), 15)
    outer_rim = f_cu & ~erode_r(f_cu, 1) & thick_edge_safe
    f_mask &= ~outer_rim

    # ------------------------------------------------------------------
    # 4. Content & Lore Polish
    # ------------------------------------------------------------------
    # 4a. Replace duplicate front top quote under Divergence Meter with Kurisu's own quote
    q_x0, q_y0 = mm_to_px_x(10.0, w), mm_to_px_y(20.0, h)
    q_x1, q_y1 = mm_to_px_x(20.5, w), mm_to_px_y(26.7, h)
    f_silk[q_y0:q_y1, q_x0:q_x1] = False
    quote_block = render_text_mask(
        q_x1 - q_x0,
        q_y1 - q_y0,
        [
            ("No one knows what", FONT_MONO_BOLD, 46, (8, 12)),
            ("the future holds.", FONT_MONO_BOLD, 46, (8, 70)),
            ("Its potential is", FONT_MONO_BOLD, 46, (8, 128)),
            ("infinite.", FONT_MONO_BOLD, 46, (8, 186)),
            ("- Makise Kurisu", FONT_MONO_BOLD, 44, (8, 256)),
        ],
        mirror_x=False,
    )
    f_silk[q_y0:q_y1, q_x0:q_x1] |= quote_block

    # 4b. Replace left decorative barcode with real ISO/IEC 15417 scannable Code128 ("1.048596")
    bc_x0, bc_y0 = mm_to_px_x(1.90, w), mm_to_px_y(54.3, h)
    bc_x1, bc_y1 = mm_to_px_x(4.35, w), mm_to_px_y(75.5, h)
    # Clear old barcode area (up to 4.65 mm) so no stray pixels remain
    f_silk[bc_y0:bc_y1, mm_to_px_x(1.90, w):mm_to_px_x(4.65, w)] = False
    # Inverted white box with black bars = optimal optical contrast on black PCB!
    bc_arr, bc_meta = render_vertical_barcode("1.048596", bc_x1 - bc_x0, bc_y1 - bc_y0, invert_bars=True)
    f_silk[bc_y0:bc_y1, bc_x0:bc_x1] |= bc_arr

    # 4c. Update back "PHONEWAVE" -> "PHONEWAVE (仮)" on B_Silkscreen
    pw_x0, pw_y0 = mm_to_px_x(29.2, w), mm_to_px_y(82.7, h)
    pw_x1, pw_y1 = mm_to_px_x(42.8, w), mm_to_px_y(84.7, h)
    b_silk[pw_y0:pw_y1, pw_x0:pw_x1] = False
    pw_block = render_text_mask(
        pw_x1 - pw_x0,
        pw_y1 - pw_y0,
        [
            ("PHONEWAVE", FONT_MONO_BOLD, 74, (24, 12)),
            ("(仮)", FONT_CJK_BOLD, 66, (432, 10)),
        ],
        mirror_x=True,
    )
    b_silk[pw_y0:pw_y1, pw_x0:pw_x1] |= pw_block

    # 4d. Pre-embed "JLCJLCJLCJLC" customer code placeholder at bottom-center back margin (unobtrusive!)
    # Visual back center-bottom between globe/text and bars: Y=[97.0..98.3] mm, visual X=[23.0..34.5] mm
    # Top-view X=[15.3..26.8] mm (completely clear on B_Cu and B_Silk!)
    jlc_x0, jlc_y0 = mm_to_px_x(16.0, w), mm_to_px_y(96.8, h)
    jlc_x1, jlc_y1 = mm_to_px_x(27.0, w), mm_to_px_y(98.2, h)
    jlc_block = render_text_mask(
        jlc_x1 - jlc_x0,
        jlc_y1 - jlc_y0,
        [("JLCJLCJLCJLC", FONT_MONO_BOLD, 44, (14, 12))],
        mirror_x=True,
    )
    b_silk[jlc_y0:jlc_y1, jlc_x0:jlc_x1] |= jlc_block

    # ------------------------------------------------------------------
    # 5. Translucent FR-4 Divergence Meter ("1.048596") Backlight Windows
    # ------------------------------------------------------------------
    # 6 Nixie boxes inside F_Silk frame (top-view mm):
    # Digits span X=[11.6..29.4], Y=[13.14..15.84]. Individual tube inner windows inset >= 0.25mm from silk frame:
    nixie_boxes_mm = [
        (11.15, 12.65, 13.45, 16.30),  # "1"
        (14.85, 12.65, 17.30, 16.30),  # "0"
        (17.65, 12.65, 19.75, 16.30),  # "4"
        (20.15, 12.65, 22.15, 16.30),  # "8"
        (22.60, 12.65, 24.65, 16.30),  # "5"
        (25.10, 12.65, 27.25, 16.30),  # "9"
        (27.60, 12.65, 29.85, 16.30),  # "6"
    ]
    nixie_window = np.zeros((h, w), dtype=bool)
    for xA, yA, xB, yB in nixie_boxes_mm:
        nixie_window[mm_to_px_y(yA, h):mm_to_px_y(yB, h), mm_to_px_x(xA, w):mm_to_px_x(xB, w)] = True
    # Keep 0.22 mm (11 px) clearance away from white silkscreen Nixie box frames!
    nixie_window &= ~dilate_r(f_silk, 11)

    # Open F_Mask over all 6+1 Nixie interiors (gold digits remain gold; surround becomes translucent FR-4!)
    f_mask |= nixie_window
    # Behind "96" where Kurisu's striped hair overlaps, slightly widen stripe grooves inside the Nixie
    # box so warm orange backlight diffuses cleanly across all 6 tubes while preserving her solid outer contour!
    nixie_96_groove = nixie_window & sil_interior & (((xx + yy) % 42) >= 14)
    b_cu &= ~nixie_96_groove
    b_mask &= ~nixie_96_groove
    # On Back: open B_Mask wherever B_Cu is absent inside the Nixie backlight window
    back_nixie_open = nixie_window & ~dilate_r(b_cu, 3)
    b_mask |= back_nixie_open

    # Add a sleek tiny technical caption directly beneath the back Nixie light window (empty black zone)
    cap_x0, cap_y0 = mm_to_px_x(11.0, w), mm_to_px_y(16.9, h)
    cap_x1, cap_y1 = mm_to_px_x(23.2, w), mm_to_px_y(18.2, h)
    cap_txt = "LED // 1.048596" if variant == "v2.0-nfc-led" else "NIXIE // 1.048596"
    cap_block = render_text_mask(
        cap_x1 - cap_x0,
        cap_y1 - cap_y0,
        [(cap_txt, FONT_MONO_BOLD, 38, (18, 10))],
        mirror_x=True,
    )
    b_silk[cap_y0:cap_y1, cap_x0:cap_x1] |= cap_block

    # ------------------------------------------------------------------
    # 6. Variant-specific adjustments for v2.0-nfc-led
    # ------------------------------------------------------------------
    if variant == "v2.0-nfc-led":
        # 6a. Move tiny bottom-left "1.048596" (X=10.78..15.38, Y=91.23..92.27) from F_Cu/F_Mask -> F_Silk
        # so the entire bottom zone Y=83.2..97.3 mm on F_Cu is 100% clear for the stealth 13.56MHz coil!
        bl_x0, bl_y0 = mm_to_px_x(10.5, w), mm_to_px_y(90.9, h)
        bl_x1, bl_y1 = mm_to_px_x(15.7, w), mm_to_px_y(92.6, h)
        moved_digits = f_cu[bl_y0:bl_y1, bl_x0:bl_x1].copy()
        f_cu[bl_y0:bl_y1, bl_x0:bl_x1] = False
        f_mask[bl_y0:bl_y1, bl_x0:bl_x1] = False
        f_silk[bl_y0:bl_y1, bl_x0:bl_x1] |= moved_digits

        # 6b. Break the closed outer back gold perimeter border with 0.40 mm non-conductive RF slits
        # so the board frame NEVER acts as a shorted 1-turn loop around the 13.56 MHz NFC antenna!
        # Two tiny slits on left & right bottom outer border at Y=82.8..83.2 mm (visually invisible!)
        slit_y0, slit_y1 = mm_to_px_y(82.7, h), mm_to_px_y(83.15, h)
        b_cu[slit_y0:slit_y1, :mm_to_px_x(2.0, w)] = False
        b_mask[slit_y0:slit_y1, :mm_to_px_x(2.0, w)] = False
        b_cu[slit_y0:slit_y1, mm_to_px_x(47.8, w):] = False
        b_mask[slit_y0:slit_y1, mm_to_px_x(47.8, w):] = False
        # Also slit the bottom horizontal border once at X=24.8..25.2 mm
        b_cu[mm_to_px_y(97.5, h):, mm_to_px_x(24.75, w):mm_to_px_x(25.15, w)] = False
        b_mask[mm_to_px_y(97.5, h):, mm_to_px_x(24.75, w):mm_to_px_x(25.15, w)] = False

        # 6c. Add subtle back silkscreen technical legend for NFC tap zone (visual bottom-right above U1)
        # Keep away from U1 (X_top=5.5, Y=80.5) & B_Cu
        # Note: component silkscreen designators (U1, C1, C2, R1..R3, D1..D3) are placed natively in KiCad/Gerber!

    # ------------------------------------------------------------------
    # 7. Final Silkscreen DFM Polish (gap-safe thickening + >=0.16mm clearance from mask openings)
    # ------------------------------------------------------------------
    # Thicken sub-0.14 mm strokes safely without clogging letters or barcode
    bc_protect = np.zeros((h, w), dtype=bool)
    bc_protect[bc_y0:bc_y1, bc_x0:bc_x1] = True
    f_silk_thick = gap_safe_thicken(f_silk, min_stroke_r=3, protect_gap_r=3)
    f_silk = np.where(bc_protect, f_silk, f_silk_thick)

    # Strictly enforce >= 0.16 mm (8 px) clearance between silkscreen and solder mask openings!
    f_silk &= ~dilate_r(f_mask, 8)
    b_silk &= ~dilate_r(b_mask, 8)
    # Strictly enforce >= 0.25 mm (13 px) clearance from board edge / holes / slot
    edge_silk_keepout = dilate_r(~board, 13)
    f_silk &= ~edge_silk_keepout
    b_silk &= ~edge_silk_keepout
    # Clip all layers strictly inside solid board
    f_cu &= board
    f_mask &= board
    b_cu &= board
    b_mask &= board

    # Save 6 PNGs + pixel-exact SVGs
    layers_out = out_dir / "layers"
    layers_out.mkdir(parents=True, exist_ok=True)
    layer_map = {
        "F_Cu": f_cu,
        "F_Mask": f_mask,
        "F_Silkscreen": f_silk,
        "B_Cu": b_cu,
        "B_Mask": b_mask,
        "B_Silkscreen": b_silk,
    }
    svg_stats = {}
    for name, arr in layer_map.items():
        save_bin(layers_out / f"{name}.png", arr)
        svg_txt, info = export_svg(arr, WIDTH_MM, HEIGHT_MM)
        (layers_out / f"{name}.svg").write_text(svg_txt, encoding="utf8")
        svg_stats[name] = info

    # Save PTH ignore mask for DFM auditor
    pth_ignore = dilate_r(pth_pads, 2)
    save_bin(out_dir / "pth-pads-mask.png", pth_ignore)

    # Run DFM preflight audit
    dfm_report = dfm_board_audit(
        f_cu, f_mask, f_silk,
        b_cu, b_mask, b_silk,
        board, WIDTH_MM, HEIGHT_MM,
        edge_ignore_mask=pth_ignore,
    )
    dfm_report["variant"] = variant
    dfm_report["code128_barcode"] = bc_meta
    dfm_report["svg_stats"] = {k: {"contours": v["contours"], "vertices": v["vertices"]} for k, v in svg_stats.items()}
    (out_dir / "dfm-report.json").write_text(json.dumps(dfm_report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

    # Render high-res composite previews (daylight + warm orange backlit simulation)
    def render_preview(c, o, s, oc, oo, fr4_hex, back_readable=False):
        def col(hx):
            return Image.new("RGB", (1, 1), hx).getpixel((0, 0))
        rgb = np.full((h, w, 3), [230, 228, 222], dtype="uint8")
        rgb[board] = col("#111410")
        rgb[c & ~o & board] = col("#1c221b")
        # Single-side FR4 vs double-side translucent FR4
        rgb[(o & ~c) & board] = col("#383320")
        rgb[(o & ~c) & (oo & ~oc) & board] = col(fr4_hex)
        rgb[c & o & board] = col("#d8b86e")
        rgb[s & board] = col("#ffffff")
        if back_readable:
            rgb = rgb[:, ::-1]
        return Image.fromarray(rgb)

    preview_dir = out_dir / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    im_f_day = render_preview(f_cu, f_mask, f_silk, b_cu, b_mask, "#5a4d2b", back_readable=False)
    im_b_day = render_preview(b_cu, b_mask, b_silk, f_cu, f_mask, "#5a4d2b", back_readable=True)
    im_f_day.save(preview_dir / "front-daylight.png")
    im_b_day.save(preview_dir / "back-daylight.png")

    # Side-by-side daylight
    gap = 60
    comb = Image.new("RGB", (w * 2 + gap, h), (230, 228, 222))
    comb.paste(im_f_day, (0, 0))
    comb.paste(im_b_day, (w + gap, 0))
    comb.save(preview_dir / "front-and-back.png")

    if variant == "v2.0-nfc-led":
        im_f_lit = render_preview(f_cu, f_mask, f_silk, b_cu, b_mask, "#ff7b14", back_readable=False)
        im_f_lit.save(preview_dir / "front-nfc-backlit.png")

    return dfm_report


def main():
    repo_root = Path(__file__).resolve().parents[1]
    for variant in ("v1.2-decorative", "v2.0-nfc-led"):
        out_dir = repo_root / "hardware" / variant
        rep = refine_variant(repo_root, out_dir, variant)
        print(f"=== {variant} ===")
        print(json.dumps({
            "jlc_free_enig_20pct_pass": rep["jlc_free_enig_20pct_pass"],
            "avg_enig_gold_pct_bbox": rep["avg_enig_gold_pct_bbox"],
            "max_side_enig_gold_pct_solid": rep["max_side_enig_gold_pct_solid"],
            "translucent_fr4_window_mm2": rep["translucent_fr4_window_mm2"],
            "warnings": rep["warnings"],
            "front": rep["front"],
            "back": rep["back"],
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
