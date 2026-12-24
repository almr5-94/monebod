#!/usr/bin/env python3
"""Painted family tree wall prints, from the family's own list to checked print files.

  family_tree.py read  <family file> work/                       read the list, say what it holds, prepare the questions
  family_tree.py make  work/ --family "Al Salem" --who men,women,everyone [--draft]   paint, then check every name
  family_tree.py check work/family.json sheet.svg men|women|everyone                  check one finished sheet again

Reads .csv .tsv .xlsx .ged .json .txt. Needs Python 3 with numpy and Pillow (openpyxl for Excel), Node 18+ and Chrome or Chromium.
"""
import argparse, collections as C, html, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent; NB = '\u00a0'; SHEETS = ('men', 'women', 'everyone')
SIZES = [(1000, 700), (1200, 850), (1500, 1100), (2000, 1400), (2500, 1700), (3000, 2000)]
READABLE = 3.5   # millimetres: a letter this tall is read comfortably from about a metre
TITLES = {'ar': dict(men='شجرة عائلة {}', women='بنات عائلة {}', everyone='شجرة عائلة {}', both='شجرة عائلة {} الكبرى'),
          'en': dict(men='The {} Family Tree', women='The Daughters of the {} Family', everyone='The {} Family Tree', both='The Great {} Family Tree')}
load = lambda f: json.loads(Path(f).read_text(encoding='utf-8'))
def save(f, d): Path(f).parent.mkdir(parents=True, exist_ok=True); Path(f).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8'); return f
def node(*a):
    r = subprocess.run(['node', str(HERE / 'studio.mjs'), *map(str, a)], capture_output=True, text=True, env={**os.environ, 'PYTHON': sys.executable})
    if r.returncode: raise RuntimeError((r.stderr or r.stdout).strip()[-900:])
    return r.stdout

# ---------- the family ----------
def shape(m):
    """Who is born into the family, who married in, and which generation each person is in, worked out from the parent links alone."""
    P = {str(p['id']): p for p in m['people']}; mates = C.defaultdict(list)
    for u in m.get('unions') or []: mates[str(u['a'])].append(str(u['b'])); mates[str(u['b'])].append(str(u['a']))
    folks = {i: [str(x) for x in p.get('parents') or [] if str(x) in P] for i, p in P.items()}
    kids = {x for q in folks.values() for x in q}
    married = {i for i in P if not folks[i] and any(folks[j] or P[j].get('sex') == 'M' and P[i].get('sex') == 'F' for j in mates[i])}
    gen = {}
    def up(i, seen=()):
        if i in gen: return gen[i]
        if i in seen: return 1
        q = folks[i]; own = [x for x in q if x not in married] or q; dad = next((x for x in own if P[x].get('sex') == 'M'), own[0] if own else None)
        gen[i] = 1 + up(dad, (*seen, i)) if dad else 1; return gen[i]
    for i in P:
        if i not in married: up(i)
    for i in married: gen[i] = max((gen.get(j, 1) for j in mates[i] if j not in married), default=1)
    return P, folks, mates, married, gen, kids

def fold(s):
    s = re.sub('[\u064b-\u0652\u0640]', '', s.strip().lower())
    for a, b in (('[أإآٱ]', 'ا'), ('ة(?!\\w)', 'ه'), ('ى(?!\\w)', 'ي'), ('[\\s\u00a0\\-\'’]+', '')): s = re.sub(a, b, s)
    return s
def spellings(m):
    g = C.defaultdict(C.Counter)
    for p in m['people']:
        n = p.get('name', '').strip()
        if n and len(n.split()) < 3: g[fold(n)][n] += 1
    return [[dict(name=n, times=k) for n, k in c.most_common()] for c in g.values() if len(c) > 1]
def unify(m):
    to = {v['name']: g[0]['name'] for g in spellings(m) for v in g[1:]}; log = []
    for p in m['people']:
        n = p.get('name', '').strip()
        if n in to: p['asWritten'] = p['name']; p['name'] = to[n]; log.append(dict(id=p['id'], was=n, now=to[n]))
    return log

