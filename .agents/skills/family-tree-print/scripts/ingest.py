#!/usr/bin/env python3
"""Read any lineage-shaped file and write one normalised model.json.

  ingest.py <file> [-o model.json] [--sheet NAME] [--map role=Column ...] [--hijri yes|no|auto] [--title T]

Reads: GEDCOM .ged, .csv/.tsv, .xlsx, .json (flat, nodes+links, or nested children), indented .txt/.md outlines.
Roles for --map: id name parent father mother spouse sex status birth death place death_place lat lon group title marriage source target
The model keeps everything found; problems are listed in model["issues"] and never silently fixed away.
"""
import argparse, csv, io, json, re, sys
from pathlib import Path

DIG = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
ROLES = {
 'id': ['id','code','key','personid','nodeid','ref','no','number','الرقم','رقم','المعرف','الرمز','الرمزالتعريفي','رمزالتعريف','رمزالفرد','رقمالفرد','المعرفالفريد'],
 'name': ['name','fullname','person','label','title_name','member','employee','employeename','الاسم','الاسمالكامل','اسم','اسمالفرد'],
 'given': ['first','firstname','givenname','given','الاسمالاول','الاسمالأول'],
 'surname': ['last','lastname','surname','familyname','اللقب','العائلة'],
 'parent': ['parent','parentid','parentname','manager','managerid','reportsto','supervisor','parentcode','reportstoid','الأصل','رمزالأصل','رمزالاصل','رقمالأصل','معرفالأصل','رمزالأب','رمزالوالد','المدير','الرئيسالمباشر','التابعلـ'],
 'father': ['father','fatherid','fathername','dad','الأب','الاب','اسمالأب','اسمالاب','رقمالأب','رقمالاب','الوالد'],
 'mother': ['mother','motherid','mothername','mum','mom','الأم','الام','اسمالأم','اسمالام','رقمالأم','الوالدة'],
 'spouse': ['spouse','spouses','spouseid','husband','wife','wives','partner','marriedto','الزوج','الزوجة','الزوجات','الزوج/الزوجة'],
 'sex': ['sex','gender','الجنس','النوع'],
 'status': ['status','living','alive','isliving','vitalstatus','deceased','isdead','الحالة','حالةالحياة','علىقيدالحياة','متوفى'],
 'birth': ['birth','born','birthyear','birthdate','dob','dateofbirth','yearofbirth','start','startyear','startdate','founded','year','from','الميلاد','تاريخالميلاد','سنةالميلاد','المولد'],
 'death': ['death','died','deathyear','deathdate','dod','dateofdeath','yearofdeath','end','endyear','enddate','to','الوفاة','تاريخالوفاة','سنةالوفاة'],
 'place': ['place','birthplace','placeofbirth','city','town','location','country','region','مكانالميلاد','المكان','المدينة','البلد','المنطقة'],
 'death_place': ['deathplace','placeofdeath','lastplace','residence','currentplace','currentcity','مكانالوفاة','السكن','الإقامة'],
 'lat': ['lat','latitude'], 'lon': ['lon','lng','long','longitude'],
 'group': ['group','branch','house','clan','tribe','department','dept','division','category','type','sector','الفرع','الفخذ','البيت','القسم','الإدارة','الادارة','القطاع'],
 'title': ['title','position','role','jobtitle','occupation','profession','job','المهنة','الوظيفة','المسمىالوظيفي'],
 'marriage': ['marriage','marriageyear','marriagedate','married','الزواج','سنةالزواج','تاريخالزواج'],
 'source': ['source','fromid','src'], 'target': ['target','toid','dst'],
}
norm = lambda s: re.sub(r'[\s_\-.()#:]+', '', str(s)).lower()

