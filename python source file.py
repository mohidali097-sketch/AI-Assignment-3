"""University timetabling with a Genetic Algorithm (CCP). Pure stdlib (matplotlib optional for plots).
Run GUI:  python timetable_ga.py          -> http://localhost:8000   (all data + time slots editable in the page)
Run exps: python timetable_ga.py exp [gens]
"""
import random, json, sys, time, copy, csv, io, statistics as st
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, HTTPServer

D = 5; DAYS = "Mon Tue Wed Thu Fri".split()
BREAK = set()                           # blocked slot(s): Friday prayer break (see 'fb' below)
P = 7; NS = D * P; SL = []              # periods/day, slots/week, slot times in minutes: set from the editable slot table
W = dict(gap=3, run=4, pref=2, bal=1, frag=30, room=1, last=1, move=6)   # frag = course not in one consecutive block (soft)  # soft weights
HARD = 1000                              # penalty per hard violation

def mins(x): h, m = x.split(':'); return int(h) * 60 + int(m)
def fm(m): return f"{m // 60:02d}:{m % 60:02d}"
def hhmm(m): h = m // 60 % 24; return f"{h % 12 or 12}:{m % 60:02d} {'AM' if h < 12 else 'PM'}"
def hour_slots(start, n):                 # every slot is exactly 1 hour, back-to-back
    a = mins(start); return [{'start': fm(a + 60 * i), 'end': fm(a + 60 * (i + 1))} for i in range(max(1, int(n)))]
def set_slots(sl, fb=''):                # fb = Friday break start time "HH:MM" (must match a slot start; '' = none)
    global P, NS, SL, BREAK
    SL = sorted([mins(x['start']), mins(x['end'])] for x in sl if x['start'] and x['end'] and mins(x['end']) > mins(x['start'])) or [[510, 570]]
    P = len(SL); NS = D * P; BREAK = {4 * P + p for p in range(P) if fb and SL[p][0] == mins(fb)}
def ptime(p, dur=1): return f"{hhmm(SL[p][0])} - {hhmm(SL[p + dur - 1][1])}"
def plen(p): return SL[p][1] - SL[p][0]
def ltxt(m): h, mm = divmod(m, 60); return " ".join(x for x in (f"{h} hour" + "s" * (h > 1) if h else "", f"{mm} min" if mm else "") if x)

def span(s, need):
    """# of back-to-back slots a session starting at slot s must cover to reach `need` minutes (0 = impossible).
    Fixes variable-length slots: a 1-hour session placed on a 30-min slot automatically extends over the next slot."""
    p = s % P; tot = 0
    for k in range(P - p):
        if s + k in BREAK or (k and SL[p + k][0] != SL[p + k - 1][1]): return 0   # Friday break / gap inside the block
        tot += plen(p + k)
        if tot >= need: return k + 1
    return 0

def parse_unavail(txt):                  # "Mon, Tue1-3, Fri5" -> set of slot indices
    out = set()
    for tok in (txt or '').replace(';', ',').split(','):
        tok = tok.strip()
        if tok[:3].title() in DAYS:
            dd = DAYS.index(tok[:3].title()); rng = tok[3:]
            try:
                a, _, b = rng.partition('-'); ps = range(P) if not rng else range(int(a) - 1, int(b or a))
            except ValueError: continue
            out |= {dd * P + p for p in ps if 0 <= p < P}
    return out

