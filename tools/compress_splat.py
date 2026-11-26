#!/usr/bin/env python3
"""Compress a 3DGS .ply into PlayCanvas 'compressed.ply' (16 B/splat, no SH).
Usage: compress_splat.py input.ply output.compressed.ply [max_splats] [meta.json]
Keeps all bright (neon) splats, then the most visible others (opacity x footprint), up to max_splats (default 3M)."""
import sys, json, numpy as np

SH_C0 = 0.28209479177387814

def read_header(path):
    props, n = [], 0
    with open(path, 'rb') as f:
        assert f.readline().strip() == b'ply'
        while True:
            l = f.readline().decode('ascii', 'replace').strip()
            if l.startswith('element vertex'): n = int(l.split()[2])
            elif l.startswith('property'):
                t, name = l.split()[1:3]; props.append((name, t))
            elif l == 'end_header': return n, props, f.tell()

def main():
    src, dst = sys.argv[1], sys.argv[2]
    cap = int(sys.argv[3]) if len(sys.argv) > 3 else 3_000_000
    meta_path = sys.argv[4] if len(sys.argv) > 4 else None
    n, props, off = read_header(src)
    tmap = {'float': '<f4', 'double': '<f8', 'uchar': 'u1', 'int': '<i4', 'uint': '<u4'}
    dt = np.dtype([(p, tmap[t]) for p, t in props])
    v = np.memmap(src, dtype=dt, mode='r', offset=off, shape=(n,))
    col = lambda k: np.asarray(v[k], dtype=np.float32)

    op = col('opacity'); alpha = 1 / (1 + np.exp(-op))
    s = np.stack([col(f'scale_{i}') for i in range(3)], 1)
    x = np.stack([col(c) for c in 'xyz'], 1)
    ok = np.isfinite(x).all(1) & np.isfinite(s).all(1) & np.isfinite(op) & (alpha > 1/255)
    score = np.where(ok, alpha * np.exp(np.clip(s.sum(1), -60, 30) * (2/3)), -1)
    # Neon tubes are many tiny, bright, fairly opaque splats: a footprint-based score drops them.
    # Always keep them by ranking them above everything else.
    rgb0 = np.stack([col(f'f_dc_{i}') for i in range(3)], 1) * SH_C0 + 0.5
    bright = ok & (rgb0.max(1) > 0.75) & (alpha > 0.2)
    score = np.where(bright, 1e9 + alpha, score)
    print('bright splats protected:', int(bright.sum()), file=sys.stderr)
    del rgb0
    k = min(cap, int(ok.sum()))
    idx = np.argpartition(-score, k - 1)[:k] if k < n else np.nonzero(ok)[0]
    del score

    p = x[idx]
    lo, hi = np.percentile(p, 1, 0), np.percentile(p, 99, 0)
    q = (np.clip((p - lo) / np.maximum(hi - lo, 1e-6), 0, 1) * 1023).astype(np.uint64)
    def spread(a):
        a = (a | (a << 16)) & 0x030000FF; a = (a | (a << 8)) & 0x0300F00F
        a = (a | (a << 4)) & 0x030C30C3; a = (a | (a << 2)) & 0x09249249; return a
    morton = spread(q[:, 0]) | (spread(q[:, 1]) << 1) | (spread(q[:, 2]) << 2)
    idx = idx[np.argsort(morton, kind='stable')]

    p = x[idx]; sc = s[idx]; a = alpha[idx]
    rot = np.stack([col(f'rot_{i}')[idx] for i in range(4)], 1)
    rgb = np.stack([col(f'f_dc_{i}')[idx] for i in range(3)], 1) * SH_C0 + 0.5
    del x, s
    m = len(idx); nc = (m + 255) // 256; pad = nc * 256 - m
    padf = lambda arr: np.concatenate([arr, np.repeat(arr[-1:], pad, 0)]) if pad else arr
    P, S, C = (padf(t).reshape(nc, 256, 3) for t in (p, sc, rgb))

    def unorm(val, bits):
        t = (1 << bits) - 1
        return np.clip(np.floor(val * t + 0.5), 0, t).astype(np.uint32)
    def norm(val, mn, mx):
        d = mx - mn
        r = np.where(d[:, None, :] < 1e-5, 0, (val - mn[:, None, :]) / np.where(d < 1e-5, 1, d)[:, None, :])
        return np.clip(r, 0, 1)
    pmin, pmax = P.min(1), P.max(1)
    smin, smax = np.clip(S.min(1), -20, 20), np.clip(S.max(1), -20, 20)
    cmin, cmax = C.min(1), C.max(1)
    def p111011(t):
        return (unorm(t[..., 0], 11) << 21) | (unorm(t[..., 1], 10) << 11) | unorm(t[..., 2], 11)
    pos = p111011(norm(P, pmin, pmax)).reshape(-1)[:m]
    scl = p111011(norm(S, smin, smax)).reshape(-1)[:m]
    cn = norm(C, cmin, cmax).reshape(-1, 3)[:m]
    color = (unorm(cn[:, 0], 8) << 24) | (unorm(cn[:, 1], 8) << 16) | (unorm(cn[:, 2], 8) << 8) | unorm(a, 8)

    rot /= np.maximum(np.linalg.norm(rot, axis=1, keepdims=True), 1e-12)
    largest = np.argmax(np.abs(rot), 1)
    sign = np.where(rot[np.arange(m), largest] < 0, -1.0, 1.0).astype(np.float32)
    rot *= sign[:, None]
    packed = largest.astype(np.uint32)
    nrm = np.sqrt(2) * 0.5
    for j in range(3):  # the three non-largest components, ascending order
        comp_idx = np.where(j < largest, j, j + 1)
        packed = (packed << 10) | unorm(rot[np.arange(m), comp_idx] * nrm + 0.5, 10)

    chunks = np.concatenate([pmin, pmax, smin, smax, cmin, cmax], 1).astype('<f4')
    names = ['min_x','min_y','min_z','max_x','max_y','max_z','min_scale_x','min_scale_y','min_scale_z',
             'max_scale_x','max_scale_y','max_scale_z','min_r','min_g','min_b','max_r','max_g','max_b']
    hdr = ['ply', 'format binary_little_endian 1.0', f'element chunk {nc}'] + [f'property float {k}' for k in names] + \
          [f'element vertex {m}'] + [f'property uint packed_{k}' for k in ('position','rotation','scale','color')] + ['end_header']
    verts = np.stack([pos, packed, scl, color], 1).astype('<u4')
    with open(dst, 'wb') as f:
        f.write(('\n'.join(hdr) + '\n').encode()); f.write(chunks.tobytes()); f.write(verts.tobytes())

    # framing hints for the viewer (dense core of the scene)
    w = a > 0.5
    core = p[w] if w.sum() > 1000 else p
    center = np.median(core, 0)
    radius = float(np.percentile(np.linalg.norm(core - center, axis=1), 80))
    # 'focus': where the neon is (bright, opaque splats), so the viewer can aim at the sign itself
    b = (rgb.max(1) > 0.75) & (a > 0.5)
    bp = p[b] if b.sum() > 500 else core
    focus = np.median(bp, 0)
    focus_r = float(np.percentile(np.linalg.norm(bp - focus, axis=1), 85))
    meta = dict(source=src.split('/')[-1], splats_in=int(n), splats_out=int(m),
                center=[round(float(c), 4) for c in center], radius=round(radius, 4),
                focus=[round(float(c), 4) for c in focus], focus_radius=round(focus_r, 4))
    print(json.dumps(meta))
    if meta_path: json.dump(meta, open(meta_path, 'w'), indent=1)

if __name__ == '__main__': main()