def year_of(v, hijri, issues, who):
    """-> (year, 'MM-DD' or None). Hijri years are converted only when marked, or when the caller says so."""
    if v is None or str(v).strip() == '': return None, None
    if hasattr(v, 'year'): return v.year, f'{v.month:02d}-{v.day:02d}'
    s = str(v).translate(DIG)
    m = re.search(r'(?<!\d)(\d{3,4})(?!\d)', s) if not re.fullmatch(r'\s*\d+(\.0+)?\s*', s) else re.search(r'(\d+)', s)
    if not m: 
        issues.append(('unreadable_date', who, str(v))); return None, None
    y = int(m.group(1))
    if re.search(r'\bB\.?C', s, re.I): y = -y
    marked = bool(re.search(r'هـ|ه\b|\bA\.?H\b|hijri|@#DHIJRI', s, re.I))
    if hijri == 'yes' or (hijri == 'auto' and marked): return round(y * 0.970229 + 621.5643), None
    md = None
    d = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if d: md = f'{int(d[2]):02d}-{int(d[3]):02d}'
    else:
        d = re.search(r'(\d{1,2})\s+(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)', s, re.I)
        if d: md = f"{'JANFEBMARAPRMAYJUNJULAUGSEPOCTNOVDEC'.index(d[2].upper())//3+1:02d}-{int(d[1]):02d}"
    if not -4000 < y < 2200: issues.append(('impossible_year', who, str(v))); return None, None
    return y, md

def sex_of(v):
    s = norm(v or '')
    if s in ('m','male','man','ذكر','رجل','son','1'): return 'M'
    if s in ('f','female','woman','أنثى','انثى','امرأة','daughter','2'): return 'F'
    return None

NO = ('لا','no','n','false','0','none','-','—')
def dead_of(v, head):
    """True deceased, False living, None not said. A yes/no column is read by what its heading asks."""
    s = norm(v or '')
    if s in ('متوفى','متوفي','متوفاة','متوفية','ميت','ميتة','مرحوم','المرحوم','رحمهالله','رحمهاالله','dead','deceased','died','late','d'): return True
    if s in ('حي','حية','حيه','علىقيدالحياة','living','alive','live','l'): return False
    asks_dead = norm(head) in ('deceased','isdead','متوفى')
    if s in ('yes','y','true','1','نعم'): return asks_dead
    if s in NO and s: return None if s in ('-','—','none') else not asks_dead
    return None

def decode(raw):
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'): return raw.decode('utf-16')
    for e in ('utf-8-sig', 'cp1256', 'cp1252'):
        try: return raw.decode(e)
        except UnicodeDecodeError: pass
    return raw.decode('latin-1')

class Model:
    def __init__(s): s.p = {}; s.u = []; s.links = []; s.issues = []; s.src = {}
    def add(s, id, **k):
        id = str(id).strip()
        if id in s.p: s.issues.append(('duplicate_id', id, k.get('name') or '')); return s.p[id]
        s.p[id] = dict(id=id, parents=[], **{a: b for a, b in k.items() if b not in (None, '')}); return s.p[id]
    def union(s, a, b, year=None):
        if a == b or a not in s.p or b not in s.p: return
        for u in s.u:
            if {u['a'], u['b']} == {a, b}:
                if year and not u.get('year'): u['year'] = year
                return
        s.u.append({k: v for k, v in dict(a=a, b=b, year=year).items() if v is not None})

def gedcom(text, M, hijri):
    recs, stack = [], []
    for ln in text.splitlines():
        m = re.match(r'\s*(\d+)\s+(?:(@[^@]+@)\s+)?(\S+)(?:\s(.*))?$', ln)
        if not m: continue
        lv, xr, tag, val = int(m[1]), m[2], m[3], (m[4] or '').strip()
        n = dict(tag=tag, val=val, x=xr, kids=[])
        stack = stack[:lv]
        if lv == 0: recs.append(n)
        elif stack: stack[-1]['kids'].append(n)
        stack.append(n)
    get = lambda n, *t: next((k for k in n['kids'] if k['tag'] == t[0]), None) if len(t) == 1 else (lambda q: get(q, *t[1:]) if q else None)(get(n, t[0]))
    val = lambda n, *t: (get(n, *t) or {}).get('val')
    for r in recs:
        if r['tag'] != 'INDI': continue
        nm = re.sub(r'\s+', ' ', (val(r, 'NAME') or '').replace('/', ' ')).strip()
        sur = re.search(r'/([^/]+)/', val(r, 'NAME') or '')
        b, bmd = year_of(val(r, 'BIRT', 'DATE'), hijri, M.issues, r['x']); d, dmd = year_of(val(r, 'DEAT', 'DATE'), hijri, M.issues, r['x'])
        q = M.add(r['x'].strip('@'), name=nm, sex=sex_of(val(r, 'SEX')), birth=b, death=d, birthMD=bmd, deathMD=dmd,
              place=val(r, 'BIRT', 'PLAC'), group=(sur[1].strip() if sur else None), title=val(r, 'OCCU'), dead=(True if get(r, 'DEAT') else None))
        mv = []
        for k in r['kids']:
            if k['tag'] in ('BIRT', 'RESI', 'DEAT', 'EMIG', 'IMMI') and val(k, 'PLAC'):
                y, _ = year_of(val(k, 'DATE'), hijri, [], '')
                e = dict(year=y, place=val(k, 'PLAC')); la, lo = val(k, 'PLAC', 'MAP', 'LATI'), val(k, 'PLAC', 'MAP', 'LONG')
                if la and lo:
                    e['lat'] = float(la.strip('NS')) * (-1 if 'S' in la else 1); e['lon'] = float(lo.strip('EW')) * (-1 if 'W' in lo else 1)
                mv.append(e)
        if mv: q['moves'] = mv
    for r in recs:
        if r['tag'] != 'FAM': continue
        h, w = [(val(r, t) or '').strip('@') for t in ('HUSB', 'WIFE')]
        if h and w: M.union(h, w, year_of(val(r, 'MARR', 'DATE'), hijri, [], '')[0])
        for k in r['kids']:
            if k['tag'] == 'CHIL':
                c = M.p.get(k['val'].strip('@'))
                if c: c['parents'] += [x for x in (h, w) if x in M.p and x not in c['parents']]
                else: M.issues.append(('missing_person', k['val'], 'child in ' + str(r['x'])))
    M.src['format'] = 'gedcom'

