"""Compact pure-Python QR Code generator (Byte mode, ECC Level L, versions 1-6).

Outputs crisp, scannable inline SVG with zero external dependencies.
Supports payloads up to 134 UTF-8 bytes.
"""

# (version, total_data_codewords, ec_codewords_per_block, alignment_centers)
_VERSIONS = [
    (1, 19, 7, ()),
    (2, 34, 10, (6, 18)),
    (3, 55, 15, (6, 22)),
    (4, 80, 20, (6, 26)),
    (5, 108, 26, (6, 30)),
    (6, 136, 18, (6, 34)),  # Version 6-L uses 2 blocks of 68 data + 18 EC each
]

# Precompute GF(256) log/antilog tables with primitive polynomial 0x11d
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    g = [1]
    for i in range(degree):
        ng = [0] * (len(g) + 1)
        root = _EXP[i]
        for j, coef in enumerate(g):
            ng[j] ^= coef
            ng[j + 1] ^= _gf_mul(coef, root)
        g = ng
    return g


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        factor = buf[i]
        if factor != 0:
            for j in range(1, len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], factor)
    return buf[len(data):]


def _choose_version(byte_len: int):
    # Byte mode header (4 bits) + length (8 bits) + data + terminator (<=4 bits)
    needed_codewords = (4 + 8 + byte_len * 8 + 7) // 8
    for spec in _VERSIONS:
        if spec[1] >= needed_codewords:
            return spec
    raise ValueError(f"QR payload too long ({byte_len} bytes; max 134)")


def _encode_data(payload: bytes, total_data: int) -> list[int]:
    bits = []

    def push(val: int, count: int):
        for i in range(count - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)          # Byte mode
    push(len(payload), 8)    # Character count (versions 1-9)
    for b in payload:
        push(b, 8)
    capacity = total_data * 8
    push(0, min(4, capacity - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    out = []
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i:i + 8]:
            byte = (byte << 1) | b
        out.append(byte)
    pad = (0xEC, 0x11)
    idx = 0
    while len(out) < total_data:
        out.append(pad[idx & 1])
        idx += 1
    return out


def _interleave(data: list[int], version: int, ec_len: int) -> list[int]:
    if version == 6:
        blocks = [data[:68], data[68:]]
    else:
        blocks = [data]
    ec_blocks = [_rs_remainder(b, ec_len) for b in blocks]
    result = []
    max_d = max(len(b) for b in blocks)
    for i in range(max_d):
        for b in blocks:
            if i < len(b):
                result.append(b[i])
    for i in range(ec_len):
        for e in ec_blocks:
            result.append(e[i])
    return result


def _bch_format(mask: int) -> int:
    # ECC Level L = 0b01
    data = (0b01 << 3) | mask
    rem = data << 10
    gen = 0b10100110111
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= gen << i
    return ((data << 10) | rem) ^ 0b101010000010010


def _build_base_matrix(version: int, align: tuple[int, ...]):
    size = 17 + 4 * version
    mat = [[False] * size for _ in range(size)]
    used = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool):
        mat[r][c] = val
        used[r][c] = True

    def finder(top: int, left: int):
        for r in range(-1, 8):
            for c in range(-1, 8):
                rr, cc = top + r, left + c
                if 0 <= rr < size and 0 <= cc < size:
                    dark = (
                        (0 <= r <= 6 and (c in (0, 6)))
                        or (0 <= c <= 6 and (r in (0, 6)))
                        or (2 <= r <= 4 and 2 <= c <= 4)
                    )
                    set_func(rr, cc, dark)

    finder(0, 0)
    finder(0, size - 7)
    finder(size - 7, 0)

    # Alignment patterns
    for r in align:
        for c in align:
            if (r < 9 and c < 9) or (r < 9 and c >= size - 8) or (r >= size - 8 and c < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) in (0, 2)
                    set_func(r + dr, c + dc, dark)

    # Timing patterns
    for i in range(8, size - 8):
        val = (i % 2) == 0
        set_func(6, i, val)
        set_func(i, 6, val)

    # Dark module
    set_func(4 * version + 9, 8, True)

    # Reserve format info areas
    for i in range(9):
        used[8][i] = True
        used[i][8] = True
    for i in range(8):
        used[8][size - 1 - i] = True
    for i in range(7):
        used[size - 1 - i][8] = True

    return mat, used


