"""41절: 끝 레벨 8 보드를 10.24 메타 덱(meta/decks_1024.DECKS)으로 나누고, 선택받은 자 특성이 그 덱이 받는 특성(덱별 chosen 목록)인 몫.
덱은 선택받은 자 몫 1을 뺀 특성 인원으로 나눈다. 표준 라이브러리만, 모은 값만.
  표:   python audit/chosen_trait.py dump <tables.json>        (저장소에서, 유닛 특성·코스트·덱 표를 옮긴다)
  봇:   python audit/chosen_trait.py bot <final_rows.json> <tables.json>
  실제: python -I audit/chosen_trait.py real <csv> <tables.json>"""
import csv, json, random, re, sys
from collections import defaultdict
if sys.argv[1] == 'dump':
    sys.path.insert(0, '.')
    from meta.decks_1024 import CHAMPION_TRAITS, DECKS
    from Simulator.stats import COST
    json.dump({'traits': {k.lower(): v for k, v in CHAMPION_TRAITS.items()}, 'cost': {k.lower(): v for k, v in COST.items()},
               'decks': {k: {f: d[f] for f in ('signature', 'carry', 'chosen', 'units')} for k, d in DECKS.items()}}, open(sys.argv[2], 'w'))
    sys.exit()
T = json.load(open(sys.argv[3]))
def classify(units, counts):  # meta/decks_1024.classify와 같은 규칙
    return [k for k, d in T['decks'].items() if all(counts.get(t, 0) >= n for t, n in d['signature'].items())
            and (not d['carry'] or set(units) & set(d['carry']))]
c = defaultdict(lambda: [0, 0]); games = []
def board(units, items, counts, ch, trait, place, game=None):
    """units: 보드 유닛 이름, items: 이름별 아이템 수, counts: 선택받은 자 몫을 뺀 특성 인원."""
    add = lambda k: (c[k].__setitem__(0, c[k][0] + 1), c[k].__setitem__(1, c[k][1] + place))
    add('check|chosen boards')
    decks = classify(units, counts)
    if len(decks) != 1: return add('check|not one deck' if decks else 'check|no deck')
    d = decks[0]; fit = trait in T['decks'][d]['chosen']; carry = items[ch] == max(items.values())
    tag = 'fit' if fit else 'miss'
    for k in ('all', d): add(f'{k}|{tag}')
    add(f'all|{tag}|carry' if carry else f'all|{tag}|not carry')
    if fit and ch not in T['decks'][d]['units']: add('all|fit|not deck unit')
    if game is not None: games[-1].append(fit)
if sys.argv[1] == 'real':
    UNIT = re.compile(r"'(\w+)': \{'items': \[([^\]]*)\], 'stars': (\d)\}"); TRAIT = re.compile(r"'(\w+)': (\d+)")
    csv.field_size_limit(10 ** 7)
    with open(sys.argv[2], encoding='utf-8', newline='') as f:
        drop = {row['match_id'] for row in csv.DictReader(f) if int(float(row['placement'])) == 1 and int(float(row['last_round'])) < 19}
    rows = []
    with open(sys.argv[2], encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            if row['match_id'] in drop or row['patch_version'] != '10.24' or int(float(row['level'])) != 8: continue
            us = {n.lower(): len([x for x in it.split(',') if x.strip()]) for n, it, s in UNIT.findall(row['units'])}
            ch = row['chosen_unit'].lower()
            if ch not in us or T['cost'].get(ch, 0) in (0, 5): continue
            counts = {t.lower(): int(n) for t, n in TRAIT.findall(row['traits'])}; trait = row['chosen_trait'].lower()
            if not trait:  # 특성 칸이 빈 줄은 판정할 수 없어 세고 뺀다
                c['check|empty chosen_trait'][0] += 1; continue
            own = sum(trait in T['traits'].get(u, []) for u in us)
            c['check|unknown unit'][0] += sum(u not in T['traits'] for u in us)
            c['check|trait not on chosen unit'][0] += trait not in T['traits'].get(ch, [])
            c['check|bonus counted'][0] += counts.get(trait, 0) - own >= 1
            rows.append((us, counts, ch, trait, int(float(row['placement']))))
    minus = c['check|bonus counted'][0] > 0.95 * len(rows)
    c['check|minus one'][0] = int(minus)
    for us, counts, ch, trait, p in rows:
        if minus and trait in counts: counts[trait] -= 1
        board(list(us), us, counts, ch, trait, p)
else:
    for g in json.load(open(sys.argv[2], encoding='utf-8'))['rows']:
        games.append([])
        for s in g['seats']:
            if s['level'] != 8: continue
            us = [u for u in s['units'] if u[1] > 0]; ch = next((u for u in us if u[4]), None)
            if ch is None or ch[1] == 5: continue
            counts = {t: v[0] for t, v in s['traits'].items()}  # 켜진 특성만 적혀 있다
            if ch[4] in counts: counts[ch[4]] -= 1
            items = defaultdict(int)
            for u in us: items[u[0]] = max(items[u[0]], len(u[3]))
            board([u[0] for u in us], items, counts, ch[0], ch[4], s['place'], game=True)
    rng = random.Random(0); fs = []
    for _ in range(1000):
        pick = [x for _ in games for x in games[rng.randrange(len(games))]]
        fs.append(sum(pick) / len(pick))
    m = sum(fs) / len(fs); c['bootstrap F sd'] = [round((sum((x - m) ** 2 for x in fs) / (len(fs) - 1)) ** .5, 5), 0]
print(json.dumps(dict(sorted(c.items()))))