def table(rows, M, hijri, override):
    rows = [r for r in rows if any(str(c).strip() for c in r if c is not None)]
    # the header is the row (first 10) matching the most known column names
    score = lambda r: sum(any(norm(c) in v for v in ROLES.values()) for c in r if c is not None)
    h = max(range(min(10, len(rows))), key=lambda i: score(rows[i]))
    head = [str(c).strip() if c is not None else '' for c in rows[h]]; body = rows[h+1:]
    col = {}
    for role, names in ROLES.items():
        for i, c in enumerate(head):
            if norm(c) in [norm(n) for n in names] and i not in col.values(): col.setdefault(role, i); 
    # second look: the same words with "employee", "member" ... around them
    who = r'(employees?|emp|staff|persons?|people|members?|individual|worker|child|الموظف|موظف|الفرد|فرد|الشخص|العضو|الابن)'
    for role, names in ROLES.items():
        if role in col: continue
        for i, c in enumerate(head):
            t = re.sub(f'^{who}|{who}$', '', norm(c)); f = [t]
            if role in ('parent', 'father', 'mother', 'spouse'): f.append(re.sub(r'^(رقم|كود|معرف|اسم)|(id|no|number|code|name|badge)$', '', norm(c)))
            if t and i not in col.values() and any(x and x != norm(c) and x in [norm(n) for n in names] for x in f): col[role] = i; break
    for role, c in override.items():
        if c not in head: sys.exit(f'--map {role}={c}: no such column. Columns are: {head}')
        col = {r: i for r, i in col.items() if i != head.index(c)}; col[role] = head.index(c)
    # parents given as codes but no id column recognised: take the column that holds those codes
    cell = lambda r, i: re.sub(r'\.0$', '', str(r[i]).translate(DIG)).strip() if i < len(r) and r[i] is not None else ''
    refs = {cell(r, col[k]) for r in body for k in ('parent', 'father', 'mother') if k in col} - {''}
    if refs and 'id' not in col and 'source' not in col:
        for i, c in enumerate(head):
            v = [cell(r, i) for r in body]
            if i != col.get('name') and i not in [col.get(k) for k in ('parent', 'father', 'mother', 'spouse')] and len(set(v)) == len(v) and len(refs & set(v)) >= .6 * len(refs):
                col = {k: j for k, j in col.items() if j != i}; col['id'] = i; break
    M.src.update(format='table', columns=head, mapped={r: head[i] for r, i in col.items()}, header_row=h+1,
                 unused=[c for i, c in enumerate(head) if c and i not in col.values()])
    g = lambda r, role: (r[col[role]] if role in col and col[role] < len(r) else None)
    txt = lambda v: re.sub(r'\.0$', '', str(v).translate(DIG)).strip() if v is not None else ''
    if 'source' in col and 'target' in col:
        for r in body:
            a, b = txt(g(r, 'source')), txt(g(r, 'target'))
            for x in (a, b):
                if x and x not in M.p: M.add(x, name=x)
            if a and b and a != b and a not in M.p[b]['parents']: M.p[b]['parents'].append(a)
        return
    if 'name' not in col and 'given' not in col: sys.exit(f'No name column found. Columns are: {head}. Say which is which with --map name=... father=... etc.')
    names, pend = {}, []
    # a column that says the same thing on every row is no fact about anyone
    telling = {i for i in range(len(head)) if len({txt(r[i]) for r in body if i < len(r)}) > 1}
    for n, r in enumerate(body, 1):
        nm = txt(g(r, 'name')) or ' '.join(x for x in (txt(g(r, 'given')), txt(g(r, 'surname'))) if x)
        id = txt(g(r, 'id')) or f'r{n}'
        if not nm: M.issues.append(('no_name', id, ''))
        if id in M.p: M.issues.append(('duplicate_id', id, nm)); id = f'{id}~{n}'
        b, bmd = year_of(g(r, 'birth'), hijri, M.issues, id); d, dmd = year_of(g(r, 'death'), hijri, M.issues, id)
        num = lambda v: float(txt(v)) if re.fullmatch(r'-?\d+(\.\d+)?', txt(v)) else None
        q = M.add(id, name=nm, sex=sex_of(g(r, 'sex')), birth=b, death=d, birthMD=bmd, deathMD=dmd, place=txt(g(r, 'place')), group=txt(g(r, 'group')) or txt(g(r, 'surname')),
                  title=txt(g(r, 'title')), lat=num(g(r, 'lat')), lon=num(g(r, 'lon')))
        dd = dead_of(g(r, 'status'), head[col['status']]) if 'status' in col else None
        if dd: q['dead'] = True
        ex = {head[i]: txt(r[i]) for i in range(min(len(head), len(r))) if head[i] and i not in col.values() and i in telling and norm(txt(r[i])) not in NO and txt(r[i])}
        if ex: q['attrs'] = ex
        dp = txt(g(r, 'death_place'))
        if dp and dp != q.get('place'): q['moves'] = [dict(year=b, place=q.get('place')), dict(year=d or (b + 25 if b else None), place=dp)] if q.get('place') else [dict(year=b, place=dp)]
        names.setdefault(nm, []).append(id)
        pend.append((id, {k: txt(g(r, k)) for k in ('parent', 'father', 'mother', 'spouse')}, year_of(g(r, 'marriage'), hijri, [], '')[0]))
    homes = {}
    def find(ref, who, what, make):
        if ref in M.p: return ref
        c = names.get(ref)
        if c:
            if len(c) > 1: M.issues.append(('ambiguous_name', who, f'{what} "{ref}" matches {len(c)} people; first used'))
            return c[0]
        M.issues.append(('added_from_reference', who, f'{what} "{ref}" had no row of their own'))
        id = 'x:' + ref; M.add(id, name=ref, **({'sex': make} if make else {})); names[ref] = [id]; return id
    # "Fatima" as a mother in two different households is two women, not one
    for id, k, my in pend:
        m, dad = k['mother'], k['father'] or k['parent']
        if m and dad and ' ' not in m and m not in M.p and m not in names: homes.setdefault(m, {}).setdefault(dad, len(homes.get(m, {})))
    for id, k, my in pend:
        sx = M.p[id].get('sex'); m, dad = k['mother'], k['father'] or k['parent']
        if len(homes.get(m, {})) > 1 and dad:
            x = f'x:{m}~{homes[m][dad]}'
            if x not in M.p: M.add(x, name=m, sex='F'); M.issues.append(('added_from_reference', id, f'mother "{m}" had no row of their own'))
            k['mother'] = x
        for role, mk in (('parent', None), ('father', 'M'), ('mother', 'F')):
            if k[role] and k[role] not in ('0', '-', '—'):
                f = find(k[role], id, role, mk)
                if mk and not M.p[f].get('sex'): M.p[f]['sex'] = mk
                if f != id and f not in M.p[id]['parents']: M.p[id]['parents'].append(f)
        for sp in re.split(r'[;,،|/]+', k['spouse']) if k['spouse'] else []:
            if sp.strip(): M.union(id, find(sp.strip(), id, 'spouse', {'M': 'F', 'F': 'M'}.get(sx)), my)
    lineage_names(M)
    if 'status' in col: elders(M, {i for i, _, _ in pend})

