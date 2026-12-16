"""40절: 레벨 8 끝 보드의 선택받은 자가 왜 주 딜러(아이템을 가장 많이 든 유닛, 동점 포함)가 아닌지 가른다. 표준 라이브러리만, 모은 값만.
  봇:   python audit/chosen_carry.py bot <final_rows.json> <build_rows.jsonl.gz> <덱 정의 txt>
  실제: python -I audit/chosen_carry.py real <csv> <cost.json>   (선택받은 자의 아이템 수 몫만)"""
import csv, gzip, json, re, sys
from collections import defaultdict
c = defaultdict(lambda: [0, 0])
def add(key, place):
    c[key][0] += 1; c[key][1] += place
def nitems(n):
    return '0' if n == 0 else '1-2' if n <= 2 else '3+'
if sys.argv[1] == 'real':
    UNIT = re.compile(r"'(\w+)': \{'items': \[([^\]]*)\], 'stars': (\d)\}")
    csv.field_size_limit(10 ** 7); cost = json.load(open(sys.argv[3]))
    with open(sys.argv[2], encoding='utf-8', newline='') as f:
        drop = {row['match_id'] for row in csv.DictReader(f) if int(float(row['placement'])) == 1 and int(float(row['last_round'])) < 19}
    with open(sys.argv[2], encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            if row['match_id'] in drop or row['patch_version'] != '10.24' or int(float(row['level'])) != 8: continue
            us = {n: len([x for x in it.split(',') if x.strip()]) for n, it, s in UNIT.findall(row['units'])}
            ch = row['chosen_unit']
            if ch not in us or cost.get(ch.lower(), 0) in (0, 5): continue
            add('items|' + nitems(us[ch]), int(float(row['placement'])))
else:
    decks = {}
    for line in open(sys.argv[4], encoding='utf-8'):
        if line.startswith('#') or not line.strip(): continue
        _, name, style, _, body = [x.strip() for x in line.split('|')]
        us = [(u.replace('_', ''), held) for u, held in re.findall(r'(\w+)(?:\[([^\]]*)\])?', body)]
        decks[name] = ({u for u, _ in us}, {u for u, h in us if h}, style == 'Slow Roll')
    build = {}
    with gzip.open(sys.argv[3], 'rt', encoding='utf-8') as f:
        for line in f:
            b = json.loads(line); build[b['seed']] = b
    for g in json.load(open(sys.argv[2], encoding='utf-8'))['rows']:
        b = build[g['seed']]
        assert b['pnum'] == [s['pnum'] for s in g['seats']]
        for s, rounds in zip(g['seats'], b['rounds']):
            if s['level'] != 8: continue
            us = [u for u in s['units'] if u[1] > 0]; ch = next((u for u in us if u[4]), None)
            if ch is None or ch[1] == 5: continue
            units, holders, slow = decks[s['deck']]
            p = s['place']; kind = 'slow' if slow else 'normal'
            carry = len(ch[3]) == max(len(u[3]) for u in us)
            cat = 'off' if ch[0] not in units else 'holder' if ch[0] in holders else 'unit'
            add('check|all', p); carry and add('check|carry', p)
            add(f'{kind}|{cat}', p); carry and add(f'{kind}|{cat}|carry', p)
            add('items|' + nitems(len(ch[3])), p)
            buys = [r for r in rounds if f'{ch[0]}_{ch[4]}_c' in r['bought']]
            when = 'none' if not buys else 'before4-1' if buys[-1]['slot'] < 15 else 'lv<=7' if buys[-1]['level'] <= 7 else 'lv8+'
            add(f'{kind}|{cat}|bought {when}', p)
            if carry: continue
            l8 = [r for r in rounds if r['level'] == 8]
            seen = any(n.split('_')[0] in holders for r in l8 for n in r['chosen_seen'])
            sold = any(x[2] for r in l8 for x in r['sold'])
            why = 'a_items' if cat == 'holder' else 'b_seen' if seen else 'c_sold' if sold else 'd_kept'
            add(f'{kind}|why|{why}', p)
            why != 'a_items' and add(f'{kind}|why|{why}|{cat} cost{ch[1]}', p)
print(json.dumps(dict(sorted(c.items())), ensure_ascii=False))
