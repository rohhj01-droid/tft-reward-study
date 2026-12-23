"""충실도 성적표(audit/fidelity.md) 44절: 43절의 여덟 자리 기록 둘(A_규칙, A_AI)을 성적표의 흐름 잣대로 읽는다. 새 판은 돌리지 않는다.
A_AI 기록을 넣어 보기 전에 만들었다(2026-12-24). 셈은 있던 도구를 그대로 부른다. 초반 기준점은 hra/save_lesson, 끝 보드와 탈락 라운드는
audit/fidelity_process_read, 살아 있는 자리 수는 meta/real_games와 같은 칸이다. 새로 세는 것은 선택받은 자를 사고판 기록(대전 기록의 보드로
확인한 판매, 시뮬레이터의 틈 둘)과, 그때 글이 「판다」고 적은 조건에서 정말 더 파는지뿐이다.

    python -m audit.chosen_flow <실행 폴더> --real results/real_games_set4.json --out results/chosen_flow_44.json
"""
import argparse
import gzip
import json
import os
import statistics as st
from collections import Counter

import audit.fidelity_process_read as pr
from audit.fidelity_flow import SCHEDULE
from hra import save_lesson as sv
from meta.real_games import ALIVE, quantile, round_name, slot_round

SALES = (('0', 0, 0), ('1~2', 1, 2), ('3~5', 3, 5), ('6~8', 6, 8), ('9+', 9, 999))  # 자리마다 판 횟수의 묶음
# 조사 보고서의 조건표: (이름, 칸들, 그때 글이 「판다」고 적은 조건). 라운드를 시작할 때 선택받은 자를 든 자리만 센다
WHY = (('2-7: 연승 중이 아니다', (8,), lambda r: r['streak'] < 2), ('3-2: 체력 70 미만', (10,), lambda r: r['hp'] < 70),
       ('3-7: 40골드 이상', (14,), lambda r: r['gold'] >= 40))
HOLD = (13, 15, 21, 24, 27, 29, 31)  # 든 선택받은 자를 보는 대전: 3-6, 4-1, 5-1, 5-5, 6-1, 6-3, 6-6
CHOSEN = ('chosen_on_board', 'chosen_four_on_board', 'chosen_five_on_board')  # 도구에 「갈라졌다」 크기가 없는 값. 이 절에서 10%p로 정했다


def number(name):
    """'6-1' -> 라운드 번호(meta.real_games.round_name의 거꾸로)."""
    stage, k = map(int, name.split('-'))
    return k if stage == 1 else 5 + 7 * (stage - 2) + k - 1


def ms(v):
    return [round(st.mean(v), 4), round(st.stdev(v) / len(v) ** .5, 4)]


def share(k, n):
    return [round(k / n, 4), round((k / n * (1 - k / n) / n) ** .5, 4)]


def side(d, se):
    """그때 글의 방향(양수)과 같은 쪽인가."""
    return '같은 쪽' if d > 2 * se else '반대쪽' if d < -2 * se else '가르지 못한다'


def cell(real, base, new):
    """[값, 표준오차] 둘과 실제 값 -> fidelity_process_read.moved와 같은 판정."""
    moved = abs(new[0] - base[0]) > 2 * (base[1] ** 2 + new[1] ** 2) ** .5
    return {'real': real, 'base': base[0], 'new': new[0],
            'verdict': 'same' if not moved else 'toward' if abs(real - new[0]) < abs(real - base[0]) else 'away'}


def load(w, kind):
    inv = lambda n: os.path.join(w, 'meta', 'inversion', f'chosen_trade_43_A_{kind}_{n}')
    head = json.load(open(inv('final_rows.json'), encoding='utf-8'))
    with gzip.open(inv('build_rows.jsonl.gz'), 'rt', encoding='utf-8') as f:
        builds = [json.loads(line) for line in f]
    assert not head['errors'] and [g['seed'] for g in head['rows']] == [b['seed'] for b in builds]
    return head['rows'], builds


