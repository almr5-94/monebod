// Core: turns model.json + spec into a tree the layouts can draw. Runs unchanged in Node and in the browser.
(() => {
const L = globalThis.LCS ??= { layouts: {}, meta: {} };
const NOW = L.NOW = new Date().getFullYear();
L.hash = s => { let h = 2166136261; for (const c of String(s)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); h ^= h >>> 15; h = Math.imul(h, 2246822507); return ((h ^ h >>> 13) >>> 0) / 4294967296; };
L.clamp = (v, a, b) => Math.max(a, Math.min(b, v));
L.pol = (a, r) => [Math.cos(a) * r, Math.sin(a) * r];
L.lerp = (a, b, t) => a + (b - a) * t;
L.mix = (c1, c2, t) => { const p = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)); const a = p(c1), b = p(c2); return '#' + a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0')).join(''); };
L.lum = c => { const f = i => { const v = parseInt(c.slice(i, i + 2), 16) / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(1) + .7152 * f(3) + .0722 * f(5); };
L.inkOn = c => L.lum(c) > .3 ? '#1b1a17' : '#ffffff';
L.isAr = s => /[\u0600-\u06ff]/.test(s || '');
// Approximate advance width (em) without a font engine; Arabic joins make it narrower than Latin capitals.
L.tw = (s, size) => { let w = 0; for (const c of String(s)) w += /[\u064b-\u065f]/.test(c) ? 0 : /[\u0600-\u06ff]/.test(c) ? .5 : /[A-Z0-9MWmw]/.test(c) ? .64 : /[ .,'il|]/.test(c) ? .3 : .54; return w * size; };

L.terms = {
  en: { family: { item: 'person', items: 'people', birth: 'born', death: 'died', parent: 'Parents', child: 'Children', link: 'Married to', branch: 'Branch', gen: 'Generation' },
        org: { item: 'position', items: 'positions', birth: 'since', death: 'until', parent: 'Reports to', child: 'Direct reports', par: 'reports to', chi: 'manages', link: 'Works with', branch: 'Division', gen: 'Level' },
        other: { item: 'item', items: 'items', birth: 'from', death: 'to', parent: 'Comes from', child: 'Leads to', chi: 'leads to', link: 'Linked with', branch: 'Branch', gen: 'Level' },
        ui: { search: 'Find a name', how: 'How are two people related?', a: 'First name', b: 'Second name', show: 'Show the link', clear: 'Clear', center: 'Centre on', table: 'List view', chart: 'Chart view', ambient: 'Slow tour', legend: 'Colours', other: 'Other', none: 'No link found in this data', est: 'estimated', men: 'Men', women: 'Women', unknown: 'Not recorded', reset: 'Show all', save: 'Save picture', living: 'Living', steps: 'steps', now: 'now', drag: 'Drag to move, scroll or pinch to zoom, tap a name for details', drag3: 'Drag to turn, scroll or pinch to zoom, tap a point for details', meet: 'Shared ancestor', today: 'On this day', close: 'Close', father: 'father', mother: 'mother', par: 'comes from', son: 'son', daughter: 'daughter', chi: 'child', husband: 'husband', wife: 'wife', spo: 'spouse', noresult: 'No match', born: 'Born', place: 'Place', views: 'View', more: 'more' } },
  ar: { family: { item: 'فرد', items: 'فرداً', birth: 'وُلد', death: 'توفي', parent: 'الوالدان', child: 'الأبناء', link: 'الزواج', branch: 'الفرع', gen: 'الجيل' },
        org: { item: 'وظيفة', items: 'وظيفة', birth: 'منذ', death: 'حتى', parent: 'يتبع', child: 'يتبعه', par: 'يتبع', chi: 'يتبعه', link: 'يعمل مع', branch: 'القطاع', gen: 'المستوى' },
        other: { item: 'عنصر', items: 'عنصراً', birth: 'من', death: 'إلى', parent: 'الأصل', child: 'الفروع', link: 'مرتبط بـ', branch: 'الفرع', gen: 'المستوى' },
        ui: { search: 'ابحث عن اسم', how: 'ما صلة القرابة بين شخصين؟', a: 'الاسم الأول', b: 'الاسم الثاني', show: 'أظهر الصلة', clear: 'مسح', center: 'اجعله في المركز', table: 'عرض القائمة', chart: 'عرض الشجرة', ambient: 'جولة هادئة', legend: 'الألوان', other: 'أخرى', none: 'لا توجد صلة في هذه البيانات', est: 'تقديري', men: 'رجال', women: 'نساء', unknown: 'غير مسجل', reset: 'عرض الكل', save: 'حفظ صورة', living: 'أحياء', steps: 'خطوات', now: 'الآن', drag: 'اسحب للتحريك، ومرر للتكبير، واضغط على الاسم للتفاصيل', drag3: 'اسحب للتدوير، ومرر للتكبير، واضغط على النقطة للتفاصيل', meet: 'يلتقيان عند', today: 'في مثل هذا اليوم', close: 'إغلاق', father: 'الأب', mother: 'الأم', par: 'الأصل', son: 'الابن', daughter: 'الابنة', chi: 'فرع', husband: 'الزوج', wife: 'الزوجة', spo: 'الزوج', noresult: 'لا نتائج', born: 'الميلاد', place: 'المكان', views: 'طريقة العرض', more: 'آخرون' } }
};
L.T = (lang, kind) => ({ ...L.terms[lang].ui, ...(L.terms[lang][kind] || L.terms[lang].other) });

// ---- people → tree ----
L.prepare = (model, spec = {}) => {
  let people = model.people.map(p => ({ ...p, parents: [...p.parents] })), unions = model.unions || [];
  const P0 = new Map(people.map(p => [p.id, p]));
  const kids0 = new Map(people.map(p => [p.id, []])); for (const p of people) for (const q of p.parents) kids0.get(q)?.push(p.id);
  const sp0 = new Map(people.map(p => [p.id, []])); for (const u of unions) { sp0.get(u.a)?.push(u.b); sp0.get(u.b)?.push(u.a); }
  // scope: everyone | descendants of X | ancestors of X | within N steps of X
  const sc = spec.scope || {}; let keep = null;
  if (sc.root && P0.has(sc.root) && sc.type && sc.type !== 'all') {
    keep = new Set([sc.root]); let fr = [sc.root];
    if (sc.type === 'near') for (let d = 0; d < (sc.steps || 4); d++) fr = fr.flatMap(i => [...P0.get(i).parents, ...kids0.get(i), ...sp0.get(i)]).filter(i => !keep.has(i) && keep.add(i));
    else { while (fr.length) fr = fr.flatMap(i => sc.type === 'ancestors' ? P0.get(i).parents : kids0.get(i)).filter(i => !keep.has(i) && keep.add(i)); if (sc.type === 'descendants') for (const i of [...keep]) for (const s of sp0.get(i)) keep.add(s); }
  }
  if (keep) { people = people.filter(p => keep.has(p.id)); for (const p of people) p.parents = p.parents.filter(q => keep.has(q)); }
  const P = new Map(people.map(p => [p.id, p])); unions = unions.filter(u => P.has(u.a) && P.has(u.b));
  for (const p of people) { p.kids = []; p.sp = []; p.tk = []; p.att = []; p.tp = null; p.host = null; }
  for (const p of people) for (const q of p.parents) P.get(q).kids.push(p);
  for (const u of unions) { P.get(u.a).sp.push({ p: P.get(u.b), year: u.year }); P.get(u.b).sp.push({ p: P.get(u.a), year: u.year }); }
  // descendants of each parentless person decide who the main founder is
  const reach = r => { const s = new Set([r]), q = [r]; while (q.length) for (const k of q.pop().kids) if (!s.has(k)) { s.add(k); q.push(k); } return s; };
  const tops = people.filter(p => !p.parents.length); const lineage = spec.lineage || 'father';
  const cand = tops.filter(p => p.kids.length).map(p => [p, reach(p)]).sort((a, b) => b[1].size - a[1].size || (a[0].sex === 'F') - (b[0].sex === 'F'));
  const inTree = new Set(), roots = [];
  for (const [r, s] of cand) {
    if (inTree.has(r)) continue;
    let fresh = 0; for (const x of s) if (!inTree.has(x)) fresh++;
    if (fresh < 2 || r.sp.some(x => inTree.has(x.p)) ) continue;       // a married-in parent is not a new tree
    roots.push(r); for (const x of s) inTree.add(x);
  }
  for (const p of people) {
    const c = p.parents.map(q => P.get(q)).filter(q => inTree.has(q)); if (!c.length || !inTree.has(p) || roots.includes(p)) continue;
    const want = lineage === 'mother' ? 'F' : 'M'; p.tp = c.find(q => q.sex === want) || c[0]; p.tp.tk.push(p);
  }
  for (const p of people) if (!inTree.has(p)) { const h = p.sp.find(x => inTree.has(x.p))?.p || p.kids.flatMap(k => k.parents).map(q => P.get(q)).find(q => q !== p && inTree.has(q)); if (h) { p.host = h; h.att.push(p); } else { roots.push(p); inTree.add(p); } }
  // a person with no tree link of any kind is still placed, under the shared start point
  let root; if (roots.length === 1) root = roots[0];
  else { root = { id: '', name: '', virtual: true, parents: [], kids: [], sp: [], tk: roots, att: [], tp: null }; for (const r of roots) r.tp = root; }
  // years: fill gaps from relatives, marking every filled value as estimated
  const hasDates = people.filter(p => p.birth != null).length >= Math.max(2, people.length * .05);
  for (const p of people) p.y = p.birth ?? null;
  if (hasDates) for (let it = 0; it < 14; it++) for (const p of people) if (p.y == null) {
    const g = []; for (const k of p.kids) if (k.y != null) g.push(k.y - 28); for (const q of p.parents) { const y = P.get(q).y; if (y != null) g.push(y + 28); }
    for (const s of p.sp) if (s.p.y != null) g.push(s.p.y + (p.sex === 'F' ? 3 : -3)); if (p.tp) for (const s of p.tp.tk) if (s.y != null) g.push(s.y + 1);
    if (g.length) { p.y = Math.round(g.reduce((a, b) => a + b) / g.length); p.est = true; }
  }
  for (const p of people) p.tk.sort((a, b) => (a.y ?? 9999) - (b.y ?? 9999));
  if (root.virtual) root.tk.sort((a, b) => (b.kids.length > 0) - (a.kids.length > 0) || (a.y ?? 9999) - (b.y ?? 9999));
  const order = []; const st = [[root, root.virtual ? -1 : 0]];
  while (st.length) { const [n, d] = st.pop(); n.depth = d; for (const a of n.att) a.depth = d; order.push(n); for (let i = n.tk.length - 1; i >= 0; i--) st.push([n.tk[i], d + 1]); }
  for (let i = order.length - 1; i >= 0; i--) { const n = order[i]; n.size = (n.virtual ? 0 : 1) + n.att.length; n.leaves = 0; for (const k of n.tk) { n.size += k.size; n.leaves += k.leaves; } n.leaves ||= 1; n.own = 1 + n.att.length; n.w = n.own; let s = 0; for (const k of n.tk) s += k.w; n.w = Math.max(n.own, s); n.desc = n.size - n.own; }
  if (hasDates) { const g = {}; for (const n of order) if (!n.virtual && n.y != null) (g[n.depth] ??= []).push(n.y); for (const p of people) if (p.y == null) { const a = g[p.depth] || [1900]; p.y = Math.round(a.reduce((x, y) => x + y) / a.length); p.est = true; } }
  // branches: split the biggest until no branch swallows the picture
  const want = spec.branchCount || 8; let heads = root.tk.length ? [...root.tk] : [root];
  for (let g = 0; g < 60; g++) { heads.sort((a, b) => b.size - a.size); const h = heads[0]; if (!h || !h.tk.length || (heads.filter(x => x.size > people.length * .01).length >= want && h.size < people.length * .4) || heads.length > want * 6) break; if (h.size < 4) break; heads.splice(0, 1, ...h.tk); }
  heads.sort((a, b) => b.size - a.size);
  const branches = heads.map((h, i) => ({ i, head: h, name: h.name, size: h.size }));
  { const seen = {}; for (const b of branches) seen[b.name] = (seen[b.name] || 0) + 1; for (const b of branches) if (seen[b.name] > 1 && b.head.tp && !b.head.tp.virtual) b.name = model.meta?.lineage && L.isAr(b.name) && !b.head.tp.clan ? `${b.name} ${b.head.sex === 'F' ? 'بنت' : 'بن'} ${b.head.tp.name}` : `${b.name} (${b.head.tp.name})`; const s2 = {}; for (const b of branches) { s2[b.name] = (s2[b.name] || 0) + 1; if (s2[b.name] > 1) b.name += ` ${s2[b.name]}`; } }
  for (const b of branches) { const q = [b.head]; while (q.length) { const n = q.pop(); n.br = b.i; for (const a of n.att) a.br = b.i; q.push(...n.tk); } }
  const cross = unions.filter(u => { const a = P.get(u.a), b = P.get(u.b); return a.host !== b && b.host !== a; }).map(u => ({ a: P.get(u.a), b: P.get(u.b), year: u.year }));
  const extra = []; for (const p of people) for (const q of p.parents) { const o = P.get(q); if (o !== p.tp && o.host !== p.tp && !(p.tp && p.tp.sp?.some(s => s.p === o))) extra.push({ a: o, b: p }); }
  const ys = people.map(p => p.y).filter(y => y != null); const y0 = ys.reduce((a, b) => Math.min(a, b), Infinity), y1 = ys.reduce((a, b) => Math.max(a, b), -Infinity);
  const maxDepth = order.reduce((m, n) => Math.max(m, n.depth), 0);
  const F = { people, P, unions, root, roots, order, branches, cross, extra, hasDates, y0, y1, maxDepth, kind: model.meta?.kind || 'family', meta: model.meta || {} };
  const terms = L.T(spec.lang || (F.meta.script === 'arabic' ? 'ar' : 'en'), F.kind); F.terms = terms; F.lang = spec.lang || (F.meta.script === 'arabic' ? 'ar' : 'en');
  return F;
};
L.living = p => !p.death && !p.dead && (p.y == null || p.y > NOW - 105);
L.ancestorsOf = (F, id) => { const s = new Set(); const q = [F.P.get(id)]; while (q.length) for (const x of q.pop().parents) if (!s.has(x)) { s.add(x); q.push(F.P.get(x)); } return s; };

// ---- colour meaning ----
// At most 8 hues; everything beyond folds into one neutral "Other" so no colour ever stands for two things.
L.colorer = (F, spec, th) => {
  const pal = spec.palette?.length ? spec.palette : th.cat, by = spec.colorBy || 'branch', U = F.terms; let key, items;
  const top = f => { const c = new Map(); for (const p of F.people) { const v = f(p); if (v) c.set(v, (c.get(v) || 0) + 1); } const s = [...c].sort((a, b) => b[1] - a[1]); const h = s.slice(0, s.length > 8 ? 7 : 8); const m = new Map(h.map(([k], i) => [k, pal[i % pal.length]])); items = h.map(([k, n], i) => ({ label: k, color: pal[i], key: k, n })); const rest = F.people.length - h.reduce((a, b) => a + b[1], 0); if (rest) items.push({ label: s.length > 8 ? U.other : U.unknown, color: th.other, key: null, n: rest }); return p => m.has(f(p)) ? f(p) : null; };
  if (by === 'none') { items = []; return { of: () => th.accent, key: () => null, items }; }
  if (by === 'branch') { const many = F.branches.length > 8, k = many ? 7 : 8; key = p => p.br != null && p.br < k ? p.br : null; const pos = new Map(F.order.map((n, i) => [n, i])), sq = F.branches.slice(0, k).sort((a, b) => pos.get(a.head) - pos.get(b.head)); items = sq.map((b, i) => ({ label: b.name, color: pal[i % pal.length], key: b.i, n: b.size })); const rest = F.people.filter(p => key(p) == null).length; if (rest) items.push({ label: U.other, color: th.other, key: null, n: rest }); }
  else if (by === 'sex') { key = p => p.sex || null; items = [{ label: U.men, color: th.men || pal[0], key: 'M' }, { label: U.women, color: th.women || pal[1], key: 'F' }]; for (const i of items) i.n = F.people.filter(p => p.sex === i.key).length; const r = F.people.filter(p => !p.sex).length; if (r) items.push({ label: U.unknown, color: th.other, key: null, n: r }); }
  else if (by === 'living') { key = p => L.living(p) ? 'L' : 'D'; const wo = spec.show === 'women'; items = [{ label: wo && F.lang === 'ar' ? 'على قيد الحياة' : U.living, color: wo ? '#c2527c' : th.dark ? '#5cc08a' : '#2e7d4f', key: 'L' }, { label: F.lang === 'ar' ? (wo ? 'متوفيات' : 'متوفون') : 'Deceased', color: th.dark ? '#a79c8c' : '#8a7a66', key: 'D' }]; for (const i of items) i.n = F.people.filter(p => key(p) === i.key).length; }
  else if (by === 'kin') { // men and women of the family, those who married in, and those who have died
    const ar = F.lang === 'ar', w = F.people.some(p => p.host && p.sex === 'F'), h = F.people.some(p => p.host && p.sex !== 'F'); key = p => p.host ? 'W' : !L.living(p) ? 'D' : p.sex === 'F' ? 'F' : 'M';
    items = [{ label: U.men, color: '#2e7d4f', key: 'M' }, { label: U.women, color: '#c2527c', key: 'F' }, { label: ar ? (w && !h ? 'زوجات' : 'أزواج وزوجات') : w && !h ? 'Wives' : 'Married in', color: '#d9a13b', key: 'W' }, { label: ar ? 'متوفون' : 'Deceased', color: th.dark ? '#a79c8c' : '#8a7a66', key: 'D' }]; for (const i of items) i.n = F.people.filter(p => key(p) === i.key).length; items = items.filter(i => i.n); }
  else if (by === 'generation' || by === 'century') { // ordered → one ramp, light to dark
    const yr = F.people.map(p => p.y).filter(y => y != null), rg = yr.length ? Math.max(...yr) - Math.min(...yr) : 0, cs = rg <= 8 ? 1 : rg <= 40 ? 5 : rg <= 80 ? 10 : rg <= 180 ? 25 : 50;
    const val = by === 'generation' ? p => p.depth : p => p.y == null ? null : Math.floor(p.y / cs) * cs; const vs = [...new Set(F.people.map(val))].filter(v => v != null).sort((a, b) => a - b);
    const ramp = t => t < .5 ? L.mix(th.ramp[0], th.ramp[1], t * 2) : L.mix(th.ramp[1], th.ramp[2], t * 2 - 1); const m = new Map(vs.map((v, i) => [v, ramp(vs.length < 2 ? .6 : i / (vs.length - 1))]));
    key = val; items = vs.map(v => ({ label: by === 'generation' ? `${U.gen} ${v + (F.root.clan ? 0 : 1)}` : cs > 1 ? `${v}–${v + cs - 1}` : `${v}`, color: m.get(v), key: v, n: F.people.filter(p => val(p) === v).length }));
  } else key = top(by === 'place' ? p => p.place : by === 'group' ? p => p.group : by === 'title' ? p => p.title : p => p.attrs?.[by]);
  const cm = new Map(items.map(i => [i.key, i.color])); return { of: p => cm.get(key(p)) || th.other, key, items };
};

// ---- labels ----
// a long name on two lines, broken near the middle and never after a joining word
L.two = (t, from = 7) => { const w = t.split(' '); if (w.length < 3 || L.tw(t, 1) < from) return [t]; let b = null, bd = 1e9; for (let i = 1; i < w.length; i++) { if (/^(بن|بنت|ابن|bin|bint|ibn|al)$/i.test(w[i - 1])) continue; const d = Math.max(L.tw(w.slice(0, i).join(' '), 1), L.tw(w.slice(i).join(' '), 1)); if (d < bd) { bd = d; b = i; } } return b ? [w.slice(0, b).join(' '), w.slice(b).join(' ')] : [t]; };
L.colorTitle = (F, k) => { const ar = F.lang === 'ar', org = F.kind === 'org', fam = F.kind === 'family', t = F.terms; return { branch: t.branch, generation: t.gen, place: t.place, living: ar ? 'الحالة' : 'Status', sex: ar ? 'الجنس' : 'Men and women', century: ar ? (fam ? 'فترة الميلاد' : 'فترة البداية') : fam ? 'Birth period' : 'Start period', group: org ? (ar ? 'الإدارة' : 'Department') : fam ? (ar ? 'البيت' : 'House') : (ar ? 'المجموعة' : 'Group') }[k] || t.legend; };
L.labeler = (F, spec) => {
  const lb = spec.label || {}, nm = lb.name || 'given';
  // three-part name through the real father; a family name shared by all of them is said once, at the end
  const chain = p => { const a = [p]; let q = p; const dad = x => { const c = x.parents.map(i => F.P.get(i)).filter(Boolean); return c.find(y => y.sex === 'M') || c.find(y => y.sex !== 'F') || null; }; for (let i = 0; i < 2; i++) { q = dad(q); if (!q || q.virtual || q.anon) break; a.push(q); } if (a.length < 2) return p.name; const w = a.map(x => x.name.split(/\s+/)), last = w[0][w[0].length - 1], same = w.every(x => x.length > 1 && x[x.length - 1] === last), ar = L.isAr(p.name), n = w.map(x => (same ? x.slice(0, -1) : x).join(' ')); return n[0] + (ar ? (p.sex === 'F' ? ' بنت ' : ' بن ') : ' ') + n.slice(1).join(ar ? ' بن ' : ' ') + (same ? ' ' + last : ''); };
  // the whole line of fathers; it stops at a hidden person, and a family name at the top is added without "bin"
  const line = (p, max = 99) => { if (p.anon) return F.terms.living; const ar = L.isAr(p.name), a = [p.name]; let q = p, s = ''; for (let i = 0; i < max; i++) { const c = q.parents.map(x => F.P.get(x)).filter(Boolean), d = c.find(y => y.sex === 'M') || c.find(y => y.sex !== 'F'); if (!d || d.virtual || d.anon) break; if (d.clan) { s = ' ' + d.name; break; } a.push((ar ? (i || p.sex !== 'F' ? ' بن ' : ' بنت ') : i || p.sex !== 'F' ? ' bin ' : ' bint ') + d.name); q = d; } return a.join('') + s; };
  const name = p => { let s = p.virtual ? '' : p.anon ? F.terms.living : F.meta.lineage && nm === 'chain' ? line(p, 2) : nm === 'line' ? line(p) : nm === 'chain' ? chain(p) : nm === 'first' ? p.name.split(/\s+/)[0] : nm === 'full' && p.group && !p.name.includes(p.group) ? `${p.name} ${p.group}` : p.name; return s || '—'; };
  const dates = p => p.anon ? '' : p.birth == null && p.death == null ? '' : `${p.birth ?? '?'}–${p.death ?? (L.living(p) ? '' : '?')}`;
  const extra = p => lb.extra === 'dates' ? dates(p) : lb.extra === 'place' ? p.place || '' : lb.extra === 'title' ? p.title || '' : lb.extra === 'kids' ? (p.kids.length ? `${p.kids.length}` : '') : '';
  return { name, line, dates, extra, full: p => { const e = extra(p); return e ? `${name(p)} ${e}` : name(p); }, fit: (s, size, w) => { if (L.tw(s, size) <= w) return s; let c = [...s]; while (c.length > 2 && L.tw(c.join(''), size) > w - size * .5) c.pop(); return c.join('').trim() + '…'; } };
};

// ---- shortest family link ----
// people asking how two names are related mean by blood first; a marriage link is used when it is much shorter
L.kinship = (F, a, b) => {
  const near = L.nearest(F, a, b), blood = L.bloodline(F, a, b); if (!near || !blood) return near || blood; const plain = /^u*d*s?$/.test(near.slice(1).map(s => s.rel[0]).join('')); return !plain || blood.length <= near.length + (near.length > 2 ? 4 : 0) ? blood : near;
};
L.bloodline = (F, a, b) => {
  const up = s => { const m = new Map([[s, null]]); let q = [s]; while (q.length) { const n = []; for (const i of q) for (const x of F.P.get(i)?.parents || []) if (!m.has(x)) { m.set(x, i); n.push(x); } q = n; } return m; }, trail = (m, x) => { const o = []; for (let c = x; c != null; c = m.get(c)) o.push(c); return o; };
  const A = up(a), B = up(b); let best = null; for (const x of A.keys()) if (B.has(x)) { const p = trail(A, x), q = trail(B, x), n = p.length + q.length; if (!best || n < best.n) best = { n, p, q }; }
  return best && [...best.p.reverse().map((id, i) => ({ id, rel: i ? 'up' : undefined })), ...best.q.slice(1).map(id => ({ id, rel: 'down' }))];
};
L.nearest = (F, a, b) => {
  const from = new Map([[a, null]]); let q = [a];
  while (q.length && !from.has(b)) { const nx = []; for (const i of q) { const p = F.P.get(i); const nb = [...p.parents.map(x => [x, 'up']), ...p.kids.map(k => [k.id, 'down']), ...p.sp.map(s => [s.p.id, 'sp'])]; for (const [x, r] of nb) if (!from.has(x)) { from.set(x, [i, r]); nx.push(x); } } q = nx; }
  if (!from.has(b)) return null; const path = []; let c = b; while (c != null) { const f = from.get(c); path.unshift({ id: c, rel: f?.[1] }); c = f?.[0]; } return path;
};
// the relationship in words: "Omar is Hind's first cousin", «هند: ابنة عم عمر»; `meet` is the shared ancestor
L.kinName = (F, path, name) => {
  if (F.kind !== 'family' || !path || path.length < 2) return null; const ar = F.lang === 'ar', P = i => F.P.get(i), A = name(P(path[0].id)), B = name(P(path[path.length - 1].id)), sx = (p, m, f, n) => p.sex === 'F' ? f : p.sex === 'M' ? m : n ?? m;
  const wed = path.length > 1 && path[path.length - 1].rel === 'sp', q = wed ? path.slice(0, -1) : path, r = q.slice(1).map(s => s.rel[0]).join(''), sp = wed ? P(path[path.length - 1].id) : null, spw = sp && (ar ? sx(sp, 'زوج', 'زوجة') : sx(sp, 'husband', 'wife', 'spouse'));
  if (!r) return { text: ar ? `${B}: ${spw} ${A}` : `${B} is ${A}'s ${spw}` }; const far = { text: ar ? `${B} و${A}: صلة عن طريق الزواج` : `${B} and ${A} are linked through marriage` }; if (!/^u*d*$/.test(r)) return far;
  const u = r.lastIndexOf('u') + 1, d = r.length - u, b = P(q[q.length - 1].id), meet = u && d && u + d > 2 ? P(q[u].id) : null, up1 = u ? P(q[1].id) : null; let w, tail = '';
  const pa = P(q[0].id).parents, pb = b.parents, half = u === 1 && d === 1 && !wed && pa.length === 2 && pb.length === 2 && pa.filter(i => pb.includes(i)).length === 1;
  if (ar) {
    const dad = up1 && sx(up1, 'والد', 'والدة');
    if (!d) w = u === 1 ? sx(b, 'والد', 'والدة') : u === 2 ? sx(b, 'جد', 'جدة') : u === 3 ? `${sx(b, 'جد', 'جدة')} ${dad}` : sx(b, 'جد أعلى لـ', 'جدة عليا لـ');
    else if (!u) w = d === 1 ? sx(b, 'ابن', 'ابنة') : d === 2 ? sx(b, 'حفيد', 'حفيدة') : 'من ذرية';
    else { const kid = d === 1 ? '' : d === 2 ? sx(b, 'ابن ', 'ابنة ') : d === 3 ? sx(b, 'حفيد ', 'حفيدة ') : null, s = P(q[u + 1].id); if (u === 1 && kid != null) { w = kid + (kid ? sx(s, 'أخ', 'أخت') : sx(s, 'أخو', 'أخت')); if (half) tail = P(q[1].id).sex === 'F' ? ' من الأم' : ' من الأب'; } else if (u <= 3 && kid != null) { const by = P(q[u - 1].id); w = kid + (by.sex === 'F' ? sx(s, 'خال', 'خالة') : sx(s, 'عم', 'عمة')) + (u === 3 ? ` ${dad}` : ''); } else w = null; }
    if (!w) return { text: wed ? far.text : `${B} و${A}: قرابة بعيدة`, meet }; return { text: `${B}: ${wed ? spw + ' ' : ''}${w}${w.endsWith('لـ') ? '' : ' '}${A}${tail}`, meet };
  }
  const gr = n => n > 3 ? `${n}-times-great-` : 'great-'.repeat(Math.max(0, n));
  if (!d) w = u === 1 ? sx(b, 'father', 'mother', 'parent') : gr(u - 2) + sx(b, 'grandfather', 'grandmother', 'grandparent'); else if (!u) w = d === 1 ? sx(b, 'son', 'daughter', 'child') : gr(d - 2) + sx(b, 'grandson', 'granddaughter', 'grandchild');
  else if (u === 1 && d === 1) w = (half ? 'half-' : '') + sx(b, 'brother', 'sister', 'sibling'); else if (u === 1) w = gr(d - 2) + sx(b, 'nephew', 'niece', 'niece or nephew'); else if (d === 1) w = gr(u - 2) + sx(b, 'uncle', 'aunt', 'aunt or uncle');
  else { const k = Math.min(u, d) - 1, m = Math.abs(u - d); w = `${['', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth'][k] || k + 'th'} cousin${m ? `, ${m === 1 ? 'once' : m === 2 ? 'twice' : m + ' times'} removed` : ''}`; }
  return { text: wed ? `${B} is the ${spw} of ${A}'s ${w}` : `${B} is ${A}'s ${w}`, meet };
};
L.relWord = (F, s) => { const p = F.P.get(s.id), t = F.terms, fam = F.kind === 'family'; return s.rel === 'up' ? (fam && p.sex ? (p.sex === 'M' ? t.father : t.mother) : t.par) : s.rel === 'down' ? (fam && p.sex ? (p.sex === 'M' ? t.son : t.daughter) : t.chi) : s.rel === 'sp' ? (p.sex === 'M' ? t.husband : p.sex === 'F' ? t.wife : t.spo) : ''; };

// ---- scene: a flat list of marks that both the canvas viewer and the SVG writer understand ----
L.Scene = class {
  constructor() { this.items = []; this.at = new Map(); this.b = [1e9, 1e9, -1e9, -1e9]; this.notes = []; }
  grow(x, y, r = 0) { const b = this.b; if (x - r < b[0]) b[0] = x - r; if (y - r < b[1]) b[1] = y - r; if (x + r > b[2]) b[2] = x + r; if (y + r > b[3]) b[3] = y + r; }
  path(d, o = {}) { this.items.push({ t: 'p', d, ...o }); return this; }           // o: stroke w fill op id a b dash
  poly(pts, o = {}) { let d = ''; pts.forEach((p, i) => { d += (i ? 'L' : 'M') + p[0].toFixed(2) + ' ' + p[1].toFixed(2); this.grow(p[0], p[1]); }); return this.path(d + (o.open ? '' : 'Z'), o); }
  dot(x, y, r, o = {}) { this.items.push({ t: 'c', x, y, r, ...o }); this.grow(x, y, r); return this; }
  rect(x, y, w, h, o = {}) { this.items.push({ t: 'r', ...o, sw: o.w || (o.stroke ? 1 : 0), x, y, w, h }); this.grow(x, y); this.grow(x + w, y + h); return this; }
  pic(key, x, y, w, h, o = {}) { this.items.push({ t: 'i', key, x, y, w, h, ...o }); const [a, b] = o.rot && o.rot % 180 ? [h, w] : [w, h]; this.grow(x - a / 2, y - b / 2); this.grow(x + a / 2, y + b / 2); return this; } // a painted piece from spec.art, x and y at its middle; print only
  text(x, y, s, str, o = {}) { if (str) { this.items.push({ t: 't', x, y, s, str: String(str), ...o }); if (!o.nogrow) { const w = L.tw(str, s), a = o.anchor === 'middle' ? .5 : o.anchor === 'end' ? 1 : 0, c = Math.cos(o.rot || 0), n = Math.sin(o.rot || 0); this.grow(x - w * a * c, y - w * a * n, s / 2); this.grow(x + w * (1 - a) * c, y + w * (1 - a) * n, s / 2); } } return this; }
  put(p, x, y, r) { this.at.set(p.id, { x, y, r }); }
};
const f2 = n => (+n).toFixed(2);
L.link = (x0, y0, x1, y1) => `M${f2(x0)} ${f2(y0)}L${f2(x1)} ${f2(y1)}`;
L.curve = (x0, y0, cx, cy, dx, dy, x1, y1) => `M${f2(x0)} ${f2(y0)}C${f2(cx)} ${f2(cy)} ${f2(dx)} ${f2(dy)} ${f2(x1)} ${f2(y1)}`;
L.quad = (x0, y0, cx, cy, x1, y1) => `M${f2(x0)} ${f2(y0)}Q${f2(cx)} ${f2(cy)} ${f2(x1)} ${f2(y1)}`;
L.arc = (r, a0, a1, cx = 0, cy = 0) => { const p = L.pol(a0, r), q = L.pol(a1, r); return `M${f2(cx + p[0])} ${f2(cy + p[1])}A${f2(r)} ${f2(r)} 0 ${Math.abs(a1 - a0) > Math.PI ? 1 : 0} ${a1 > a0 ? 1 : 0} ${f2(cx + q[0])} ${f2(cy + q[1])}`; };
L.sector = (r0, r1, a0, a1) => { const p = L.pol(a0, r0), q = L.pol(a0, r1), s = L.pol(a1, r1), t = L.pol(a1, r0), g = a1 - a0 > Math.PI ? 1 : 0; return `M${f2(p[0])} ${f2(p[1])}L${f2(q[0])} ${f2(q[1])}A${f2(r1)} ${f2(r1)} 0 ${g} 1 ${f2(s[0])} ${f2(s[1])}L${f2(t[0])} ${f2(t[1])}A${f2(r0)} ${f2(r0)} 0 ${g} 0 ${f2(p[0])} ${f2(p[1])}Z`; };
L.smooth = pts => { let d = `M${f2(pts[0][0])} ${f2(pts[0][1])}`; for (let i = 0; i < pts.length - 1; i++) { const a = pts[i - 1] || pts[i], b = pts[i], c = pts[i + 1], e = pts[i + 2] || c; d += `C${f2(b[0] + (c[0] - a[0]) / 6)} ${f2(b[1] + (c[1] - a[1]) / 6)} ${f2(c[0] - (e[0] - b[0]) / 6)} ${f2(c[1] - (e[1] - b[1]) / 6)} ${f2(c[0])} ${f2(c[1])}`; } return d; };
// ribbon between two points whose width changes along a cubic
L.ribbon = (p0, c0, c1, p1, w0, w1) => { const L1 = [], R1 = []; for (let i = 0; i <= 10; i++) { const t = i / 10, u = 1 - t, b = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t], x = b[0] * p0[0] + b[1] * c0[0] + b[2] * c1[0] + b[3] * p1[0], y = b[0] * p0[1] + b[1] * c0[1] + b[2] * c1[1] + b[3] * p1[1], g = [3 * u * u, 6 * u * t, 3 * t * t]; let dx = g[0] * (c0[0] - p0[0]) + g[1] * (c1[0] - c0[0]) + g[2] * (p1[0] - c1[0]), dy = g[0] * (c0[1] - p0[1]) + g[1] * (c1[1] - c0[1]) + g[2] * (p1[1] - c1[1]); const n = Math.hypot(dx, dy) || 1, w = L.lerp(w0, w1, t) / 2; dx /= n; dy /= n; L1.push([x - dy * w, y + dx * w]); R1.unshift([x + dy * w, y - dx * w]); } return L1.concat(R1); };

// angles: every person owns a private wedge, so two people can only share a direction if one descends from the other
L.wedges = (F, a0 = -Math.PI / 2, sweep = Math.PI * 2, gapShare = .06) => {
  const nb = Math.max(1, F.branches.length), gap = F.root.w * gapShare / nb, tot = F.root.w + gap * nb; const u = sweep / tot; let extra = 0; F.root.a0 = 0;
  for (const n of F.order) { let c = n.a0; const s = n.tk.reduce((q, k) => q + k.w, 0); c += Math.max(0, (n.w - s) / 2); for (const k of n.tk) { k.a0 = c; c += k.w; } }
  const seen = new Set(); for (const n of F.order) { if (n.br != null && !seen.has(n.br)) { seen.add(n.br); extra += gap; } n.shift = extra; }
  for (const n of F.order) { n.span = n.w * u; const own = n.own; n.am = a0 + (n.a0 + n.w / 2 + (n.shift || 0)) * u; if (n.tk.length) { const f = n.tk[0], l = n.tk[n.tk.length - 1]; n.am = a0 + ((f.a0 + f.w / 2 + f.shift) + (l.a0 + l.w / 2 + l.shift)) / 2 * u; } n.slot = u; const step = Math.min(u, n.span / own); n.att.forEach((q, i) => { q.am = n.am + step * ((i >> 1) + 1) * (i % 2 ? -1 : 1) * (own > 1 ? 1 : 0); q.slot = u; q.span = u; }); if (!n.tk.length && n.att.length) { const k0 = n.am - step * (own - 1) / 2; n.am = k0; n.att.forEach((q, i) => q.am = k0 + step * (i + 1)); } }
  return u;
};
// push sorted angles apart until each has at least `min`, moving as little as possible
L.spread = (arr, min) => { const it = arr.map(v => ({ p: v, n: 1, s: v })); const bl = []; it.forEach((x, i) => { let b = { s: x.s - i * min, n: 1 }; while (bl.length && bl[bl.length - 1].s / bl[bl.length - 1].n > b.s / b.n) { const q = bl.pop(); b = { s: b.s + q.s, n: b.n + q.n }; } bl.push(b); }); const out = []; for (const b of bl) for (let k = 0; k < b.n; k++) out.push(b.s / b.n + out.length * min); return out; };

// ---- weighted Voronoi by power-diagram clipping; k siblings cost O(k²) so the whole tree stays fast ----
L.area = p => { let a = 0; for (let i = 0, n = p.length; i < n; i++) { const q = p[(i + 1) % n]; a += p[i][0] * q[1] - q[0] * p[i][1]; } return Math.abs(a) / 2; };
L.centroid = p => { let a = 0, x = 0, y = 0; for (let i = 0, n = p.length; i < n; i++) { const q = p[(i + 1) % n], c = p[i][0] * q[1] - q[0] * p[i][1]; a += c; x += (p[i][0] + q[0]) * c; y += (p[i][1] + q[1]) * c; } return Math.abs(a) < 1e-12 ? [p.reduce((s, q) => s + q[0], 0) / p.length, p.reduce((s, q) => s + q[1], 0) / p.length] : [x / 3 / a, y / 3 / a]; };
// widest horizontal room for a line of text of height h centred on (x, y) inside a polygon
L.chord = (p, x, y, h) => { let m = Infinity; for (const yy of [y - h / 2, y, y + h / 2]) { let l = -Infinity, r = Infinity; for (let i = 0, n = p.length; i < n; i++) { const a = p[i], b = p[(i + 1) % n]; if ((a[1] > yy) !== (b[1] > yy)) { const q = a[0] + (b[0] - a[0]) * (yy - a[1]) / (b[1] - a[1]); if (q <= x) l = Math.max(l, q); else r = Math.min(r, q); } } m = Math.min(m, 2 * Math.min(x - l, r - x)); } return m === Infinity ? 0 : Math.max(0, m); };
L.fitText = (p, c, str, max) => { let s = max; const w = Math.max(1, L.tw(str, 1)); for (let i = 0; i < 14; i++) { const k = L.chord(p, c[0], c[1], s) * .9 / w; if (k >= s) break; s = Math.max(k, s * .82); } return s; };
// sorted angles on a full circle: start after the widest gap, then even out if there is no room to spare
L.spreadCircle = (arr, min) => { const n = arr.length; if (n < 2) return [...arr]; let g = -1, at = 0; for (let i = 0; i < n; i++) { const d = i ? arr[i] - arr[i - 1] : arr[0] + 2 * Math.PI - arr[n - 1]; if (d > g) { g = d; at = i; } } const r = [...arr.slice(at), ...arr.slice(0, at).map(v => v + 2 * Math.PI)]; let o = L.spread(r, min); const room = 2 * Math.PI - min; if (o[n - 1] - o[0] > room + 1e-9) { const m = (o[0] + o[n - 1]) / 2; o = o.map((_, i) => m - Math.PI + (i + .5) * 2 * Math.PI / n); } return [...o.slice(n - at), ...o.slice(0, n - at)]; };
const clip = (p, nx, ny, c) => { const o = []; for (let i = 0, n = p.length; i < n; i++) { const a = p[i], b = p[(i + 1) % n], da = a[0] * nx + a[1] * ny - c, db = b[0] * nx + b[1] * ny - c; if (da <= 0) o.push(a); if ((da < 0 && db > 0) || (da > 0 && db < 0)) { const t = da / (da - db); o.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]); } } return o; };
L.inside = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c; return c; };
L.power = (poly, w, seed, start) => { // poly must be convex for exact cells; the coastline shapes are close enough to it
  const k = w.length; if (k === 1) return [poly]; const A = L.area(poly), W = w.reduce((a, b) => a + b, 0), c = L.centroid(poly), R = Math.sqrt(A / Math.PI);
  const S = w.map((_, i) => { if (start?.[i]) return [...start[i]]; const a = i * 2.39996 + L.hash(seed) * 6.28, r = R * .75 * Math.sqrt((i + .5) / k); let q = [c[0] + Math.cos(a) * r, c[1] + Math.sin(a) * r]; for (let t = 0; t < 6 && !L.inside(poly, q[0], q[1]); t++) q = [L.lerp(q[0], c[0], .3), L.lerp(q[1], c[1], .3)]; return q; });
  const V = w.map(v => A * v / W / Math.PI * .3); let cells = [];
  for (let it = 0; it < (k > 40 ? 18 : 34); it++) {
    cells = S.map((s, i) => { let q = poly; for (let j = 0; j < k && q.length > 2; j++) if (j !== i) { const t = S[j], nx = t[0] - s[0], ny = t[1] - s[1]; q = clip(q, nx, ny, (t[0] * t[0] + t[1] * t[1] - s[0] * s[0] - s[1] * s[1] + V[i] - V[j]) / 2); } return q; });
    for (let i = 0; i < k; i++) { const q = cells[i], a = q.length > 2 ? L.area(q) : 0, goal = A * w[i] / W; if (a > 0) S[i] = L.centroid(q); else S[i] = [L.lerp(S[i][0], c[0], .2), L.lerp(S[i][1], c[1], .2)]; V[i] += (goal - a) / Math.PI * .55; }
    // keep every site inside its own cell: cap weight differences by site distance
    for (let i = 0; i < k; i++) { let m = Infinity; for (let j = 0; j < k; j++) if (j !== i) m = Math.min(m, (S[i][0] - S[j][0]) ** 2 + (S[i][1] - S[j][1]) ** 2 + V[j]); if (V[i] > m * .96) V[i] = m * .96; }
  }
  return cells;
};
// one cell per person; a person with descendants keeps a cell of their own inside their family's region
L.treemap = (F, shape, opt = {}) => {
  F.root.region = shape; const wt = opt.own || (n => 1);
  for (let i = F.order.length - 1; i >= 0; i--) { const n = F.order[i]; n.tw = (n.virtual ? 0 : wt(n)) + n.att.reduce((s, a) => s + wt(a), 0) + n.tk.reduce((s, k) => s + k.tw, 0); }
  for (const n of F.order) {
    const g = n.region; if (!g || g.length < 3) continue; const parts = []; if (!n.virtual) parts.push({ self: n, w: wt(n) }); for (const a of n.att) parts.push({ self: a, w: wt(a) }); for (const k of n.tk) parts.push({ k, w: k.tw });
    const A = L.area(g), c = L.centroid(g), from = n.entry || c; let start;
    if (opt.directed && parts.length > 1) { const dx = c[0] - from[0], dy = c[1] - from[1], len = Math.hypot(dx, dy) || 1, R = Math.sqrt(A / Math.PI), ux = dx / len || 0, uy = dy / len || -1; let ki = 0, kn = n.tk.length; start = parts.map(p => { if (p.self) return [c[0] - ux * R * .6 + (p.self === n ? 0 : uy * R * .25), c[1] - uy * R * .6 - (p.self === n ? 0 : ux * R * .25)]; const t = kn > 1 ? ki++ / (kn - 1) - .5 : 0, a = Math.atan2(uy, ux) + t * 3.6; return [c[0] + Math.cos(a) * R * .5, c[1] + Math.sin(a) * R * .5]; }).map(q => { for (let t = 0; t < 8 && !L.inside(g, q[0], q[1]); t++) q = [L.lerp(q[0], c[0], .35), L.lerp(q[1], c[1], .35)]; return q; }); }
    const cells = L.power(g, parts.map(p => p.w), n.id + n.name, start);
    parts.forEach((p, i) => { const q = cells[i]; if (p.self) { p.self.cell = q; p.self.c = q.length > 2 ? L.centroid(q) : c; } else { p.k.region = q.length > 2 ? q : [[c[0], c[1]], [c[0] + .01, c[1]], [c[0], c[1] + .01]]; p.k.entry = n.virtual ? from : n.c || c; } });
  }
};
})();
