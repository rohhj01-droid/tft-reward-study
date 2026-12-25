"""48절: 끝 보드에서 남는 아이템을 어떻게 썼나를 실제 챌린저 기록(10.24)과 견준다. 결과가 나오기 전에 만들었다(2026-12-25).
  python -I -X utf8 audit/leftover_items.py --real <대전 기록 CSV>     실제 기록을 모아 REAL의 표를 찍는다(모은 수만, 식별 칸은 읽지 않는다)
  python -m audit.leftover_items <끝 보드 기록> [<견줄 끝 보드 기록>]     audit/fidelity_process.py가 --final로 적은 파일. 뒤엣것이 켠 쪽이다
  python -m audit.leftover_items --pick <끝 보드 기록>...     남는 아이템을 올리는 때 고르기(48절 「3번의 때 고르기」)
재는 것(끝 보드마다): 도적의 장갑이 있나, 낱개 조각을 든 유닛이 있나, 유닛에 붙은 조각 수(완성 아이템은 2, 도적의 장갑도 2), 특성 아이템이 있나,
선택받은 자가 완성 아이템을 하나라도 들었나(선택받은 자가 보드에 있는 자리만, 49절). 등수(1~2등, 3~8등)와 끝난 단계(4, 5, 6, 7)가 같은 실제
보드의 평균을 빼서 「실제와의 차」를 낸다. 표준오차는 판 단위다. 49절의 참고 값(extras)도 찍는다.
두 기록을 견줄 때의 거리는 때 고르기와 같은 세 묶음(GROUPS) 거리의 평균이다. 한데 모으면 묶음끼리 모자람과 넘침이 지워진다."""
import csv
import json
import re
import sys
from collections import Counter
from math import copysign

NAMES = ('도적의 장갑', '낱개 조각 든 유닛', '붙은 조각 수', '특성 아이템', '선택받은 자의 완성 아이템')
GROUPS = ('4단계에 끝남', '5단계부터 3~8등', '1~2등')
# (1~2등인가, 끝난 단계) -> 위 다섯의 평균. --real로 만든 값이다. 4·5단계에 끝난 1~2등은 실제 기록이 여섯뿐이라 6단계 것을 쓴다
REAL = {
    (False, 4): (0.066, 0.455, 8.442, 0.169, 0.571),  # 보드 5130개
    (False, 5): (0.115, 0.296, 13.142, 0.292, 0.696),  # 보드 49584개
    (False, 6): (0.128, 0.330, 17.071, 0.353, 0.791),  # 보드 59361개
    (False, 7): (0.134, 0.343, 20.594, 0.423, 0.853),  # 보드 1288개
    (True, 6): (0.164, 0.337, 18.487, 0.421, 0.823),  # 보드 22782개
    (True, 7): (0.154, 0.325, 20.653, 0.453, 0.855),  # 보드 15796개
}
UNIT = re.compile(r"'(\w+)': \{'items': \[([^\]]*)\]")


def measures(units):
    """유닛마다 든 아이템의 조각 수 목록과 도적의 장갑·특성 아이템 여부 [(조각 수들, 장갑인가, 특성 아이템이 있나)] -> 재는 것 넷."""
    return (any(gloves for _, gloves, _ in units), any(1 in parts for parts, gloves, _ in units if not gloves),
            sum(2 if gloves else sum(parts) for parts, gloves, _ in units), any(emblem for _, _, emblem in units))