def up(M, q):
    """The parent a line is counted through: the father, or the only one recorded."""
    ps = [M.p[x] for x in q['parents'] if x in M.p]
    return next((x for x in ps if x.get('sex') == 'M'), ps[0] if len(ps) == 1 else None)

def lineage_names(M):
    """Names written out as a whole line of descent ("Ahmad bin Sulaiman bin Ahmad ... Al-Hamad") are cut back to the
    person's own name, because the chart itself shows the line. The engine rebuilds any length from the links."""
    own = {}
    for q in M.p.values():
        f = up(M, q); n = re.sub(r'\s+', ' ', q.get('name', '')).strip()
        if not f: continue
        fn = re.sub(r'\s+', ' ', f.get('name', '')).strip()
        m = fn and re.fullmatch(r'(.+?)( (?:بن|بنت|ابن|ابنة|bin|bint|ibn|binti))? ' + re.escape(fn), n)
        if m: own[q['id']] = (m[1], bool(m[2]), f['id'])
    linked = sum(1 for v in own.values() if v[1])
    if linked < 10 or linked < .5 * sum(bool(up(M, q)) for q in M.p.values()): return
    for id, (n, link, f) in own.items():
        M.p[id]['name'] = n
        # "Uthman Al-Hamad" under "Al-Hamad": the top entry is the family's name, not a forefather
        if not link and not M.p[f]['parents']: M.p[f]['clan'] = True
    M.src['lineage'] = True

