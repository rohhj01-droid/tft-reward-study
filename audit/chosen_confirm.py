"""45절 읽기: 확인 실행 넷(넷 대 넷)을 43절 B_규칙, B_AI(시드 1)와 짝지어 판정 가·나·다와 나란히 적는 값을 낸다. 결과가 나오기 전에
만들었다(2026-12-24). 아직 결과 파일이 없는 실행은 건너뛴다.
  python -m audit.chosen_confirm <45절 실행 폴더> [결과를 적을 파일]
짝짓는 셈은 43절 판정 1의 것이다(audit.chosen_trade_read.pair). 차는 「뒤의 실행 − 앞의 실행」이고 양수면 뒤의 실행의 켠 자리가 높다."""
import json
import os
import statistics as st
import sys
from collections import Counter

from audit.chosen_trade_read import pair, strength
from hra.chosen_trade_ai import BUY, NAMES, ROLL, SELL
from meta.real_games import round_name, slot_round

RUNS = (('nosell', 'f_s1.pt', SELL), ('s2', 'f_s2.pt', None), ('s3', 'f_s3.pt', None), ('noroll', 'f_s1.pt', ROLL))
STAGE6 = 27  # 6-1의 라운드 번호


def share_of(d, se, word):
    """다 켠 시드 1과 짝지은 차(끈 실행 − 다 켠 실행)로 그 물음의 몫을 말한다."""
    return f'{word} 등수를 올린다' if d < -2 * se else f'{word} 등수를 내린다' if d > 2 * se else '구별되지 않는다'


def bare(choices):
    """고르기 기록에서 마지막 「판다」 뒤에 「산다」가 없는가(선택받은 자 없이 끝난 자리의 어림. 넷 대 넷 기록에는 보드가 없다)."""
    last = lambda kind: max((i for i, c in enumerate(choices) if c[1] == kind and c[-1] == 1), default=-1)
    return last(SELL) > last(BUY)


def side(x):
    """나란히 적는 값: 켠 자리의 평균 등수, 8등과 4등 안의 몫, 물음마다 물은 횟수와 1을 고른 몫, 단계마다 「판다」 횟수(자리당),
    6단계부터 끝난 켠 자리 가운데 선택받은 자 없이 끝난 몫의 어림."""
    seats = [r for g in x['rows'] for r in g if r['lesson']]
    picks = Counter((c[1], c[-1]) for r in seats for c in r.get('choices', []))
    sold = Counter(round_name(slot_round(c[0]))[0] for r in seats for c in r.get('choices', []) if c[1] == SELL and c[-1] == 1)
    late = [r for r in seats if r['curve'][-1][0] >= STAGE6]
    return {'seats': len(seats), 'place': round(st.mean(r['place'] for r in seats), 3),
            'eighth': round(sum(r['place'] == 8 for r in seats) / len(seats), 4), 'top4': round(sum(r['place'] <= 4 for r in seats) / len(seats), 4),
            'asked': {n: {'asked': picks[k, 0] + picks[k, 1], 'yes': round(picks[k, 1] / max(1, picks[k, 0] + picks[k, 1]), 4)} for k, n in enumerate(NAMES)},
            'sold_per_seat_by_stage': {s: round(v / len(seats), 3) for s, v in sorted(sold.items())},
            'ended_stage6_up': len(late), 'bare_at_end': round(sum(bare(r.get('choices', [])) for r in late) / max(1, len(late)), 4)}


def main(w, out=None):
    js = lambda p: json.load(open(p, encoding='utf-8'))
    rule, s1 = js('results/chosen_trade_43_B_rule.json'), js('results/chosen_trade_43_B_ai.json')
    base = pair(rule, s1)
    res = {'base': {'s1_vs_rule': {k: base[k] for k in ('games', 'diff', 'se', 'verdict')}, 'rule': side(rule), 's1': side(s1)}, 'runs': {}}
    for name, net, off in RUNS:
        p = os.path.join(w, 'results', f'chosen_trade_45_B_{name}.json')
        if not os.path.exists(p):
            continue
        x = js(p)
        a, b, s = pair(rule, x), pair(s1, x), side(x)
        yes = sum(c[-1] for g in x['rows'] for r in g for c in r.get('choices', []) if c[1] == off)
        checks = {'errors': len(x['errors']), 'games': len(x['rows']), 'same_seats_as_rule': a['same_seats'], 'net_ok': x.get('net') == net,
                  'switch_ok': off is None or yes == 0}
        res['runs'][name] = {'checks': checks, 'usable': checks == {'errors': 0, 'games': 400, 'same_seats_as_rule': True, 'net_ok': True, 'switch_ok': True},
                             'vs_rule': {k: a[k] for k in ('diff', 'se', 'verdict', 'diff_up_down', 'hp_gap')},
                             'vs_s1': {'diff': b['diff'], 'se': b['se'], 'diff_up_down': b['diff_up_down'], 'changed_games': b['changed_games'],
                                       'verdict': share_of(b['diff'], b['se'], {SELL: '팔기가', ROLL: '더 굴리기가'}[off]) if off is not None
                                       else strength(b['diff'], b['se']).replace('AI가', '이 시드가').replace('규칙이', '시드 1이')},
                             'side': s}
    r = res['runs']
    if 's2' in r and 's3' in r:
        res['judgment_ga'] = '세 시드 모두 세다' if all(r[k]['vs_rule']['verdict'] == 'AI가 세다' for k in ('s2', 's3')) else '시드에 따라 갈린다'
    text = json.dumps(res, ensure_ascii=False, indent=1)
    if out:
        open(out, 'w', encoding='utf-8', newline='\n').write(text + '\n')
    print(text)


if __name__ == '__main__':
    yes, no = lambda k: [0, k, 0, 0, 0, None, None, 1], lambda k: [0, k, 0, 0, 0, None, None, 0]
    assert [bare(c) for c in ([], [yes(BUY)], [yes(BUY), yes(SELL)], [yes(BUY), yes(SELL), no(BUY)], [yes(BUY), yes(SELL), yes(BUY), no(SELL)])] \
        == [False, False, True, True, False]
    assert [share_of(d, .1, '팔기가') for d in (-.3, 0, .3)] == ['팔기가 등수를 올린다', '구별되지 않는다', '팔기가 등수를 내린다']
    main(*sys.argv[1:3])