def real(path):
    """아이템 번호는 재료 번호(1~9, 8 주걱, 9 장갑) 둘을 이은 것이고 한 자리면 낱개 조각이다."""
    csv.field_size_limit(10 ** 9)
    n, total, chosen = Counter(), {}, {}
    for row in csv.DictReader(open(path, encoding='utf-8', newline='')):
        if not row['patch_version'].startswith('10.24'):
            continue
        stage = min(7, 2 + (int(row['last_round']) - 5) // 7)
        if stage < 4:
            continue
        named = {name: [i.strip() for i in held.split(',') if i.strip()] for name, held in UNIT.findall(row['units'])}
        units = list(named.values())
        key = int(row['placement']) <= 2, stage
        if row['chosen_unit'] in named:  # 선택받은 자가 보드에 있는 보드만: 완성 아이템(두 자리 번호)을 하나라도 들었나
            chosen[key] = [a + b for a, b in zip(chosen.get(key, [0, 0]), (any(len(i) == 2 for i in named[row['chosen_unit']]), 1))]
        n[key] += 1
        got = measures([([len(i) for i in ids], '99' in ids, any(len(i) == 2 and '8' in i and i != '88' for i in ids)) for ids in units])
        total[key] = [a + b for a, b in zip(total.get(key, [0] * 4), got)]
    for key in sorted(n):
        print(f'    {key}: ({", ".join(f"{v / n[key]:.3f}" for v in total[key])}, {chosen[key][0] / chosen[key][1]:.3f}),  # 보드 {n[key]}개')


def seats(rows):
    """판마다 [(재는 것 다섯, 같은 등수·단계의 실제 평균, GROUPS의 번호)]. 4단계 전에 끝난 자리는 뺀다. 실제 기록처럼 같은 이름은 한 장만 센다(별이 큰
    쪽). 다섯째는 선택받은 자가 보드에 없으면 None이다."""
    from Simulator.item_stats import basic_items, item_builds, trait_items
    from Simulator.stats import round_stage
    emblems = set(trait_items.values())
    games = {}
    for game in rows:
        games[game['seed']] = out = []
        for s in game['seats']:
            stage, top = min(7, round_stage(s['last_slot'])), s['place'] <= 2
            if stage < 4:
                continue
            held = {u[0]: u[3] for u in sorted(s['units'], key=lambda u: u[2])}.values()
            units = [([1 if i in basic_items else 2 for i in items if i in basic_items or i in item_builds], 'thieves_gloves' in items,
                      any(i in emblems for i in items)) for items in held]
            chosen = next((u[3] for u in s['units'] if u[4]), None)
            fifth = None if chosen is None else any(i in item_builds for i in chosen)
            out.append((measures(units) + (fifth,), REAL[top, max(6, stage) if top else stage], 2 if top else int(stage > 4)))
    return games


def gap(games, group=None):
    """재는 것마다 (실제와의 차(자리 평균), 판 단위 표준오차, 판마다의 남은 값(다른 실행과 짝지을 때 쓴다)). group을 주면 그 묶음의 자리만. 값이 None인
    자리(선택받은 자가 보드에 없다)는 그 재는 것에서 뺀다."""
    games = {seed: [(x, r) for x, r, g in seats if group in (None, g)] for seed, seats in games.items()}
    out = []
    for k in range(len(NAMES)):
        cells = {seed: [x[k] - r[k] for x, r in g if x[k] is not None] for seed, g in games.items()}
        n = sum(map(len, cells.values()))
        d = sum(map(sum, cells.values())) / n
        left = {seed: sum(v - d for v in c) / n for seed, c in cells.items()}
        out.append((d, sum(v * v for v in left.values()) ** .5, left))
    return sum(map(len, games.values())), out


def distance(cells):
    """실제와의 거리. 칸이 여럿이면(묶음 셋) 평균이다."""
    return sum(abs(d) for d, _, _ in cells) / len(cells)


def farther(a, b):
    """앞 실행의 칸들 a와 뒤 실행의 칸들 b -> (뒤 실행이 실제에서 더 먼 만큼, 같은 판끼리 짝지은 표준오차). 차가 0을 넘어 부호가 바뀌면 남은 값의 부호도 뒤집는다."""
    pull = Counter()
    for sign, cells in ((1, b), (-1, a)):
        for d, _, left in cells:
            for seed, v in left.items():
                pull[seed] += sign * copysign(1, d) * v / len(cells)
    return distance(b) - distance(a), sum(v * v for v in pull.values()) ** .5


def word(far, se):
    return '2 표준오차 넘게 가까워졌다' if far < -2 * se else '2 표준오차 넘게 멀어졌다' if far > 2 * se else '2 표준오차 안이다'


def pick(runs):
    """{이름: (낱개 조각의 세 묶음 칸, 붙은 조각 수의 세 묶음 칸)} -> 고른 이름. 낱개 조각의 거리가 가장 짧은 것. 거기서 1 표준오차 안인 것이 더 있으면 그
    가운데 붙은 조각 수의 거리가 가장 짧은 것."""
    best = min(runs, key=lambda p: distance(runs[p][0]))
    tied = [p for p in runs if p == best or (lambda far, se: far < se)(*farther(runs[best][0], runs[p][0]))]
    return min(tied, key=lambda p: distance(runs[p][1]))


def kayn(rows):
    """케인이 보드나 벤치에 있는 끝 보드의 수와, 그 가운데 형태 아이템이 칸에 남은 수."""
    left = [any(i.startswith('kayn') for i in s['items']) for g in rows for s in g['seats'] if any(u[0] == 'kayn' for u in s['units'] + s['bench'])]
    return len(left), sum(left)


def extras(rows):
    """49절의 참고 값: (자리 수, 벤치 장이 보드의 같은 이름 장보다 완성 아이템을 더 든 자리, 칸에 주걱이 남은 자리, 보드 유닛이 든 특성 아이템 수,
    그 가운데 끝 보드에서 켜진 것, 그 하나로 단계가 오른 것). 특성 수는 시뮬레이터처럼 센다(같은 이름은 한 번, 선택받은 자 특성 +1, 상징은 든 만큼)."""
    from Simulator.item_stats import item_builds, trait_items
    from Simulator.origin_class_stats import origin_class, tiers
    emblem = {item: trait for trait, item in trait_items.items()}
    full = lambda items: 0 if 'thieves_gloves' in items else sum(i in item_builds for i in items)
    level = lambda t, n: sum(n >= s for s in tiers[t])
    out = Counter()
    for s in (s for g in rows for s in g['seats']):
        out['자리'] += 1
        out['벤치 장'] += any(full(b[3]) > max(full(u[3]) for u in s['units'] if u[0] == b[0]) for b in s['bench'] if any(u[0] == b[0] for u in s['units']))
        out['주걱'] += 'spatula' in s['items']
        count = Counter(t for name in {u[0] for u in s['units']} for t in origin_class[name])
        count.update(u[4] for u in s['units'] if u[4])
        made = [emblem[i] for u in s['units'] for i in u[3] if i in emblem]
        count.update(made)
        out['특성 아이템'] += len(made)
        out['켜짐'] += sum(level(t, count[t]) > 0 for t in made)
        out['오름'] += sum(level(t, count[t]) > level(t, count[t] - 1) for t in made)
    return out


def main(paths, picking=False):
    files = [json.load(open(p, encoding='utf-8')) for p in paths]
    games = [seats(f['rows']) for f in files]
    assert not any(f['errors'] for f in files), '오류 난 판이 있다'
    names = [f"{f['arm']} {f.get('net') or ''}" for f in files]
    assert all(set(g) == set(games[0]) for g in games) and len(set(names)) == len(files), '시드가 다르거나 팔이 같다'
    assert all(f[k] == files[0][k] for f in files for k in ('actions_per_turn', 'textbook', 'chosen_shop_chance')), '판의 설정이 다르다'
    runs = {name: [[gap(g, group)[1][k] for group in range(3)] for k in range(len(NAMES))] for name, g in zip(names, games)}
    for name, f, g in zip(names, files, games):
        n, cells = gap(g)
        print(name, '\n  한데 모으면 자리', n, '|', ' | '.join(f'{what} {d:+.3f} ± {se:.3f}' for what, (d, se, _) in zip(NAMES, cells)),
              '| 케인 있는 보드 {}개 가운데 형태 아이템이 남은 것 {}개'.format(*kayn(f['rows'])))
        e = extras(f['rows'])
        print('  참고(49절): 자리 {자리} | 벤치 장이 더 든 자리 {벤치 장} | 칸에 주걱이 남은 자리 {주걱} | 특성 아이템 {특성 아이템}개 가운데 켜진 것 {켜짐}, 단계가 오른 것 {오름}'.format(**e))
        for what, c in zip(NAMES, runs[name]):
            print(f'  {what}: 거리 {distance(c):.3f} (' + ', '.join(f'{group} {d:+.3f} ± {se:.3f}' for group, (d, se, _) in zip(GROUPS, c)) + ')')
    if picking:
        print('고른 것:', pick({name: cells[1:3] for name, cells in runs.items()}))
    elif len(files) == 2:
        for what, a, b in zip(NAMES, *runs.values()):
            print(f'{what}: 거리 {distance(a):.3f} -> {distance(b):.3f},', '{:+.3f} ± {:.3f}'.format(*farther(a, b)), word(*farther(a, b)))


if __name__ == '__main__':
    # 장갑 든 유닛은 빌린 아이템 둘을 빼고 2로, 그 낱개 조각도 세지 않는다
    assert measures([([2, 1], False, False), ([2, 1, 2], True, False), ([], False, False)]) == (True, True, 5, False)
    assert measures([([2, 1, 2], True, True)]) == (True, False, 2, True)
    cell = lambda d, *left: (d, None, dict(enumerate(left)))
    assert [round(v, 6) for v in farther([cell(-.3, .1, -.1)], [cell(-.1, .1, -.1)])] == [-.2, 0]  # 두 실행이 판마다 똑같이 움직인다
    assert [round(v, 6) for v in farther([cell(-.3, .3, -.4)], [cell(.1, .3, -.4)])] == [-.2, 1]  # 부호가 바뀌면 남은 값이 더해진다
    assert [word(f, .1) for f in (-.3, -.1, .1, .3)] == ['2 표준오차 넘게 가까워졌다', '2 표준오차 안이다', '2 표준오차 안이다', '2 표준오차 넘게 멀어졌다']
    three = lambda d, noise, parts: ([cell(d, noise)] * 3, [cell(parts, 0)] * 3)
    assert pick({'가': three(.1, 0, 2), '나': three(-.2, .5, 1), '다': three(.9, .1, 0)}) == '나'  # 나는 1 표준오차 안이고 조각 수가 더 가깝다
    assert pick({'가': three(.1, 0, 2), '나': three(-.2, .05, 1)}) == '가'
    assert kayn([{'seats': [{'units': [['kayn']], 'bench': [], 'items': ['kayn_rhast']}, {'units': [], 'bench': [['kayn']], 'items': []},
                            {'units': [], 'bench': [], 'items': ['kayn_rhast']}]}]) == (2, 1)
    if sys.argv[1] == '--real':
        real(sys.argv[2])
    else:
        main([a for a in sys.argv[1:] if a != '--pick'], sys.argv[1] == '--pick')
