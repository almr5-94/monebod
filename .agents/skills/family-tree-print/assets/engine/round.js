// Circular and organic methods: star map, circular cladogram, botanical strands, tree rings, Voronoi cells
(() => {
const L = globalThis.LCS, { pol, mix, clamp, hash } = L, PI = Math.PI;
const rtext = (sc, a, r, s, str, o = {}) => { const [x, y] = pol(a, r), f = Math.cos(a) < -1e-6; sc.text(x, y, s, str, { ...o, rot: f ? a + PI : a, anchor: o.inward ? (f ? 'start' : 'end') : (f ? 'end' : 'start') }); };
L.rtext = rtext;
const radial = (a0, r0, a1, r1) => { const m = (r0 + r1) / 2, p = pol(a0, r0), c = pol(a0, m), d = pol(a1, m), q = pol(a1, r1); return L.curve(p[0], p[1], c[0], c[1], d[0], d[1], q[0], q[1]); };
const bridge = (p, q, pull = .35) => L.quad(p.x, p.y, (p.x + q.x) / 2 * pull, (p.y + q.y) / 2 * pull, q.x, q.y);
const niceStep = span => [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find(s => span / s <= 9) || 2000;
L.niceStep = niceStep;

// 1. Time-ring star map: distance from the centre is the birth year
L.layouts.star = (F, spec, th, { col, lab }) => {
  const sc = new L.Scene(), slots = L.wedges(F, -PI / 2 + .12, PI * 2 - .24), T = F.hasDates, lo = T ? F.y0 : 0, hi = T ? F.y1 : Math.max(1, F.maxDepth);
  const R = Math.max(430, 5.2 / slots), R0 = R * .07, rad = p => R0 + ((T ? p.y : p.depth) - lo) / ((hi - lo) || 1) * (R - R0), out = R * 1.07;
  sc.dot(0, 0, out, { fill: th.disc || th.bg, stroke: th.line, w: R * .0015 });
  if (th.dark) for (let i = 0; i < 420; i++) { const a = hash('s' + i) * 2 * PI, r = Math.sqrt(hash('r' + i)) * out; sc.dot(...pol(a, r), R * .0007 * (1 + hash(i) * 1.6), { fill: th.ink, op: .28 }); }
  const st = T ? niceStep(hi - lo) : 1; for (let y = Math.ceil(lo / st) * st; y <= hi; y += st) { const r = R0 + (y - lo) / ((hi - lo) || 1) * (R - R0); if (r < R0 * 1.2 && T) continue; sc.dot(0, 0, r, { stroke: th.line, w: R * .0011, fill: null, op: .75 }); sc.text(0, -r, R * .017, T ? y : `${F.terms.gen} ${y + 1}`, { anchor: 'middle', fill: th.muted, halo: th.disc || th.bg }); }
  const dotR = p => clamp(R * .0022 * (1 + Math.sqrt(p.desc || 0) * .32), R * .0022, R * .017);
  for (const p of F.people) { const r = rad(p); if (p.host) { const gap = (dotR(p.host) + dotR(p) * 1.6) * 1.15 * (1 + p.host.att.indexOf(p) * .6), d = Math.abs(p.am - p.host.am) * r, dr = Math.abs(rad(p.host) - r); if (d < gap && dr < gap) p.am = p.host.am + (p.am < p.host.am ? -1 : 1) * Math.sqrt(gap * gap - dr * dr) / Math.max(r, 1); } const [x, y] = pol(p.am, r); sc.put(p, x, y, dotR(p)); p._r = r; }
  for (const p of F.people) if (p.tp && !p.tp.virtual) sc.path(radial(p.tp.am, p.tp._r, p.am, p._r), { stroke: mix(col.of(p), th.disc || th.bg, .3), w: clamp(R * .0007 * (1 + Math.sqrt(p.desc) * .16), 0, R * .004), op: .7, a: p.tp.id, b: p.id });
  for (const p of F.people) if (p.host) { const h = sc.at.get(p.host.id), q = sc.at.get(p.id); sc.path(L.link(h.x, h.y, q.x, q.y), { stroke: th.spouse, w: R * .0009, op: .75, a: p.id, b: p.host.id }); }
  for (const c of F.cross) sc.path(bridge(sc.at.get(c.a.id), sc.at.get(c.b.id), .72), { stroke: th.spouse, w: R * .0011, op: .5, a: c.a.id, b: c.b.id, cross: 1 });
  for (const p of F.people) { const q = sc.at.get(p.id), c = col.of(p); if (th.dark) sc.dot(q.x, q.y, q.r * 2.6, { fill: c, op: .16, id: p.id }); sc.dot(q.x, q.y, q.r, { fill: p.est ? (th.disc || th.bg) : th.dark ? mix(c, '#ffffff', .25) : c, stroke: p.est ? c : null, w: q.r * .35, id: p.id }); }
  for (const p of F.people) { const q = sc.at.get(p.id), tx = lab.full(p), few = clamp(Math.sqrt(500 / F.people.length), 1, 2); let s = clamp(Math.min(p.span * p._r * .8, few * (R * .009 + R * .0016 * Math.log2(1 + (p.desc || 0)))), R * .0024, R * .021 * Math.sqrt(few)); const r0 = p._r + q.r * 1.8; let room = R * 1.1 - r0; for (const k of p.tk) if (Math.abs(k.am - p.am) * p._r < s * 1.3) room = Math.min(room, k._r - r0 - R * .012); s = Math.max(Math.min(s, room / Math.max(1, L.tw(tx, 1))), Math.min(s, R * .0024)); rtext(sc, p.am, r0, s, tx, { id: p.id, fill: th.ink, halo: th.disc || th.bg, bold: p.desc > F.people.length * .03, nogrow: 1 }); }
  if (F.people.some(p => p.est)) sc.notes.push('hollow'); return sc;
};

// 2. Circular cladogram with data rings outside the names
L.ringColor = (F, spec, th, kind) => L.colorer(F, { ...spec, palette: null, colorBy: kind }, kind === 'sex' && spec.colorBy !== 'sex' ? { ...th, men: L.mix(th.ink, th.bg, .2), women: L.mix(th.ink, th.bg, .72) } : th);
L.layouts.cladogram = (F, spec, th, { col, lab }) => {
  const sc = new L.Scene(), u = L.wedges(F, -PI / 2 + .05, PI * 2 - .1, .05), S = 10, R = Math.max(300, S / u), D = Math.max(1, F.maxDepth), rad = d => R * (.1 + .9 * Math.pow((d + (F.root.virtual ? 1 : 0)) / (D + (F.root.virtual ? 1 : 0)), .8));
  const fs = Math.min(R * .035, u * R * .84), rim = F.people.filter(p => (!p.tk.length && !p.host) || (p.host && !p.host.tk.length)); const nameW = Math.min(fs * 16, rim.reduce((m, p) => Math.max(m, L.tw(lab.full(p), fs)), 0));
  const rings = (spec.rings || ['branch', 'sex', 'century', 'children']).filter(k => k !== 'century' || F.hasDates).filter(k => k !== 'sex' || F.people.some(p => p.sex)), rw = Math.max(fs * 1.5, R * .022);
  for (const p of F.people) { const own = p.host && p.host.tk.length, h = p.host || p, r = (!h.tk.length) ? rad(h.depth) : rad(h.depth); const [x, y] = pol(p.am, r); p._r = r; sc.put(p, x, y, own ? R * .0025 : clamp(R * .003 * (1 + Math.log2(1 + (p.desc || 0)) * .3), R * .003, R * .012)); }
  for (const p of F.order) if (p.tk.length) { const r = p.virtual ? 0 : p._r, rm = p.virtual ? rad(0) * .5 : L.lerp(p._r, rad(p.depth + 1), .5); const c = p.virtual ? th.muted : col.of(p); if (!p.virtual) sc.path(L.link(...pol(p.am, r), ...pol(p.am, rm)), { stroke: c, w: R * .0014, a: p.id, b: p.id }); for (const k of p.tk) { const ck = col.of(k), w = clamp(R * .0009 * (1 + Math.sqrt(k.desc) * .2), 0, R * .006); sc.path((Math.abs(k.am - p.am) > 1e-4 && rm > 0 ? L.arc(rm, p.am, k.am) : '') + L.link(...pol(k.am, rm), ...pol(k.am, k._r)), { stroke: ck, w, op: .9, a: p.id, b: k.id }); } }
  for (const c of F.cross) sc.path(bridge(sc.at.get(c.a.id), sc.at.get(c.b.id), .25), { stroke: th.spouse, w: R * .0012, op: .4, a: c.a.id, b: c.b.id, cross: 1 });
  for (const p of rim) { if (p._r < R - 1) sc.path(L.link(...pol(p.am, p._r), ...pol(p.am, R)), { stroke: th.line, w: R * .0006, op: .9, a: p.id, b: p.id }); rtext(sc, p.am, R + fs * .5, fs, lab.fit(lab.full(p), fs, nameW), { id: p.id, fill: th.ink }); }
  for (const p of F.people) { const q = sc.at.get(p.id); sc.dot(q.x, q.y, q.r, { fill: p.host ? th.bg : col.of(p), stroke: p.host ? col.of(p.host) : null, w: q.r * .4, id: p.id }); }
  for (const p of F.people) if (!rim.includes2 && (p.tk.length || (p.host && p.host.tk.length))) { const s = clamp(Math.min(p.span * p._r * .7, p.host ? fs * .8 : Math.max(R * .016, fs * 1.05), p.host ? 1e9 : (rad(p.depth + 1) - p._r - sc.at.get(p.id).r * 1.6) * .88 / Math.max(1, L.tw(lab.name(p), 1) * 1.1)), fs * .3, Math.max(R * .02, fs * 1.05)); rtext(sc, p.am, p._r + sc.at.get(p.id).r * 1.6, s, lab.name(p), { id: p.id, fill: th.ink, halo: th.bg, bold: !p.host, nogrow: 1 }); }
  let r0 = R + fs + nameW + rw * .5; const seg = rim.map(p => [p, p.am - u / 2, p.am + u / 2]); sc.legends = [];
  for (const k of rings) {
    if (k === 'children' || k === 'life') { const v = p => k === 'life' ? (p.birth != null && p.death ? p.death - p.birth : 0) : (p.host || p).tp?.tk.length || 0; const m = Math.max(1, ...rim.map(v)); sc.dot(0, 0, r0, { stroke: th.line, w: R * .0008, fill: null }); for (const [p, a, b] of seg) if (v(p)) sc.path(L.sector(r0, r0 + rw * 2.2 * v(p) / m, a, b), { fill: th.accent, id: p.id }); sc.legends.push({ title: k === 'life' ? (F.lang === 'ar' ? 'مدة العمر' : 'Length of life') : (F.lang === 'ar' ? 'عدد الإخوة' : 'Brothers and sisters'), bar: `1–${m}`, color: th.accent }); r0 += rw * 2.6; continue; }
    const c = k === (spec.colorBy || 'branch') ? col : L.ringColor(F, spec, th, k); for (const [p, a, b] of seg) sc.path(L.sector(r0, r0 + rw, a, b), { fill: c.of(p), id: p.id });
    if (c !== col) sc.legends.push({ title: L.colorTitle(F, k), items: c.items }); r0 += rw * 1.25;
  }
  sc.grow(0, 0, r0 + rw * .4); return sc;
};

// 3. Botanical strands: a bough is exactly as thick as the number of people it carries
const leafShape = (x, y, a, len, wid) => { const c = Math.cos(a), s = Math.sin(a), q = (u, v) => [x + c * u - s * v, y + s * u + c * v].map(n => n.toFixed(2)).join(' '); return `M${q(0, 0)}C${q(len * .25, -wid * .75)} ${q(len * .7, -wid * .6)} ${q(len, 0)}C${q(len * .7, wid * .6)} ${q(len * .25, wid * .75)} ${q(0, 0)}Z`; };
L.leafShape = leafShape;
L.layouts.botanical = (F, spec, th, { col, lab }) => {
  const sc = new L.Scene(), sweep = PI * 1.42, u = L.wedges(F, -PI / 2 - sweep / 2, sweep, .1), R = Math.max(420, 9 / u), D = Math.max(1, F.maxDepth), wood = th.wood || mix(th.ink, th.bg, .25);
  const tot = F.root.leaves, TW = R * clamp(.09 + tot / 9000, .1, .2), rad = n => n.virtual ? 0 : R * Math.pow((n.depth + (F.root.virtual ? 1 : 0)) / (D + (F.root.virtual ? 1 : 0)), .72) * (.93 + .14 * hash(n.id));
  const wd = n => Math.max(R * .0011, TW * n.leaves / tot * (1 + .35 * n.depth / D));
  for (const n of F.order) { n._r = rad(n); n._p = n === F.root ? [0, 0] : pol(n.am, n._r); }
  sc.poly(L.ribbon([0, R * .62], [0, R * .42], [0, R * .2], [0, 0], TW * 1.5, TW), { fill: wood }); for (const s of [-1, 1]) sc.poly(L.ribbon([s * TW * .3, R * .5], [s * TW * .5, R * .58], [s * TW * 1.1, R * .62], [s * TW * 2.1, R * .665], TW * .55, 1), { fill: wood });
  const items = [];
  for (const n of F.order) { const ws = n.tk.map(wd), sum = ws.reduce((a, b) => a + b, 0), dir = n === F.root ? -PI / 2 : n.am, px = -Math.sin(dir), py = Math.cos(dir); let o = -sum / 2; n.tk.forEach((k, i) => { const w = ws[i], c = o + w / 2; o += w; const s = [n._p[0] + px * c, n._p[1] + py * c], gap = k._r - n._r, c0 = [s[0] + Math.cos(dir) * gap * .45, s[1] + Math.sin(dir) * gap * .45], c1 = pol(k.am, k._r - gap * .5); items.push([k, L.ribbon(s, c0, c1, k._p, w * 1.02, w)]); }); }
  for (const [k, pts] of items) sc.poly(pts, { fill: mix(wood, col.of(k), clamp(.12 + k.depth / D * .62, 0, .8)), a: k.tp.id, b: k.id });
  for (const c of F.cross) { const a = (c.a.host || c.a)._p, b = (c.b.host || c.b)._p; if (a && b) sc.path(L.quad(a[0], a[1], (a[0] + b[0]) * .56, (a[1] + b[1]) * .56, b[0], b[1]), { stroke: th.spouse, w: R * .0013, op: .55, dash: R * .006, a: c.a.id, b: c.b.id, cross: 1 }); }
  for (const n of F.order) if (!n.virtual) { const [x, y] = n._p, c = col.of(n), lf = Math.min(R * .035, u * R * 1.5); if (!n.tk.length) { sc.path(leafShape(x, y, n.am, lf * 1.5, lf * .62), { fill: c, id: n.id }); sc.grow(...pol(n.am, n._r + lf * 1.5)); sc.put(n, ...pol(n.am, n._r + lf * .7), lf * .4); } else { const r = Math.max(R * .0035, wd(n) * .36); sc.dot(x, y, r, { fill: mix(wood, th.bg, .55), stroke: wood, w: r * .22, id: n.id }); sc.put(n, x, y, r); }
    n.att.forEach((p, i) => { const r = lf * .2, a = n.am + (i % 2 ? -1 : 1) * PI / 2, d = n.tk.length ? Math.max(R * .0035, wd(n) * .36) + r * 1.4 : lf * .55, q = [x + Math.cos(a) * d + Math.cos(n.am) * i * r * 2, y + Math.sin(a) * d + Math.sin(n.am) * i * r * 2]; sc.dot(...q, r, { fill: th.spouse, id: p.id }); sc.put(p, ...q, r); }); }
  for (const n of F.order) if (!n.virtual) { const lf = Math.min(R * .035, u * R * 1.5), end = !n.tk.length; const s = end ? Math.min(u * R * .8, R * .016) : clamp(Math.min(n.span * n._r * .5, R * .024), R * .0035, R * .024); if (n === F.root) sc.text(0, R * .14, Math.min(R * .03, TW * .9 / Math.max(1, L.tw(lab.name(n), 1))), lab.name(n), { id: n.id, anchor: 'middle', fill: L.inkOn(wood), bold: 1 }); else rtext(sc, n.am, n._r + (end ? lf * 1.7 : sc.at.get(n.id).r * 1.3), s, lab.full(n), { id: n.id, fill: th.ink, halo: end ? null : th.bg, bold: !end, nogrow: !end }); }
  return sc;
};

// 4a. Tree-ring slice: each ring is a stretch of years, swollen where more people were born
L.layouts.rings = (F, spec, th, { col, lab }) => {
  const sc = new L.Scene(), u = L.wedges(F, -PI / 2, PI * 2, .05), T = F.hasDates, st = T ? (F.y1 - F.y0 > 500 ? 50 : 25) : 1, lo = T ? Math.floor(F.y0 / st) * st : 0, val = p => T ? p.y : p.depth, nb = Math.max(1, Math.floor((T ? F.y1 : F.maxDepth) - lo) / st + 1 | 0), N = 300;
  const cnt = Array.from({ length: nb }, () => new Float64Array(N)); for (const p of F.people) { const b = clamp(Math.floor((val(p) - lo) / st), 0, nb - 1), i = ((p.am + PI / 2) / (2 * PI) * N % N + N) % N; for (let k = -16; k <= 16; k++) cnt[b][(Math.round(i) + k + N) % N] += Math.exp(-k * k / 60); }
  const mx = Math.max(...cnt.map(c => Math.max(...c))) || 1, base = 26, R = [new Float64Array(N).fill(18)]; for (let b = 0; b < nb; b++) R.push(R[b].map((r, i) => r + base * (.55 + 2.6 * Math.sqrt(cnt[b][i] / mx)) + Math.sin(i / N * 2 * PI * 5 + b) * .8));
  const pts = r => Array.from(r, (v, i) => pol(i / N * 2 * PI - PI / 2, v)), wood = th.wood || '#8a5a34', last = R[nb];
  sc.poly(pts(last.map((v, i) => v + 17 + 3 * hash('b' + i))), { fill: mix(wood, '#000000', .45) }); sc.poly(pts(last.map(v => v + 6)), { fill: mix(wood, '#000000', .2) });
  for (let b = nb; b > 0; b--) sc.poly(pts(R[b]), { fill: mix(th.sap || '#e7cfa4', wood, (b % 2 ? .1 : .24) + .16 * (1 - b / nb)), stroke: mix(wood, '#000000', .12), w: 1.1 });
  for (let b = 1; b <= nb; b++) for (const f of [.35, .7]) sc.poly(pts(R[b].map((v, i) => L.lerp(R[b - 1][i], v, f))), { stroke: wood, w: .35, op: .4 });
  const at = (p) => { const v = (val(p) - lo) / st, b = clamp(Math.floor(v), 0, nb - 1), i = ((p.am + PI / 2) / (2 * PI) * N % N + N) % N, j = Math.floor(i), f = i - j, g = k => L.lerp(R[k][j % N], R[k][(j + 1) % N], f); return L.lerp(g(b), g(b + 1), .15 + .7 * (T ? v - b : .5)); };
  for (const p of F.people) { p._r = at(p); const [x, y] = pol(p.am, p._r); sc.put(p, x, y, clamp(1.7 + Math.sqrt(p.desc || 0) * .22, 1.7, 9)); }
  for (const p of F.people) if (p.tp && !p.tp.virtual) sc.path(radial(p.tp.am, p.tp._r, p.am, p._r), { stroke: '#3a2413', w: .5, op: .35, a: p.tp.id, b: p.id });
  for (const c of F.cross) sc.path(bridge(sc.at.get(c.a.id), sc.at.get(c.b.id), .8), { stroke: '#7a1f1f', w: .6, op: .45, a: c.a.id, b: c.b.id, cross: 1 });
  for (const p of F.people) { const q = sc.at.get(p.id); sc.dot(q.x, q.y, q.r, { fill: p.est ? '#efdcb8' : col.of(p), stroke: p.est ? col.of(p) : '#2a1a0d', w: p.est ? .8 : .3, id: p.id }); }
  // names run outward or inward along the radius, whichever is free; they shrink only when both ways are taken
  const NB = 90, taken = Array.from({ length: NB }, () => []), bk = a => ((Math.floor((a + PI) / (2 * PI) * NB) % NB) + NB) % NB;
  for (const p of [...F.people].sort((a, b) => (b.desc || 0) - (a.desc || 0))) { const t = lab.name(p), q = sc.at.get(p.id).r * 1.3, i = Math.round(((p.am + PI / 2) / (2 * PI) * N % N + N) % N) % N, s0 = clamp(Math.min(p.span * p._r * .75, 9), .9, 9), w1 = Math.max(1, L.tw(t, 1)) * 1.05; let best = null;
    for (const k of [1, .8, .62, .48, .36]) { for (const inward of [false, true]) { const s = s0 * k, r0 = inward ? p._r - q - s * w1 : p._r + q, r1 = r0 + s * w1; if (r1 > last[i] || r0 < 4) continue; const b = bk(p.am), hit = [b - 1, b, b + 1].some(z => taken[(z + NB) % NB].some(o => { const da = Math.abs(((o.a - p.am + 3 * PI) % (2 * PI)) - PI); return o.r0 < r1 && r0 < o.r1 && da * Math.max(r0, o.r0) < (s + o.s) * .52; })); if (!hit) { best = { s, inward, r0, r1 }; break; } } if (best) break; }
    best ??= { s: s0 * .36, inward: p._r + q + s0 * .36 * w1 > last[i], r0: p._r, r1: p._r }; taken[bk(p.am)].push({ a: p.am, r0: best.r0, r1: best.r1, s: best.s }); rtext(sc, p.am, p._r + (best.inward ? -q : q), best.s, t, { inward: best.inward, id: p.id, fill: '#21140a', bold: p.desc > 40, nogrow: 1 }); }
  if (T) for (let b = 1; b <= nb; b++) { const i = Math.round(N * .001), r = (R[b - 1][i] + R[b][i]) / 2; sc.text(0, -r, 7, lo + (b - 1) * st, { anchor: 'middle', fill: '#21140a', halo: '#e7cfa4', bold: 1 }); }
  sc.paperOnly = 1; return sc;
};

// 4b. Voronoi cells: every person is one cell; families are provinces
const circle = (R, n = 96) => Array.from({ length: n }, (_, i) => pol(i / n * 2 * PI, R));
L.layouts.voronoi = (F, spec, th, { col, lab }) => {
  const sc = new L.Scene(), R = Math.max(300, Math.sqrt(F.people.length) * 26), imp = n => 1 + Math.min(5, Math.log2(1 + (n.desc || 0)) * .55); L.treemap(F, circle(R), { own: imp });
  sc.dot(0, 0, R * 1.012, { fill: th.line });
  for (const p of F.people) if (p.cell?.length > 2) { const c = col.of(p); sc.poly(p.cell, { fill: p.tk.length ? c : mix(c, th.bg, p.host ? .62 : .22 + .3 * hash(p.id)), stroke: th.bg, w: R * .0016, id: p.id }); const s = Math.sqrt(L.area(p.cell)); sc.put(p, p.c[0], p.c[1], s * .3); } else { const c = p.c || [0, 0]; sc.dot(...c, R * .002, { fill: col.of(p), id: p.id }); sc.put(p, ...c, R * .002); }
  for (const d of [3, 2, 1]) for (const n of F.order) if (n.depth === d + (F.root.virtual ? -1 : 0) && n.region && n.tk.length) sc.poly(n.region, { stroke: th.bg, w: R * [0, .008, .005, .003][d], op: .95 });
  for (const b of F.branches) if (b.head.region && b.size > 3) sc.poly(b.head.region, { stroke: th.ink, w: R * .0035 });
  for (const c of F.cross) { const a = sc.at.get(c.a.id), b = sc.at.get(c.b.id); sc.path(L.quad(a.x, a.y, (a.x + b.x) / 2 * .8, (a.y + b.y) / 2 * .8, b.x, b.y), { stroke: th.ink, w: R * .0014, op: .28, a: c.a.id, b: c.b.id, cross: 1 }); }
  for (const p of F.people) if (p.cell?.length > 2) { const w = Math.sqrt(L.area(p.cell)), t = lab.name(p), s = L.fitText(p.cell, p.c, t, Math.min(w * .82 / Math.max(1.5, L.tw(t, 1)), w * .34)), c = col.of(p), bg = p.tk.length ? c : mix(c, th.bg, p.host ? .62 : .37); sc.text(p.c[0], p.c[1], s, t, { anchor: 'middle', id: p.id, fill: L.inkOn(bg), bold: p.tk.length > 0, nogrow: 1 }); const e = lab.extra(p); if (e) sc.text(p.c[0], p.c[1] + s * .95, s * .55, e, { anchor: 'middle', id: p.id, fill: L.inkOn(bg), nogrow: 1 }); }
  return sc;
};
})();
