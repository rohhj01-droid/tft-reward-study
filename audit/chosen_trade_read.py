"""43절 읽기: 실행 폴더의 결과를 읽어 셈 확인, 판정 1(세기), 판정 2(잣대 넷), 나란히 적는 값을 낸다. 결과가 나오기 전에 만들었다(2026-12-23).
  python -m audit.chosen_trade_read <실행 폴더>
체력 차는 38절의 셈이다(라운드를 시작할 때 켠 네 자리 평균 − 끈 네 자리 평균, 탈락은 0). 판 때는 A 기록에서 센다(레벨은 라운드를 시작할 때)."""
import glob
import gzip
import json
import os
import statistics as st
import sys
from collections import Counter

import numpy as np
import torch

from audit.chosen_yardsticks import compare
from hra.chosen_ai import W, combined, load
from hra.chosen_trade_ai import NAMES, RANDOM, SELL, STATE_SIZE
from hra.spend_lesson import adjusted
from meta.real_games import round_name, slot_round

REAL = {'fit': .676, 'carry': .423, 'cheap': .096, 'none': .105}   # 39절 바로잡음 2, 41절
UNIT, HOLDER, WANTED = STATE_SIZE + 6, STATE_SIZE + 7, STATE_SIZE + 11   # 대상 칸: 덱 유닛, 아이템 받는 유닛, 덱이 받는 특성


def strength(d, se):
    return 'AI가 세다' if d > 2 * se else '규칙이 세다' if d < -2 * se else '구별되지 않는다'


def likeness(real, rule, ai, se):
    """움직임이 표준오차의 2배를 넘을 때, 실제와의 거리가 줄었으면 가까워진 것이다(지나쳐서 거리가 늘면 멀어진 것)."""
    if abs(ai - rule) <= 2 * se:
        return '그대로'
    return '가까워졌다' if abs(ai - real) < abs(rule - real) else '멀어졌다'


def ms(v):
    return f'{st.mean(v):+.3f} ± {st.stdev(v) / len(v) ** .5:.3f}'


def collected(d):
    """모은 폴더 하나의 판 수, 시드가 겹치지 않고 이어지는가, 오류 판, 경험 수, 물음마다 1을 고른 몫."""
    seeds, errors, n, yes = [], 0, np.zeros(3), np.zeros(3)
    for f in sorted(glob.glob(os.path.join(d, 'chunk_*.npz'))):
        with np.load(f) as z:
            kind = z['s'][:, STATE_SIZE:STATE_SIZE + 3].argmax(1)
            seeds += z['seeds'].tolist(); errors += len(json.loads(str(z['errors'])))
            n += np.bincount(kind, minlength=3); yes += np.bincount(kind, z['a'], minlength=3)
    return {'games': len(seeds), 'seeds_ok': sorted(seeds) == list(range(min(seeds), min(seeds) + len(seeds))), 'errors': errors,
            'transitions': int(n.sum()), 'yes_share': dict(zip(NAMES, (yes / n).round(4).tolist()))}


def pair(rule, ai):
    """넷 대 넷 두 실행(같은 시드)을 짝지은 판정 1과 곁 값."""
    lesson = lambda x: [[r['lesson'] for r in g] for g in x['rows']]
    strip = lambda g: [{k: v for k, v in r.items() if k != 'choices'} for r in g]
    a, d = adjusted(ai, rule), [q - p for p, q in zip(rule['per_game'], ai['per_game'])]

    def gap(x, slot):
        hp = lambda g, on: st.mean({c[0]: c[3] for c in r['curve']}.get(slot, 0) for r in g if r['lesson'] == on)
        return [hp(g, True) - hp(g, False) for g in x['rows']]
    asked = Counter((c[1], c[-1]) for g in ai['rows'] for r in g for c in r.get('choices', []))
    return {'errors': [len(rule['errors']), len(ai['errors'])], 'same_seats': rule['seeds'] == ai['seeds'] and lesson(rule) == lesson(ai),
            'games': a['games'], 'diff': round(a['diff'], 4), 'se': round(a['se'], 4), 'verdict': strength(a['diff'], a['se']),
            'unpaired': {'rule': ms(rule['per_game']), 'ai': ms(ai['per_game'])},
            'changed_games': sum(strip(g) != strip(h) for g, h in zip(rule['rows'], ai['rows'])),
            'diff_up_down': [sum(v > 0 for v in d), sum(v < 0 for v in d)],
            'hp_gap': {round_name(slot_round(s)): ms([q - p for p, q in zip(gap(rule, s), gap(ai, s))]) for s in (9, 15, 21, 27)},
            'asked': {n: {'asked': asked[k, 0] + asked[k, 1], 'yes': round(asked[k, 1] / max(1, asked[k, 0] + asked[k, 1]), 4)}
                      for k, n in enumerate(NAMES)}}