def short_wives(m):
    """Women who married in are often written with a whole line of descent. On the big sheet: first name and family name."""
    P, folks, mates, married, *_ = shape(m); log = []
    for i in married:
        p = P[i]; w = p['name'].split()
        if len(w) < 2: continue
        k = 2 if w[0] in ('عبد', 'أم', 'ام', 'أبو', 'ابو') and len(w) > 2 else 1; first, rest = w[:k], w[k:]
        now = NB.join(first + ([] if not rest else ['آل', rest[-1]] if len(rest) > 1 and rest[-2] in ('ال', 'آل') else rest[-2:] if len(rest) > 1 and rest[-2].lower() in ('al', 'bin', 'el') else rest[-1:]))
        if now.replace(NB, ' ') != p['name']: log.append(dict(id=i, was=p['name'], now=now.replace(NB, ' '))); p['asWritten'] = p['name']
        p['name'] = now
    return log

def lineage(m):
    """The family's own line: everyone reached from the founder through fathers. A daughter's children belong to their father's family, unless no father is written for them."""
    P, folks, mates, married, *_ = shape(m); own = {}
    def born(i, seen=()):
        if i in own: return own[i]
        if i in seen: return True
        q = folks[i]; dad = next((x for x in q if P[x].get('sex') == 'M'), q[0] if q else None)
        own[i] = i not in married if dad is None else born(dad, (*seen, i)); return own[i]
    for i in P: born(i)
    return {i for i in P if own[i]}
def men_line(m):
    P, folks, *_ = shape(m); own = lineage(m); ok = {}
    def up(i):
        if i not in ok: ok[i] = False; q = [x for x in folks[i] if x in own and P[x].get('sex') != 'F']; ok[i] = i in own and P[i].get('sex') != 'F' and (not folks[i] or any(up(x) for x in q))
        return ok[i]
    return {i for i in P if up(i)}
def beside_each(m):
    """Someone who married in and is written under two husbands (or wives) stands beside each of them, not only the first."""
    P, folks, mates, married, *_ = shape(m); log = []
    for i in married:
        for h in list(dict.fromkeys(mates[i]))[1:]:
            n = f'{i}@{h}'; m['people'].append({**json.loads(json.dumps(P[i])), 'id': n})
            for u in m['unions']:
                if {str(u['a']), str(u['b'])} == {i, h}: u.update({k: n for k in 'ab' if str(u[k]) == i})
            for p in m['people']:
                q = [str(x) for x in p.get('parents') or []]
                if i in q and h in q: p['parents'] = [n if x == i else x for x in q]
            log.append((P[i]['name'], P[h]['name']))
    return log
def alone(m, again):
    """Couples whose two names do not stand together on the sheet with everyone."""
    P, folks, mates, married, *_ = shape(m); bad = []; nm = lambda i: P[i]['name'].replace(NB, ' ')
    for i in P:
        if i in married: bad += [f'{nm(i)} beside {nm(h)}' for h in [h for h in dict.fromkeys(mates[i]) if f'{i}@{h}' not in again][1:]]
        else: bad += [f'{nm(i)} beside {nm(h)}' for h in dict.fromkeys(mates[i]) if h not in married and P[i].get('sex') == 'F' and f'{i}@{h}' not in again]
    return bad
def only(m, keep):
    for p in m['people']: p['parents'] = [x for x in p.get('parents') or [] if str(x) in keep]
    m['people'] = [p for p in m['people'] if str(p['id']) in keep]; m['unions'] = [u for u in m.get('unions') or [] if str(u['a']) in keep and str(u['b']) in keep]; return m
def sheet_model(m, who):
    m = json.loads(json.dumps(m)); return (m, (short_wives(m), beside_each(m))[0]) if who == 'everyone' else (only(m, men_line(m) if who == 'men' else lineage(m)), [])
