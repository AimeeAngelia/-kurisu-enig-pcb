"""Exact pixel-edge SVG conversion, generalized from export_svg.cjs.
Keeps islands/holes and only removes collinear vertices. No smoothing or area filter.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from pcb_art import load_mask, new_path, write_json, positive, digest


def contours(bits):
    h, w = bits.shape; stride = w + 1; edges = {}
    upper = np.zeros_like(bits); upper[1:] = bits[:-1]
    right = np.zeros_like(bits); right[:, :-1] = bits[:, 1:]
    lower = np.zeros_like(bits); lower[:-1] = bits[1:]
    left = np.zeros_like(bits); left[:, 1:] = bits[:, :-1]
    for boundary, dx, dy, direction in [(bits & ~upper, 0, 0, 0), (bits & ~right, 1, 0, 1),
                                        (bits & ~lower, 1, 1, 2), (bits & ~left, 0, 1, 3)]:
        for y, x in zip(*np.where(boundary)):
            key = (int(y) + dy) * stride + int(x) + dx
            edges.setdefault(key, []).append(direction)
    count = sum(map(len, edges.values())); loops = []; steps = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    while edges:
        start = next(iter(edges)); key = start; previous = -1; p = []; visited = 0
        while True:
            x, y = key % stride, key // stride; p.append((x, y)); choices = edges.get(key)
            if not choices: raise ValueError('Open pixel-edge contour')
            preference = [(previous + 1) % 4, previous, (previous + 3) % 4, (previous + 2) % 4] if previous >= 0 else choices
            d = next(v for v in preference if v in choices); choices.remove(d)
            if not choices: del edges[key]
            key = (y + steps[d][1]) * stride + x + steps[d][0]; previous = d; visited += 1
            if visited > count: raise ValueError('Contour did not close')
            if key == start: break
        q = []
        for i, b in enumerate(p):
            a, c = p[i - 1], p[(i + 1) % len(p)]
            if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]): q.append(b)
        loops.append(q)
    return loops


def export(mask, width_mm, height_mm):
    rings = contours(mask); h, w = mask.shape
    d = ''.join('M' + 'L'.join(f'{x} {y}' for x, y in p) + 'Z' for p in rings)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_mm}mm" height="{height_mm}mm" viewBox="0 0 {w} {h}"><path d="{d}" fill="black" fill-rule="evenodd"/></svg>\n'
    return svg, {'canvas_px': [w, h], 'contours': len(rings), 'vertices': sum(map(len, rings)),
                 'simplification': 'Collinear vertices only; no small-feature removal', 'external_renderer_verified': False}


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('input'); p.add_argument('output')
    p.add_argument('--width-mm', type=positive, required=True); p.add_argument('--height-mm', type=positive, required=True)
    p.add_argument('--report'); a = p.parse_args()
    svg, info = export(load_mask(a.input), a.width_mm, a.height_mm)
    new_path(a.output).write_text(svg, encoding='utf8'); info['source_sha256'] = digest(a.input)
    if a.report: write_json(a.report, info)
    print(json.dumps(info, indent=2))


if __name__ == '__main__':
    try: main()
    except (ValueError, OSError) as e: print(f'ERROR: {e}', file=sys.stderr); sys.exit(2)