def early(builds):
    """그때 글의 기준점 8개(2~3단계 골드·레벨)와 레벨 일정. 기준점은 4-1 전에 탈락한 자리가 없는 판만 센다(audit/fidelity_flow와 같다)."""
    games = [[{'curve': [[r['slot'], r['level'], r['gold'], r['hp']] for r in seat], 'place': p} for seat, p in zip(b['rounds'], b['place'])]
             for b in builds]
    kept = [g for g in games if all(s['curve'][-1][0] >= sv.LAST for s in g)]
    marks = sv.checks([[sv.seat(s) for s in g] for g in kept])
    out = {'games': len(kept), 'marks': {str(no): {'name': m['name'], 'met': [round(m['met'], 4), round(m['se'], 4)], 'mean': round(m['mean'], 2),
                                                 'verdict': sv.verdict(m['met'])} for no, m in marks.items()}, 'schedule': {}}
    for slot, level, label in SCHEDULE:
        alive = [c[1] for g in games for s in g for c in s['curve'] if c[0] == slot]
        out['schedule'][label] = {'met': share(sum(lv >= level for lv in alive), len(alive)), 'seats': len(alive)}
    return out


def pace(finals):
    """판마다 그 라운드를 시작할 때 살아 있던 자리 수(meta/real_games.ALIVE와 같은 칸)와 1등이 끝난 라운드."""
    rounds = [[slot_round(s['last_slot']) for s in g['seats']] for g in finals]
    win = Counter(slot_round(s['last_slot']) for g in finals for s in g['seats'] if s['place'] == 1)
    return {'alive': {name: ms([sum(r >= first for r in g) for g in rounds]) for name, first in ALIVE.items()},
            'winner_last_round': {k: quantile(win, q) for k, q in (('q1', .25), ('median', .5), ('q3', .75))}}


def flagged(s):
    """상태(보드와 벤치) -> 든 선택받은 자 {(이름, 특성): 코스트}."""
    return {(u[0], u[4]): u[1] for u in s['units'] + s['bench'] if u[4]}