def _place_data(mat, used, codewords: list[int]):
    size = len(mat)
    bits = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bits.append((cw >> i) & 1)
    idx = 0
    up = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not used[r][c]:
                    mat[r][c] = bool(bits[idx]) if idx < len(bits) else False
                    idx += 1
        up = not up
        col -= 2


def _mask_fn(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return (r // 2 + c // 3) % 2 == 0
    if mask == 5:
        return ((r * c) % 2 + (r * c) % 3) == 0
    if mask == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _apply_format(mat, mask: int):
    size = len(mat)
    fmt = _bch_format(mask)
    for i in range(15):
        bit = bool((fmt >> i) & 1)
        if i < 6:
            mat[i][8] = bit
        elif i < 8:
            mat[i + 1][8] = bit
        else:
            mat[size - 15 + i][8] = bit
        if i < 8:
            mat[8][size - 1 - i] = bit
        elif i < 9:
            mat[8][15 - i] = bit
        else:
            mat[8][14 - i] = bit


def _penalty(mat) -> int:
    size = len(mat)
    score = 0
    # Rule 1: consecutive runs >= 5
    for r in range(size):
        run = 1
        for c in range(1, size):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    for c in range(size):
        run = 1
        for r in range(1, size):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    # Rule 2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                score += 3
    # Rule 3: finder-like patterns
    p1 = (True, False, True, True, True, False, True, False, False, False, False)
    p2 = (False, False, False, False, True, False, True, True, True, False, True)
    for r in range(size):
        row = tuple(mat[r])
        for c in range(size - 10):
            seg = row[c:c + 11]
            if seg == p1 or seg == p2:
                score += 40
    for c in range(size):
        col = tuple(mat[r][c] for r in range(size))
        for r in range(size - 10):
            seg = col[r:r + 11]
            if seg == p1 or seg == p2:
                score += 40
    # Rule 4: dark ratio
    dark = sum(sum(1 for cell in row if cell) for row in mat)
    pct = (dark * 100) / (size * size)
    score += int(abs(pct - 50) // 5) * 10
    return score


def encode_matrix(text: str) -> list[list[bool]]:
    payload = text.encode("utf-8")
    version, total_data, ec_len, align = _choose_version(len(payload))
    data_cw = _encode_data(payload, total_data)
    full_cw = _interleave(data_cw, version, ec_len)
    base, used = _build_base_matrix(version, align)
    _place_data(base, used, full_cw)
    size = len(base)

    best_mat = None
    best_score = None
    for mask in range(8):
        cand = [row[:] for row in base]
        for r in range(size):
            for c in range(size):
                if not used[r][c] and _mask_fn(mask, r, c):
                    cand[r][c] = not cand[r][c]
        _apply_format(cand, mask)
        sc = _penalty(cand)
        if best_score is None or sc < best_score:
            best_score = sc
            best_mat = cand
    return best_mat


def qr_svg(text: str, box: int = 200, quiet: int = 3, color: str = "#163824") -> str:
    mat = encode_matrix(text)
    size = len(mat)
    total = size + quiet * 2
    rects = []
    for r, row in enumerate(mat):
        c = 0
        while c < size:
            if row[c]:
                start = c
                while c < size and row[c]:
                    c += 1
                rects.append(
                    f'<rect x="{start + quiet}" y="{r + quiet}" width="{c - start}" height="1"/>'
                )
            else:
                c += 1
    body = "".join(rects)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'width="{box}" height="{box}" shape-rendering="crispEdges" role="img" '
        f'aria-label="QR code">'
        f'<rect width="{total}" height="{total}" fill="#ffffff"/>'
        f'<g fill="{color}">{body}</g></svg>'
    )
