"""48절: 끝 보드에서 남는 아이템을 어떻게 썼나를 실제 챌린저 기록(10.24)과 견준다. 결과가 나오기 전에 만들었다(2026-12-25).
  python -I -X utf8 audit/leftover_items.py --real <대전 기록 CSV>     실제 기록을 모아 REAL의 표를 찍는다(모은 수만, 식별 칸은 읽지 않는다)
  python -m audit.leftover_items <끝 보드 기록> [<견줄 끝 보드 기록>]     audit/fidelity_process.py가 --final로 적은 파일
재는 것(끝 보드마다): 도적의 장갑이 있나, 낱개 조각을 든 유닛이 있나, 유닛에 붙은 조각 수(완성 아이템은 2, 도적의 장갑도 2), 특성 아이템이 있나
(마지막 것은 참고만). 등수(1~2등, 3~8등)와 끝난 단계(5, 6, 7)가 같은 실제 보드의 평균을 빼서 「실제와의 차」를 낸다. 표준오차는 판 단위다."""
import csv
import json
import re
import sys
from collections import Counter

NAMES = ('도적의 장갑', '낱개 조각 든 유닛', '붙은 조각 수', '특성 아이템')
# (1~2등인가, 끝난 단계) -> 위 넷의 평균. --real로 만든 값이다. 5단계에 끝난 1~2등은 실제 기록이 넷뿐이라 6단계 것을 쓴다
REAL = {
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
        if stage < 5:
            continue
        units = [[i.strip() for i in held.split(',') if i.strip()] for _, held in UNIT.findall(row['units'])]
        key = int(row['placement']) <= 2, stage
        n[key] += 1
        got = measures([([len(i) for i in ids], '99' in ids, any(len(i) == 2 and '8' in i and i != '88' for i in ids)) for ids in units])
        total[key] = [a + b for a, b in zip(total.get(key, [0] * 4), got)]
    for key in sorted(n):
        print(f'    {key}: ({", ".join(f"{v / n[key]:.3f}" for v in total[key])}),  # 보드 {n[key]}개')


def seats(path):
    """판마다 [(재는 것 넷, 같은 등수·단계의 실제 평균)]. 5단계 전에 끝난 자리는 뺀다."""
    from Simulator.item_stats import basic_items, item_builds, trait_items
    from Simulator.stats import round_stage
    emblems = set(trait_items.values())
    games = {}
    for game in json.load(open(path, encoding='utf-8'))['rows']:
        games[game['seed']] = out = []
        for s in game['seats']:
            stage = min(7, round_stage(s['last_slot']))
            if stage < 5:
                continue
            top = s['place'] <= 2
            units = [([1 if i in basic_items else 2 for i in u[3] if i in basic_items or i in item_builds], 'thieves_gloves' in u[3],
                      any(i in emblems for i in u[3])) for u in s['units']]
            out.append((measures(units), REAL[top, 6 if top and stage == 5 else stage]))
    return games


def gap(games):
    """실제와의 차(자리 평균)와 판 단위 표준오차, 판마다의 남은 값(다른 실행과 짝지을 때 쓴다)."""
    n = sum(map(len, games.values()))
    out = []
    for k in range(4):
        d = sum(x[k] - r[k] for g in games.values() for x, r in g) / n
        left = {seed: sum(x[k] - r[k] - d for x, r in g) / n for seed, g in games.items()}
        out.append((d, sum(v * v for v in left.values()) ** .5, left))
    return n, out


def verdict(a, b):
    """앞 실행의 차 a와 뒤 실행의 차 b(차, 표준오차, 판마다의 남은 값) -> (더 멀어진 만큼, 그 표준오차, 말)."""
    far = abs(b[0]) - abs(a[0])
    se = sum((b[2].get(s, 0) - a[2].get(s, 0)) ** 2 for s in {*a[2], *b[2]}) ** .5
    return far, se, '가까워졌다' if far < 0 else '2 표준오차 넘게 멀어졌다' if far > 2 * se else '멀어졌지만 2 표준오차 안이다'


def main(paths):
    runs = [gap(seats(p)) for p in paths]
    for p, (n, cells) in zip(paths, runs):
        print(p.replace('\\', '/').split('/')[-1], '자리', n, '|', ' | '.join(f'{name} {d:+.3f} ± {se:.3f}' for name, (d, se, _) in zip(NAMES, cells)))
    if len(runs) == 2:
        for name, a, b in zip(NAMES, runs[0][1], runs[1][1]):
            far, se, word = verdict(a, b)
            print(f'  {name}: 실제와의 거리 {abs(a[0]):.3f} -> {abs(b[0]):.3f} ({far:+.3f} ± {se:.3f}) {word}')


if __name__ == '__main__':
    # 장갑 든 유닛은 빌린 아이템 둘을 빼고 2로, 그 낱개 조각도 세지 않는다
    assert measures([([2, 1], False, False), ([2, 1, 2], True, False), ([], False, False)]) == (True, True, 5, False)
    assert measures([([2, 1, 2], True, True)]) == (True, False, 2, True)
    assert [verdict((a, 1, {1: 0}), (b, 1, {1: se}))[2] for a, b, se in ((-.3, .1, .1), (.1, -.5, .1), (.1, .2, .1))] == [
        '가까워졌다', '2 표준오차 넘게 멀어졌다', '멀어졌지만 2 표준오차 안이다']
    if sys.argv[1] == '--real':
        real(sys.argv[2])
    else:
        main(sys.argv[1:])