def trades(finals, builds):
    """선택받은 자를 사고판 기록을 대전 기록의 보드로 확인해서 센다. 라운드 기록의 「판 것」은 고른 행동이라 안 팔린 것도 들어 있다(시뮬레이터가
    판매를 거절하면 그대로 남는다). 판 것으로 세는 것은 그다음 대전 때 그 유닛을 들고 있지 않은 판매뿐이고, 한 라운드의 같은 유닛은 한 번만 센다.
    - loops: 다음 대전 때도 들고 있는 선택받은 자를 한 라운드에 3번 이상 팔려 한 라운드(턴을 통째로 버린다).
    - flag_lost: 선택받은 자를 샀는데 다음 대전 때 그 표시가 없고 그 이름의 표시 없는 3성이 있는(또는 그 라운드에 판) 일. 2성 두 장이 있을 때
      선택받은 자를 사면 시뮬레이터가 표시 없는 3성으로 합치고, 그 자리는 선택받은 자를 또 살 수 있다(실제는 3성도 선택받은 자다).
    - holding: 그 대전 때 든 선택받은 자의 코스트별 몫(살아 있는 자리, 0은 없음). why: 그때 글의 조건(WHY)에서 판 몫."""
    c, sold, stage, level, hold, rows, rolls = Counter(), Counter(), Counter(), Counter(), Counter(), Counter(), {True: [], False: []}
    for g, b in zip(finals, builds):
        seen = {(f['pnum'][j], f['round']): f['board'][j] for f in b['fights'] for j in ((0,) if f['ghost'] else (0, 1))}
        for last, seat, p in zip(g['seats'], b['rounds'], b['pnum']):
            slots = sorted(t for q, t in seen if q == p)
            n = loop = lost = 0
            for r in seat:
                after = flagged(next((seen[p, u] for u in slots if u >= r['slot']), last))   # 이 라운드의 대전 때(없으면 그다음 대전, 끝 상태)
                units = next((seen[p, u] for u in slots if u >= r['slot']), last)
                before = next((flagged(seen[p, u]) for u in reversed(slots) if u < r['slot']), {})
                tries = Counter((x[0], x[2]) for x in r['sold'] if x[2])
                gone = [x for x in tries if x not in after]
                c['tries'] += sum(tries.values())
                loop += any(k >= 3 and x in after for x, k in tries.items())
                for x in (x.split('_')[:2] for x in r['bought'] if x.endswith('_c')):
                    c['buy_tries'] += 1
                    three = any(u[0] == x[0] and u[2] == 3 and not u[4] for u in units['units'] + units['bench'])
                    lost += tuple(x) not in after and tuple(x) not in tries and (three or any(y[0] == x[0] and y[1] == 3 and not y[2] for y in r['sold']))
                n += len(gone)
                name = round_name(slot_round(r['slot']))
                stage[name[0]] += len(gone)
                stage[name] += len(gone)
                level[r['level']] += len(gone)
                if before:
                    for why, at, cond in WHY:
                        if r['slot'] in at:
                            rows[why, cond(r)] += 1
                            rows[why, cond(r), 'sold'] += bool(gone)
                if r['slot'] == 15:
                    rolls[r['hp'] < 70].append(r['rolls'])
            sold[n] += 1
            c.update(seats=1, loop_seats=int(loop > 0), loop_rounds=loop, lost_seats=int(lost > 0), lost=lost)
            for t in HOLD:
                if (p, t) in seen:
                    hold[t, max(flagged(seen[p, t]).values(), default=0)] += 1
    seats, total = c['seats'], sum(n * k for n, k in sold.items())
    why = {}
    for name, _, _ in WHY:
        yes, no = share(rows[name, True, 'sold'], rows[name, True]), share(rows[name, False, 'sold'], rows[name, False])
        d, se = yes[0] - no[0], (yes[1] ** 2 + no[1] ** 2) ** .5
        why[name] = {'sold_if_yes': yes, 'seats_yes': rows[name, True], 'sold_if_no': no, 'seats_no': rows[name, False],
                     'diff': round(d, 4), 'se': round(se, 4), 'verdict': side(d, se)}
    low, well = ms(rolls[True]), ms(rolls[False])
    d, se = low[0] - well[0], (low[1] ** 2 + well[1] ** 2) ** .5
    why['4-1: 체력 70 미만이면 더 굴린다'] = {'rolls_if_yes': low, 'seats_yes': len(rolls[True]), 'rolls_if_no': well, 'seats_no': len(rolls[False]),
                                    'diff': round(d, 4), 'se': round(se, 4), 'verdict': side(d, se)}
    alive = lambda t: sum(k for (u, _), k in hold.items() if u == t)
    return {'sold_per_seat': {name: round(sum(k for n, k in sold.items() if lo <= n <= hi) / seats, 4) for name, lo, hi in SALES},
            'mean_sold': round(total / seats, 3), 'max_sold': max(sold), 'sale_tries': c['tries'], 'sales': total, 'buy_tries': c['buy_tries'],
            'loops': {'rounds': c['loop_rounds'], 'seats': round(c['loop_seats'] / seats, 4)},
            'flag_lost': {'events': c['lost'], 'seats': round(c['lost_seats'] / seats, 4)},
            'sold_when': {k: round(v / total, 4) for k, v in sorted(stage.items()) if len(k) == 1 or k in ('2-7', '3-2', '4-1')},
            'sold_at_level': {str(k): round(v / total, 4) for k, v in sorted(level.items()) if v},
            'holding': {round_name(slot_round(t)): {str(cost): round(hold[t, cost] / alive(t), 4) for cost in range(6)} | {'seats': alive(t)} for t in HOLD},
            'why': why}


def read(w, kind, real):
    finals, builds = load(w, kind)
    a = pr.reading_a(finals, real)
    for row in list(a['by_stage'].values()) + [a['winner']]:  # 선택받은 자를 든 몫에도 「갈라졌다」(10%p이고 표준오차의 2배 넘게)를 단다
        for k in CHOSEN:
            row[k]['apart'] = bool(abs(row[k]['real'] - row[k]['sim']) >= .10 and abs(row[k]['real'] - row[k]['sim']) > 2 * row[k]['se'])
    return {'a': a, 'b': pr.reading_b(finals), 'items': pr.items(finals), 'out_rounds': pr.out_rounds(finals, real),
            'chosen': pr.chosen_process(builds), 'early': early(builds), 'pace': pace(finals), 'trades': trades(finals, builds)}