def elders(M, listed):
    """Someone known only as a wife or mother has no status. When everybody listed in that generation and above has died, so has she."""
    depth = {}
    def d(id, seen=()):
        if id not in depth: f = up(M, M.p[id]); depth[id] = d(f['id'], (*seen, id)) + 1 if f and f['id'] not in seen else 0
        return depth[id]
    alive = [d(i) for i in listed if i in M.p and not M.p[i].get('dead')]
    first = min(alive, default=10**6)
    for id, q in M.p.items():
        if id in listed or q.get('dead'): continue
        gen = [d(o) - 1 for o in listed if o in M.p and id in M.p[o]['parents']]
        if gen and max(gen) < first: q['dead'] = True

def js(obj, M, hijri):
    first = lambda d, *k: next((d[x] for x in k if isinstance(d, dict) and d.get(x) not in (None, '')), None)
    def person(d, id):
        b, bmd = year_of(first(d, 'birth', 'born', 'birthYear', 'start', 'year'), hijri, M.issues, id); e, emd = year_of(first(d, 'death', 'died', 'deathYear', 'end'), hijri, M.issues, id)
        q = M.add(id, name=str(first(d, 'name', 'label', 'title', 'id') or ''), sex=sex_of(first(d, 'sex', 'gender')), birth=b, death=e, birthMD=d.get('birthMD') or bmd, deathMD=d.get('deathMD') or emd,
              place=first(d, 'place', 'birthPlace', 'city'), group=first(d, 'group', 'branch', 'house', 'category', 'type'), title=first(d, 'occupation', 'role', 'position'), lat=d.get('lat'), lon=d.get('lon'), moves=d.get('moves'), attrs=d.get('attrs'))
        return q
    def nest(d, par, path):
        q = person(d, str(d.get('id', path))); 
        if par: q['parents'].append(par)
        for i, c in enumerate(d.get('children') or []): nest(c, q['id'], f'{path}.{i}')
    M.src['format'] = 'json'
    L = obj if isinstance(obj, list) else first(obj, 'people', 'nodes', 'persons', 'individuals', 'members')
    if L is None: return nest(obj, None, 'n0')
    if any(isinstance(d.get('children'), list) and d['children'] and isinstance(d['children'][0], dict) for d in L):
        for i, d in enumerate(L): nest(d, None, f'n{i}')
        return
    for i, d in enumerate(L): person(d, str(d.get('id', f'n{i}')))
    for i, d in enumerate(L):
        id = str(d.get('id', f'n{i}')); ps = d.get('parents') or [d.get(k) for k in ('parent', 'father', 'mother', 'parentId', 'fatherId', 'motherId')]
        for x in ps:
            if x not in (None, '') and str(x) in M.p and str(x) != id and str(x) not in M.p[id]['parents']: M.p[id]['parents'].append(str(x))
        for x in d.get('children') or []:
            if str(x) in M.p and id not in M.p[str(x)]['parents']: M.p[str(x)]['parents'].append(id)
        for x in d.get('spouses') or ([d['spouse']] if d.get('spouse') else []): M.union(id, str(x))
    if isinstance(obj, dict):
        for u in first(obj, 'unions', 'marriages') or []: M.union(str(u['a']), str(u['b']), u.get('year'))
        for l in first(obj, 'links', 'edges') or []:
            a, b = str(first(l, 'source', 'from', 'parent')), str(first(l, 'target', 'to', 'child'))
            if a in M.p and b in M.p:
                if str(l.get('type', '')).lower() in ('marriage', 'spouse', 'union', 'married'): M.union(a, b, l.get('year'))
                elif a not in M.p[b]['parents']: M.p[b]['parents'].append(a)

