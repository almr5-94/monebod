// Puts brothers in the order that keeps sons close to their fathers on crowded curves. stdin: {T, fam, par:[], m:[], first, w:[], f0:[], seed, evals}; stdout: {cost, kids}
// The real packing is used for every try, so what it scores is what gets drawn.
let s = ''; for await (const c of process.stdin) s += c;
const { T, fam, par, m, first, w, f0, seed, evals } = JSON.parse(s), n = par.length, kids = par.map(() => []), U = new Float64Array(n), off = new Float64Array(n); par.forEach((p, i) => p >= 0 && kids[p].push(i));
let h = seed * 2654435761 >>> 0; const rnd = () => { h = h + 0x6D2B79F5 | 0; let t = Math.imul(h ^ h >>> 15, 1 | h); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const tops = par.flatMap((p, i) => p < 0 ? [i] : []); let lev = []; const build = () => { lev = [tops]; for (;;) { const b = lev[lev.length - 1].flatMap(i => kids[i]); if (!b.length) return; lev.push(b); } };
const S = new Float64Array(n), B = new Float64Array(n), C = new Int32Array(n);
const solve = it => {
  const K = lev.length; for (let k = first; k < K; k++) { const a = lev[k]; let x = 0; a.forEach((i, j) => { if (j) x += par[i] === par[a[j - 1]] ? 0 : fam * w[k]; off[i] = x + m[i] * w[k] / 2; x += m[i] * w[k]; }); const s = (T - x) / 2; for (const i of a) U[i] = off[i] + s; }
  const seq = []; for (let k = K - 1; k >= first; k--) seq.push(k); for (let k = first; k < K; k++) seq.push(k);
  for (let t = 0; t < it; t++) for (const k of seq) { const a = lev[k]; let c = 0; for (const i of a) { let s = 0, q = 0; if (k > first) { s += U[par[i]]; q++; } const v = kids[i]; if (v.length) { s += U[v[0]] + U[v[v.length - 1]]; q += 2; } if (!q) { s = U[i] * .2; q = .2; } S[c] = s - off[i] * q; B[c] = q; C[c++] = 1; while (c > 1 && S[c - 2] / B[c - 2] > S[c - 1] / B[c - 1]) { S[c - 2] += S[c - 1]; B[c - 2] += B[c - 1]; C[c - 2] += C[c - 1]; c--; } }
    const z = a[a.length - 1], hi = Math.max(0, T - off[z] - m[z] * w[k] / 2); let j = 0; for (let b = 0; b < c; b++) { const v = Math.min(hi, Math.max(0, S[b] / B[b])); for (let q = 0; q < C[b]; q++, j++) U[a[j]] = off[a[j]] + v; } }
  let tot = 0, M = 0; for (let k = first + 1; k < K; k++) for (const i of lev[k]) { let d = Math.abs(U[i] - U[par[i]]) * f0[k]; if (k === first + 1) d *= .7; tot += d * d; if (d > M) M = d; } return tot / 2e3 * 473 / n + M * 3;
};
build(); let best = solve(12), cur = best, keep = kids.map(v => [...v]); const ch = kids.flatMap((v, i) => v.length > 1 ? [i] : []);
if (ch.length) { for (let q = 0; q < ch.length * 3; q++) { const v = kids[ch[q % ch.length]], a = rnd() * v.length | 0, b = rnd() * v.length | 0; [v[a], v[b]] = [v[b], v[a]]; } build(); cur = solve(12);
  for (let e = 0; e < evals; e++) { const t = 250 * (1 - e / evals) ** 2.5 + .3, i = ch[rnd() * ch.length | 0], v = kids[i], a = rnd() * v.length | 0, b = rnd() * v.length | 0; if (a === b) continue; const old = v.slice(); if (rnd() < .5) [v[a], v[b]] = [v[b], v[a]]; else v.splice(b, 0, v.splice(a, 1)[0]); build(); const z = solve(12); if (z < cur || rnd() < Math.exp((cur - z) / t)) { cur = z; if (z < best) { best = z; keep = kids.map(x => x.slice()); } } else kids[i] = old; } }
console.log(JSON.stringify({ cost: best, kids: keep }));
