"""43절 판정 2: 봇 끝 보드 기록 둘(같은 시드의 규칙 판과 AI 판)의 레벨 8 끝 보드에서 39~41절 잣대 넷을 세고, 판을 다시 뽑아 차의 표준오차를 낸다.
  python -m audit.chosen_yardsticks <규칙 final_rows.json> [<AI final_rows.json>]
잣대(몫 = 분자 / 분모):
  none   선택받은 자가 없는 보드 / 모든 보드                                              (39절 바로잡음 2)
  cheap  선택받은 자가 1~2코스트, 1~2성, 주 딜러 아닌 보드 / 모든 보드                    (39절 바로잡음 2)
  carry  선택받은 자가 주 딜러(아이템을 가장 많이 든 유닛, 동점 포함)인 보드 / 모든 보드  (39절 바로잡음 2)
  fit    선택받은 자 특성이 덱이 받는 특성인 보드 / 5코스트가 아닌 선택받은 자가 있고 덱이 하나로 갈린 보드 (41절 F, audit/chosen_trait.py와 같은 셈)
파일을 둘 주면 둘째 − 첫째의 차와, 같은 판 번호를 함께 다시 뽑은(1,000번) 표준오차를 낸다."""
import json
import random
import sys

from meta.decks_1024 import DECKS, classify

KEYS = ('none', 'cheap', 'carry', 'fit')


def games(path):
    """판마다 잣대별 [분자, 분모]."""
    out = []
    for g in json.load(open(path, encoding='utf-8'))['rows']:
        c = {k: [0, 0] for k in KEYS}
        for s in g['seats']:
            if s['level'] != 8:
                continue
            us = [u for u in s['units'] if u[1] > 0]
            ch = next((u for u in us if u[4]), None)
            carry = ch is not None and len(ch[3]) == max(len(u[3]) for u in us)
            for k, hit in (('none', ch is None), ('carry', carry),
                           ('cheap', ch is not None and ch[1] <= 2 and ch[2] <= 2 and not carry)):
                c[k][0] += hit; c[k][1] += 1
            if ch is None or ch[1] == 5:
                continue
            counts = {t: v[0] for t, v in s['traits'].items()}   # 켜진 특성만 적혀 있다
            if ch[4] in counts:
                counts[ch[4]] -= 1                                 # 덱은 선택받은 자 몫 1을 뺀 인원으로 나눈다
            decks = classify([u[0] for u in us], counts)
            if len(decks) == 1:
                c['fit'][0] += ch[4] in DECKS[decks[0]]['chosen']; c['fit'][1] += 1
        out.append(c)
    return out


def share(gs, k):
    n = sum(g[k][1] for g in gs)
    return sum(g[k][0] for g in gs) / n if n else float('nan')


def compare(paths):
    runs = [games(p) for p in paths]
    out = {k: {'share': [share(r, k) for r in runs], 'n': [sum(g[k][1] for g in r) for r in runs]} for k in KEYS}
    if len(runs) == 2:
        assert len(runs[0]) == len(runs[1]), '판 수가 다르다'
        rng, n = random.Random(0), len(runs[0])
        draws = {k: [] for k in KEYS}
        for _ in range(1000):
            ids = [rng.randrange(n) for _ in range(n)]
            a, b = [runs[0][i] for i in ids], [runs[1][i] for i in ids]
            for k in KEYS:
                draws[k].append(share(b, k) - share(a, k))
        for k in KEYS:
            m = sum(draws[k]) / 1000
            out[k]['diff'] = out[k]['share'][1] - out[k]['share'][0]
            out[k]['se'] = (sum((x - m) ** 2 for x in draws[k]) / 999) ** .5
    return out


if __name__ == '__main__':
    print(json.dumps(compare(sys.argv[1:]), indent=1))