def expected(m, who):
    """Everyone who must be on the sheet, worked out from the family's list, not from the picture."""
    P, folks, mates, married, gen, _ = shape(m)
    if who == 'everyone': return set(P), set()
    if who == 'men': return men_line(m), set()
    own = lineage(m); want = {i for i in own if P[i].get('sex') == 'F' and folks[i]}; line = set()
    for i in want:
        while True:
            q = [x for x in folks[i]]; i = next((x for x in q if P[x].get('sex') == 'M'), q[0] if q else None)
            if i is None or i in line: break
            if i not in want: line.add(i)
    return want, line

def settings(m, who, title, lang, colour=None, theme='manuscript', detail=None, art=None, font='naskh'):
    known = any(p.get('dead') or p.get('death') for p in m['people'])
    s = dict(title=title, subtitle='', views=['mushajjar'], outputs=['print'], theme=theme, font=font, lang=lang, levels='round', colorBy=colour or ('kin' if who == 'everyone' else 'living' if known else 'branch'),
             label=dict(name='given', extra='none'), scope=dict(type='all'), lineage='father', living='full', dates='estimate', spouses=True)
    if who == 'women': s['show'] = 'women'
    if who == 'everyone': s['repeatPartners'] = True
    if detail: s['paintDetail'] = detail
    if art: s['art'] = {k: {**v, 'file': str((Path(art).parent / v['file']).resolve())} for k, v in load(art).items()}
    return s