def sales(path):
    """여덟 자리 기록에서 선택받은 자를 판 때(단계별, 레벨별 몫)와 자리당 판 횟수, 산 횟수, 굴린 횟수."""
    stage, level, seats, bought, rolls = Counter(), Counter(), 0, 0, 0
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for seat in (s for line in f for s in json.loads(line)['rounds']):
            seats += 1
            for r in seat:
                rolls += r['rolls']; bought += sum(n.endswith('_c') for n in r['bought'])
                k = sum(bool(s[2]) for s in r['sold'])
                stage[round_name(slot_round(r['slot']))[0]] += k; level[r['level']] += k
    n = sum(stage.values())
    share = lambda c: {str(k): round(v / n, 3) for k, v in sorted(c.items()) if v}
    return {'per_seat': {'sold': round(n / seats, 2), 'bought': round(bought / seats, 2), 'rolls': round(rolls / seats, 1)},
            'by_stage': share(stage), 'by_level': share(level)}


def sell_reason(d, nets):
    """신경망이 고른 판(d)의 「팔까」 상태에서 신경망마다 「판다」를 고른 몫: 레벨 묶음 × 덱에 맞나(특성이 덱이 받는 특성 / 주 딜러 자리의 유닛)."""
    s = []
    for f in sorted(glob.glob(os.path.join(d, 'chunk_*.npz'))):
        with np.load(f) as z:
            s.append(z['s'][z['s'][:, STATE_SIZE + SELL] == 1])
    s = np.concatenate(s)
    with torch.no_grad():
        sell = [torch.cat([combined(net(x), W) for x in torch.as_tensor(s).split(65536)]).argmax(1).numpy() for net in map(load, nets)]
    level, out = (s[:, 3] * 9).round(), {}
    for name, lv in (('레벨 5까지', level <= 5), ('레벨 6', level == 6), ('레벨 7', level == 7), ('레벨 8부터', level >= 8)):
        for tag, fit in (('특성 맞음', s[:, WANTED] == 1), ('특성 안 맞음', s[:, WANTED] == 0), ('아이템 받는 유닛', s[:, HOLDER] == 1),
                         ('덱 밖 유닛', s[:, UNIT] == 0)):
            m = lv & fit
            out[f'{name}, {tag}'] = {'n': int(m.sum()), 'sell': [round(float(p[m].mean()), 3) if m.any() else None for p in sell]}
    return out


def main(w):
    ck, js = os.path.join(w, 'checkpoints', 'chosen_trade'), lambda p: json.load(open(os.path.join(w, p), encoding='utf-8'))
    res = {'collected': {d: collected(os.path.join(ck, d)) for d in ('random', 'random2', 'more') if os.path.isdir(os.path.join(ck, d))}}
    for d in ('random', 'random2'):
        if d in res['collected']:
            c = res['collected'][d]
            c['random_share_ok'] = all(abs(c['yes_share'][n] - r) < .03 for n, r in zip(NAMES, RANDOM))
    res['agree'] = {os.path.basename(f): {k: v for k, v in js(f).items() if k != 'nets'} for f in sorted(glob.glob(os.path.join(ck, 'agree_*.json')))}
    nets = [os.path.join(ck, f'f_s{s}.pt') for s in (1, 2, 3)]
    res['loss'] = {os.path.basename(p): round(torch.load(p, map_location='cpu', weights_only=True)['meta']['loss_last1000'], 4) for p in nets}
    res['judgment_1'] = pair(js('results/chosen_trade_43_B_rule.json'), js('results/chosen_trade_43_B_ai.json'))
    inv = lambda k, n: os.path.join(w, 'meta', 'inversion', f'chosen_trade_43_A_{k}_{n}')
    y = compare([inv('rule', 'final_rows.json'), inv('ai', 'final_rows.json')])
    res['judgment_2'] = {k: {**y[k], 'real': REAL[k], 'verdict': likeness(REAL[k], *y[k]['share'], y[k]['se'])} for k in REAL}
    res['A_errors'] = {k: len(js(inv(k, 'final_rows.json'))['errors']) for k in ('rule', 'ai')}
    res['sales'] = {k: sales(inv(k, 'build_rows.jsonl.gz')) for k in ('rule', 'ai')}
    res['sell_reason'] = sell_reason(os.path.join(ck, 'more'), nets)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    assert [strength(d, 1) for d in (3, 0, -3)] == ['AI가 세다', '구별되지 않는다', '규칙이 세다']
    assert [likeness(.5, .3, ai, .01) for ai in (.31, .45, .2, .9)] == ['그대로', '가까워졌다', '멀어졌다', '멀어졌다']
    main(sys.argv[1])
