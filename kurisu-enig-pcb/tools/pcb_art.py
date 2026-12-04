"""Portable binary-layer utilities. Black = feature; board/ROI black = solid/selected.
Derived from the project's mask audits, material transfer and SHA-256 packaging.
No semantic segmentation, image generation, CAD anchor inference or manufacturing DRC.
"""
from pathlib import Path
import argparse, hashlib, json, math, sys, zipfile
import numpy as np
from PIL import Image


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_mask(path):
    im = Image.open(path).convert('RGBA')
    bg = Image.new('RGBA', im.size, 'white')
    rgb = np.asarray(Image.alpha_composite(bg, im).convert('RGB'))
    if not np.all(rgb[..., 0] == rgb[..., 1]) or not np.all(rgb[..., 1] == rgb[..., 2]):
        raise ValueError(f'{path}: colored input; explicitly binarize it first')
    a = rgb[..., 0]
    if not np.all((a == 0) | (a == 255)):
        raise ValueError(f'{path}: non-binary input; explicitly choose a threshold first')
    return a == 0


def same_grid(*arrays):
    if len({a.shape for a in arrays if a is not None}) != 1:
        raise ValueError('Masks must have identical canvas dimensions; automatic rescaling is forbidden')


def new_path(path):
    p = Path(path)
    if p.exists():
        raise FileExistsError(f'Refusing to overwrite {p}; choose a new revision')
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def save_mask(path, a):
    Image.fromarray(np.where(a, 0, 255).astype('uint8')).save(new_path(path))


def write_json(path, value):
    new_path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def positive(value):
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError('Must be a positive finite value')
    return value