def broken(real, rule, ai):
    """미리 적은 「깨진 흐름」 표지 여섯(44절). 하나라도 참이면 확인 실행을 돌리지 않고 유저에게 먼저 알린다."""
    win, by5 = number(real['by_place']['1']['last_round']['median']), rule['a']['ended_by_stage_5']['real']
    far = lambda x, k: abs(x['pace']['winner_last_round']['median'] - win) if k == 'win' else abs(x['a']['ended_by_stage_5']['sim'] - by5)
    units = lambda x: [x['a']['by_stage'][s]['units_per_board']['sim'] for s in ('5', '6', '7')] + [x['a']['winner']['units_per_board']['sim']]
    return {'1등이 끝난 라운드가 실제와 2라운드 넘게 다르고 규칙 기록보다 멀다': far(ai, 'win') > 2 and far(ai, 'win') > far(rule, 'win'),
            '5단계 안에 끝난 몫이 규칙 기록보다 10%p 넘게 실제에서 멀어졌다': far(ai, 'by5') - far(rule, 'by5') > .10,
            '한 판에 선택받은 자를 9번 이상 판 자리가 5%를 넘는다': ai['trades']['sold_per_seat']['9+'] > .05,
            '끝 보드 유닛 수가 규칙 기록보다 0.5장 넘게 줄었다': any(r - a > .5 for r, a in zip(units(rule), units(ai))),
            '산 선택받은 자가 바로 3성이 되며 표시를 잃은 자리가 5%를 넘는다': ai['trades']['flag_lost']['seats'] > .05,
            '안 팔리는 선택받은 자를 한 턴에 3번 넘게 팔려 한 자리가 5%를 넘는다': ai['trades']['loops']['seats'] > .05}


def main(w, real_path, out, kinds=('rule', 'ai')):
    real = json.load(open(real_path, encoding='utf-8'))['groups']['10.24']
    rule, ai = (read(w, k, real) for k in kinds)
    moved = pr.moved(rule, ai)
    moved['marks'] = {no: cell(1, m['met'], ai['early']['marks'][no]['met']) | {'name': m['name']} for no, m in rule['early']['marks'].items()}
    moved['schedule'] = {k: cell(1, v['met'], ai['early']['schedule'][k]['met']) for k, v in rule['early']['schedule'].items()}
    moved['alive'] = {k: cell(real['alive'][k], v, ai['pace']['alive'][k]) for k, v in rule['pace']['alive'].items()}
    cells = lambda x: [v for row in list(x['a']['by_stage'].values()) + [x['a']['winner']] for v in row.values() if v.get('apart') is not None]
    res = {'kind': 'chosen_flow', 'real': {'games': real['games'], 'alive': real['alive'], 'winner_last_round': real['by_place']['1']['last_round']},
           'rule': rule, 'ai': ai, 'moved': moved, 'apart_cells': {'cells': len(cells(ai)), 'rule': sum(c['apart'] for c in cells(rule)),
                                                                'ai': sum(c['apart'] for c in cells(ai))},
           'broken': broken(real, rule, ai)}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps({'broken': res['broken'], 'apart_cells': res['apart_cells'], 'first_apart': [rule['a']['first_apart'], ai['a']['first_apart']]},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    assert all(number(round_name(r)) == r for r in range(1, 50))
    assert [cell(.5, [.3, .01], [x, .01])['verdict'] for x in (.31, .45, .2, .9)] == ['same', 'toward', 'away', 'away']
    assert [side(d, 1) for d in (3, 0, -3)] == ['같은 쪽', '가르지 못한다', '반대쪽']
    ap = argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('--real', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    main(a.run, a.real, a.out)