# ---------------------------------------------------------------- data
def make_data(seed=1, scale=1.0, start='08:30', per_day=7, fb='13:30'):
    set_slots(hour_slots(start, per_day), fb); r = random.Random(seed); n = lambda x: max(2, round(x * scale))
    S = [{'id': f'S{i+1}', 'name': f'Section {i+1}', 'size': r.choice([25, 50])} for i in range(n(16))]
    R = [{'id': f'R{i+1}', 'name': f'Room {i+1}', 'cap': [60, 55, 50, 30][i % 4], 'lab': False, 'open': True} for i in range(n(8))]
    R += [{'id': f'R{n(8)+i+1}', 'name': f'Lab {i+1}', 'cap': 50, 'lab': True, 'open': True} for i in range(n(5))]
    T = []
    for i in range(n(35)):
        part = r.random() < .12; days = r.sample(range(D), 3) if part else list(range(D)); un = []
        if part: un += [DAYS[x] for x in range(D) if x not in days]       # part-time: only 3 days
        if r.random() < .3: a = r.choice([0, max(0, P - 3)]); un.append(f"{DAYS[r.choice(days)]}{a+1}-{a+3}")   # blocked half-day
        T.append({'id': f'T{i+1}', 'name': f'Teacher {i+1}', 'part': part, 'pref': r.choice([None, None, 'noearly', 'nolate']), 'unavail': ','.join(un)})
    C, load = [], defaultdict(float)
    for i in range(n(101)):
        lab = r.random() < .2; ch = 3 if lab else r.choice([3, 3, 3, 2])
        t = min(range(len(T)), key=lambda j: load[j] / (.5 if T[j]['part'] else 1) + r.random()); load[t] += ch
        C.append({'id': f'C{i+1}', 'name': f"{'Lab' if lab else 'Course'} {i+1}", 'lab': lab, 'ch': ch, 'sec': S[i % len(S)]['id'], 'teacher': T[t]['id']})
    return build({'S': S, 'T': T, 'R': R, 'C': C, 'start': start, 'n': per_day, 'fb': fb})

def build(d):
    """Validate (defaults, bad references) and derive events + domains from the editable tables."""
    d['start'] = d.get('start') or '08:30'; d['n'] = int(d.get('n') or 7); d['fb'] = d.get('fb') or ''; d['slots'] = hour_slots(d['start'], d['n']); set_slots(d['slots'], d['fb']); ev, dom, rf, byc, warn = [], [], [], defaultdict(list), []
    for t in d['T']:
        t['pref'] = t.get('pref') or None; bad = parse_unavail(t.get('unavail')); t['avail'] = [s for s in range(NS) if s not in bad]
    for r in d['R']: r.setdefault('open', True); r['cap'] = int(r.get('cap') or 0)
    for x in d['S']: x['size'] = int(x.get('size') or 0)
    tix, six = {t['id']: j for j, t in enumerate(d['T'])}, {x['id']: j for j, x in enumerate(d['S'])}
    for ci, c in enumerate(d['C']):
        if c['sec'] not in six or c['teacher'] not in tix: warn.append(f"{c['name']}: unknown section/teacher, skipped"); continue
        sec, av = d['S'][six[c['sec']]], set(d['T'][tix[c['teacher']]]['avail']); c['ch'] = int(c.get('ch') or 1)
        need, cnt = 60, c['ch']           # one 1-hour session per credit hour; being back-to-back is only a SOFT preference ('frag')
        rm = [j for j, r in enumerate(d['R']) if r['open'] and r['lab'] == bool(c['lab']) and r['cap'] >= sec['size']]
        sl = [s for s in range(NS) if span(s, need) and all(s + k in av for k in range(span(s, need)))]
        if not rm or not sl: warn.append(f"{c['name']}: no feasible room/slot")
        for _ in range(cnt):
            byc[ci].append(len(ev)); ev.append((ci, need, tix[c['teacher']], six[c['sec']], bool(c['lab']))); dom.append(sl); rf.append(rm)
    d.update(ev=ev, dom=dom, ds=[set(x) for x in dom], rf=rf, byc=byc, warn=warn)
    if d['fb'] and not BREAK: warn.append(f"Friday break {d['fb']} does not match any slot start time")
    return d

