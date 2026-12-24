#!/usr/bin/env python3
"""A made-up family for trying the prints: sample_family.py N out.csv [--lang ar|en] [--seed 1]. Descent runs through the men, as in most family lists."""
import argparse, csv, random
a = argparse.ArgumentParser(description=__doc__); a.add_argument('n', type=int); a.add_argument('out'); a.add_argument('--lang', default='ar', choices=['ar', 'en']); a.add_argument('--seed', type=int, default=1); o = a.parse_args(); R = random.Random(o.seed)
ar = o.lang == 'ar'
M = 'أحمد سالم يوسف خالد ناصر فهد إبراهيم حمد راشد طارق عمر بدر سعد جاسم مبارك علي صالح ماجد فيصل نواف' if ar else 'Ahmad Salem Yusuf Khalid Nasser Fahad Ibrahim Hamad Rashid Tariq Omar Bader Saad Jassim Mubarak Ali Saleh Majed Faisal Nawaf'
W = 'مريم نورة سارة حصة لطيفة عائشة فاطمة دانة منيرة شيخة ريم أمل هند بدرية لولوة' if ar else 'Maryam Noura Sara Hessa Latifa Aisha Fatima Dana Munira Sheikha Reem Amal Hind Badria Lulwa'
S = 'المرجاني النخيلي الساحلي البستاني الورّاق' if ar else 'Al-Marjani Al-Nakhili Al-Sahili Al-Bustani Al-Warraq'
M, W, S = M.split(), W.split(), S.split(); H = ['الرقم', 'الاسم', 'الأب', 'الأم', 'الجنس', 'الحالة'] if ar else ['ID', 'Name', 'Father', 'Mother', 'Sex', 'Status']
male, female, alive, dead = ('ذكر', 'أنثى', 'حي', 'متوفى') if ar else ('M', 'F', 'Living', 'Deceased'); rows = []
def add(name, dad, mum, sex, g): rows.append(dict(id=len(rows) + 1, name=name, dad=dad, mum=mum, sex=sex, g=g)); return rows[-1]
def pick(L, used): return R.choice([x for x in L if x not in used] or L)
q = [add('عبدالله' if ar else 'Abdullah', '', '', 'M', 1)]
while q and len(rows) < o.n:
    p = q.pop(0)
    if p['g'] > 2 and R.random() < .2: continue
    k = 6 if p['g'] == 1 else R.randint(2, 6); used = set(); cousin = [x for x in rows if x['sex'] == 'F' and x['g'] == p['g'] and x['dad'] != p['dad'] and not x.get('wed')]
    if cousin and R.random() < .12: w = R.choice(cousin); w['wed'] = 1; mum = w['id']
    else: mum = f"{pick(W, ())} {pick(M, ())} {pick(S, ())}"
    for j in range(k):
        if len(rows) >= o.n: break
        sex = 'M' if p['g'] == 1 and j < 4 or R.random() < .52 else 'F'; n = pick(M if sex == 'M' else W, used); used.add(n); c = add(n, p['id'], mum, sex, p['g'] + 1)
        if sex == 'M': q.append(c)
top = max(r['g'] for r in rows); w = csv.writer(open(o.out, 'w', newline='', encoding='utf-8')); w.writerow(H)
for r in rows: w.writerow([r['id'], r['name'], r['dad'], r['mum'], male if r['sex'] == 'M' else female, dead if r['g'] <= top - 3 or r['g'] == top - 2 and R.random() < .4 else alive])