def outline(text, M, hijri):
    st = []; M.src['format'] = 'outline'
    for n, ln in enumerate(text.splitlines()):
        m = re.match(r'^([\s│├└─|+`]*)(?:(#+)|[-*•])?\s*(.+)$', ln.replace('\t', '    '))
        if not ln.strip() or not m: continue
        ind = len(m[2]) if m[2] else len(m[1]) + 10
        t = m[3].strip().translate(DIG); y = re.search(r'\(?\b(\d{3,4})\s*[-–]\s*(\d{3,4})?\)?', t)
        nm = re.sub(r'\s*\(?\b\d{3,4}\s*[-–]\s*(\d{3,4})?\)?', '', t).strip() or t
        q = M.add(f'l{n}', name=nm, birth=int(y[1]) if y else None, death=int(y[2]) if y and y[2] else None)
        while st and st[-1][0] >= ind: st.pop()
        if st: q['parents'].append(st[-1][1])
        st.append((ind, q['id']))

def men_only(M):
    women = {i for i, q in M.p.items() if q.get('sex') == 'F'}
    cut = {i for i, q in M.p.items() if i not in women and q['parents'] and not set(q['parents']) - women}
    grew = True
    while grew:
        more = {i for i, q in M.p.items() if i not in women | cut and q['parents'] and not set(q['parents']) - women - cut}
        grew = bool(more); cut |= more
    gone = women | cut
    unknown = sum(1 for i, q in M.p.items() if i not in gone and not q.get('sex'))
    print(f'men only: left out {len(women)} women and {len(cut)} men linked only through a woman: ' + ', '.join(M.p[i]['name'] for i in cut) + (f'; {unknown} people have no sex recorded and stay' if unknown else ''))
    M.src['left_out'] = dict(women=len(women), through_women=[M.p[i]['name'] for i in cut])
    M.p = {i: q for i, q in M.p.items() if i not in gone}
    for q in M.p.values(): q['parents'] = [x for x in q['parents'] if x not in gone]
    M.u = [u for u in M.u if u['a'] not in gone and u['b'] not in gone]
    M.issues = [i for i in M.issues if i[1] not in gone and not (i[0] == 'added_from_reference' and i[2].startswith(('mother', 'spouse')))]