# ---------------------------------------------------------------- objective
def evaluate(d, ch, ref=None):
    """returns (#hard violations, weighted soft penalty, component dict)"""
    ev, seen, hard = d['ev'], set(), 0
    sd, td, rd, cd = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(int)
    tl, comp, cs, labc = defaultdict(lambda: [0] * D), defaultdict(float), defaultdict(list), set()
    for i, (s, rm) in enumerate(ch):
        c, need, t, sec, lab = ev[i]; dur = span(s, need); pf = d['T'][t]['pref']
        for k in range(dur):
            day, p = divmod(s + k, P)
            for key in ((0, t, s + k), (1, rm, s + k), (2, sec, s + k)):   # teacher/room/section clash
                if key in seen: hard += 1
                else: seen.add(key)
            cs[c].append(s + k); sd[sec, day].add(p); td[t, day].add(p); tl[t][day] += 1
            if not lab and p == P - 1: comp['last'] += 1
            if (pf == 'noearly' and p == 0) or (pf == 'nolate' and p >= P - 2): comp['pref'] += 1
        rd[sec, s // P].add(rm)
        if lab: labc.add(c)
    def run(ps):
        ps, r, tot = sorted(ps), 1, 0
        for a, b in zip(ps, ps[1:]):
            if b == a + 1: r += 1
            else: tot += max(0, r - 3); r = 1
        return tot + max(0, r - 3)
    for ps in sd.values(): comp['gap'] += max(ps) - min(ps) + 1 - len(ps); comp['run'] += run(ps)
    for ps in td.values(): comp['run'] += run(ps)
    for c, sl in cs.items():             # soft: penalise every extra non-consecutive block of a course (labs count double)
        sl.sort(); blocks = 1 + sum(not (b == a + 1 and b % P) for a, b in zip(sl, sl[1:])); comp['frag'] += (blocks - 1) * (2 if c in labc else 1)
    for v in rd.values(): comp['room'] += len(v) - 1
    for l in tl.values(): m = sum(l) / D; comp['bal'] += sum((x - m) ** 2 for x in l) / D
    if ref: comp['move'] = sum(a != b for a, b in zip(ch, ref))
    return hard, sum(W[k] * v for k, v in comp.items()), comp

def fit(d, ch, ref=None):
    h, s, _ = evaluate(d, ch, ref); return HARD * h + s

# ---------------------------------------------------------------- GA operators
def keys(e, g):
    _, need, t, sec, _ = e; s, rm = g; dur = span(s, need)
    for k in range(dur): yield (0, t, s + k); yield (1, rm, s + k); yield (2, sec, s + k)

def rand_gene(d, i, r):                  # chromosome gene = (start slot, room); teacher/section fixed by data
    return (r.choice(d['dom'][i]) if d['dom'][i] else 0, r.choice(d['rf'][i]) if d['rf'][i] else 0)

def repair(d, ch, r, tries=25):
    """Move clashing events to a random clash-free (slot, room); keeps domains valid."""
    ev, occ = d['ev'], defaultdict(int)
    for i, g in enumerate(ch):
        for k in keys(ev[i], g): occ[k] += 1
    order = list(range(len(ch))); r.shuffle(order)
    for i in order:
        if any(occ[k] > 1 for k in keys(ev[i], ch[i])):
            for k in keys(ev[i], ch[i]): occ[k] -= 1
            new = ch[i]
            for _ in range(tries):
                g = rand_gene(d, i, r)
                if all(occ[k] == 0 for k in keys(ev[i], g)): new = g; break
            ch[i] = new
            for k in keys(ev[i], new): occ[k] += 1

def mutate(d, c, r, pm):
    for i in range(len(c)):
        if r.random() < pm:
            s, rm = c[i]; x = r.random()
            if x < .3: c[i] = rand_gene(d, i, r)                                   # relocate
            elif x < .5 and d['rf'][i]: c[i] = (s, r.choice(d['rf'][i]))           # change room
            elif x < .8:                                                           # snap next to a sibling session of the same course
                j = r.choice(d['byc'][d['ev'][i][0]]); s2 = c[j][0] + r.choice((-1, 1))
                if j != i and s2 in d['ds'][i] and s2 // P == c[j][0] // P: c[i] = (s2, c[j][1] if c[j][1] in d['rf'][i] else rm)
            else:                                                                  # same period, other day
                s2 = (s + P * r.randint(1, D - 1)) % NS
                if s2 in d['ds'][i]: c[i] = (s2, rm)

def block_move(d, c, r, courses=4, tries=40):
    """Clash-free move of a whole course to a new back-to-back block (keeps hard=0, lowers the 'frag' penalty)."""
    ev, occ = d['ev'], defaultdict(int)
    for i, g in enumerate(c):
        for k in keys(ev[i], g): occ[k] += 1
    pool = [ids for ids in d['byc'].values() if len(ids) > 1]
    for ids in r.sample(pool, min(courses, len(pool))):
        for i in ids:
            for k in keys(ev[i], c[i]): occ[k] -= 1
        for _ in range(tries):
            s0 = r.choice(d['dom'][ids[0]]) if d['dom'][ids[0]] else 0; rm = r.choice(d['rf'][ids[0]]) if d['rf'][ids[0]] else 0
            gs = [(s0 + k, rm) for k in range(len(ids))]
            if all(g[0] in d['ds'][i] and g[0] // P == s0 // P and all(occ[k] == 0 for k in keys(ev[i], g)) for g, i in zip(gs, ids)):
                for g, i in zip(gs, ids): c[i] = g
                break
        for i in ids:
            for k in keys(ev[i], c[i]): occ[k] += 1

def greedy_init(d, r):
    """Randomised constructive start: put each course into a clash-free back-to-back block if one exists, else place sessions singly."""
    ev, occ, c = d['ev'], defaultdict(int), [None] * len(d['ev']); courses = list(d['byc'].values()); r.shuffle(courses)
    for ids in courses:
        starts, rooms = list(d['dom'][ids[0]]), list(d['rf'][ids[0]]); r.shuffle(starts); r.shuffle(rooms); done = None
        for s0 in starts:
            for rm in rooms:
                gs = [(s0 + k, rm) for k in range(len(ids))]
                if all(g[0] in d['ds'][i] and g[0] // P == s0 // P and all(occ[k] == 0 for k in keys(ev[i], g)) for g, i in zip(gs, ids)): done = gs; break
            if done: break
        if not done:
            done = []
            for i in ids:
                g = rand_gene(d, i, r)
                for _ in range(25):
                    g = rand_gene(d, i, r)
                    if all(occ[k] == 0 for k in keys(ev[i], g)): break
                done.append(g)
                for k in keys(ev[i], g): occ[k] += 1
            for i, g in zip(ids, done): c[i] = g
            continue
        for i, g in zip(ids, done):
            c[i] = g
            for k in keys(ev[i], g): occ[k] += 1
    for i in range(len(c)):
        if c[i] is None: c[i] = rand_gene(d, i, r)
    return c

def ga(d, pop=40, gens=150, pm=.02, pc=.85, prep=.5, pblock=.6, seed=0, ref=None, init=None, elite=2):
    r, n = random.Random(seed), len(d['ev']); Pp = list(init or [])
    while len(Pp) < pop:
        c = greedy_init(d, r); repair(d, c, r); Pp.append(c)
    F, hist = [fit(d, c, ref) for c in Pp], []
    for _ in range(gens):
        o = sorted(range(len(Pp)), key=F.__getitem__)
        nxt, nf = [Pp[i] for i in o[:elite]], [F[i] for i in o[:elite]]; hist.append(nf[0])
        tour = lambda: Pp[min(r.sample(range(len(Pp)), 3), key=F.__getitem__)]
        while len(nxt) < pop:
            a, b = tour(), tour(); child = list(a)
            if r.random() < pc:                          # course-level uniform crossover (keeps a course's sessions together)
                for ids in d['byc'].values():
                    if r.random() < .5:
                        for i in ids: child[i] = b[i]
            mutate(d, child, r, pm)
            if r.random() < prep: repair(d, child, r)
            if r.random() < pblock: block_move(d, child, r)
            nxt.append(child); nf.append(fit(d, child, ref))
        Pp, F = nxt, nf
    i = min(range(len(Pp)), key=F.__getitem__); hist.append(F[i])
    return Pp[i], hist

def reschedule(d, ch, kind, ident, day=0, gens=40, seed=0):
    """Teacher absent on a day / room closed -> minimal-change repair (move penalty W['move'])."""
    d2 = copy.deepcopy(d)
    if kind == 'teacher':
        t = next(t for t in d2['T'] if t['id'] == ident); t['unavail'] = (t.get('unavail') or '') + ',' + DAYS[day]
    else: next(x for x in d2['R'] if x['id'] == ident)['open'] = False
    build(d2); r = random.Random(seed); new = list(ch)
    for i, (s, rm) in enumerate(ch):
        if s not in d2['ds'][i]: new[i] = rand_gene(d2, i, r)
        elif rm not in d2['rf'][i] and d2['rf'][i]: new[i] = (s, r.choice(d2['rf'][i]))
    repair(d2, new, r)
    init = [new] + [(lambda c: (mutate(d2, c, r, .01), c)[1])(list(new)) for _ in range(19)]
    best, _ = ga(d2, pop=20, gens=gens, pm=.01, seed=seed, ref=ch, init=init)
    return d2, best, sum(a != b for a, b in zip(best, ch))

# ---------------------------------------------------------------- experiments
def experiments(G=100):
    d = make_data(1); print(f"events={len(d['ev'])} warnings={d['warn']}")
    def batch(d, seeds, **kw):
        out = []
        for s in seeds:
            t0 = time.time(); ch, h = ga(d, seed=s, gens=G, **kw); hd, sf, cm = evaluate(d, ch)
            out.append((hd, sf, time.time() - t0, h, cm))
        return out
    sm = lambda x: f"{st.mean(x):8.1f} ± {st.pstdev(x):6.1f}"
    runs = batch(d, range(10)); print("\n[10 seeds] hard | soft | time(s)")
    print(sm([r[0] for r in runs]), sm([r[1] for r in runs]), sm([r[2] for r in runs]))
    agg = defaultdict(float)
    for r in runs:
        for k, v in r[4].items(): agg[k] += W[k] * v / 10
    print("error analysis (mean weighted soft penalty by term):", {k: round(v, 1) for k, v in sorted(agg.items(), key=lambda x: -x[1])})
    print("\n[scalability] scale | events | hard | soft | time")
    for sc in (.5, 1, 1.5):
        dd = make_data(1, sc); rr = batch(dd, range(3))
        print(sc, len(dd['ev']), sm([r[0] for r in rr]), sm([r[1] for r in rr]), sm([r[2] for r in rr]))
    print("\n[ablation] setting | hard | soft")
    for name, kw in [('pm=0.005', dict(pm=.005)), ('pm=0.02', dict(pm=.02)), ('pm=0.06', dict(pm=.06)),
                     ('no repair', dict(prep=0)), ('pop=15', dict(pop=15)), ('pop=80', dict(pop=80))]:
        rr = batch(d, range(3), **kw); print(name, sm([r[0] for r in rr]), sm([r[1] for r in rr]))
    try:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        for r in runs: plt.plot(r[3], alpha=.4)
        plt.xlabel('generation'); plt.ylabel('best cost'); plt.yscale('log'); plt.title('GA convergence (10 seeds)')
        plt.savefig('convergence.png', dpi=120); print("saved convergence.png")
    except ImportError: print("matplotlib missing: pip install matplotlib for plots")

# ---------------------------------------------------------------- web GUI
G_ = {'d': None, 'ch': None, 'msg': 'Edit data/time slots if you like, then Run GA.'}
RAW = ('S', 'T', 'R', 'C', 'start', 'n', 'fb')
def raw(): return {k: ([{a: b for a, b in x.items() if a != 'avail'} for x in G_['d'][k]] if k == 'T' else G_['d'][k]) for k in RAW}
def state():
    d, ch, ev = G_['d'], G_['ch'], []
    for i, (s, rm) in enumerate(ch or []):
        c, need, t, sec, _ = d['ev'][i]; dur = span(s, need)
        ev.append(dict(c=d['C'][c]['name'], sec=d['S'][sec]['name'], teacher=d['T'][t]['name'], room=d['R'][rm]['name'], slot=s, dur=dur, time=ptime(s % P, dur)))
    nm = lambda k: sorted({x['name'] for x in d[k]})
    return dict(events=ev, sec=nm('S'), teacher=nm('T'), room=nm('R'), msg=G_['msg'], P=P, brk=sorted(BREAK),
                times=[f"{ptime(p)} ({ltxt(plen(p))})" for p in range(P)], info=f"{P} one-hour slots per day ({ptime(0, P)}), Mon-Fri. Back-to-back slots for a course are a soft preference (penalised, not enforced)." + (f" Friday {ptime(min(BREAK) % P)} is a break." if BREAK else ""))
def short_courses(d, ch):                # courses whose scheduled minutes < credit hours x 60 (should always be 0)
    m = defaultdict(int)
    for i, (s, rm) in enumerate(ch): c, need, *_ = d['ev'][i]; m[c] += sum(plen(s % P + j) for j in range(span(s, need)))
    return sum(1 for c, v in m.items() if v < d['C'][c]['ch'] * 60)
def summary(tag):
    h, s, cm = evaluate(G_['d'], G_['ch']); return f"{tag}: hard violations={h}, courses short of credit-hour minutes={short_courses(G_['d'], G_['ch'])}, soft penalty={s:.1f}, " + ", ".join(f"{k}={v:.0f}" for k, v in cm.items())
def csv_text():
    o = io.StringIO(); w = csv.writer(o); w.writerow("section course teacher room day start_period duration_slots time".split())
    for e in state()['events']: w.writerow([e['sec'], e['c'], e['teacher'], e['room'], DAYS[e['slot'] // P], e['slot'] % P + 1, e['dur'], e['time']])
    return o.getvalue()

PAGE = """<!doctype html><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1"><title>GA Timetable</title>
<style>
:root{--bg:#f4f6fa;--card:#fff;--tx:#1f2937;--mut:#6b7280;--bd:#e2e6ee;--pri:#4f46e5;--pri2:#4338ca;--acc:#eef0ff;--hd:#f0f2f8;--ok:#047857;--shadow:0 1px 3px rgba(0,0,0,.08)}
@media(prefers-color-scheme:dark){:root{--bg:#12141c;--card:#1b1e29;--tx:#e5e7eb;--mut:#9ca3af;--bd:#2c3140;--pri:#818cf8;--pri2:#a5b4fc;--acc:#272b45;--hd:#232736;--ok:#34d399;--shadow:none}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{background:linear-gradient(120deg,#4f46e5,#7c3aed);color:#fff;padding:18px 28px}header h1{margin:0;font-size:20px}header p{margin:2px 0 0;opacity:.85;font-size:13px}
main{max-width:1280px;margin:0 auto;padding:18px;display:grid;gap:16px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px 18px;box-shadow:var(--shadow)}
.card h2{margin:0 0 12px;font-size:15px}
.bar{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:flex-end}
label{display:flex;flex-direction:column;font-size:12px;color:var(--mut);gap:3px}
input,select{font:inherit;color:var(--tx);background:var(--card);border:1px solid var(--bd);border-radius:7px;padding:5px 8px}
input[type=checkbox]{width:16px;height:16px;accent-color:var(--pri)}
input:focus,select:focus{outline:2px solid var(--pri);outline-offset:-1px}
button,.btn{font:inherit;cursor:pointer;border:1px solid var(--bd);background:var(--card);color:var(--tx);border-radius:8px;padding:6px 13px;text-decoration:none;display:inline-block}
button:hover,.btn:hover{background:var(--acc)}
.pri{background:var(--pri);border-color:var(--pri);color:#fff;font-weight:600}.pri:hover{background:var(--pri2)}
#msg{margin:0;padding:10px 14px;background:var(--acc);border-left:4px solid var(--pri);border-radius:6px;white-space:pre-wrap;font:13px ui-monospace,Menlo,Consolas,monospace}
#info{margin:0 0 10px;color:var(--mut)}
details.sec{border:1px solid var(--bd);border-radius:9px;margin-bottom:8px;overflow:hidden}
details.sec summary{cursor:pointer;padding:9px 14px;font-weight:600;background:var(--hd)}
details.sec>div{padding:10px 14px;overflow-x:auto;max-height:340px;overflow-y:auto}
.et{border-collapse:collapse;margin-bottom:8px}.et th{position:sticky;top:0;background:var(--card);text-align:left;font-size:12px;color:var(--mut);padding:4px 8px}
.et td{padding:3px 6px;border-top:1px solid var(--bd)}
.x{color:#dc2626;padding:2px 8px}
.gridwrap{overflow-x:auto}
#g{border-collapse:separate;border-spacing:4px;width:100%;table-layout:fixed;min-width:760px}
#g th{background:var(--hd);border-radius:8px;padding:7px;font-weight:600}#g th small{display:block;color:var(--mut);font-weight:400}
#g td{vertical-align:top;border:1px dashed var(--bd);border-radius:8px;padding:4px;height:64px}
.ev{background:var(--acc);border-left:3px solid var(--pri);border-radius:6px;padding:4px 7px;margin-bottom:3px;font-size:13px}.ev small{display:block;color:var(--mut);font-size:11px}
</style>
<header><h1>University Timetable &mdash; Genetic Algorithm</h1><p>Edit time slots and data, run the GA, inspect timetables, and reschedule with minimal changes.</p></header>
<main>
<section class=card><h2>1. Data &amp; time slots</h2><div id=ed></div>
<div class=bar><button class=pri onclick=apply()>Apply changes</button>
<label>First slot starts<input id=st type=time value=08:30 onchange="X.start=this.value"></label><label>Friday break starts (blank = none)<input id=fb type=time value=13:30 onchange="X.fb=this.value"></label><label>1-hour slots per day<input id=ns type=number value=7 size=3 onchange="X.n=+this.value"></label><label>Scale<input id=sc value=1 size=3></label><button onclick=gen()>Generate random data</button></div></section>
<section class=card><h2>2. Run the genetic algorithm</h2><div class=bar>
<label>Population<input id=pop value=30 size=4></label><label>Generations<input id=gen value=100 size=4></label>
<button class=pri onclick=run()>Run GA</button><a class=btn href=/api/csv>Export CSV</a></div></section>
<section class=card><h2>3. Reschedule</h2><div class=bar>
<label>Disruption<select id=kind onchange=ent()><option>teacher<option>room</select></label><label>Who / which<select id=en></select></label>
<label>Day (0=Mon .. 4=Fri)<input id=day value=0 size=2></label><button class=pri onclick=rs()>Repair timetable</button></div></section>
<section class=card><h2>Timetable</h2><p id=info></p><pre id=msg></pre><br>
<div class=bar><label>View by<select id=vt onchange=fill()><option value=sec>Section<option value=teacher>Teacher<option value=room>Room</select></label>
<label>Select<select id=vi onchange=draw()></select></label></div><br>
<div class=gridwrap><table id=g></table></div></section></main>
<script>
let M={},X={},op=new Set();const $=i=>document.getElementById(i);
const COLS={S:[['name','Name','text'],['size','Students','number']],
 T:[['name','Name','text'],['part','Part-time','bool'],['pref','Preference','pref'],['unavail','Unavailable (e.g. Mon, Tue1-3)','text']],
 C:[['name','Course','text'],['lab','Lab','bool'],['ch','Credit hrs','number'],['sec','Section','S'],['teacher','Teacher','T']],
 R:[['name','Name','text'],['cap','Capacity','number'],['lab','Lab room','bool'],['open','Open','bool']]};
const TITLE={S:'Sections',T:'Teachers',C:'Courses',R:'Rooms'};
function cell(k,i,c){let[f,,t]=c,v=X[k][i][f],h=`onchange="X.${k}[${i}].${f}=`;
 if(t=='bool')return`<input type=checkbox ${v?'checked':''} ${h}this.checked">`;
 if(t=='S'||t=='T')return`<select ${h}this.value">${X[t].map(o=>`<option value="${o.id}" ${o.id==v?'selected':''}>${o.name}`).join('')}</select>`;
 if(t=='pref')return`<select ${h}this.value||null">${['','noearly','nolate'].map(o=>`<option ${o==(v||'')?'selected':''}>${o}`).join('')}</select>`;
 return`<input type=${t} value="${v??''}" size=${t=='text'?18:6} ${h}${t=='number'?'+this.value':'this.value'}">`}
function add(k){let b={S:{name:'New section',size:30},T:{name:'New teacher',part:false,pref:null,unavail:''},
 C:{name:'New course',lab:false,ch:3,sec:X.S[0]?.id,teacher:X.T[0]?.id},R:{name:'New room',cap:50,lab:false,open:true}}[k];
 b.id=k+(Math.max(0,...X[k].map(o=>+String(o.id).slice(1)||0))+1);X[k].push(b);edit()}
function edit(){$('ed').innerHTML=Object.keys(COLS).map(k=>`<details class=sec ${op.has(k)?'open':''} ontoggle="this.open?op.add('${k}'):op.delete('${k}')"><summary>${TITLE[k]} (${X[k].length})</summary><div>
 <table class=et><tr>${COLS[k].map(c=>'<th>'+c[1]).join('')}<th>${X[k].map((r,i)=>'<tr>'+COLS[k].map(c=>'<td>'+cell(k,i,c)).join('')+`<td><button class=x onclick="X.${k}.splice(${i},1);edit()">&times;</button>`).join('')}</table>
 <button onclick="add('${k}')">+ add row</button></div></details>`).join('')}
const opts=a=>a.map(x=>`<option>${x}`).join('');
const sync=()=>fetch('/api/data',{method:'POST',body:JSON.stringify(X)});
const post=async(u,b)=>{$('msg').textContent='working...';await fetch(u,{method:'POST',body:JSON.stringify(b)});load()};
async function load(){X=await (await fetch('/api/data')).json();M=await (await fetch('/api/state')).json();$('msg').textContent=M.msg;$('info').innerHTML='<b>'+M.info+'</b>';edit();ent();fill();$('st').value=X.start;$('ns').value=X.n;$('fb').value=X.fb}
function ent(){$('en').innerHTML=X[$('kind').value=='teacher'?'T':'R'].map(o=>`<option value=${o.id}>${o.name}`).join('')}
function fill(){$('vi').innerHTML=opts(M[$('vt').value]);draw()}
function draw(){let t=$('vt').value,v=$('vi').value,h='<tr><th>';for(const d of 'Mon Tue Wed Thu Fri'.split(' '))h+='<th>'+d;
 for(let p=0;p<M.P;p++){h+='<tr><th>P'+(p+1)+'<small>'+M.times[p]+'</small>';for(let d=0;d<5;d++){let s=d*M.P+p,c=M.events.filter(e=>e[t]==v&&s>=e.slot&&s<e.slot+e.dur).map(e=>`<div class=ev><b>${e.c}</b><small>${e.sec} &middot; ${e.teacher} &middot; ${e.room}<br>${e.time}</small></div>`).join('');h+='<td>'+(M.brk.includes(s)?'<i>Break</i>':c)}}
 $('g').innerHTML=h}
apply=async()=>{await sync();load()};
gen=()=>post('/api/gen',{scale:+$('sc').value,start:X.start,n:X.n,fb:X.fb});
run=async()=>{await sync();post('/api/run',{pop:+$('pop').value,gens:+$('gen').value})};
rs=()=>post('/api/resched',{kind:$('kind').value,id:$('en').value,day:+$('day').value});
load()</script>"""

class H(BaseHTTPRequestHandler):
    def out(s, body, ct='application/json'):
        s.send_response(200); s.send_header('Content-Type', ct); s.end_headers(); s.wfile.write(body.encode())
    def do_GET(s):
        if s.path == '/': s.out(PAGE, 'text/html')
        elif s.path == '/api/state': s.out(json.dumps(state()))
        elif s.path == '/api/data': s.out(json.dumps(raw()))
        elif s.path == '/api/csv': s.out(csv_text(), 'text/csv')
    def do_POST(s):
        b = json.loads(s.rfile.read(int(s.headers['Content-Length'])) or '{}')
        try:
            if s.path in ('/api/gen', '/api/data'):
                G_['d'] = make_data(1, b.get('scale', 1), b.get('start', '08:30'), b.get('n', 7), b.get('fb', '13:30')) if s.path == '/api/gen' else build({k: b[k] for k in RAW})
                G_['ch'] = None; G_['msg'] = f"{len(G_['d']['ev'])} sessions to schedule from {len(G_['d']['C'])} courses. Warnings: {G_['d']['warn'] or 'none'}"
            elif s.path == '/api/run':
                t0 = time.time(); G_['ch'], _ = ga(G_['d'], pop=b['pop'], gens=b['gens']); G_['msg'] = summary(f"GA done in {time.time()-t0:.1f}s")
            elif G_['ch'] and s.path == '/api/resched':
                G_['d'], new, moved = reschedule(G_['d'], G_['ch'], b['kind'], b['id'], b['day']); G_['ch'] = new
                G_['msg'] = summary(f"Rescheduled ({moved} of {len(new)} sessions moved)")
        except Exception as e: G_['msg'] = f"Error: {e!r}"
        s.out('{}')

if __name__ == '__main__':
    if sys.argv[1:2] == ['exp']: experiments(int(sys.argv[2]) if len(sys.argv) > 2 else 100)
    else: G_['d'] = make_data(1); print("http://localhost:8000"); HTTPServer(('', 8000), H).serve_forever()
