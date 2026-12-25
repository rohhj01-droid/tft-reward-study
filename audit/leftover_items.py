"""48절: 끝 보드에서 남는 아이템을 어떻게 썼나를 실제 챌린저 기록(10.24)과 견준다. 결과가 나오기 전에 만들었다(2026-12-25).
  python -I -X utf8 audit/leftover_items.py --real <대전 기록 CSV>     실제 기록을 모아 REAL의 표를 찍는다(모은 수만, 식별 칸은 읽지 않는다)
  python -m audit.leftover_items <끝 보드 기록> [<견줄 끝 보드 기록>]     audit/fidelity_process.py가 --final로 적은 파일. 뒤엣것이 켠 쪽이다
  python -m audit.leftover_items --pick <끝 보드 기록>...     남는 아이템을 올리는 때 고르기(48절 「3번의 때 고르기」)
재는 것(끝 보드마다): 도적의 장갑이 있나, 낱개 조각을 든 유닛이 있나, 유닛에 붙은 조각 수(완성 아이템은 2, 도적의 장갑도 2), 특성 아이템이 있나
(마지막 것은 참고만). 등수(1~2등, 3~8등)와 끝난 단계(4, 5, 6, 7)가 같은 실제 보드의 평균을 빼서 「실제와의 차」를 낸다. 표준오차는 판 단위다.
두 기록을 견줄 때의 거리는 때 고르기와 같은 세 묶음(GROUPS) 거리의 평균이다. 한데 모으면 묶음끼리 모자람과 넘침이 지워진다."""
import csv
import json
import re
import sys
from collections import Counter
from math import copysign

NAMES = ('도적의 장갑', '낱개 조각 든 유닛', '붙은 조각 수', '특성 아이템')
GROUPS = ('4단계에 끝남', '5단계부터 3~8등', '1~2등')
# (1~2등인가, 끝난 단계) -> 위 넷의 평균. --real로 만든 값이다. 4·5단계에 끝난 1~2등은 실제 기록이 여섯뿐이라 6단계 것을 쓴다
REAL = {
    (False, 4): (0.066, 0.455, 8.442, 0.169),  # 보드 5130개
    (False, 5): (0.115, 0.296, 13.142, 0.292),  # 보드 49584개
    (False, 6): (0.128, 0.330, 17.071, 0.353),  # 보드 59361개
    (False, 7): (0.134, 0.343, 20.594, 0.423),  # 보드 1288개
    (True, 6): (0.164, 0.337, 18.487, 0.421),  # 보드 22782개
    (True, 7): (0.154, 0.325, 20.653, 0.453),  # 보드 15796개
}
UNIT = re.compile(r"'(\w+)': \{'items': \[([^\]]*)\]")


def measures(units):
    """유닛마다 든 아이템의 조각 수 목록과 도적의 장갑·특성 아이템 여부 [(조각 수들, 장갑인가, 특성 아이템이 있나)] -> 재는 것 넷."""
    return (any(gloves for _, gloves, _ in units), any(1 in parts for parts, gloves, _ in units if not gloves),
            sum(2 if gloves else sum(parts) for parts, gloves, _ in units), any(emblem for _, _, emblem in units))


def real(path):
    """아이템 번호는 재료 번호(1~9, 8 주걱, 9 장갑) 둘을 이은 것이고 한 자리면 낱개 조각이다."""
    csv.field_size_limit(10 ** 9)
    n, total = Counter(), {}
    for row in csv.DictReader(open(path, encoding='utf-8', newline='')):
        if not row['patch_version'].startswith('10.24'):
            continue
        stage = min(7, 2 + (int(row['last_round']) - 5) // 7)
        if stage < 4:
            continue
        units = [[i.strip() for i in held.split(',') if i.strip()] for _, held in UNIT.findall(row['units'])]
        key = int(row['placement']) <= 2, stage
        n[key] += 1
        got = measures([([len(i) for i in ids], '99' in ids, any(len(i) == 2 and '8' in i and i != '88' for i in ids)) for ids in units])
        total[key] = [a + b for a, b in zip(total.get(key, [0] * 4), got)]
    for key in sorted(n):
        print(f'    {key}: ({", ".join(f"{v / n[key]:.3f}" for v in total[key])}),  # 보드 {n[key]}개')


def seats(rows):
    """판마다 [(재는 것 넷, 같은 등수·단계의 실제 평균, GROUPS의 번호)]. 4단계 전에 끝난 자리는 뺀다. 실제 기록처럼 같은 이름은 한 장만 센다(별이 큰 쪽)."""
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
            out.append((measures(units), REAL[top, max(6, stage) if top else stage], 2 if top else int(stage > 4)))
    return games


def gap(games, group=None):
    """재는 것마다 (실제와의 차(자리 평균), 판 단위 표준오차, 판마다의 남은 값(다른 실행과 짝지을 때 쓴다)). group을 주면 그 묶음의 자리만."""
    games = {seed: [(x, r) for x, r, g in seats if group in (None, g)] for seed, seats in games.items()}
    n = sum(map(len, games.values()))
    out = []
    for k in range(4):
        d = sum(x[k] - r[k] for g in games.values() for x, r in g) / n
        left = {seed: sum(x[k] - r[k] - d for x, r in g) / n for seed, g in games.items()}
        out.append((d, sum(v * v for v in left.values()) ** .5, left))
    return n, out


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


def main(paths, picking=False):
    files = [json.load(open(p, encoding='utf-8')) for p in paths]
    games = [seats(f['rows']) for f in files]
    assert not any(f['errors'] for f in files), '오류 난 판이 있다'
    names = [f"{f['arm']} {f.get('net') or ''}" for f in files]
    assert all(set(g) == set(games[0]) for g in games) and len(set(names)) == len(files), '시드가 다르거나 팔이 같다'
    assert all(f[k] == files[0][k] for f in files for k in ('actions_per_turn', 'textbook', 'chosen_shop_chance')), '판의 설정이 다르다'
    runs = {name: [[gap(g, group)[1][k] for group in range(3)] for k in range(4)] for name, g in zip(names, games)}
    for name, f, g in zip(names, files, games):
        n, cells = gap(g)
        print(name, '\n  한데 모으면 자리', n, '|', ' | '.join(f'{what} {d:+.3f} ± {se:.3f}' for what, (d, se, _) in zip(NAMES, cells)),
              '| 케인 있는 보드 {}개 가운데 형태 아이템이 남은 것 {}개'.format(*kayn(f['rows'])))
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