# ---------- read ----------
def read(o):
    w = Path(o.work); w.mkdir(parents=True, exist_ok=True); f = w / 'family.json'
    a = [sys.executable, str(HERE / 'ingest.py'), o.file, '-o', str(f), '--kind', 'family', '--hijri', o.hijri] + (['--sheet', o.sheet] if o.sheet else []) + (['--map', *o.map] if o.map else [])
    r = subprocess.run(a, capture_output=True, text=True)
    if r.returncode: sys.exit((r.stderr or r.stdout).strip()[-900:])
    if r.stderr.strip(): print(r.stderr.strip())
    m = load(f); changed = unify(m) if o.unify else []; save(f, m); P, folks, mates, married, gen, _ = shape(m); lang = 'ar' if m['meta']['script'] == 'arabic' else 'en'
    n = lambda t: sum(bool(t(i, p)) for i, p in P.items()); dead = n(lambda i, p: p.get('dead') or p.get('death'))
    roots = [i for i in P if not folks[i] and i not in married]
    own = lineage(m); ml = men_line(m); facts = dict(people=len(P), generations=max(gen.values()), start=[P[i]['name'] for i in roots][:12], startCount=len(roots), men=n(lambda i, p: p.get('sex') == 'M'), women=n(lambda i, p: p.get('sex') == 'F'), sexUnknown=n(lambda i, p: not p.get('sex')),
                 womenBornInFamily=n(lambda i, p: p.get('sex') == 'F' and folks[i] and i in own), daughtersChildren=n(lambda i, p: i not in own and i not in married), menThroughMotherOnly=[P[i]['name'] for i in P if i in own and P[i].get('sex') == 'M' and i not in ml], marriedIn=len(married), deceased=dead, statusKnown=dead > 0, marriagesInsideFamily=sum(folks.get(str(u['a']), []) != [] and folks.get(str(u['b']), []) != [] for u in m.get('unions') or []),
                 columns=m['meta'].get('mapped'), columnsNotUsed=m['meta'].get('unused'), language=lang, spellings=spellings(m), unified=changed,
                 doubts={t: [dict(id=i['id'], name=P.get(str(i['id']), {}).get('name', ''), note=i['note']) for i in m['issues'] if i['type'] == t] for t in dict.fromkeys(i['type'] for i in m['issues'])})
    if two := [dict(id=i, name=P[i]['name'], note='written as the mother of children of ' + ' and '.join(P[j]['name'] for j in mates[i]) + '; one woman, or two with the same name?') for i in P if i in married and P[i].get('sex') == 'F' and len(set(mates[i])) > 1]: facts['doubts']['wife_of_two_men'] = two
    can = [s for s in SHEETS if s != 'women' or facts['womenBornInFamily'] >= 8]
    if not facts['women']: can = ['everyone']
    def fit(s):
        sm, _ = sheet_model(m, s)
        if len(sm['people']) < 8: return s, None
        mf, sf = save(w / f'.{s}.model.json', sm), save(w / f'.{s}.spec.json', settings(sm, s, 'x', lang))
        try: return s, [dict(cm=[z['mm'][0] // 10, z['mm'][1] // 10], letters=z['typical'], smallest=z['smallest']) for z in json.loads(node('measure', mf, sf, ','.join(f'{a}x{b}' for a, b in SIZES)))]
        finally: mf.unlink(); sf.unlink()
    with ThreadPoolExecutor(3) as ex: sizes = {s: z for s, z in ex.map(fit, can) if z}
    facts['sheets'] = {s: dict(names=len(set().union(*expected(m, s))), sizes=z, recommended=next((x['cm'] for x in z if x['letters'] >= READABLE), z[-1]['cm'])) for s, z in sizes.items()}
    facts['questions'] = questions(facts); save(w / 'facts.json', facts); tell(facts); print(f'\nEverything above, and the questions to ask, are in {w / "facts.json"}')

WHO = dict(men=('Men', 'Every man in the line, fathers to sons'), women=('Women of the family', 'Every woman born into the family; their fathers are shown small, wives from other families are left out'), everyone=('Everyone', 'Every name on the list, wives beside their husbands'))
def questions(f):
    q = []; sh = f['sheets']; lab = lambda s: f"{WHO[s][0]}"
    if len(sh) > 1: q.append(dict(id='who', question='Who should be on the tree? Each choice is its own print.', header='Who', multiSelect=True, options=[dict(label=lab(s), description=f"{WHO[s][1]} ({v['names']} names)") for s, v in sh.items()]))
    cm = lambda s, k: sh[s]['sizes'][max(0, min(len(sh[s]['sizes']) - 1, [z['cm'] for z in sh[s]['sizes']].index(sh[s]['recommended']) + k))]
    line = lambda k: '; '.join(f"{lab(s).lower()} {cm(s, k)['cm'][0]} × {cm(s, k)['cm'][1]} cm, letters {cm(s, k)['letters']:.1f} mm" for s in sh)
    if sh:
        op = [dict(label='Comfortable to read (Recommended)', description=line(0))] + [dict(label=l, description=line(k)) for k, l in ((-1, 'One size smaller'), (1, 'One size larger')) if line(k) != line(0)]
        q.append(dict(id='size', question='How large should the print be? Letters of about 3 mm are read from a metre away.', header='Size', multiSelect=False, options=op))
    if f['statusKnown']: q.append(dict(id='colour', question='What should the colours of the name plates show?', header='Colours', multiSelect=False, options=[dict(label='Living and deceased (Recommended)', description='Two quiet colours; on the sheet with everyone, women and wives get their own'), dict(label='Family branches', description="One colour for each of the founder's branches"), dict(label='Generations', description='One colour for each generation')]))
    if f['spellings']: q.append(dict(id='spelling', question='The same name is written in more than one way. Use one spelling?', header='Spelling', multiSelect=False, options=[dict(label='Use the most common (Recommended)', description='; '.join(' / '.join(v['name'] for v in g) for g in f['spellings'][:6])[:300]), dict(label='Keep as written', description='Print each name exactly as it stands in the list')]))
    q.append(dict(id='title', question='What title should the panel at the foot of the tree carry?', header='Title', multiSelect=False, options=[dict(label='Family name only (Recommended)', description=TITLES[f['language']]['men'].format('…')), dict(label='My own words', description='Type the title exactly as it should be printed')])); return q
def tell(f):
    print(f"{f['people']} people in {f['generations']} generations: {f['men']} men, {f['women']} women" + (f", {f['sexUnknown']} with no sex recorded" if f['sexUnknown'] else '') + f". {f['womenBornInFamily']} women were born into the family, {f['marriedIn']} people married in, {f['marriagesInsideFamily']} marriages join two branches.")
    if f['daughtersChildren']: print(f"{f['daughtersChildren']} people descend from a daughter and another family's man; they appear only on the sheet with everyone.")
    if f['menThroughMotherOnly']: print(f"{len(f['menThroughMotherOnly'])} men have only a mother written for them, so they are not on the men's sheet: " + ', '.join(f['menThroughMotherOnly'][:12]))
    print(f"The tree starts from {', '.join(f['start'])}" + (f" and {f['startCount'] - 12} more" if f['startCount'] > 12 else '') + '.' + (f" {f['startCount']} starting points: several of them may be missing a father in the list." if f['startCount'] > 1 else ''))
    print(f"Marked deceased: {f['deceased']}." if f['statusKnown'] else 'Nothing says who is living or deceased, so plates are coloured by branch.'); print('Columns used:', f['columns'], '| not used:', f['columnsNotUsed'])
    for g in f['spellings']: print('Spelled differently:', ' / '.join(f"{v['name']} ({v['times']})" for v in g))
    for c in f['unified']: print(f"Now one spelling: {c['was']} -> {c['now']} ({c['id']})")
    for t, l in f['doubts'].items(): print(f'Doubt, {t.replace("_", " ")}: {len(l)}, for example', '; '.join(f"{x['name'] or x['id']}: {x['note']}" for x in l[:3]))
    for s, v in f['sheets'].items(): print(f"Sheet '{s}': {v['names']} names; letters " + ', '.join(f"{z['cm'][0]}x{z['cm'][1]} cm {z['letters']:.1f} mm" for z in v['sizes']) + f"; recommended {v['recommended'][0]}x{v['recommended'][1]} cm")
    if not f['sheets']: print('Too few people to fill a crown (at least 8 are needed).')

# ---------- check ----------
def check(m, svg, who):
    """Compare the names in the finished picture with the family's list."""
    P, folks, mates, married, gen, _ = shape(m); want, line = expected(m, who); clan = any(p.get('clan') for p in m['people']); s = Path(svg).read_text(encoding='utf-8')
    box = [float(x) for x in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', s).groups()]
    G = [(float(x), float(y), html.unescape(i), int(g), html.unescape(t).replace(NB, ' ')) for x, y, i, g, t in re.findall(r'<text transform="translate\(([-\d.]+) ([-\d.]+)\)[^>]*?data-id="([^"]*)" data-gen="(\d+)"[^>]*>([^<]*)<', s)]
    again = [g for g in G if '@' in g[2]]; G = [g for g in G if '@' not in g[2]]; n = C.Counter(g[2] for g in G); nm = lambda i: P[i]['name'].replace(NB, ' ') if i in P else i
    first = lambda i: {w.split()[0] for w in (P[i]['name'], P[i].get('asWritten') or P[i]['name']) if w.split()}
    r = dict(sheet=who, onTheList=len(want), connectingFathers=len(line), drawn=len(G), namedAgainBesideHusband=len(again), missing=[nm(i) for i in sorted(want | line) if not n[i]], drawnTwice=[nm(i) for i, k in n.items() if k > 1], notAskedFor=[g[4] for g in G if g[2] not in want | line],
             wrongName=[f'{g[4]} for {nm(g[2])}' for g in G if g[2] in P and g[4].split()[0].rstrip('…') not in first(g[2]) and not any(f.startswith(g[4].split()[0].rstrip('…')) for f in first(g[2]))], wrongGeneration=[g[4] for g in G if g[2] in P and g[3] + clan not in ({gen[j] for j in mates[g[2]]} if g[2] in married else {gen[g[2]]})], offTheSheet=[g[4] for g in G + again if g[0] < 40 or g[1] < 40 or g[0] > box[0] - 40 or g[1] > box[1] - 40], notBesideSpouse=alone(m, {g[2] for g in again}) if who == 'everyone' else [])
    r['pass'] = bool(G) and not any(r[k] for k in ('missing', 'drawnTwice', 'notAskedFor', 'wrongName', 'wrongGeneration', 'offTheSheet', 'notBesideSpouse')); return r

# ---------- make ----------
def aside(f, old):
    if f.exists(): old.mkdir(parents=True, exist_ok=True); shutil.move(str(f), str(old / f.name))
def make(o):
    w = Path(o.work); m = load(w / 'family.json'); facts = load(w / 'facts.json'); lang = o.lang or facts['language']; who = [s for s in SHEETS if s in o.who.split(',')]; bad = set(o.who.split(',')) - set(SHEETS)
    if bad or not who: sys.exit(f'--who takes {", ".join(SHEETS)}; got {o.who}')
    if no := [s for s in who if s not in facts['sheets']]: sys.exit(f'This list has too few people for: {", ".join(no)}')
    pick = lambda v: dict(x.split('=', 1) for x in v or [] if '=' in x and x.split('=', 1)[0] in SHEETS) | {'*': x for x in v or [] if x.split('=', 1)[0] not in SHEETS}
    ttl, siz = pick(o.title), pick(o.size); out = Path(o.out) if o.out else w / ('drafts' if o.draft else 'print'); stamp = time.strftime('%Y%m%d-%H%M%S'); out.mkdir(parents=True, exist_ok=True)
    if '*' in ttl and len(who) > 1: sys.exit('Give each sheet its own title: --title men="..." women="..."')
    if not o.family and any(s not in ttl and '*' not in ttl for s in who): sys.exit('Give the family name with --family, or a title for every sheet with --title')
    def title(s): return ttl.get(s) or ttl.get('*') or TITLES[lang]['both' if s == 'everyone' and 'men' in who else s].format(o.family)
    def size(s):
        z = siz.get(s) or siz.get('*') or 'recommended'; a = [x['cm'] for x in facts['sheets'][s]['sizes']]; k = a.index(facts['sheets'][s]['recommended'])
        if z in ('recommended', 'smaller', 'larger'): return [10 * c for c in a[max(0, min(len(a) - 1, k + dict(recommended=0, smaller=-1, larger=1)[z]))]]
        x = re.fullmatch(r'(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)', z.strip().lower())
        if not x or not all(300 <= 10 * float(v) <= 6000 for v in x.groups()): sys.exit(f'Size "{z}" is not understood; write centimetres as 150x110 (30 to 600), or recommended, smaller, larger')
        return [round(10 * float(v)) for v in x.groups()]
    if len({title(s) for s in who}) < len(who): sys.exit('Two sheets have the same title; their files would overwrite each other')
    plan = {s: (title(s), size(s)) for s in who}
    def one(s):
        t0 = time.time(); sm, short = sheet_model(m, s); d = out / f'.{s}-{stamp}'; d.mkdir(); mf = save(d / 'model.json', sm)
        sp = settings(sm, s, plan[s][0], lang, o.colour, o.theme, o.detail or (1.5 if o.draft else None), o.art, o.font); sp['printMm'] = plan[s][1]; sp.update({'siblings': 'given'} if o.keep_order else {}); sf = save(d / 'spec.json', sp)
        print(f'{s}: painting {plan[s][1][0] // 10} × {plan[s][1][1] // 10} cm…', flush=True)
        try: node('build', mf, sf, d / 'o')
        except RuntimeError as e: return dict(sheet=s, title=plan[s][0], error=str(e), check={'pass': False})
        r = load(d / 'o/report.json')
        if 'round' not in r: return dict(sheet=s, title=plan[s][0], error='; '.join(r['warnings']) or 'the painted tree was not drawn', check={'pass': False})
        files = {}
        for f in r['files']:
            f = Path(f['file']); g = out / f.name; aside(g, out / 'components' / stamp); shutil.move(str(f), str(g)); files['preview' if g.suffix == '.png' else g.suffix[1:]] = str(g.resolve())
        ck = check(m, files['svg'], s); ck['namesCovered'] = [' / '.join(x).replace(NB, ' ') for x in r['round']['covered']]; ck['pass'] = ck['pass'] and not ck['namesCovered']; p = r['print'][0]
        res = dict(sheet=s, title=plan[s][0], cm=p['cm'], letterMm=p['typicalNameMm'], smallestLetterMm=p['smallestNameMm'], pictureDpi=p['pictureDpi'], files=files, check=ck, warnings=r['warnings'], notes=r.get('notes', []), shortenedNames=short, seconds=round(time.time() - t0))
        shutil.rmtree(d); print(f"{s}: {'every name checked' if ck['pass'] else 'CHECK FAILED'}, {ck['drawn']} names, letters {p['typicalNameMm']} mm, {res['seconds']} s", flush=True); return res
    with ThreadPoolExecutor(o.at_once) as ex: res = list(ex.map(one, who))
    rep = dict(draft=bool(o.draft), family=o.family, sheets=res, unifiedSpellings=facts['unified'], ok=all(r['check']['pass'] and not r.get('error') for r in res)); save(out / 'report.json', rep)
    for r in res:
        print(f"\n{r['sheet']}: {r['title']}" + (f"\n  NOT MADE: {r['error']}" if r.get('error') else f"\n  {r['cm'][0]} × {r['cm'][1]} cm, letters {r['letterMm']} mm (smallest {r['smallestLetterMm']}), painted picture {r['pictureDpi']} dots per inch"))
        for k, v in r.get('files', {}).items(): print(f'  {k}: {v}')
        for k, v in r['check'].items():
            if isinstance(v, list) and v: print(f'  PROBLEM, {k}: {len(v)}: ' + ', '.join(v[:8]))
        for x in r.get('warnings', []): print('  warning:', x)
        for x in r.get('notes', []): print('  note:', x.replace('Set "siblings": "given" to keep the order of the list.', 'Use --keep-order to keep the order of the list.'))
        if r.get('shortenedNames'): print(f"  {len(r['shortenedNames'])} wives' names shortened, for example {r['shortenedNames'][0]['was']} -> {r['shortenedNames'][0]['now']}")
    print('\nReport:', out / 'report.json'); sys.exit(0 if rep['ok'] else 1)

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = a.add_subparsers(dest='do', required=True)
    r = s.add_parser('read'); r.add_argument('file'); r.add_argument('work'); r.add_argument('--sheet'); r.add_argument('--map', nargs='*', default=[]); r.add_argument('--hijri', default='auto', choices=['yes', 'no', 'auto']); r.add_argument('--unify', action='store_true', help='write each name in its most common spelling')
    k = s.add_parser('make'); k.add_argument('work'); k.add_argument('--family', default='', help='family name as it should appear in the title'); k.add_argument('--who', default='men'); k.add_argument('--size', nargs='*', help='recommended, smaller, larger or 150x110 (cm); per sheet: women=150x110'); k.add_argument('--title', nargs='*', help='one title, or men="..." women="..."')
    k.add_argument('--colour', choices=['living', 'branch', 'generation', 'sex', 'kin']); k.add_argument('--theme', default='manuscript'); k.add_argument('--font', default='naskh', choices=['naskh', 'amiri'], help='lettering of the names'); k.add_argument('--lang', choices=['ar', 'en']); k.add_argument('--draft', action='store_true', help='coarse painting in a minute or two'); k.add_argument('--detail', type=float); k.add_argument('--art', help='own painted pieces, see references/look.md'); k.add_argument('--keep-order', action='store_true', help='brothers and sisters in the order of the list, instead of where they fit best'); k.add_argument('--out'); k.add_argument('--at-once', type=int, default=2)
    c = s.add_parser('check'); c.add_argument('model'); c.add_argument('svg'); c.add_argument('who', choices=SHEETS)
    o = a.parse_args()
    if o.do == 'read': read(o)
    elif o.do == 'make': make(o)
    else: r = check(load(o.model), o.svg, o.who); print(json.dumps(r, ensure_ascii=False, indent=1)); sys.exit(0 if r['pass'] else 1)
if __name__ == '__main__': main()
