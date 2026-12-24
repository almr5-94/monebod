#!/usr/bin/env python3
"""The round painted tree: one curve per generation, names along the boughs, painted bark and leaves.
   round_tree.py plan.json out.svg report.json     (studio.mjs writes the plan and calls this; needs numpy and Pillow)
Everything is laid out on a sheet about 1500 x 1100 units and scaled to the real size at the end."""
import base64, html, json, math, os, random, subprocess, sys, zlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__)); P = json.load(open(sys.argv[1], encoding='utf-8')); ART = P['art']; T_ = P['theme']; NODE = os.environ.get('NODE', 'node')
z = min(P['mm'][0] / 1500, P['mm'][1] / 1100); W, H = round(P['mm'][0] / z), round(P['mm'][1] / z); Q = P.get('q') or min(6, max(2.5, z * 6))
EDGE, BAND, RIM, DROP = 48, 34, 14, math.radians(25); rnd = random.Random(7); pr = np.random.default_rng(3); rtl = P['rtl']; GOLD = T_['gold']
hexa = lambda c: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)); e = lambda v: f'{v:.2f}'.rstrip('0').rstrip('.')

# ---- letters
RAQM = features.check('raqm'); FACE = ImageFont.truetype(P['font']['bold'], 200, layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC); _c = {}
def ink(s):
    "width, top and bottom of a word about its baseline, in ems"
    if s not in _c:
        arab = any('\u0600' <= c <= '\u06ff' for c in s); b = FACE.getbbox(s or ' ', anchor='ls', **({'direction': 'rtl' if arab else 'ltr'} if RAQM else {})); _c[s] = ((b[2] - b[0]) / 200 * (1 if RAQM or not arab else .85), b[1] / 200, b[3] / 200)
    return _c[s]
class Node: pass
X = []
for i, d in enumerate(P['nodes']):
    n = Node(); n.i = i; n.id = d['id']; n.lines = [(s, r) for s, r in d['lines']]; n.fill, n.stroke, n.gen, n.att = d['fill'], d['stroke'], d['gen'], [Node() for _ in d['att']]; n.par = d['par']; n.kids = []; n.quiet = d.get('quiet'); X.append(n)
    for a, q in zip(n.att, d['att']): a.id, a.lines, a.fill, a.stroke, a.gen, a.att, a.host = q['id'], [(s, r) for s, r in q['lines']], q['fill'], q['stroke'], d['gen'], [], n
    for q in (n, *n.att): q.em = max(ink(s)[0] * r for s, r in q.lines); q.em += .45 * any(len(s) > 11 and (' ' in s or '\u00a0' in s) for s, _ in q.lines); q.high = (.98 if n.quiet else 1.12) + sum(r * 1.0 for _, r in q.lines[1:])
CH = [X[i] for i in P['chain']]; onchain = set(P['chain'])
for n in X:
    if n.i not in onchain and n.par is not None and n.par >= 0 and n.par not in onchain: X[n.par].kids.append(n)
tops = [n for n in X if n.i not in onchain and (n.par is None or n.par < 0 or n.par in onchain)]
def levels(): 
    out = [tops]
    while True:
        nx = [k for n in out[-1] for k in n.kids]
        if not nx: return out
        out.append(nx)
def wrapt(t): return t if t > -1.8 else t + 2 * math.pi
def roomy(v):
    "those without children go where the fan leaves most room"
    a = [n for n in v if n.kids]; b = [n for n in v if not n.kids]
    if not a or not b: return v
    t = [sum(wrapt(float(polar(U[UP][j], 1)[2])) for j, q in enumerate(LV[UP]) if top_of(q) is n) / max(1, sum(top_of(q) is n for q in LV[UP])) for n in a]; t = [math.pi / 2 if n.size > .4 * ALL else v for n, v in zip(a, t)]; edge = [math.pi + .1, *t, -.1]; g = max(range(len(a) + 1), key=lambda i: edge[i] - edge[i + 1]); return a[:g] + b + a[g:]
def top_of(q):
    while q.par is not None and q.par >= 0 and q.par not in onchain: q = X[q.par]
    return q
def weigh():
    for L in reversed(levels()):
        for n in L: n.size = 1 + sum(k.size for k in n.kids)
weigh(); ALL = sum(n.size for n in tops) + len(CH)

# ---- the curve of the crown
free = H - 2 * EDGE; ax = W / 2 - EDGE - 6; down = 302 if H <= 1100 else 302 + min(260, (H - 1100) * .3); ay = min(free - down - 6, ax * 1.9); low_ = (math.sin(DROP) / (down - 8)) ** 2 - (math.cos(DROP) / ax) ** 2; by = min(ax, 690 if H <= 1100 else 1e9, math.sin(DROP) / low_ ** .5 if low_ > 0 else 1e9); cx, cy = W / 2, H - EDGE - down
th = np.linspace(math.pi + DROP, -DROP, 6001); c_, s_ = np.cos(th), np.sin(th); R = np.where(s_ >= 0, ((np.abs(c_) / ax) ** 4 + (np.abs(s_) / ay) ** 4) ** -.25, ((c_ / ax) ** 2 + (s_ / by) ** 2) ** -.5); S = np.concatenate([[0], np.cumsum((R[1:] + R[:-1]) / 2 * (th[0] - th[-1]) / 6000)]); ST = S[-1]; A0 = float(R.min())
def polar(u, f): t = np.interp(u, S, th); r = np.interp(u, S, R) * f; return cx + r * np.cos(t), cy - r * np.sin(t), t
LV = levels(); K = len(LV); slots = [sum(1 + len(n.att) for n in L) for L in LV]
lead_ = sum(bool(n.kids) for n in LV[0]); UP = 2 if K > 2 and slots[0] <= 4 and slots[1] <= 8 else 1 if K > 1 and (slots[0] <= 6 or lead_ <= 3 and slots[0] <= 14) else 0; wideup = [1 if not L else max(max([n.em + 1, *((a.em + 1) * .66 for a in n.att)]) for n in L) for L in LV]
RU, SU = [76, 158], [17, 15.5]
for k in range(UP): SU[k] = min(SU[k], [105, 100][k] / wideup[k]) if wideup[k] else SU[k]
MID = [66, 138, 206][UP]
fam = .16; lead = [max(max(q.high for q in (n, *n.att)) for n in L) + .04 for L in LV]; em = [float(np.percentile([q.em for n in L for q in (n, *n.att)], 96)) for L in LV]
def shape(s, weights):
    "font, plate length and place of every curve for a common letter size s"
    font = {k: s * grown.get(k, 1) for k in range(UP, K)}; room = A0 - RIM - MID; ln = {k: (em[k] + .95) * font[k] for k in font}; gaps = room - sum(ln.values()); q = sum(weights[k] for k in font); f0, f1, full, gap = {}, {}, {}, {}; r = A0 - RIM
    for k in range(K - 1, UP - 1, -1):
        gap[k] = gaps * weights[k] / q; f1[k] = r / A0; f0[k] = (r - ln[k]) / A0; r -= ln[k] + gap[k]
        w = font[k] * lead[k] / max(f0[k], .02); fams = len({n.par for n in LV[k]}) - 1; full[k] = w * (slots[k] + fam * fams) / ST
    return font, ln, f0, f1, gap, full, gaps / len(font)
even = {k: 1. for k in range(UP, K)}; grown = {}
def fits(s): f = shape(s, even); return max(f[5].values()) <= .89 and f[6] >= min(34, 60 * 5 / (K - UP) * .7) and min(f[2].values()) > .03
lo, hi = .3, 22.
for _ in range(40): m = (lo + hi) / 2; lo, hi = (m, hi) if fits(m) else (lo, m)
size = lo
def spread(keep):
    "curves with room to spare get larger letters, the inner ones first, as long as the boughs keep enough length"
    grown.clear(); grown.update({k: 1. for k in even}); least = max(34, shape(size, even)[6] * keep); open_ = set(even)
    while open_:
        k = min(open_, key=lambda k: (round(grown[k] * (1 + .12 * (k - UP)), 3), k)); was = grown[k]; grown[k] = was * 1.04; f = shape(size, even)
        if f[5][k] > .84 or f[6] < least or min(f[2].values()) < .03 or f[0][k] > (17 if K - UP > 2 else 24) or grown[k] > 2.6: grown[k] = was; open_.discard(k)
