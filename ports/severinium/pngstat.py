"""Tiny pure-Python PNG reader for screenshot sanity checks.

No Pillow required. Decodes enough of the format to report size, distinct
colors, the dominant color's share, and mean luminance — enough to assert
"this screenshot is not a blank shell" in CI without human eyes.

Supports the subset Severin's headless screenshots use: 8-bit depth,
color types 0/2/3/4/6, non-interlaced.
"""
import os, struct, zlib


def size(path):
    """Cheap: read just the IHDR -> (width, height)."""
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"not a PNG: {path}")
    w, h = struct.unpack(">II", head[16:24])
    return w, h


def load(path):
    """Decode a PNG -> (width, height, channels, raw bytes).

    Channels is 3 (RGB) or 4 (RGBA); gray/palette inputs are expanded.
    """
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"not a PNG: {path}")
    ihdr = None
    idat = bytearray()
    plte = None
    pos = 8
    while pos + 8 <= len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos:pos + 8])
        body = raw[pos + 8:pos + 8 + length]
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif ctype == b"IDAT":
            idat += body
        elif ctype == b"PLTE":
            plte = body
        elif ctype == b"IEND":
            break
        pos += 12 + length
    if ihdr is None:
        raise ValueError(f"missing IHDR: {path}")
    width, height, depth, ct, _comp, _filt, interlace = ihdr
    if depth != 8 or interlace != 0:
        raise NotImplementedError(
            f"unsupported PNG (depth={depth}, interlace={interlace}): {path}")
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
    stride = width * ch
    data = bytearray(zlib.decompress(bytes(idat)))
    expected = height * (stride + 1)
    if len(data) < expected:
        raise ValueError(f"truncated PNG: {len(data)} bytes < {expected}")
    out = bytearray(height * stride)
    prev = bytearray(stride)
    src = 0
    for y in range(height):
        ftype = data[src]
        src += 1
        line = bytearray(data[src:src + stride])
        src += stride
        if ftype == 1:                                   # sub
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 0xFF
        elif ftype == 2:                                 # up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:                                 # average
            for i in range(stride):
                left = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:                                 # paeth
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                p = a + b - c
                pa = p - a if p >= a else a - p
                pb = p - b if p >= b else b - p
                pc = p - c if p >= c else c - p
                if pa <= pb and pa <= pc:
                    pr = a
                elif pb <= pc:
                    pr = b
                else:
                    pr = c
                line[i] = (line[i] + pr) & 0xFF
        elif ftype != 0:
            raise ValueError(f"bad filter type {ftype}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    # normalize to RGB(A)
    if ct in (2, 6):
        return width, height, (4 if ct == 6 else 3), out
    rgb = bytearray(width * height * 3)
    if ct == 0:                                          # grayscale
        for i in range(width * height):
            v = out[i]
            rgb[3 * i] = rgb[3 * i + 1] = rgb[3 * i + 2] = v
        return width, height, 3, rgb
    if ct == 4:                                          # gray + alpha
        rgba = bytearray(width * height * 4)
        for i in range(width * height):
            v = out[2 * i]
            rgba[4 * i] = rgba[4 * i + 1] = rgba[4 * i + 2] = v
            rgba[4 * i + 3] = out[2 * i + 1]
        return width, height, 4, rgba
    for i in range(width * height):                      # palette
        j = 3 * out[i]
        rgb[3 * i] = plte[j]
        rgb[3 * i + 1] = plte[j + 1]
        rgb[3 * i + 2] = plte[j + 2]
    return width, height, 3, rgb


def save(path, w, h, data, ch=3):
    """Write an 8-bit non-interlaced PNG (the counterpart to load())."""
    ct = {3: 2, 4: 6}[ch]
    stride = w * ch
    raw = bytearray()
    for y in range(h):
        raw.append(0)                                    # filter: none
        raw += data[y * stride:(y + 1) * stride]

    def chunk(ctype, body):
        return (struct.pack(">I", len(body)) + ctype + body
                + struct.pack(">I", zlib.crc32(ctype + body) & 0xFFFFFFFF))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ct, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(chunk(b"IEND", b""))
    return path


def crop(path, x, y, w, h, scale=1, out=None):
    """Cut a region out of a screenshot. Free: the frame is already on disk.

    A crop's value is budget, not detail: a consumer that resizes every
    input into a fixed image budget spends all of it on your region
    instead of a sliver of the full frame. `scale` only duplicates pixels
    (nearest neighbor) — it adds no detail; use it when a consumer needs a
    bigger canvas, never to read smaller text. To actually gain detail,
    re-render at a larger size (Harness.css, e.g. a font-size bump) and
    screenshot again. Out-of-range edges are clamped; a region entirely
    outside the image raises.
    """
    W, H, ch, data = load(path)
    scale = max(1, int(scale))
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(W, int(x) + int(w)), min(H, int(y) + int(h))
    cw, chh = x1 - x0, y1 - y0
    if cw <= 0 or chh <= 0:
        raise ValueError(f"empty crop ({x},{y} {w}x{h}) of {W}x{H} image")
    src_stride = W * ch
    ow, oh = cw * scale, chh * scale
    out_data = bytearray(ow * oh * ch)
    if scale == 1:
        for yy in range(chh):
            i = yy * ow * ch
            j = (y0 + yy) * src_stride + x0 * ch
            out_data[i:i + cw * ch] = data[j:j + cw * ch]
    else:                                # nearest-neighbor replication
        for yy in range(oh):
            srow = (y0 + yy // scale) * src_stride + x0 * ch
            drow = yy * ow * ch
            for xx in range(ow):
                si = srow + (xx // scale) * ch
                di = drow + xx * ch
                out_data[di:di + ch] = data[si:si + ch]
    if out is None:
        root, _ = os.path.splitext(path)
        out = f"{root}.crop-{x0}-{y0}-{cw}x{chh}.png"
    save(out, ow, oh, out_data, ch)
    return {"path": out, "rect": [x0, y0, cw, chh], "scale": scale,
            "width": ow, "height": oh}


def stats(path):
    """-> dict(width, height, distinct_colors, top_color, top_ratio, mean_luma)."""
    w, h, ch, data = load(path)
    n = w * h
    counts = {}
    luma = 0
    if ch >= 3:
        for i in range(0, len(data), ch):
            r = data[i]
            g = data[i + 1]
            b = data[i + 2]
            c = (r << 16) | (g << 8) | b
            counts[c] = counts.get(c, 0) + 1
            luma += r * 299 + g * 587 + b * 114
    else:
        for v in data:
            c = (v << 16) | (v << 8) | v
            counts[c] = counts.get(c, 0) + 1
            luma += v * 1000
    top_c, top_n = max(counts.items(), key=lambda kv: kv[1])
    return {"width": w, "height": h, "distinct_colors": len(counts),
            "top_color": "#%06x" % top_c, "top_ratio": round(top_n / n, 4),
            "mean_luma": round(luma / (1000 * n), 1)}


def palette(path, n=8, min_share=0.0):
    """The frame's most common colors -> [(hex, share), ...] longest first."""
    w, h, ch, data = load(path)
    counts = {}
    if ch >= 3:
        for i in range(0, len(data), ch):
            c = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
            counts[c] = counts.get(c, 0) + 1
    else:
        for v in data:
            c = (v << 16) | (v << 8) | v
            counts[c] = counts.get(c, 0) + 1
    total = w * h
    out = []
    for c, k in sorted(counts.items(), key=lambda kv: -kv[1])[:n * 4]:
        share = k / total
        if share < min_share:
            break
        out.append(("#%06x" % c, round(share, 4)))
        if len(out) >= n:
            break
    return out


def color_map(path, cols=16, rows=None):
    """A coarse grid of each cell's dominant color, as text.

    Returns one line per grid row, cells as #rrggbb. This is the spatial
    counterpart to ascii_preview: where the luma ramp shows *shape*, this
    shows *what color is where* (panels, buttons, images, empty areas).
    """
    w, h, ch, data = load(path)
    rows = rows or max(1, round(cols * h / w * 0.5))
    lines = []
    for ry in range(rows):
        y0, y1 = ry * h // rows, max(ry + 1, (ry + 1) * h // rows)
        row = []
        for rx in range(cols):
            x0, x1 = rx * w // cols, max(rx + 1, (rx + 1) * w // cols)
            counts = {}
            for y in range(y0, y1):
                base = y * w
                for x in range(x0, x1):
                    i = (base + x) * ch
                    c = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2]
                    counts[c] = counts.get(c, 0) + 1
            top = max(counts.items(), key=lambda kv: kv[1])[0]
            row.append("#%06x" % top)
        lines.append(" ".join(row))
    return "\n".join(lines)


def diff(path_a, path_b, tol=0, cols=48):
    """Compare two screenshots of the same viewport.

    This is the "I changed the DOM — what actually moved?" tool. Returns a
    dict with the changed-pixel count/ratio, the bounding box of all change,
    a coarse ascii map of change density, and the top from->to color pairs
    (quantized to 4 bits/channel so antialiasing doesn't explode the list).
    """
    wa, ha, cha, da = load(path_a)
    wb, hb, chb, db = load(path_b)
    if (wa, ha) != (wb, hb):
        raise ValueError(f"size mismatch: {wa}x{ha} vs {wb}x{hb}")
    ch = min(cha, chb)
    stride = wa * ch
    n = wa * ha
    changed = 0
    min_x, min_y, max_x, max_y = wa, ha, -1, -1
    pairs = {}
    cw = max(1, -(-wa // cols))
    ch_h = max(1, -(-ha // cw))
    grid = [0] * (cw * ch_h)
    for y in range(ha):
        ra = da[y * stride:(y + 1) * stride]
        rb = db[y * stride:(y + 1) * stride]
        if ra == rb:                       # fast path: identical row
            continue
        for x in range(wa):
            i = (y * wa + x) * ch
            pa = (da[i] << 16) | (da[i + 1] << 8) | da[i + 2]
            pb = (db[i] << 16) | (db[i + 1] << 8) | db[i + 2]
            d = (abs(da[i] - db[i]) + abs(da[i + 1] - db[i + 1])
                 + abs(da[i + 2] - db[i + 2])) if ch >= 3 else abs(da[i] - db[i])
            if d <= tol:
                continue
            changed += 1
            if x < min_x: min_x = x
            if x > max_x: max_x = x
            if y < min_y: min_y = y
            if y > max_y: max_y = y
            grid[(y // ch_h) * cw + x // cw] += 1
            qa = ((pa >> 20) << 8) | (((pa >> 12) & 0xF) << 4) | ((pa >> 4) & 0xF)
            qb = ((pb >> 20) << 8) | (((pb >> 12) & 0xF) << 4) | ((pb >> 4) & 0xF)
            if qa != qb:
                k = (qa, qb)
                pairs[k] = pairs.get(k, 0) + 1
    if changed == 0:
        return {"changed": 0, "ratio": 0.0, "bbox": None, "map": "",
                "pairs": []}
    ramp = " .:-=+*#%@"
    lines = []
    cell_area = cw * ch_h
    for gy in range(ch_h):
        line = []
        for gx in range(cw):
            d = grid[gy * cw + gx] / cell_area
            line.append(ramp[min(9, int(d * 10))])
        lines.append("".join(line))
    def deq(q):
        return "#%06x" % (((q >> 8 & 0xF) * 17) << 16
                          | ((q >> 4 & 0xF) * 17) << 8
                          | (q & 0xF) * 17)
    top_pairs = [{"from": deq(a), "to": deq(b), "n": k}
                 for (a, b), k in sorted(pairs.items(), key=lambda kv: -kv[1])[:8]]
    return {"changed": changed, "ratio": round(changed / n, 4),
            "bbox": [min_x, min_y, max_x - min_x + 1, max_y - min_y + 1],
            "map": "\n".join(lines), "pairs": top_pairs}


def ascii_preview(path, cols=72, rows=None):
    """Coarse luminance art — enough to tell a modal from a blank shell."""
    w, h, ch, data = load(path)
    rows = rows or max(1, round(h / w * cols * 0.5))
    ramp = " .:-=+*#%@"
    lines = []
    for ry in range(rows):
        y = min(h - 1, (2 * ry + 1) * h // (2 * rows))
        row = []
        for rx in range(cols):
            x = min(w - 1, (2 * rx + 1) * w // (2 * cols))
            i = (y * w + x) * ch
            l = (data[i] * 299 + data[i + 1] * 587 + data[i + 2] * 114) // 1000
            row.append(ramp[min(9, l * 10 // 256)])
        lines.append("".join(row))
    return "\n".join(lines)