def finish(M):
    # break loops (someone recorded as their own ancestor) because no layout can place them; report each cut
    state = {}
    for s in list(M.p):
        if s in state: continue
        stack = [(s, iter(list(M.p[s]['parents'])))]; state[s] = 1
        while stack:
            n, it = stack[-1]
            for x in it:
                if x not in M.p: M.p[n]['parents'].remove(x); continue
                if state.get(x) == 1:
                    M.p[n]['parents'].remove(x); M.issues.append(('ancestor_loop', n, f'link to parent {M.p[x].get("name")} removed'))
                elif x not in state: state[x] = 1; stack.append((x, iter(list(M.p[x]['parents'])))); break
            else: state[n] = 2; stack.pop()
    for q in M.p.values():
        if q.get('birth') and q.get('death') and not 0 <= q['death'] - q['birth'] <= 115: M.issues.append(('lifespan', q['id'], f"{q['birth']}-{q['death']}"))
        for x in q['parents']:
            pb = M.p[x].get('birth')
            if pb and q.get('birth') and not 12 <= q['birth'] - pb <= 90: M.issues.append(('parent_age', q['id'], f"born {q['birth']}, parent {M.p[x].get('name')} born {pb}"))
        if len(q['parents']) == 2 and M.src.get('format') != 'table': M.union(*q['parents'])
        if len(q['parents']) == 2 and M.src.get('format') == 'table' and {M.p[x].get('sex') for x in q['parents']} == {'M', 'F'}: M.union(*q['parents'])
    ys = [q['birth'] for q in M.p.values() if q.get('birth')]
    if ys and max(ys) <= 1460 and min(ys) > 1000: M.issues.append(('maybe_hijri', '', f'all years fall in {min(ys)}-{max(ys)}; ask whether they are Hijri, then re-run with --hijri yes'))
    f = M.src.get('format'); mp = M.src.get('mapped', {})
    fam = f == 'gedcom' or M.u or {'father', 'mother', 'spouse'} & set(mp)
    sexed = sum(1 for q in M.p.values() if q.get('sex')) > len(M.p) * .3
    org = 'title' in mp and not sexed or re.search(r'manager|reports|supervisor|department|المدير|الإدارة|الوظيف', ' '.join(M.src.get('columns', [])), re.I)
    multi = sum(len(q['parents']) > 1 for q in M.p.values())
    M.src['kind'] = 'family' if fam else 'org' if org else 'family' if sexed else 'network' if multi > len(M.p) * .05 else 'hierarchy'

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('file'); a.add_argument('-o', default='model.json'); a.add_argument('--sheet'); a.add_argument('--map', nargs='*', default=[]); a.add_argument('--hijri', default='auto', choices=['yes', 'no', 'auto']); a.add_argument('--title')
    a.add_argument('--kind', choices=['family', 'org', 'network', 'hierarchy'])
    a.add_argument('--only', choices=['men'], help='men: leave out every woman, and anyone linked to the family only through a woman')
    o = a.parse_args(); f = Path(o.file); M = Model(); ext = f.suffix.lower()
    ov = dict(x.split('=', 1) for x in o.map)
    bad = set(ov) - set(ROLES)
    if bad: sys.exit(f'Unknown role {bad}. Roles: {" ".join(ROLES)}')
    if ext in ('.xlsx', '.xlsm'):
        import openpyxl
        wb = openpyxl.load_workbook(f, data_only=True, read_only=True); ws = wb[o.sheet] if o.sheet else wb.worksheets[0]
        if len(wb.sheetnames) > 1: print(f'note: sheets are {wb.sheetnames}; reading "{ws.title}" (use --sheet for another)', file=sys.stderr)
        table([list(r) for r in ws.iter_rows(values_only=True)], M, o.hijri, ov)
    else:
        t = decode(f.read_bytes())
        if ext in ('.ged', '.gedcom') or t.lstrip('\ufeff').startswith('0 HEAD'): gedcom(t, M, o.hijri)
        elif ext == '.json': js(json.loads(t), M, o.hijri)
        elif ext in ('.csv', '.tsv'):
            try: d = csv.Sniffer().sniff(t[:4000], ',;\t|')
            except csv.Error: d = csv.excel
            table(list(csv.reader(io.StringIO(t), d)), M, o.hijri, ov)
        elif ext in ('.txt', '.md'): outline(t, M, o.hijri)
        else: sys.exit(f'{ext} is not supported; export it as .ged, .csv, .xlsx or .json')
    if not M.p: sys.exit('No people or items found in this file.')
    if o.only == 'men': men_only(M)
    finish(M)
    if o.kind: M.src['kind'] = o.kind
    if M.src['kind'] != 'family': M.issues = [i for i in M.issues if i[0] not in ('parent_age', 'lifespan')]
    ar = sum(bool(re.search(r'[\u0600-\u06ff]', q.get('name', ''))) for q in M.p.values())
    meta = dict(title=o.title or f.stem, file=f.name, script='arabic' if ar > len(M.p) / 2 else 'latin', **M.src)
    json.dump(dict(meta=meta, people=list(M.p.values()), unions=M.u, issues=[dict(type=t, id=i, note=n) for t, i, n in M.issues]), open(o.o, 'w', encoding='utf-8'), ensure_ascii=False)
    from collections import Counter
    print(f"{len(M.p)} people/items, {sum(len(q['parents']) for q in M.p.values())} parent links, {len(M.u)} couples -> {o.o} (kind: {meta['kind']}, script: {meta['script']})")
    if 'mapped' in meta: print('columns used:', meta['mapped'], '| not used:', meta['unused'])
    for t, n in Counter(i[0] for i in M.issues).items(): print(f'issue {t}: {n}, e.g.', next(i[1:] for i in M.issues if i[0] == t))
if __name__ == '__main__': main()
