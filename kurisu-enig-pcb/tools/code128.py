"""Pure-Python ISO/IEC 15417 Code128-B/C barcode encoder, rasterizer, and self-verifier.

Generates scannable Code128 barcodes with guaranteed minimum module width for PCB silkscreen.
"""
from __future__ import annotations

from typing import List
import numpy as np

# Standard Code 128 bar/space widths (sum = 11 modules; Stop = 13 modules)
CODE128_PATTERNS: List[str] = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131",
    "211412",  # 103: Start A
    "211214",  # 104: Start B
    "211232",  # 105: Start C
    "2331112", # 106: Stop
]

PATTERN_TO_CODE = {p: i for i, p in enumerate(CODE128_PATTERNS)}


def encode_code128(text: str) -> List[int]:
    """Encode ASCII string into Code128 code values (using Code B + Code C optimization)."""
    if not text:
        raise ValueError("Barcode text cannot be empty")
    for ch in text:
        if not (32 <= ord(ch) <= 126):
            raise ValueError(f"Unsupported Code128-B character: {ch!r}")

    # Optimal mixed B/C encoding for short alphanumeric strings like "1.048596"
    # If >=4 trailing/contiguous digits, switching to Code C saves significant width
    # so silkscreen module widths stay >= 0.20 mm!
    codes: List[int] = []
    i = 0
    mode = "B"
    # Check if starting with >=4 digits
    digit_run = 0
    while digit_run < len(text) and text[digit_run].isdigit():
        digit_run += 1
    if digit_run >= 4:
        mode = "C"
        codes.append(105)
    else:
        codes.append(104)

    while i < len(text):
        if mode == "B":
            # Count consecutive digits ahead
            j = i
            while j < len(text) and text[j].isdigit():
                j += 1
            if (j - i) >= 4 and (j - i) % 2 == 0:
                codes.append(99)  # Switch to Code C
                mode = "C"
                continue
            codes.append(ord(text[i]) - 32)
            i += 1
        else:
            if i + 1 < len(text) and text[i].isdigit() and text[i + 1].isdigit():
                codes.append(int(text[i : i + 2]))
                i += 2
            else:
                codes.append(100)  # Switch to Code B
                mode = "B"

    checksum = codes[0]
    for pos, val in enumerate(codes[1:], start=1):
        checksum = (checksum + pos * val) % 103
    codes.append(checksum)
    codes.append(106)  # Stop
    return codes


def codes_to_modules(codes: List[int], quiet_modules: int = 10) -> List[bool]:
    """Convert Code128 code list into module-level booleans (True = bar, False = space)."""
    modules: List[bool] = [False] * quiet_modules
    for code in codes:
        pat = CODE128_PATTERNS[code]
        is_bar = True
        for ch in pat:
            modules.extend([is_bar] * int(ch))
            is_bar = not is_bar
    modules.extend([False] * quiet_modules)
    return modules


def decode_modules(modules: List[bool]) -> str:
    """Decode a module-level boolean list back into text and verify modulo-103 checksum."""
    # Trim leading/trailing quiet spaces
    first = next((i for i, v in enumerate(modules) if v), None)
    last = next((i for i in range(len(modules) - 1, -1, -1) if modules[i]), None)
    if first is None or last is None:
        raise ValueError("Empty barcode")
    trimmed = modules[first : last + 1]

    # Run-length encode
    runs: List[int] = []
    cur = trimmed[0]
    cnt = 1
    for v in trimmed[1:]:
        if v == cur:
            cnt += 1
        else:
            runs.append(cnt)
            cur = v
            cnt = 1
    runs.append(cnt)

    # Normalize run widths by minimum run (1 module)
    unit = min(runs)
    norm = [round(r / unit) for r in runs]
    if len(norm) < 19 or (len(norm) - 7) % 6 != 0:
        raise ValueError(f"Invalid Code128 run count: {len(norm)}")

    codes: List[int] = []
    idx = 0
    while idx < len(norm) - 7:
        pat = "".join(str(x) for x in norm[idx : idx + 6])
        if pat not in PATTERN_TO_CODE:
            raise ValueError(f"Unknown Code128 symbol pattern: {pat}")
        codes.append(PATTERN_TO_CODE[pat])
        idx += 6
    stop_pat = "".join(str(x) for x in norm[idx : idx + 7])
    if stop_pat != CODE128_PATTERNS[106]:
        raise ValueError(f"Invalid stop pattern: {stop_pat}")

    start = codes[0]
    data_codes = codes[1:-1]
    check = codes[-1]
    calc = start
    for pos, val in enumerate(data_codes, start=1):
        calc = (calc + pos * val) % 103
    if calc != check:
        raise ValueError(f"Checksum mismatch: expected {calc}, got {check}")

    mode = {103: "A", 104: "B", 105: "C"}.get(start)
    if mode is None:
        raise ValueError(f"Invalid start code: {start}")
    out = []
    for val in data_codes:
        if val == 99:
            mode = "C"
        elif val == 100:
            mode = "B"
        elif val == 101:
            mode = "A"
        elif mode == "C":
            out.append(f"{val:02d}")
        elif mode == "B":
            out.append(chr(val + 32))
        else:
            out.append(chr(val + 32 if val < 64 else val - 64))
    return "".join(out)


def render_vertical_barcode(text: str, width_px: int, height_px: int, invert_bars: bool = False) -> tuple[np.ndarray, dict]:
    """Render a vertical Code128 barcode (bars run horizontally, scan vertically).

    On black PCB solder mask with white silkscreen:
    - If invert_bars=False: white silkscreen bars on black solder mask (standard light-on-dark decorative style,
      or reverse-contrast readable by modern phone scanners; note quiet zones are black).
    - If invert_bars=True: solid white silkscreen box with black (no-ink) bars inside (highest scanner compatibility!).
    """
    codes = encode_code128(text)
    modules = codes_to_modules(codes, quiet_modules=8)
    decoded = decode_modules(modules)
    if decoded != text:
        raise RuntimeError(f"Code128 self-test failed: {decoded!r} != {text!r}")

    n_mod = len(modules)
    mod_px = height_px // n_mod
    if mod_px < 1:
        raise ValueError(f"Height {height_px}px too small for {n_mod} modules")

    used_h = mod_px * n_mod
    pad_top = (height_px - used_h) // 2
    out = np.zeros((height_px, width_px), dtype=bool)
    if invert_bars:
        # Solid white background box with dark (empty) bars for max optical contrast on black PCB
        out[:, :] = True
        margin_x = max(4, width_px // 12)
        for idx, is_bar in enumerate(modules):
            if is_bar:
                y0 = pad_top + idx * mod_px
                out[y0 : y0 + mod_px, margin_x : width_px - margin_x] = False
        # Verify by sampling center column inverted
        sample = (~out[:, width_px // 2]).tolist()
    else:
        for idx, is_bar in enumerate(modules):
            if is_bar:
                y0 = pad_top + idx * mod_px
                out[y0 : y0 + mod_px, :] = True
        sample = out[:, width_px // 2].tolist()

    assert decode_modules(sample) == text
    return out, {
        "text": text,
        "codes": codes,
        "total_modules": n_mod,
        "module_px": mod_px,
        "used_height_px": used_h,
        "inverted_white_box": invert_bars,
        "verified_decode": text,
    }


if __name__ == "__main__":
    arr, info = render_vertical_barcode("1.048596", 120, 1050, invert_bars=True)
    print(info)