def airy_(sh): return float(np.clip(.84 / max(sh[5].values()), 1, 3.5))
def arrange(sh, evals, seeds):
    font, ln, f0 = sh[:3]; st = airy_(sh); order = [n for L in LV for n in L]; ix = {n.i: j for j, n in enumerate(order)}; msg = dict(T=ST, fam=fam, par=[ix.get(n.par, -1) if n.par is not None else -1 for n in order], m=[1 + len(n.att) for n in order], first=UP, w=[0] * UP + [st * font[k] * lead[k] / f0[k] for k in range(UP, K)], f0=[0] * UP + [f0[k] for k in range(UP, K)], evals=evals)
    run = lambda sd: json.loads(subprocess.run([NODE, HERE + '/round_order.mjs'], input=json.dumps({**msg, 'seed': sd}), capture_output=True, text=True, check=True).stdout)
    keep = os.environ.get('ROUND_ORDER'); keep = keep and f"{keep}.{zlib.crc32(json.dumps(msg).encode())}"
    if keep and os.path.exists(keep): best = json.load(open(keep)); return [setattr(n, 'kids', [order[j] for j in v]) for n, v in zip(order, best['kids'])]
    with ThreadPoolExecutor(min(6, os.cpu_count() or 2)) as p: best = min(p.map(run, range(1, seeds + 1)), key=lambda r: r['cost'])
    if keep: json.dump(best, open(keep, 'w'))
    for n, v in zip(order, best['kids']): n.kids = [order[j] for j in v]
def pack(sh, it=60):
    font, ln, f0 = sh[:3]; st = airy_(sh); off, U = {}, {}
    for k in range(UP, K):
        w = st * font[k] * lead[k] / f0[k]; x = 0.; o = []
        for j, n in enumerate(LV[k]):
            if j and n.par != LV[k][j - 1].par: x += fam * w
            m = (1 + len(n.att)) * w; o.append(x + m / 2); x += m
        off[k] = np.array(o); U[k] = off[k] + (ST - x) / 2; off[k, 'max'] = max(0, ST - x)
    at = {k: {n.i: j for j, n in enumerate(LV[k])} for k in U}
    for _ in range(it):
        for k in [*range(K - 1, UP - 1, -1), *range(UP, K)]:
            B = []; o = off[k]
            for j, n in enumerate(LV[k]):
                a = b = 0.
                if k > UP: a += U[k - 1][at[k - 1][n.par]]; b += 1
                if n.kids: a += U[k + 1][at[k + 1][n.kids[0].i]] + U[k + 1][at[k + 1][n.kids[-1].i]]; b += 2
                if not b: a, b = U[k][j] * .2, .2
                B.append([a - o[j] * b, b, 1])
                while len(B) > 1 and B[-2][0] / B[-2][1] > B[-1][0] / B[-1][1]: q = B.pop(); B[-1] = [B[-1][0] + q[0], B[-1][1] + q[1], B[-1][2] + q[2]]
            U[k] = np.clip(np.concatenate([[q[0] / q[1]] * q[2] for q in B]), 0, off[k, 'max']) + o
    return U, {k: max(abs(U[k][at[k][n.i]] - U[k - 1][at[k - 1][n.par]]) for n in LV[k]) * f0[k] for k in range(UP + 1, K)}
ev = 0 if P['order'] != 'fit' else int(min(30000, 1.2e7 / len(X)))
def settle():
    "place everyone, giving the longest gaps to the generations whose boughs travel furthest sideways"
    global LV
    LV = levels(); U, runs = pack(shape(size, even)); mean = np.mean(list(runs.values())) if runs else 1; wt = {k: float(np.clip(.55 + .5 * runs.get(k, mean) / max(mean, 1e-6), .6, 1.7)) for k in even}; sh = shape(size, wt)
    if max(sh[5].values()) > .97: sh = shape(size, even)
    U, runs = pack(sh); return sh, U, max([runs[k] / max(sh[4][k], 1) for k in runs] or [0])
if ev: arrange(shape(size, even), ev, 6)
for go, keep in enumerate((.66, .8, .92, 1, 1, 1, 1)):
    if go > 3: size *= .94
    spread(keep) if keep < 1 else grown.clear(); sh, U, steep = settle()
    if steep < 4: break
if ev:
    was = [(n, n.kids) for n in X]; before = (sh, U, steep); arrange(sh, ev, 6); sh, U, steep = settle()
    if steep > before[2]:
        for n, v in was: n.kids = v
        LV = levels(); sh, U, steep = before
FONT, LEN, F0, F1, GAP, FULL, _ = sh
if UP: tops[:] = roomy(tops); LV = levels(); U, _ = pack(sh)

# ---- where every name goes
N = []
def put(q, x, y, a, t, s, k, hl=None): q.x, q.y, q.a, q.t, q.s, q.k = float(x), float(y), a, t, s, k; q.hh = s * q.high / 2; q.hl = max((q.em + .95) * s / 2 - .6, hl or 0); N.append(q)
for k in range(UP, K):
    L, w = LV[k], FONT[k] * lead[k] / F0[k]; seq = []
    for n, u in zip(L, U[k]):
        m = 1 + len(n.att); us = [u + (j - (m - 1) / 2) * w for j in range(m)]; us = us[::-1] if rtl else us
        for q, v in zip((n, *n.att), us): q.u = v
        seq += sorted((n, *n.att), key=lambda q: q.u)
    for j, q in enumerate(seq):
        room = min([abs(q.u - seq[b].u) for b in (j - 1, j + 1) if 0 <= b < len(seq)] or [ST / 4]) * F0[k]; reach = LEN[k] + GAP[k] * (.35 if k < K - 2 else 0); own = q.high + .04; g = (room / own) if room < FONT[k] * lead[k] * 1.18 else room - FONT[k] * lead[k] * .7
        q.s = min(max(FONT[k], min(FONT[k] * 1.22, g / (1 if room < FONT[k] * lead[k] * 1.18 else own))), max(reach, LEN[k]) / (q.em + .95))
    for a, b in zip(seq, seq[1:]):
        have = abs(a.u - b.u) * F0[k]
        if (a.s * a.high + b.s * b.high) / 2 + .02 * FONT[k] > have: m = max(min(FONT[k], a.s, b.s), have / (max(a.high, b.high) + .04)); a.s, b.s = min(a.s, m), min(b.s, m)
    for q in seq: x, y, t = polar(q.u, (F0[k] + F1[k]) / 2); put(q, x, y, (-math.degrees(t) + 90) % 180 - 90, float(t), q.s, k, LEN[k] / 2 - .6); rr = float(np.interp(q.u, S, R)); mid = (F0[k] + F1[k]) / 2; q.fa, q.fb = mid - (q.hl - 1.5) / rr, mid + (q.hl - 1.5) / rr
def group(n, x, y, s, k, side=0):
    "a name lying flat, with husband or wife beside it"
    put(n, x, y, 0, math.atan2(cy - y, x - cx), s, k); edge = {1: x + n.hl, -1: x - n.hl}; d = -1 if rtl else 1
    for a in n.att: r = s * (.72 if len(n.att) < 3 else .55); wd = (a.em + .95) * r; put(a, edge[d] + d * (wd / 2 + 1.5), y, 0, n.t, r, k); edge[d] += d * (wd + 2.5); d = d if side else d
def below(n, x, y, s, k=-1):
    "the wives of the person in the middle stand on the trunk under the name, two to a line when there are many"
    put(n, x, y, 0, math.pi / 2, s, k); free = (hi_ if len(CH) > 2 else cy + down * .42 if len(CH) > 1 else lo_) - 20 * HU_[0] * .62 - (y + n.hh); rows = 1 if len(n.att) < 2 else 2; per = math.ceil(len(n.att) / rows); r = min(s * .62, (free / rows - 2) / max(a.high for a in n.att)); ls = [n.att[i:i + per] for i in range(0, len(n.att), per)]; r = min([r] + [118 / (sum(a.em + .95 for a in l) + .4 * len(l)) for l in ls]); h = max(a.high for a in n.att) * r + 2.5; yy = y + n.hh + 3 + h / 2
    for l in ls:
        w = [(a.em + .95) * r + 2.5 for a in l]; e_ = x - sum(w) / 2
        for a, v in zip(l[::-1] if rtl else l, w[::-1] if rtl else w): put(a, e_ + v / 2, yy, 0, math.pi / 2, r, k); e_ += v
        yy += h
def pile(n, x, y, s, k):
    "near the trunk the wives stand under their husband, so sons keep their large letters"
    put(n, x, y, 0, math.atan2(cy - y, x - cx), s, k); yy = y + n.hh + 2
    for a in n.att: r = s * (.66 if len(n.att) < 3 else .52); h = a.high * r; put(a, x, yy + h / 2, 0, n.t, r, k); yy += h + 2