def mask_info(a, width_mm, height_mm):
    h, w = a.shape
    ys, xs = np.where(a)
    bbox = None if not len(xs) else [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    metric = None if bbox is None else [bbox[0] * width_mm / w, bbox[1] * height_mm / h,
                                        (bbox[2] - bbox[0]) * width_mm / w,
                                        (bbox[3] - bbox[1]) * height_mm / h]
    return {'canvas_px': [w, h], 'feature_pixels': int(a.sum()), 'bbox_px_exclusive': bbox,
            'geometric_bbox_xywh_mm_y_down': metric, 'area_mm2': float(a.sum() * width_mm * height_mm / (w * h))}


def neighbors(a):
    h, w = a.shape
    out = np.zeros_like(a)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                out[max(0, dy):min(h, h + dy), max(0, dx):min(w, w + dx)] |= a[max(0, -dy):min(h, h - dy), max(0, -dx):min(w, w - dx)]
    return out


def dilate_r(mask, r):
    """Fast separable box/octagonal binary dilation of radius r pixels (pure NumPy)."""
    if r <= 0:
        return mask.copy()
    m = mask.copy()
    for _ in range(r):
        m2 = m.copy()
        m2[1:] |= m[:-1]
        m2[:-1] |= m[1:]
        m = m2
    for _ in range(r):
        m2 = m.copy()
        m2[:, 1:] |= m[:, :-1]
        m2[:, :-1] |= m[:, 1:]
        m = m2
    return m


def erode_r(mask, r):
    """Fast binary erosion of radius r pixels (pure NumPy)."""
    if r <= 0:
        return mask.copy()
    return ~dilate_r(~mask, r)


def min_clearance_px(source_mask, target_mask, max_r=250):
    """Return smallest Chebyshev pixel radius r in [0..max_r] where dilate_r(source, r) intersects target."""
    if not source_mask.any() or not target_mask.any():
        return None
    if np.any(source_mask & target_mask):
        return 0
    lo, hi = 1, max_r
    if not np.any(dilate_r(source_mask, hi) & target_mask):
        return None
    while lo < hi:
        mid = (lo + hi) // 2
        if np.any(dilate_r(source_mask, mid) & target_mask):
            hi = mid
        else:
            lo = mid + 1
    return lo


def dfm_side_metrics(copper, opening, silk, board, width_mm, height_mm,
                     min_cu_mm=0.127, min_silk_mm=0.153, min_bridge_mm=0.18,
                     min_silk_open_mm=0.15, edge_ignore_mask=None):
    """Compute quantitative morphological DFM metrics for one side of the PCB."""
    same_grid(copper, opening, silk, board, edge_ignore_mask)
    h, w = copper.shape
    px_mm = (width_mm / w + height_mm / h) / 2.0
    px_area = (width_mm / w) * (height_mm / h)

    exposed = copper & opening
    masked_cu = copper & ~opening
    fr4_open = opening & ~copper
    overlap = opening & silk

    def thin_fraction(m, min_mm):
        tot = int(m.sum())
        if tot == 0:
            return 0.0
        # Width < min_mm roughly corresponds to vanishing under opening of radius r = floor(min_mm / (2 * px_mm))
        r = max(1, int(round(min_mm / (2.0 * px_mm))))
        opened = dilate_r(erode_r(m, r), r)
        return float((m & ~opened).sum() / tot)

    # Solder mask bridge width between exposed-gold / mask-open regions
    r_bridge_crit = max(1, int(round(0.12 / (2.0 * px_mm))))
    r_bridge_warn = max(1, int(round(min_bridge_mm / (2.0 * px_mm))))
    b_mask_domain = board if board is not None else np.ones_like(opening)
    closed_crit = erode_r(dilate_r(opening, r_bridge_crit), r_bridge_crit)
    closed_warn = erode_r(dilate_r(opening, r_bridge_warn), r_bridge_warn)
    narrow_crit_px = int((closed_crit & ~opening & b_mask_domain).sum())
    narrow_warn_px = int((closed_warn & ~opening & b_mask_domain).sum())

    # Silkscreen proximity to mask opening
    r_silk_open = max(1, int(round(min_silk_open_mm / px_mm)))
    silk_near_open_px = int((dilate_r(opening, r_silk_open) & silk).sum())

    # Edge / cutout clearance (also treat outer canvas perimeter as board boundary)
    cu_edge_mm = None
    silk_edge_mm = None
    if board is not None:
        padded_non_board = np.ones((h + 2, w + 2), dtype=bool)
        padded_non_board[1:-1, 1:-1] = ~board
        cu_pad = np.zeros((h + 2, w + 2), dtype=bool)
        cu_pad[1:-1, 1:-1] = copper & ~edge_ignore_mask if edge_ignore_mask is not None else copper
        silk_pad = np.zeros((h + 2, w + 2), dtype=bool)
        silk_pad[1:-1, 1:-1] = silk & ~edge_ignore_mask if edge_ignore_mask is not None else silk
        cu_r = min_clearance_px(padded_non_board, cu_pad, max_r=150)
        silk_r = min_clearance_px(padded_non_board, silk_pad, max_r=150)
        cu_edge_mm = None if cu_r is None else round(cu_r * px_mm, 3)
        silk_edge_mm = None if silk_r is None else round(silk_r * px_mm, 3)

    bbox_area_px = h * w
    solid_px = int(board.sum()) if board is not None else bbox_area_px
    exposed_solid_px = int((exposed & b_mask_domain).sum())
    return {
        'enig_gold_pct_bbox': round(float(exposed.sum() / bbox_area_px * 100.0), 2),
        'enig_gold_pct_solid_board': round(float(exposed_solid_px / max(1, solid_px) * 100.0), 2),
        'copper_coverage_pct_solid': round(float((copper & b_mask_domain).sum() / max(1, solid_px) * 100.0), 2),
        'masked_copper_mm2': round(float(masked_cu.sum() * px_area), 2),
        'fr4_opening_without_copper_mm2': round(float(fr4_open.sum() * px_area), 2),
        'silk_opening_overlap_px': int(overlap.sum()),
        'silk_within_clearance_of_opening_px': silk_near_open_px,
        'silk_within_clearance_threshold_mm': min_silk_open_mm,
        'thin_copper_pct': round(thin_fraction(copper, min_cu_mm) * 100.0, 2),
        'thin_silk_pct': round(thin_fraction(silk, min_silk_mm) * 100.0, 2),
        'narrow_mask_bridge_le_0_12mm_mm2': round(narrow_crit_px * px_area, 2),
        'narrow_mask_bridge_le_target_mm2': round(narrow_warn_px * px_area, 2),
        'mask_bridge_target_mm': min_bridge_mm,
        'min_copper_edge_clearance_mm': cu_edge_mm,
        'min_silk_edge_clearance_mm': silk_edge_mm,
    }


def dfm_board_audit(f_cu, f_open, f_silk, b_cu, b_open, b_silk, board, width_mm, height_mm,
                    max_gold_pct=20.0, min_cu_mm=0.127, min_silk_mm=0.153,
                    min_bridge_mm=0.18, min_silk_open_mm=0.15, min_cu_edge_mm=0.30,
                    edge_ignore_mask=None):
    """Board-level DFM preflight check across both sides (includes JLCPCB 20% ENIG rule)."""
    same_grid(f_cu, f_open, f_silk, b_cu, b_open, b_silk, board, edge_ignore_mask)
    px_area = (width_mm / f_cu.shape[1]) * (height_mm / f_cu.shape[0])
    front = dfm_side_metrics(f_cu, f_open, f_silk, board, width_mm, height_mm,
                             min_cu_mm, min_silk_mm, min_bridge_mm, min_silk_open_mm, edge_ignore_mask)
    back = dfm_side_metrics(b_cu, b_open, b_silk, board, width_mm, height_mm,
                            min_cu_mm, min_silk_mm, min_bridge_mm, min_silk_open_mm, edge_ignore_mask)
    translucent = (f_open & ~f_cu) & (b_open & ~b_cu)
    if board is not None:
        translucent &= board
    avg_gold_bbox = round((front['enig_gold_pct_bbox'] + back['enig_gold_pct_bbox']) / 2.0, 2)
    max_gold_solid = round(max(front['enig_gold_pct_solid_board'], back['enig_gold_pct_solid_board']), 2)
    cu_balance_diff = round(abs(front['copper_coverage_pct_solid'] - back['copper_coverage_pct_solid']), 2)

    warnings = []
    if max_gold_solid > max_gold_pct:
        warnings.append(f'ENIG gold area ({max_gold_solid}%) exceeds {max_gold_pct}% JLCPCB free-coupon threshold')
    for side_name, m in [('front', front), ('back', back)]:
        if m['silk_opening_overlap_px'] > 0:
            warnings.append(f'{side_name}: {m["silk_opening_overlap_px"]} silk px overlap mask opening')
        if m['silk_within_clearance_of_opening_px'] > 0:
            warnings.append(f'{side_name}: {m["silk_within_clearance_of_opening_px"]} silk px within {min_silk_open_mm}mm of mask opening')
        if m['min_copper_edge_clearance_mm'] is not None and m['min_copper_edge_clearance_mm'] < min_cu_edge_mm:
            warnings.append(f'{side_name}: copper edge clearance {m["min_copper_edge_clearance_mm"]}mm < {min_cu_edge_mm}mm')
        if m['narrow_mask_bridge_le_0_12mm_mm2'] > 5.0:
            warnings.append(f'{side_name}: {m["narrow_mask_bridge_le_0_12mm_mm2"]} mm^2 of black mask bridge <= 0.12mm')

    return {
        'scope': 'Morphological raster DFM preflight (approximate; verify final Gerber in factory DFM/EDA).',
        'jlc_free_enig_20pct_pass': bool(max_gold_solid <= max_gold_pct and avg_gold_bbox <= max_gold_pct),
        'avg_enig_gold_pct_bbox': avg_gold_bbox,
        'max_side_enig_gold_pct_solid': max_gold_solid,
        'copper_balance_diff_pct': cu_balance_diff,
        'translucent_fr4_window_mm2': round(float(translucent.sum() * px_area), 2),
        'warnings': warnings,
        'front': front,
        'back': back,
    }


def audit(copper, opening, silk, board, width_mm, height_mm, require_equal=False):
    same_grid(copper, opening, silk, board)
    exposed = copper & opening
    overlap = exposed & silk
    outside = None if board is None else (copper | opening | silk) & ~board
    checks = {'copper_opening_equal': bool(np.array_equal(copper, opening)),
              'exposed_copper_silk_overlap_pixels': int(overlap.sum()),
              'silk_touching_exposed_copper_8_neighbors': int((exposed & neighbors(silk)).sum()),
              'opening_without_copper_pixels': int((opening & ~copper).sum()),
              'outside_solid_board_pixels': None if outside is None else int(outside.sum())}
    errors = []
    if overlap.any(): errors.append('Exposed copper and silk overlap')
    if outside is not None and outside.any(): errors.append('A layer enters a cutout or leaves the solid board')
    if require_equal and not checks['copper_opening_equal']: errors.append('Specified 1:1 copper/opening contract fails')
    return {'scope': 'Raster checks only; no minimum-width, full-clearance, CAD, Gerber or factory approval.',
            'coordinates': 'Common full-board canvas; x right, y down. BBoxes are pixel-edge geometry, NOT EDA property values.',
            'status': 'raster_errors' if errors else 'raster_checks_passed', 'errors': errors, 'checks': checks,
            'pixel_pitch_mm': [width_mm / copper.shape[1], height_mm / copper.shape[0]],
            'layers': {k: mask_info(v, width_mm, height_mm) for k, v in [('copper', copper), ('opening', opening), ('silk', silk), ('exposed_gold', exposed)]},
            'gold_fraction_bbox': float(exposed.mean()),
            'gold_fraction_solid_board': None if board is None or not board.any() else float((exposed & board).sum() / board.sum())}


def transfer(copper, opening, silk, roi, direction, protected=None):
    same_grid(copper, opening, silk, roi, protected)
    if not np.array_equal(copper, opening):
        raise ValueError('Transfer tool only supports an explicitly 1:1 copper/opening pair; preserve other mask policies separately')
    if np.any(copper & silk): raise ValueError('Existing overlap must be resolved explicitly before transfer')
    moved = (copper if direction == 'copper-to-silk' else silk) & roi
    if protected is not None and np.any(moved & protected):
        raise ValueError('Requested transfer intersects a protected region')
    c, s = copper.copy(), silk.copy()
    if direction == 'copper-to-silk': c[moved] = False; s[moved] = True
    else: s[moved] = False; c[moved] = True
    result = {'direction': direction, 'moved_pixels': int(moved.sum()),
              'merged_ink_difference_pixels': int(((c | s) ^ (copper | silk)).sum()),
              'material_changes_outside_roi': int((((c ^ copper) | (s ^ silk)) & ~roi).sum()),
              'overlap_pixels': int((c & s).sum())}
    assert result['merged_ink_difference_pixels'] == result['material_changes_outside_roi'] == result['overlap_pixels'] == 0
    return c, s, moved, result


def compare(before_c, before_s, after_c, after_s, allowed=None, protected=None):
    same_grid(before_c, before_s, after_c, after_s, allowed, protected)
    changed = (before_c ^ after_c) | (before_s ^ after_s)
    return {'changed_material_pixels': int(changed.sum()),
            'merged_ink_difference_pixels': int(((before_c | before_s) ^ (after_c | after_s)).sum()),
            'changed_outside_allowed_pixels': None if allowed is None else int((changed & ~allowed).sum()),
            'changed_protected_pixels': None if protected is None else int((changed & protected).sum())}


def pack(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    if output == root or root in output.parents: raise ValueError('Put archive outside its staging directory')
    if not root.is_dir(): raise ValueError('Missing staging directory')
    files = []
    for p in sorted(root.rglob('*')):
        if '.git' in p.parts or '__pycache__' in p.parts: continue
        if p.is_symlink(): raise ValueError(f'Do not package symlinks: {p}')
        if p.is_file(): files.append(p)
    if not files: raise ValueError('Empty staging directory')
    reserved = 'MANIFEST.sha256.json'
    if (root / reserved).exists(): raise ValueError(f'{reserved} is generated inside the archive; remove it from staging')
    manifest = {p.relative_to(root).as_posix(): {'bytes': p.stat().st_size, 'sha256': digest(p)} for p in files}
    new_path(output)
    with output.open('xb') as handle:
        with zipfile.ZipFile(handle, 'w', zipfile.ZIP_DEFLATED) as z:
            for p in files: z.write(p, root.name + '/' + p.relative_to(root).as_posix())
            z.writestr(root.name + '/' + reserved, json.dumps(manifest, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(output) as z:
        if z.testzip() is not None: raise ValueError('Archive CRC failed')
        for name, item in manifest.items():
            if hashlib.sha256(z.read(root.name + '/' + name)).hexdigest() != item['sha256']:
                raise ValueError(f'Archive hash mismatch: {name}')
    return {'archive': str(output), 'files': len(files), 'sha256': digest(output), 'crc_and_hashes_verified': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('binarize', help='Explicit grayscale threshold; alpha flattened on white')
    p.add_argument('input'); p.add_argument('output'); p.add_argument('--threshold', type=int, required=True)
    p.add_argument('--invert', action='store_true')
    p = sub.add_parser('split', help='Partition a reviewed binary ink mask by a visually approved gold ROI')
    p.add_argument('--ink', required=True); p.add_argument('--gold-roi', required=True)
    p.add_argument('--remainder', choices=['silk'], required=True, help='Explicitly assign every other ink pixel to silk')
    p.add_argument('--out-dir', required=True)
    p = sub.add_parser('audit')
    for n in ['copper', 'opening', 'silk']: p.add_argument('--' + n, required=True)
    p.add_argument('--board'); p.add_argument('--width-mm', type=positive, required=True); p.add_argument('--height-mm', type=positive, required=True)
    p.add_argument('--require-equal-opening', action='store_true'); p.add_argument('--output', required=True)
    p = sub.add_parser('transfer')
    for n in ['copper', 'opening', 'silk', 'roi']: p.add_argument('--' + n, required=True)
    p.add_argument('--direction', choices=['copper-to-silk', 'silk-to-copper'], required=True)
    p.add_argument('--protected'); p.add_argument('--out-dir', required=True)
    p = sub.add_parser('compare')
    for n in ['before-copper', 'before-silk', 'after-copper', 'after-silk']: p.add_argument('--' + n, required=True)
    p.add_argument('--allowed'); p.add_argument('--protected'); p.add_argument('--output', required=True)
    p = sub.add_parser('dfm', help='Morphological DFM preflight audit for both PCB sides (includes JLCPCB 20% ENIG check)')
    for n in ['front-copper', 'front-opening', 'front-silk', 'back-copper', 'back-opening', 'back-silk']:
        p.add_argument('--' + n, required=True)
    p.add_argument('--board')
    p.add_argument('--edge-ignore-mask', help='Optional binary mask of intentional PTH pads to exclude from edge clearance')
    p.add_argument('--width-mm', type=positive, required=True)
    p.add_argument('--height-mm', type=positive, required=True)
    p.add_argument('--max-gold-pct', type=positive, default=20.0)
    p.add_argument('--min-cu-mm', type=positive, default=0.127)
    p.add_argument('--min-silk-mm', type=positive, default=0.153)
    p.add_argument('--min-bridge-mm', type=positive, default=0.18)
    p.add_argument('--min-silk-open-mm', type=positive, default=0.15)
    p.add_argument('--min-cu-edge-mm', type=positive, default=0.30)
    p.add_argument('--output', required=True)
    p = sub.add_parser('preview', help='Engineering palette composite; never a manufacturing layer')
    for n in ['copper', 'opening', 'silk', 'board', 'output']: p.add_argument('--' + n, required=True)
    p.add_argument('--other-copper', help='Optional opposite-side copper mask for translucent FR-4 detection')
    p.add_argument('--other-opening', help='Optional opposite-side mask opening for translucent FR-4 detection')
    p.add_argument('--board-color', default='#111410'); p.add_argument('--gold-color', default='#d8b86e'); p.add_argument('--silk-color', default='#ffffff')
    p.add_argument('--masked-copper-color', default='#1c211b', help='Subtle relief tone for black-masked copper without opening')
    p.add_argument('--fr4-color', default='#4d462b', help='Bare FR-4 color (opening without copper); set warm orange for backlight simulation')
    p.add_argument('--back-readable', action='store_true', help='Mirror the complete preview, including holes; never alter production masks')
    p = sub.add_parser('pack'); p.add_argument('root'); p.add_argument('output')
    args = parser.parse_args()
    if args.cmd == 'binarize':
        if not 1 <= args.threshold <= 255: raise ValueError('Threshold must be 1..255')
        im = Image.open(args.input).convert('RGBA')
        gray = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im).convert('L')
        a = np.asarray(gray) < args.threshold
        save_mask(args.output, ~a if args.invert else a)
        result = {'input_sha256': digest(args.input), 'threshold': args.threshold, 'invert': args.invert, 'output': args.output}
    elif args.cmd == 'split':
        ink, roi = load_mask(args.ink), load_mask(args.gold_roi); same_grid(ink, roi)
        dst = Path(args.out_dir)
        if dst.exists(): raise FileExistsError('Choose a new output revision directory')
        copper, silk = ink & roi, ink & ~roi
        for n, m in [('COPPER', copper), ('MASK_OPEN', copper), ('SILK', silk)]: save_mask(dst / (n + '.png'), m)
        result = {'ink_sha256': digest(args.ink), 'gold_roi_sha256': digest(args.gold_roi),
                  'merged_ink_difference_pixels': int(((copper | silk) ^ ink).sum()),
                  'semantic_classification_verified': False, 'note': 'ROI ownership needs visual review; no shape or character recognition is performed.'}
        write_json(dst / 'split_check.json', result)
    elif args.cmd == 'audit':
        result = audit(load_mask(args.copper), load_mask(args.opening), load_mask(args.silk), load_mask(args.board) if args.board else None,
                       args.width_mm, args.height_mm, args.require_equal_opening)
        result['inputs_sha256'] = {k: digest(getattr(args, k)) for k in ['copper', 'opening', 'silk']}
        write_json(args.output, result)
        if result['errors']: print(json.dumps(result, ensure_ascii=False)); return 2
    elif args.cmd == 'transfer':
        dst = Path(args.out_dir)
        if dst.exists(): raise FileExistsError('Choose a new output revision directory')
        c, s, moved, result = transfer(*[load_mask(getattr(args, k)) for k in ['copper', 'opening', 'silk', 'roi']],
                                       args.direction, load_mask(args.protected) if args.protected else None)
        for n, a in [('COPPER', c), ('MASK_OPEN', c), ('SILK', s), ('TRANSFERRED_REVIEW', moved)]: save_mask(dst / (n + '.png'), a)
        result['inputs_sha256'] = {k: digest(getattr(args, k)) for k in ['copper', 'opening', 'silk', 'roi']}
        write_json(dst / 'transfer_check.json', result)
    elif args.cmd == 'compare':
        result = compare(*[load_mask(getattr(args, k)) for k in ['before_copper', 'before_silk', 'after_copper', 'after_silk']],
                         load_mask(args.allowed) if args.allowed else None, load_mask(args.protected) if args.protected else None)
        write_json(args.output, result)
        if (result['changed_outside_allowed_pixels'] or 0) + (result['changed_protected_pixels'] or 0): print(json.dumps(result)); return 2
    elif args.cmd == 'dfm':
        result = dfm_board_audit(
            load_mask(args.front_copper), load_mask(args.front_opening), load_mask(args.front_silk),
            load_mask(args.back_copper), load_mask(args.back_opening), load_mask(args.back_silk),
            load_mask(args.board) if args.board else None,
            args.width_mm, args.height_mm,
            max_gold_pct=args.max_gold_pct, min_cu_mm=args.min_cu_mm, min_silk_mm=args.min_silk_mm,
            min_bridge_mm=args.min_bridge_mm, min_silk_open_mm=args.min_silk_open_mm,
            min_cu_edge_mm=args.min_cu_edge_mm,
            edge_ignore_mask=load_mask(args.edge_ignore_mask) if args.edge_ignore_mask else None,
        )
        write_json(args.output, result)
    elif args.cmd == 'preview':
        c, o, s, b = [load_mask(getattr(args, k)) for k in ['copper', 'opening', 'silk', 'board']]; same_grid(c, o, s, b)
        oc = load_mask(args.other_copper) if args.other_copper else None
        oo = load_mask(args.other_opening) if args.other_opening else None
        same_grid(c, oc, oo)
        def color(value): return Image.new('RGB', (1, 1), value).getpixel((0, 0))
        rgb = np.full((*c.shape, 3), [230, 228, 222], dtype='uint8')
        rgb[b] = color(args.board_color)
        rgb[c & ~o & b] = color(args.masked_copper_color)
        fr4_mask = o & ~c & b
        if oc is not None and oo is not None:
            fr4_mask = fr4_mask & oo & ~oc
        rgb[fr4_mask] = color(args.fr4_color)
        rgb[c & o & b] = color(args.gold_color)
        rgb[s & b] = color(args.silk_color)
        if args.back_readable: rgb = rgb[:, ::-1]
        Image.fromarray(rgb).save(new_path(args.output)); result = {'preview': args.output, 'production_layer': False}
    else: result = pack(args.root, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2)); return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except (ValueError, FileExistsError, OSError) as e: print(f'ERROR: {e}', file=sys.stderr); sys.exit(2)