HU_ = [1.]
pairs = lambda: any(n.att for k in range(UP) for n in LV[k])
base = cy + down - 80; hi_, lo_ = cy + 72, base - 26; step = (lo_ - hi_) / max(1, len(CH) - 2) if len(CH) > 2 else 60
def box(n, p=0): a = math.radians(n.a); c, s = math.cos(a), math.sin(a); h, l = n.hh + p, n.hl + p; return [(n.x + u * l * c - v * h * s, n.y + u * l * s + v * h * c) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
def clash(A, C, slack=.9):
    for V in (A, C):
        for j in (0, 1):
            ex, ey = V[j + 1][0] - V[j][0], V[j + 1][1] - V[j][1]; l = math.hypot(ex, ey) or 1; p = [(x * ex + y * ey) / l for x, y in A]; q = [(x * ex + y * ey) / l for x, y in C]
            if max(p) < min(q) + slack or max(q) < min(p) + slack: return False
    return True
outer_ = len(N)
def heart(HU):
    del N[outer_:]; HU_[0] = HU
    for j, n in enumerate(CH):
        last = j == len(CH) - 1; (below if last and n.att and len(n.att) <= 6 else lambda *a: group(*a, -1))(n, cx, cy if last else lo_ - j * step if len(CH) > 2 else cy + down * .42, HU * min(25 if last else 18, 99 if last else step / 1.05 / (n.high + .6), 230 / (n.em + .95)))
    for k in range(UP - 1, -1, -1):
        free_ = [n for n in LV[k] if pairs() and not n.kids and not n.att]; L = [n for n in LV[k] if n not in free_]; r, sg = RU[k], SU[k] * HU; [put(n, cx - r, cy - r, 0, 2.3, SU[k] * min(1, HU * 1.15), k) for n in free_]; want = [(sum(wrapt(j.t) * j.size ** 2 for j in n.kids) / sum(j.size ** 2 for j in n.kids) if n.kids else None) for n in L]
        for j, v in enumerate(want):
            if v is None: l = [w for w in want[:j] if w is not None]; h = [w for w in want[j + 1:] if w is not None]; want[j] = (l[-1] + h[0]) / 2 if l and h else (l[-1] - .5 if l else h[0] + .5 if h else math.pi / 2)
        for j, n in enumerate(L):     # boughs climb: nobody sits lower than the father, and a leading branch goes straight up
            f = byi.get(n.par) if k else None; lift = min(.8, (.95 * RU[k - 1] * .8 if f else r * .34) / r); lo_t = math.asin(lift); want[j] = min(max(want[j], lo_t), math.pi - lo_t)
            if n.size > .4 * ALL and abs(want[j] - math.pi / 2) < .6: want[j] = math.pi / 2
        half = [max([(n.em + .95) * sg, *((a.em + .95) * sg * .66 for a in n.att)]) / 2 for n in L]; t = list(want); tall = max([n.high * sg + sum(a.high * sg * .66 + 2 for a in n.att) for n in L] or [0])
        for _ in range(4000):
            ok = True
            for j in range(len(t) - 1):
                if abs(r * (math.cos(t[j]) - math.cos(t[j + 1]))) < half[j] + half[j + 1] + 5 and abs(r * (math.sin(t[j]) - math.sin(t[j + 1]))) < tall + 6: t[j] += .004; t[j + 1] -= .004; ok = False
            if ok: break
        for n, v, h in zip(L, t, half): pile(n, cx + r * math.cos(v), cy - r * math.sin(v), sg, k)
byi = {n.i: n for n in X}; HU = 1.
for _ in range(24):
    heart(HU); C = [n for n in N[outer_:] if not (pairs() and not getattr(n, 'host', None) and 0 <= n.k < UP and not n.kids and not n.att)]; B_ = [box(n) for n in C]
    if not any(clash(B_[i], B_[j], .3) for i in range(len(C)) for j in range(i)): break
    HU *= .95

if P.get('measure'):     # only the sizes are wanted, for the question about the sheet
    hs = sorted(n.s * .7 * z for n in N); json.dump(dict(min=round(hs[int(len(hs) * .02)], 2), median=round(hs[len(hs) // 2], 2)), open(sys.argv[3], 'w')); sys.exit()

# ---- wood: every bough starts inside its father's, sons part company in stages, and all of it is one fused surface
S0 = 88 * min(1, (ALL / 200) ** .15); slim = {}; wide = lambda n: max(1.0, min(S0 * (n.size / ALL) ** .58, slim.get(n.i, 1e9))); B = []; field = np.random.default_rng(11)
def bez(p0, d0, p1, d1, n=60):
    t = np.linspace(0, 1, n)[:, None]; a, b, c, d = map(np.array, (p0, (p0[0] + d0[0], p0[1] + d0[1]), (p1[0] - d1[0], p1[1] - d1[1]), p1)); return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
foot = lambda n: np.array(polar(n.u, n.fa + .01)[:2]) if n.k >= UP else np.array([n.x, n.y])
for k in range(UP, K):     # neighbours who both have children keep a gap between their boughs, so it stays clear whose children follow
    L = [n for n in LV[k] if n.kids]; P_ = [foot(n) for n in L]
    for a, b, p, q in zip(L, L[1:], P_, P_[1:]):
        d = float(np.hypot(*(p - q))) * .62
        for n in (a, b): slim[n.i] = min(slim.get(n.i, 1e9), max(2.2, d))
WV = [(field.uniform(-1, 1), field.uniform(-1, 1), field.uniform(38, 95), field.uniform(0, 6.3), field.uniform(0, 6.3)) for _ in range(9)]
def sway(L):
    "a gentle drift that depends only on the place, so boughs lying together bend together"
    dx = sum(np.sin((L[:, 0] * a + L[:, 1] * b) / (math.hypot(a, b) + .1) / l * 6.283 + p) for a, b, l, p, _ in WV); dy = sum(np.sin((L[:, 0] * a + L[:, 1] * b) / (math.hypot(a, b) + .1) / l * 6.283 + q) for a, b, l, _, q in WV); return np.stack([dx, dy], 1) / 3
NS = 80; sg_ = np.linspace(0, 1, NS)
def tuck():
    "someone without children, near the trunk, sits in a clear place on a twig of his own"
    line = lambda n, f: (np.linspace((f.x, f.y) if f is not None else (cx, cy + 30), foot(n), 16), wide(n) / 2, n, f); seg = [line(n, byi[n.par] if k else None) for k in range(min(UP + 1, K)) for n in LV[k] if n.kids or k == UP]; seg.append((np.linspace((cx, cy), (cx, base), 16), S0 / 2, None, None))
    for k in range(UP):
        for n in LV[k]:
            if n.kids or n.att: continue
            f = byi[n.par] if k else None; s0 = np.array((f.x, f.y) if f is not None else (cx, cy + 14)); best = None
            for mult in (1, 1.1, 1.2, 1.3, 1.45, 1.6):
                for deg in range(-4, 186, 4):
                    t = math.radians(deg); x, y = cx + RU[k] * mult * math.cos(t), cy - RU[k] * mult * math.sin(t); c = (mult - 1) * 9
                    c += sum(40 for o in N if o is not n and abs(o.x - x) < o.hl + n.hl + 4 and abs(o.y - y) < o.hh + n.hh + 4 and not o.a) + sum(40 for o in N if o.a and math.hypot(o.x - x, o.y - y) < n.hl + o.hh + 6)
                    own = np.linspace(s0, (x, y), 14)
                    for P_, h, q, g in seg:
                        gx, gy = np.maximum(np.abs(P_[:, 0] - x) - n.hl, 0), np.maximum(np.abs(P_[:, 1] - y) - n.hh, 0); c += 3 * (np.hypot(gx, gy) < h + 5).sum()
                        if q is not None and g is not f: c += 5 * (np.hypot(*(P_[:, None] - own[None, 3:]).transpose(2, 0, 1)).min() < h + 1)
                    c += math.hypot(x - s0[0], y - s0[1]) * .012
                    if best is None or c < best[0]: best = (c, x, y, t)
            _, n.x, n.y, n.t = best
if UP: tuck()
def smooth(a, m):
    p = np.concatenate([2 * a[:1] - a[m:0:-1], a, 2 * a[-1:] - a[-2:-m - 2:-1]]); ker = np.hanning(2 * m + 3)[1:-1]; ker /= ker.sum(); return np.stack([np.convolve(p[:, i], ker, 'valid') for i in range(a.shape[1])], 1)
def family(kids, start, W0, drift):
    "kids: people in order; start(n): the straightforward curve to each; W0: width of the bough they leave"
    if not kids: return
    C = np.stack([start(n) for n in kids]); w = np.array([wide(n) for n in kids]); sz = np.array([n.size for n in kids], float); out = C.copy(); wd = np.repeat(w[:, None], NS, 1)
    bough = []
    def part(ix, s0):
        c = (C[ix] * (sz[ix] ** .7)[:, None, None]).sum(0) / (sz[ix] ** .7).sum(); T = np.gradient(c, axis=0); T /= np.hypot(*T.T)[:, None] + 1e-9; nrm = np.stack([-T[:, 1], T[:, 0]], 1); full = min(W0, S0 * (sz[ix].sum() / ALL) ** .58); cum = np.cumsum(w[ix]) - w[ix] / 2 - w[ix].sum() / 2; fit = min(1, max(0, full - w[ix].min()) / max(1e-6, w[ix].sum() - w[ix].min())); side = np.sign(((C[ix[-1]] - C[ix[0]]) * nrm).sum()) or 1
        for q, i in enumerate(ix):
            if len(ix) == 1: out[i][s0:] = C[i][s0:]; continue
            out[i][s0:] = (c + nrm * (cum[q] * fit * side))[s0:]
        if len(ix) == 1: return
        gaps = [abs(sz[ix[:j]].sum() - sz[ix[j:]].sum()) / sz[ix].sum() - .55 * np.hypot(*(foot(kids[ix[j]]) - foot(kids[ix[j - 1]]))) / (np.hypot(*(foot(kids[ix[-1]]) - foot(kids[ix[0]]))) + 1e-6) * len(ix) ** .5 + rnd.random() * .15 for j in range(1, len(ix))]; j = 1 + int(np.argmin(gaps)); deep = math.ceil(math.log2(len(ix))); s1 = s0 + int((NS * .68 - s0) / (deep + .35) * rnd.uniform(.55, 1.05)) if s0 else int(NS * rnd.uniform(.10, .2) / max(1, deep * .6)); s1 = max(s0 + 1, s1); e_ = min(NS - 1, s1 + 7); seg = smooth(c, 11)[s0:e_ + 1]; en = np.sin(math.pi * sg_[s0:e_ + 1]) ** .8; w_a = full if not s0 else full * 1.12; bough.append((seg + sway(seg) * (en * drift)[:, None], np.linspace(w_a, full * .86, len(seg)), full, 'group')); part(ix[:j], s1); part(ix[j:], s1)
    part(np.arange(len(kids)), 0)
    if len(kids) > 1: B.extend((L, np.minimum(W_, W0 * .97), w_, k) for L, W_, w_, k in bough if len(L) > 3)
    for i, n in enumerate(kids):
        L = smooth(out[i], 11); en = np.sin(math.pi * np.clip(sg_, 0, 1)) ** .8; L = L + sway(L) * (en * drift)[:, None]; w0 = min(W0 * .96, w[i] * (1.35 if len(kids) > 1 else 1.12)); W_ = w0 + (w[i] - w0) * sg_ ** .7
        if n.k >= UP and n.kids: x, y, _ = polar(np.full(14, n.u), np.linspace(n.fa + .012, n.fb + .004, 14)); L = np.vstack([L, np.stack([x, y], 1)]); W_ = np.concatenate([W_, np.full(14, w[i])])
        B.append((L, W_, float(w[i]), n.id))
def upright(p, x, y, d, back):
    "curves that leave an upright name: out of the bough below it, then away to the son"
    def f(n):
        q = foot(n); s = np.array([x - math.cos(d) * back, y + math.sin(d) * back]); D = np.hypot(*(q - s)); return bez(s, (math.cos(d) * D * .42, -math.sin(d) * D * .42), q, (math.cos(n.t) * D * .3, -math.sin(n.t) * D * .3), NS)
    return f
hub = CH[-1] if CH else None; family(tops, upright(None, cx, cy, math.pi / 2, 104), S0 * .96, 2.)
for k in range(1, K):
    for p in LV[k - 1]:
        if not p.kids: continue
        if k <= UP: far = byi.get(p.par); fx, fy = (far.x, far.y) if far is not None and p.par not in onchain else (cx, cy); d = math.atan2(fy - p.y, p.x - fx) if math.hypot(p.x - fx, p.y - fy) > 1 else math.pi / 2; family(p.kids, upright(p, p.x, p.y, d, min(22 + .5 * wide(p), .8 * math.hypot(p.x - fx, p.y - fy))), wide(p), 2.6); continue
        def out_(n, p=p): f = np.linspace(p.fa + .004, n.fa + .012, NS); g = np.clip((f - p.fb) / max(n.fa - p.fb, .01), 0, 1); x, y, _ = polar(p.u + (n.u - p.u) * (.55 * g + .45 * g * g * (3 - 2 * g)), f); return np.stack([x, y], 1)
        family(p.kids, out_, wide(p), min(3.2, GAP[k] * .045))
yb = np.linspace(base, cy - 72, 70); body = np.stack([cx + 6.5 * np.sin(np.linspace(.4, 5.6, 70)) * np.linspace(1, .3, 70), yb], 1); g_ = np.linspace(0, 1, 70); B.append((body, S0 * (.90 + .16 * (1 - g_) ** 2 + .42 * np.exp(-g_ * 7)), S0 * .9, 'trunk'))
for o_, tw_, w_ in ((-.36, .16, .36), (-.12, -.2, .42), (.16, .17, .4), (.37, -.13, .34)): B.append((np.stack([cx + S0 * (o_ * (1.25 - .3 * g_) + tw_ * np.sin(g_ * 3.0)), np.linspace(base - 1, cy - 60 - 40 * abs(o_), 70)], 1), S0 * w_ * (1.15 - .2 * g_), S0 * w_, 'rib'))
def root(x0, y0, dx, dy, w, d=0):
    e0 = np.array([x0, y0]); q = e0 + (dx, dy); L = bez(tuple(e0), (dx * .10, 40 if not d else dy * .5), tuple(q), (dx * .5, 1.5), 60); L = L + sway(L * 1.3) * (np.sin(math.pi * sg_[:60] / sg_[59]) * (2.6 + abs(dx) * .010))[:, None]; g = np.linspace(0, 1, 60); B.append((L, w * (1 - g) ** .75 + 1.1, 1., 'root'))
    if d < 2 and abs(dx) > 45: j = int(60 * rnd.uniform(.42, .6)); root(L[j, 0], L[j, 1], dx * rnd.uniform(.32, .5), rnd.uniform(5, 13) * (1 if d == 0 else -.4), w * .5, d + 1)
for sg, dx, dy, w in ((-1, 205, 4, 34), (1, 212, 3, 33), (-1, 138, 12, 30), (1, 128, 13, 31), (-1, 78, 19, 28), (1, 70, 20, 27), (1, 16, 25, 24), (-1, 24, 24, 22)): root(cx + sg * S0 * (.12 + .26 * min(1, dx / 150)), base - 52, sg * dx * S0 / 88, 52 + dy, w * S0 / 88)
art = lambda k: Image.open(ART[k]['file']).convert('RGB'); size_px = (round(W * Q), round(H * Q))
def grain(seed, long_, wide_):
    r = np.random.default_rng(seed); fy, fx = np.fft.fftfreq(2048)[:, None] * 2048, np.fft.fftfreq(2048)[None, :] * 2048; q = np.sqrt((fy / long_) ** 2 + (fx / wide_) ** 2); a = np.fft.ifft2(np.fft.fft2(r.standard_normal((2048, 2048))) * np.exp(-((q - 1) / .45) ** 2)).real; return (a / a.std()).astype(np.float32)
g1, g2, g3 = grain(1, 7, 40), grain(2, 20, 95), grain(3, 13, 120); ramp = lambda a, lo, hi: np.clip((a - lo) / (hi - lo), 0, 1) ** 1.2; GRAIN = np.clip(.95 * ramp(-g1 - .35 * g2, .55, 1.55) + .55 * ramp(-g2, .8, 1.8) + .30 * ramp(g3, .5, 1.9), 0, 1).astype(np.float32); del g1, g2, g3
GF = np.full((size_px[1], size_px[0]), -1e3, np.float32); HF = np.zeros_like(GF); TF = np.zeros((size_px[1], size_px[0]), np.float16)
def limb(L, w0, w1, key):
    "lays one bough into the surface; where it meets wood already there the two flow together"
    r = np.random.default_rng(zlib.crc32(np.round(L[-1], 1).tobytes() + key.encode())); s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(L, axis=0).T))]); T = s[-1]
    if T < .5: return
    n = int(T * Q * 1.5) + 3; t = np.linspace(0, T, n); x = np.interp(t, s, L[:, 0]); y = np.interp(t, s, L[:, 1]); w = np.interp(t, s, w0) if np.ndim(w0) else np.interp(t, [0, T], [w0, w1]); wm = float(w.max())
    if key == 't': amp = min(1.6, T * .02); x = x + amp * np.sin(t / 13 + r.random() * 6) * np.minimum(1, t / 12); y = y + amp * np.cos(t / 17 + r.random() * 6) * np.minimum(1, t / 12)
    h = w / 2 * (1 + (.05 * np.sin(t / max(14, 1.7 * wm) * 6.283 + r.random() * 6) + .035 * np.sin(t / max(6, .7 * wm) * 6.283 + r.random() * 6)))
    if key not in ('t', 'root', 'trunk', 'rib', 'group'): v = np.clip((t - (T - w[-1] * .6)) / (w[-1] * .6), 0, 1); h = h * np.sqrt(1 - v * v * .96)
    if key not in ('t', 'trunk'): v = np.clip(t / min(T * .7, w[0] * 1.5 + 2), 0, 1); h = h * (v * (2 - v)) ** .9
    if key == 'group': v = np.clip((T - t) / min(T * .3, w[-1] * .8 + 1), 0, 1); h = h * np.sin(v * math.pi / 2) ** .8
    if key in ('trunk', 'rib'): v = np.clip((T - t) / (w[-1] * 1.25), 0, 1); h = h * (v * (2 - v)) ** .9
    st = max(2, int(max(2.5, wm * .4) * Q * 1.5)); at = np.arange(n); hi, lo = np.minimum(at + st, n - 1), np.maximum(at - st, 0); tx, ty = x[hi] - x[lo], y[hi] - y[lo]; g = np.hypot(tx, ty) + 1e-9; nx, ny = -ty / g, tx / g
    hm = float(h.max()); pad = min(21., .75 * hm + .8); c = max(7, int((hm + pad) * 2 * Q * 1.5)); d = np.linspace(-hm - pad, hm + pad, c); d = d[np.argsort(-np.abs(d), kind='stable')]; XX = (x + nx * d[:, None]) * Q; YY = (y + ny * d[:, None]) * Q; ox, oy = max(0, math.floor(XX.min())), max(0, math.floor(YY.min())); X1, Y1 = min(size_px[0], math.ceil(XX.max()) + 1), min(size_px[1], math.ceil(YY.max()) + 1); pw, ph = X1 - ox, Y1 - oy
    if pw < 1 or ph < 1: return
    ix = np.clip(XX.astype(int) - ox, 0, pw - 1); iy = np.clip(YY.astype(int) - oy, 0, ph - 1); gp = np.full((ph, pw), -1e3, np.float32); hp = np.zeros((ph, pw), np.float32); tp = np.zeros((ph, pw), np.float32)
    gp[iy, ix] = h - np.abs(d)[:, None]; hp[iy, ix] = np.broadcast_to(h, XX.shape); vv = np.clip(d[:, None] / np.maximum(h, .2), -1, 1); lane = np.arcsin(vv) * max(.6, hm) ** .62 * 26 + r.random() * 2048; run = t * (15 / max(1, hm) ** .30) + r.random() * 2048; tp[iy, ix] = GRAIN[(np.broadcast_to(run, XX.shape)).astype(int) % 2048, lane.astype(int) % 2048]
    hole = gp < -900
    if hole.any() and min(ph, pw) > 2:
        for a_, b_ in ((slice(1, None), slice(None, -1)), (slice(None, -1), slice(1, None))):
            for ax_ in (0, 1): A = (a_, slice(None)) if ax_ == 0 else (slice(None), a_); C_ = (b_, slice(None)) if ax_ == 0 else (slice(None), b_); f = (gp[A] < -900) & (gp[C_] > -900); gp[A] = np.where(f, gp[C_] - .3 / Q, gp[A]); hp[A] = np.where(f, hp[C_], hp[A]); tp[A] = np.where(f, tp[C_], tp[A])
    V = (slice(oy, Y1), slice(ox, X1)); g0, h0 = GF[V], HF[V]; k = np.minimum(np.where(g0 > -900, h0, 0), hp); k = np.clip(k * np.clip(.25 + k / 40, .3, .62), .05, 21.); m = np.clip(.5 + .5 * (gp - g0) / k, 0, 1); m = np.where(gp < -900, 0, np.where(g0 < -900, 1, m)); GF[V] = np.where(gp < -900, g0, np.where(g0 < -900, gp, g0 + (gp - g0) * m + k * m * (1 - m))); HF[V] = h0 + (hp - h0) * m; TF[V] = TF[V] + (tp - TF[V]) * m
def soft(a, r):
    "a quick blur, so thick wood swells and joins without a line"
    for ax in (0, 1):
        for _ in range(2): c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in (0, 1)], 'edge'), axis=ax, dtype=np.float64); n = a.shape[ax]; a = ((np.take(c, range(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, range(n), ax)) / (2 * r + 1)).astype(np.float32)
    return a
def paint_wood():
    "light from the upper left over the fused surface, fissures drawn along the boughs, a soft ink edge"
    out = np.zeros((size_px[1], size_px[0], 4), np.uint8); D_, M_, L_ = (np.array(c, np.float32) for c in ((.235, .155, .095), (.545, .395, .255), (.865, .745, .565))); wash = np.asarray(Image.fromarray(np.random.default_rng(5).random((H // 26, W // 26)).astype(np.float32)).resize((W, H), Image.BICUBIC)); wash = Image.fromarray(wash)
    for y0 in range(0, size_px[1], 700):
        R_ = max(2, round(2.6 * Q)); M_g = 4 * R_ + 6; a, b = max(0, y0 - M_g), min(size_px[1], y0 + 700 + M_g); g, h, t = GF[a:b], HF[a:b], TF[a:b].astype(np.float32); cols = np.nonzero((g > -1).any(0))[0]
        if not len(cols): continue
        c0, c1 = max(0, cols[0] - 4), cols[-1] + 5; g, h, t = g[:, c0:c1], h[:, c0:c1], t[:, c0:c1]; al = np.clip(g * Q + .5, 0, 1); gi = np.clip(g, 0, None); q = np.minimum(gi, h); zz = np.sqrt(np.clip(q * (2 * h - q), 0, None)) + np.clip(gi - h, 0, None) * .6; strong = np.clip(h / 5, .15, 1); u = np.clip((h - 7) / 14, 0, 1) * np.clip((gi - 1.5) / 7, 0, 1); zz = zz + (soft(zz, R_) - zz) * u if u.any() else zz; zz = zz - t * np.minimum(h * .13, 1.9) * strong
        gy, gx = np.gradient(zz * Q); s_ = .72; ln = 1 / np.sqrt(1 + (gx * s_) ** 2 + (gy * s_) ** 2); lam = (gx * s_ * .50 + gy * s_ * .56 + .66) * ln; tone = np.clip(.16 + .90 * np.clip(lam, 0, 1), 0, 1); tone *= 1 - .58 * t * strong; edge = np.clip(gi / np.clip(h * .16, .22, 1.3), 0, 1); tone *= .52 + .48 * edge ** .7
        wv = np.asarray(wash.resize((size_px[0], b - a), Image.BILINEAR, box=(0, a / Q, W, min(H, b / Q))))[:, c0:c1]; tone = np.clip(tone * (.90 + .20 * wv), 0, 1)[..., None]; rgb = np.where(tone < .5, D_ + (M_ - D_) * tone * 2, M_ + (L_ - M_) * (tone * 2 - 1)); e0 = y0 - a; e1 = min(size_px[1], y0 + 700) - a; out[y0:y0 + e1 - e0, c0:c1, :3] = (rgb[e0:e1] * 255).astype(np.uint8); out[y0:y0 + e1 - e0, c0:c1, 3] = (al[e0:e1] * 255).astype(np.uint8)
    return Image.fromarray(out, 'RGBA')

# ---- title, key and generation labels, and what leaves must keep clear of
def label(s, x, y, a, size, em, hh): n = Node(); n.x, n.y, n.a, n.s, n.lines, n.hl, n.hh = float(x), float(y), a, size, [(s, 1)], (ink(s)[0] + em) * size / 2, size * hh; return n
TAG = []; KEY = []
def hits(n): b = box(n); return any(abs(n.x - o.x) < n.hl + o.hl + o.hh + n.hh and abs(n.y - o.y) < n.hl + o.hl + o.hh + n.hh and clash(b, box(o), .2) for o in N + TAG + KEY)
def inside(n): return all(EDGE < x < W - EDGE and EDGE < y < H - EDGE for x, y in box(n))
TS = 9; TITLE = ImageFont.truetype(P['font'].get('title') or P['font']['bold'], 200, layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC); arab_ = any('\u0600' <= c <= '\u06ff' for c in P['title']); GAP_ = -.13 if arab_ else 0
def heading():
    "the title sits in a panel set into the lower frame: letter size, half length, half height and the tip of its pointed ends"
    if not P['title']: return 0, 0, 0, 0, 0
    b = TITLE.getbbox(P['title'], anchor='ls', **({'direction': 'rtl' if arab_ else 'ltr'} if RAQM else {})); wd = (b[2] - b[0]) / 200 * (1 if RAQM or not arab_ else .85) + GAP_ * P['title'].count(' '); tall = (b[3] - b[1]) / 200; s = min(62, 58 / tall, min(700, W - 420) / wd); h = min(40, max(26, s * tall / 2 + 11)); l = wd * s / 2 + h * .35; return s, l, h, l + h * 1.05, -(b[1] + b[3]) / 400 * s
ts, PL, PH, tw, tb = heading(); ty = H - 54; KEY = []; items = P['legend']
if items:     # a small quiet key in a lower corner, or as near to one as the names allow
    rows = min(5, len(items)); wd = max(ink(i['label'])[0] for i in items) * TS + 30; cols = math.ceil(len(items) / rows); best = None
    def key(sd, sh):
        out = []
        for j, it in enumerate(items): n = label(it['label'], cx + sd * (W / 2 - EDGE - 20 - sh - wd * ((cols - 1 - j // rows if sd == (-1 if rtl else 1) else j // rows) + .5)), H - EDGE - 13 - (rows - 1 - j % rows) * 14, 0, TS, 0, .62); n.hl = wd / 2 - 3; n.fill, n.stroke = it['fill'], it['stroke']; out.append(n)
        return out
    for sd in ((1, -1) if rtl else (-1, 1)):
        for sh in range(0, max(1, int(W / 2 - EDGE - 20 - wd * cols - tw - 16)), 6):
            c = key(sd, sh); bad_ = sum(hits(n) for n in c)
            if best is None or bad_ < best[0]: best = (bad_, c)
            if not bad_: break
        if not best[0]: break
    KEY = best[1]
lostlabels = []
def tag(gen, spots):
    if gen <= 0: return
    for x, y, a in spots:
        n = label(f"{P['genWord']} {gen}", x, y, a, TS, .9, .72)
        if not hits(n) and inside(n): TAG.append(n); return
    lostlabels.append(gen)
if P['genWord']:
    for n in CH: gw = (ink(f"{P['genWord']} {n.gen}")[0] + .9) * TS / 2; d = -1 if rtl else 1; far = max(S0 / 2, n.hl) + 8 + gw; tag(n.gen, [(cx + e_ * (far + z_), n.y, 0) for z_ in (0, 14, 30, 60) for e_ in (-1, 1)] + [(cx, n.y + n.hh + dy, 0) for dy in (11, 14)])
    for k in range(UP): c, s = math.cos(DROP), math.sin(DROP); tag(LV[k][0].gen, [(cx + e_ * (RU[k] * c + 14), cy + RU[k] * s + dy, 0) for dy in (8, 22, 36) for e_ in (1, -1)])
    for k in range(UP, K):
        for end in (0, ST): f = (F0[k] + F1[k]) / 2; x, y, t = polar(end, f); out = -1 if end == 0 else 1; tag(LV[k][0].gen, [(x - out * d * abs(math.sin(t)), y + d * abs(math.cos(t)), (-math.degrees(t) + 90) % 180 - 90) for d in range(0, 60, 3)] + [(float(x), float(y), (-math.degrees(t) + 90) % 180 - 90) for x, y, t in (polar(abs(end - v), f) for v in np.linspace(0, ST * .45, 90))])
lostlabels = [g for g in sorted(set(lostlabels)) if not any(t.lines[0][0].endswith(f' {g}') for t in TAG)]
E_ = EDGE + 3; KEEP = [(0, 0, W, E_), (0, H - E_, W, H), (0, 0, E_, H), (W - E_, 0, W, H), (cx - tw - 10, ty - PH - 8, cx + tw + 10, H)]; plates = N + TAG + KEY

# ---- twigs: people without children carry a leafy twig as far as there is room, and open places get shoots
stop = Image.new('L', (W, H)); D = ImageDraw.Draw(stop)
for n in plates: D.polygon(box(n, 2), fill=255)
for L, w0, w1, _ in B:
    for j in range(0, len(L) - 1, 4): D.line([tuple(p) for p in L[j:j + 6]], fill=255, width=int(np.interp(j, np.arange(len(L)), w0) if np.ndim(w0) else max(w0, w1)) + 7)
for r in KEEP: D.rectangle(r, fill=255)
m = stop.copy(); D2 = ImageDraw.Draw(m); stop = np.asarray(stop) > 0; twig = []; airy = Image.new('L', (W * 2, H * 2)); D = ImageDraw.Draw(airy); thin = min(1.7, .8 + FONT[K - 1] * .1)
for k in range(UP, K):
    for n in LV[k]:
        if n.kids: continue
        f = np.arange(n.fb + .012, 1.06 - rnd.random() * .05, .004); x, y, _ = polar(np.full(len(f), n.u), f); ins = (x > 0) & (y > 0) & (x < W - 1) & (y < H - 1); hit = np.array([not o or stop[int(b), int(a)] for a, b, o in zip(x, y, ins)]); j = int(np.argmax(hit)) if hit.any() else len(f)
        if j < 5: continue
        free_ = (f[j - 1] - n.fb) * 560; reach = n.fb + (f[j - 1] - n.fb) * (rnd.uniform(.62, 1) if free_ > 60 else 1); g = np.linspace(0, 1, 34); amp = min(11, free_ * .055); x, y, _ = polar(n.u + amp * np.minimum(1, g * 2) * (np.sin(g * free_ / 34 + rnd.random() * 6) * .7 + np.sin(g * free_ / 15 + rnd.random() * 6) * .3), np.linspace(n.fb - .004, reach - .008, 34)); ok = [0 <= a < W and 0 <= b < H and not stop[int(b), int(a)] for a, b in zip(x[4:], y[4:])]; j = 4 + (ok.index(False) if False in ok else 30)
        if j < 8: continue
        pts = np.stack([x[:j], y[:j]], 1); twig.append((pts, thin * 1.25, .7, 't')); D.line([(a * 2, b * 2) for a, b in pts], fill=255, width=76); D2.line([tuple(q) for q in pts], fill=255, width=22)
        for c in range(int(free_ * j / 34 / 30)):     # side shoots, as on any twig
            q = rnd.randrange(3, j - 2); d = pts[q + 1] - pts[q - 1]; t = math.atan2(-d[1], d[0]) + rnd.choice((-1, 1)) * rnd.uniform(.4, .8); px_, py_ = pts[q]; side = [(px_, py_)]
            for _ in range(rnd.randint(14, 34)):
                px_ += math.cos(t); py_ -= math.sin(t); t += rnd.uniform(-.05, .05)
                if not (EDGE < px_ < W - EDGE and EDGE < py_ < H - EDGE) or stop[int(py_), int(px_)]: break
                side.append((px_, py_))
            if len(side) > 10: twig.append((np.array(side), thin * .8, .55, 't')); D.line([(a * 2, b * 2) for a, b in side], fill=255, width=60)
open_ = np.asarray(m) > 0; inner = [b for b in B if b[2] > 5 and b[3] not in ('root', 'trunk', 'rib', 'group')]
for _ in range(9000 if inner else 0):
    L = rnd.choice(inner)[0]; p = L[rnd.randrange(len(L))]; t = math.atan2(cy - p[1], p[0] - cx) + rnd.uniform(-1.15, 1.15); bow = rnd.uniform(-.012, .012); pts = [tuple(p)]; x, y = p; out = False; ok = 0
    for j in range(170):
        x += math.cos(t); y -= math.sin(t); t += bow
        if not (0 < x < W - 1 and 0 < y < H - 1): break
        b = open_[int(y), int(x)]
        if not out:
            if not b: out = True
            elif j > 26: break
        elif b: break
        else: ok += 1
        pts.append((x, y))
    if ok < 26: continue
    pts = np.array(pts[:-5]); twig.append((pts, 2.6, .8, 't')); D.line([(a * 2, b * 2) for a, b in pts[-ok:]], fill=255, width=70); D2.line([tuple(q) for q in pts], fill=255, width=44); open_ = np.asarray(m) > 0
airy = np.asarray(airy) > 0
for b in twig: limb(*b)
for b in sorted(B, key=lambda b: float(b[2])): limb(*b)
wood = paint_wood(); thick = np.asarray(Image.fromarray(np.where(GF > 0, HF, 0)).resize((W * 2, H * 2), Image.BOX)); del GF, HF, TF

# ---- leaves: painted sprigs set along the wood, never over a name
sh_ = np.asarray(art('sprigs')).astype(np.float32); al = np.clip((246 - sh_.min(2)) / 38, 0, 1); bg = np.array(hexa(T_['bg']), np.float32); rgb = .84 * np.where(al[..., None] > 0, (sh_ - 255 * (1 - al[..., None])) / np.maximum(al[..., None], .05), 0).clip(0, 255) + .16 * bg; sheet = Image.fromarray(np.dstack([rgb, al * 255]).astype(np.uint8), 'RGBA'); G = []
for r in range(4):
    for c in range(3):
        cw, rh, y0 = sheet.width / 3, sheet.height * .21875, sheet.height * .0662; g = sheet.crop((int(c * cw), int(y0 + r * rh), int(c * cw + cw), int(y0 + r * rh + rh))); g = g.crop(g.getchannel('A').point(lambda v: 255 * (v > 90)).getbbox()); A = np.asarray(g)[..., 3]; row = np.nonzero(A[int(A.shape[0] * .985)] > 90)[0]; G.append((g, row.mean() if len(row) else g.width / 2, g.getchannel('A').reduce(3)))
Z = 2.; busy = Image.new('L', (W * 2, H * 2)); D = ImageDraw.Draw(busy)
for n in plates: D.polygon([(x * Z, y * Z) for x, y in box(n, 1)], fill=255)
for r in KEEP: D.rectangle([v * Z for v in r], fill=255)
busy = np.asarray(busy) > 0; wm = np.asarray(wood.getchannel('A').resize((W * 2, H * 2), Image.BOX)) > 90; leafy = np.zeros(busy.shape, bool); back = Image.new('RGBA', size_px); front = Image.new('RGBA', size_px); wy, wx = np.nonzero(wm); px, py = wx / Z, wy / Z; an = np.arctan2(cy - py, px - cx); an = np.where(an < -1.8, an + 2 * math.pi, an); share = np.hypot(px - cx, py - cy) / np.interp(an, th[::-1], R[::-1]); outer = F1[K - 2] + .004 if K - UP > 1 and len(LV[K - 1]) < .5 * len(LV[K - 2]) else F1[K - 1] + .004
rim = (share > outer) | airy[wy, wx]; Rm = np.nonzero(rim)[0]; In = np.nonzero(~rim & (py < cy + 190) & (thick[wy, wx] < 7.5))[0]; seen = {}; many = W * H / 1.65e6; placed = 0
for L, tries, over, zone in ((40, 2600, .10, 'r'), (32, 4000, .16, 'r'), (25, 5000, .2, 'r'), (19, 5000, .2, 'r'), (38, 1500, .03, 'i'), (28, 2500, .04, 'i'), (20, 4000, .06, 'i'), (15, 4000, .08, 'i')):
    src = Rm if zone == 'r' else In
    for j in (pr.choice(src, int(tries * many)) if len(src) else ()):
        x, y, t = px[j], py[j], an[j]; gi = int(pr.integers(12)); g, bx, gm = G[gi]; l = L * (.88, 1, 1.12)[pr.integers(3)]; turn = round((math.degrees(t) - 90 + pr.uniform(-1, 1) * (50 if zone == 'r' else 75)) / 5) * 5; q = l / g.height; a = math.radians(turn); ky = (gi, round(l, 2), turn)
        def spin(im, b): r = im.rotate(turn, Image.BICUBIC, expand=True); dx, dy = b[0] - im.width / 2, b[1] - im.height / 2; return r, r.width / 2 + dx * math.cos(a) + dy * math.sin(a), r.height / 2 - dx * math.sin(a) + dy * math.cos(a)
        if ky not in seen: w, h = max(2, int(g.width * q * Z)), max(2, int(g.height * q * Z)); r, ux, uy = spin(gm.resize((w, h)), (bx * q * Z, h - 1.)); seen[ky] = (np.asarray(r) > 110, ux, uy)
        k_, ux, uy = seen[ky]; X0, Y0 = int(x * Z - ux), int(y * Z - uy)
        if X0 < 0 or Y0 < 0 or X0 + k_.shape[1] >= busy.shape[1] or Y0 + k_.shape[0] >= busy.shape[0]: continue
        v = (slice(Y0, Y0 + k_.shape[0]), slice(X0, X0 + k_.shape[1])); area = k_.sum()
        if (busy[v] & k_).sum() > .012 * area or (leafy[v] & k_).sum() > over * area or (zone == 'i' and (wm[v] & k_).sum() > .34 * area): continue
        leafy[v] |= k_; im = g.resize((max(2, round(g.width * q * Q)), max(2, round(g.height * q * Q))), Image.LANCZOS); r, ux, uy = spin(im, (bx * q * Q, im.height - 1.)); (front if zone == 'r' else back).alpha_composite(r, (max(0, round(x * Q - ux)), max(0, round(y * Q - uy)))); placed += 1
for x in np.arange(-205, 206, 5.5):     # low greenery where the trunk meets the ground
    g = G[int(pr.integers(12))][0]; q = pr.uniform(12, 21) * (1.1 - abs(x) / 420) / g.height; im = g.resize((max(2, round(g.width * q * Q)), max(2, round(g.height * q * Q))), Image.LANCZOS).rotate(pr.uniform(-28, 28), Image.BICUBIC, expand=True); front.alpha_composite(im, (round((cx + x + pr.uniform(-2, 2)) * Q - im.width / 2), round((base + 11 + pr.uniform(-2, 2)) * Q - im.height)))
tex = np.asarray(art('paper').resize((W, H), Image.LANCZOS)).astype(np.float32); tex = 1 + (tex / tex.mean((0, 1)) - 1) * .55; paper = Image.fromarray((tex * bg).clip(0, 255).astype(np.uint8)).resize(size_px, Image.BICUBIC).convert('RGBA')
for l in (back, wood, front): paper.alpha_composite(l)
bgf = sys.argv[2] + '.background.jpg'; paper.convert('RGB').save(bgf, quality=90, subsampling=0)

# ---- names, frame and title stay drawing, sharp at any size
o = []; b64 = lambda f: base64.b64encode(open(f, 'rb').read()).decode(); defs = ''
def pic(k, x, y, w, h, rot=0): a = ART[k]; o.append(f'<use href="#{k}" transform="translate({e(x)} {e(y)}) rotate({rot}) scale({w / a["w"]:.6f} {h / a["h"]:.6f}) translate({-a["w"] / 2} {-a["h"] / 2})"/>')
if P['frame']:
    defs = ''.join(f'<image id="{k}" width="{ART[k]["w"]}" height="{ART[k]["h"]}" preserveAspectRatio="none" href="data:image/{"png" if ART[k]["file"].lower().endswith("png") else "jpeg"};base64,{b64(ART[k]["file"])}"/>' for k in ('tile', 'mid', 'corner')); x0, y0, x1, y1, t = 12, 12, W - 12, H - 12, BAND; q = t * 1.5; tl, mw = (t * ART[k]['w'] / ART[k]['h'] for k in ('tile', 'mid'))
    for L, mx, my, rot in ((x1 - x0 - 2 * q, W / 2, y0 + t / 2, 0), (x1 - x0 - 2 * q, W / 2, y1 - t / 2, 180), (y1 - y0 - 2 * q, x0 + t / 2, H / 2, -90), (y1 - y0 - 2 * q, x1 - t / 2, H / 2, 90)):
        L += q * .2; m = max(1, round(L / (13 * tl + mw))); r = max(1, round((L - m * mw) / tl / (m + 1))); seq = (['tile'] * r + ['mid']) * m + ['tile'] * r; zz = L / sum(mw if s == 'mid' else tl for s in seq); p = -L / 2; c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for s in seq: w = (mw if s == 'mid' else tl) * zz; d = p + w / 2; pic(s, mx + d * c, my + d * s_, w + .05, t, rot); p += w
    for x in (x0 + q / 2, x1 - q / 2):
        for y in (y0 + q / 2, y1 - q / 2): pic('corner', x, y, q, q); o.append(f'<rect x="{e(x - q / 2)}" y="{e(y - q / 2)}" width="{e(q)}" height="{e(q)}" fill="none" stroke="#b98a2b" stroke-width="2.4"/>')
else:
    for d, w in ((20, 3.2), (27, .9), (40, .9)): o.append(f'<rect x="{d}" y="{d}" width="{W - 2 * d}" height="{H - 2 * d}" fill="none" stroke="{GOLD}" stroke-width="{w}"/>')
def curve(p): o.append(f'<path d="{p}" fill="none" stroke="{GOLD}" stroke-opacity=".35" stroke-width=".5"/>')
for k in range(UP, K): x, y, _ = polar(np.linspace(0, ST, 240), np.full(240, (F0[k] + F1[k]) / 2)); curve('M' + 'L'.join(f'{e(a)} {e(b)}' for a, b in zip(x, y)))
def plate(n):
    l, h = n.hl, n.hh; t = min(h * 1.5, l * .4)
    d = f'M{e(-l)} 0C{e(-l + t * .45)} {e(-h * .75)} {e(-l + t * .8)} {e(-h)} {e(-l + t * 1.3)} {e(-h)}H{e(l - t * 1.3)}C{e(l - t * .8)} {e(-h)} {e(l - t * .45)} {e(-h * .75)} {e(l)} 0C{e(l - t * .45)} {e(h * .75)} {e(l - t * .8)} {e(h)} {e(l - t * 1.3)} {e(h)}H{e(-l + t * 1.3)}C{e(-l + t * .8)} {e(h)} {e(-l + t * .45)} {e(h * .75)} {e(-l)} 0Z'
    o.append(f'<path transform="translate({e(n.x)} {e(n.y)}) rotate({e(n.a)})" d="{d}" fill="{n.fill}" stroke="{n.stroke}" stroke-width="{e(max(min(.6, n.s * .08), n.s * .06))}"/>')
def words(n, extra=''):
    tall = sum(r for _, r in n.lines[1:]); y = -tall / 2 * n.s
    for j, (v, r) in enumerate(n.lines):
        if j: y += (n.lines[j - 1][1] + r) / 2 * n.s
        _, t, b = ink(v); s = n.s * r; o.append(f'<text transform="translate({e(n.x)} {e(n.y)}) rotate({e(n.a)})" y="{y - (t + b) / 2 * s:.2f}" font-size="{s:.2f}"{extra if not j else extra.replace("data-id", "data-of")}>{html.escape(v)}</text>')
for n in N:
    for a in n.att: o.append(f'<path d="M{e(n.x)} {e(n.y)}L{e(a.x)} {e(a.y)}" stroke="{GOLD}" stroke-width="2"/>')
for n in TAG: o.append(f'<rect transform="translate({e(n.x)} {e(n.y)}) rotate({e(n.a)})" x="{e(-n.hl)}" y="{e(-n.hh)}" width="{e(2 * n.hl)}" height="{e(2 * n.hh)}" rx="{e(n.hh)}" fill="{T_["panel"]}" stroke="{GOLD}" stroke-width=".5"/>'); words(n, f' style="fill:{T_["muted"]}"')
for n in N: plate(n)
if hub: o.append(f'<g fill="none" stroke="{GOLD}" stroke-width="1.6">' + o[-len(N) + N.index(hub)].replace(f'fill="{hub.fill}"', 'fill="none"').replace(f'stroke="{hub.stroke}"', f'stroke="{GOLD}"').split(' stroke-width')[0] + ' stroke-width="1.8"/></g>')
for n in N: words(n, f' data-id="{html.escape(str(n.id))}" data-gen="{n.gen}"' + (f' style="fill:{T_["muted"]}"' if getattr(n, 'quiet', None) else ''))
for n in KEY:
    d = 1 if rtl else -1; m = Node(); m.x, m.y, m.a, m.s, m.hl, m.hh, m.fill, m.stroke = n.x + d * (n.hl - 9), n.y, 0, 5, 8, 3.6, n.fill, n.stroke; plate(m); w_ = ink(n.lines[0][0])[0] * TS; m = Node(); m.x, m.y, m.a, m.s, m.lines = n.x + d * (n.hl - 22 - w_ / 2), n.y, 0, TS, n.lines; words(m, f' style="fill:{T_["muted"]}"')
def panel(l, h):
    "a long panel whose ends step in and draw to a point, like the headings of old manuscripts"
    k = h * .42; half = [('C', .02 * h, -h + k * .75, k * .5, -h + k, k, -h + k), ('C', k * 1.15, -h * .22, k * 1.75, -h * .14, k * 2.5, 0), ('C', k * 1.75, h * .14, k * 1.15, h * .22, k, h - k), ('C', k * .5, h - k, .02 * h, h - k * .75, 0, h)]; d = f'M{e(-l)} {e(-h)}H{e(l)}'
    for sg in (1, -1):
        for _, *v in half: d += 'C' + ' '.join(f'{e(sg * (l + v[i]))} {e(sg * v[i + 1])}' for i in (0, 2, 4))
        d += f'H{e(-sg * l)}'
    return d + 'Z'
def vine(l, h):
    "a scrolling stem with curls and small leaves, faint behind the letters"
    d, lf = '', ''; n = max(2, round(2 * l / (h * 1.25))); st = 2 * l / n
    for i in range(n):
        x = -l + st * (i + .5); sg = 1 if i % 2 else -1; a = np.linspace(0, 4.1 * math.pi, 46); rr = st * .5 * (1 - a / a[-1] * .88); px_, py_ = x - rr * np.cos(a), sg * rr * np.sin(a) * min(1, h * .78 / (st * .5)); d += 'M' + 'L'.join(f'{e(u)} {e(v)}' for u, v in zip(px_, py_))
        for j in (5, 10, 15, 20, 25, 31): lf += f'<ellipse rx="{e(h * .085)}" ry="{e(h * .04)}" transform="translate({e(px_[j])} {e(py_[j])}) rotate({e(math.degrees(math.atan2(py_[j + 1] - py_[j], px_[j + 1] - px_[j])) + 40)}) translate({e(h * .08)} 0)"/>'
    return f'<g opacity=".30"><path d="{d}" fill="none" stroke="#c9a24a" stroke-width=".7"/><g fill="#c9a24a">{lf}</g></g>'
if ts:
    dim = sum(c * w for c, w in zip(hexa(T_['bg']), (.3, .59, .11))) < 110; field = '#1f3a72' if P['frame'] else T_['panel'] if dim else T_['ink']; k = PH * .42
    o.append(f'<g transform="translate({e(cx)} {ty})"><path d="{panel(PL + 4, PH + 4)}" fill="{T_["bg"]}"/><path d="{panel(PL + 2.4, PH + 2.4)}" fill="url(#gg)"/><path d="{panel(PL, PH)}" fill="{field}"/>{vine(PL, PH)}<path d="{panel(PL - 3.2, PH - 3.2)}" fill="none" stroke="#d9b45c" stroke-width=".8"/>' + ''.join(f'<g transform="translate({e(sg * (PL + k * 1.02))} 0)">' + ''.join(f'<ellipse rx="{e(PH * .072)}" ry="{e(PH * .13)}" cy="{e(-PH * .13)}" transform="rotate({a})" fill="#d9b45c"/>' for a in range(0, 360, 45)) + f'<circle r="{e(PH * .07)}" fill="#8f2f2a"/></g>' for sg in (-1, 1)) + f'<text y="{e(tb)}" font-size="{e(ts)}" style="font-family:TT;fill:url(#tg);word-spacing:{GAP_}em">{html.escape(P["title"])}</text></g>')
defs += '<linearGradient id="gg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f0d48a"/><stop offset=".5" stop-color="#b8862d"/><stop offset="1" stop-color="#e3c06c"/></linearGradient><linearGradient id="tg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fbeab4"/><stop offset=".55" stop-color="#e6bf62"/><stop offset="1" stop-color="#f3d891"/></linearGradient>'
svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{P["mm"][0]}mm" height="{P["mm"][1]}mm"><style>@font-face{{font-family:RT;src:url(data:font/ttf;base64,{b64(P["font"]["bold"])})}}@font-face{{font-family:TT;src:url(data:font/ttf;base64,{b64(P["font"].get("title") or P["font"]["bold"])})}}text{{font-family:RT;fill:#120a04;text-anchor:middle;direction:{"rtl" if rtl else "ltr"}}}</style><defs>{defs}</defs><image href="data:image/jpeg;base64,{b64(bgf)}" width="{W}" height="{H}"/>{"".join(o)}</svg>'
open(sys.argv[2], 'w', encoding='utf-8').write(svg); os.remove(bgf)
grid = {}; bad = set(); hid = set()
for j, n in enumerate(plates):
    b = box(n); r = [int(min(v[0] for v in b) // 40), int(max(v[0] for v in b) // 40), int(min(v[1] for v in b) // 40), int(max(v[1] for v in b) // 40)]
    for gx in range(r[0], r[1] + 1):
        for gy in range(r[2], r[3] + 1):
            for i in grid.get((gx, gy), ()): 
                if (i, j) not in bad and clash(box(plates[i]), b, min(.9, n.s * .1)): bad.add((i, j)); hid.update({(i, j)} if clash(box(plates[i]), b, .5 * min(n.hh, plates[i].hh)) else ())
            grid.setdefault((gx, gy), []).append(j)
hs = sorted(n.s * .7 * z for n in N); say = lambda n: n.lines[0][0]
json.dump(dict(placed=[n.id for n in N], smallestNameMm=round(hs[int(len(hs) * .02)], 2), typicalNameMm=round(hs[len(hs) // 2], 2), touching=[[say(plates[a]), say(plates[b])] for a, b in sorted(bad)], covered=[[say(plates[a]), say(plates[b])] for a, b in sorted(hid)], outside=[say(n) for n in plates if not inside(n)], unlabelled=lostlabels, reordered=bool(ev), pictureDpi=round(W * Q / P['mm'][0] * 25.4), letters=RAQM, sprigs=placed, full={k: round(v, 2) for k, v in FULL.items()}, steep=round(steep, 1), upright=UP), open(sys.argv[3], 'w'), ensure_ascii=False, indent=1)
