"""충실도 성적표(audit/fidelity.md) 16절의 읽기 넷. audit/fidelity_process.py가 적은 두 파일과 실제 판 셈(results/real_games_set4.json)을 읽는다.

    python -m audit.fidelity_process_read --final meta/inversion/process_final_rows.json --build meta/inversion/process_build_rows.jsonl.gz \
        --real results/real_games_set4.json --out results/fidelity_process_read.json

(가) 같은 단계에 끝난 보드끼리 값 0~6을 차례로 봐서 처음 갈라지는 칸. (나) 보드 유닛 수가 왜 적은가.
(다) 레벨 8 이상에서 5코스트의 길(판정 없음). (라) 아래쪽 자리가 일찍 탈락하는 길(판정 없음).

17절부터: 규칙 후보를 켠 기록을 16절 기록과 견준다.
    python -m audit.fidelity_process_read --compare results/fidelity_process_read.json results/fidelity_process_read_nodup.json
    python -m audit.fidelity_process_read --ab results/spend_lesson_nodup_....json results/spend_lesson_none_....json
"""
import argparse
import gzip
import json
import random
import statistics
from collections import Counter, defaultdict

from audit.fidelity_nine import board_counts
from meta.play_stats import family
from meta.real_games import STAGE_KEYS, slot_round
from Simulator.item_stats import basic_items, item_builds
from Simulator.stats import COST
from meta.real_games import round_name, slot_round

STAGES = (4, 5, 6, 7)
# 읽기 (가)의 값: (이름, 셈에서 값 내기, 「갈라졌다」의 크기). 순서가 게임에서 정해지는 순서다
VALUES = [('level_8_up', lambda c: c['level_8_up'] / c['seats'], 0.10), ('units_per_board', lambda c: c['units'] / c['boards'], 0.5),
          ('four_two_star_share', lambda c: c['four_two'] / max(1, c['four']), 0.10), ('five_per_board', lambda c: c['five'] / c['boards'], 0.5),
          ('level_9', lambda c: c['level_9'] / c['seats'], 0.10), ('five_two_star_share', lambda c: c['five_two'] / max(1, c['five']), 0.10)]
WATCH = [('gold_left', lambda c: c['gold'] / c['seats']), ('three_star_per_board', lambda c: c['three'] / c['boards']),
         ('items_on_board', lambda c: c['items'] / c['boards']),  # 확인만 하는 값. 18절부터 보드에 붙인 아이템의 조각 수도 본다
         # 19절 덧붙임부터: 선택받은 자를 보드에 둔 보드의 몫, 그것이 4코스트·5코스트인 보드의 몫
         ('chosen_on_board', lambda c: c['chosen'] / c['boards']), ('chosen_four_on_board', lambda c: c['chosen_four'] / c['boards']),
         ('chosen_five_on_board', lambda c: c['chosen_five'] / c['boards'])]
GROUPS = ((1, 2), (3, 4), (5, 6), (7, 8))
STARTS = {'2-1': 3, '3-1': 9, '4-1': 15, '5-1': 21, '6-1': 27}  # 단계의 첫 칸


def stage_of(slot):
    r = slot_round(slot)
    return min(7, 1 if r <= 4 else (r - 5) // 7 + 2)


def seat_counts(s):
    """끝 보드 기록 한 자리 -> meta/real_games.py의 끝난 단계별 셈과 같은 칸."""
    b = board_counts([s['record']])
    chosen = [u[1] for u in s['units'] if u[4]]  # 보드의 선택받은 자의 코스트(없으면 빈 목록)
    return Counter(seats=1, level_8_up=int(s['level'] >= 8), level_9=int(s['level'] >= 9), gold=s['gold'], boards=1, items=sum(parts(u[3]) for u in s['units']),
                   chosen=int(bool(chosen)), chosen_four=int(4 in chosen), chosen_five=int(5 in chosen),
                   **{k: b[k] for k in ('units', 'three', 'four', 'four_two', 'five', 'five_two')})


def compare(real, per_game, total, rng):
    """한 묶음(끝난 단계 하나 또는 1등)의 실제 셈과 판마다의 봇 셈 -> 값마다 [실제, 봇, 표준오차, 갈라졌나]. total은 판마다 전체 자리 수(몫의 분모)."""
    def values(games):
        c = Counter()
        for g in games:
            c.update(per_game[g])
        if not c['boards']:
            return None
        row = {name: f(c) for name, f, _ in VALUES}
        row.update({name: f(c) for name, f in WATCH}, share=c['seats'] / sum(total[g] for g in games))
        return row
    games = list(per_game)
    mine = values(games)
    boots = [v for v in (values(rng.choices(games, k=len(games))) for _ in range(1000)) if v]
    out = {}
    for name, size in [('share', 0.05)] + [(n, s) for n, _, s in VALUES] + [(n, None) for n, _ in WATCH]:
        r = real['seats'] / real['all'] if name == 'share' else dict([(n, f) for n, f, _ in VALUES] + WATCH)[name](real)
        se = statistics.pstdev(b[name] for b in boots)
        out[name] = {'real': round(r, 4), 'sim': round(mine[name], 4), 'se': round(se, 4),
                     'apart': None if size is None else bool(abs(r - mine[name]) >= size and abs(r - mine[name]) > 2 * se)}
    return out


def reading_a(finals, real):
    rng = random.Random(0)
    total = {g['seed']: len(g['seats']) for g in finals}
    all_real = real['seats']
    out, first = {}, None
    for st in STAGES:
        per_game = {g['seed']: sum((seat_counts(s) for s in g['seats'] if stage_of(s['last_slot']) == st), Counter()) for g in finals}
        out[str(st)] = compare({**real['by_stage'][str(st)], 'all': all_real}, per_game, total, rng)
        for name in ['share'] + [n for n, _, _ in VALUES]:
            if first is None and out[str(st)][name]['apart']:
                first = [st, name]
    # 1등: 실제 쪽은 등수별 표에 몫으로만 있어서, 같은 뜻의 셈으로 되돌려 넣는다
    p1 = real['by_place']['1']
    real1 = {'level_8_up': p1['level']['8'] + p1['level']['9'], 'units_per_board': p1['units_per_board'], 'four_two_star_share': p1['four_two_star_share'],
             'five_per_board': p1['five_per_board'], 'level_9': p1['level']['9'], 'five_two_star_share': p1['five_two_star_share'],
             'gold_left': p1['gold_left']['mean'], 'three_star_per_board': p1['three_star_per_board'], 'items_on_board': p1['items_per_board'],
             'chosen_on_board': p1['chosen_per_board'], 'chosen_four_on_board': p1['chosen_four_per_board'], 'chosen_five_on_board': p1['chosen_five_per_board']}
    per_game = {g['seed']: sum((seat_counts(s) for s in g['seats'] if s['place'] == 1), Counter()) for g in finals}
    games = list(per_game)

    def values(gs):
        c = Counter()
        for g in gs:
            c.update(per_game[g])
        return {name: f(c) for name, f in [(n, f) for n, f, _ in VALUES] + WATCH}
    mine = values(games)
    boots = [values(rng.choices(games, k=len(games))) for _ in range(1000)]
    winner = {}
    for name, size in [(n, s) for n, _, s in VALUES] + [(n, None) for n, _ in WATCH]:
        se = statistics.pstdev(b[name] for b in boots)
        winner[name] = {'real': round(real1[name], 4), 'sim': round(mine[name], 4), 'se': round(se, 4),
                        'apart': None if size is None else bool(abs(real1[name] - mine[name]) >= size and abs(real1[name] - mine[name]) > 2 * se)}
    early = {g['seed']: sum(stage_of(s['last_slot']) <= 5 for s in g['seats']) for g in finals}
    share = lambda gs: sum(early[g] for g in gs) / sum(total[g] for g in gs)
    by5 = {'real': round(sum(real['by_stage'][st]['seats'] for st in real['by_stage'] if int(st) <= 5) / all_real, 4), 'sim': round(share(games), 4),
           'se': round(statistics.pstdev(share(rng.choices(games, k=len(games))) for _ in range(1000)), 4)}
    return {'by_stage': out, 'first_apart': first, 'winner': winner, 'ended_by_stage_5': by5}


def reading_b(finals):
    """모자란 장수(레벨 - 같은 이름을 한 장으로 센 유닛 수) = 겹친 이름 + 빈 칸 + 그 밖(레벨보다 더 올린 장수, 음수)."""
    rows = defaultdict(Counter)
    for g in finals:
        for s in g['seats']:
            names = [u[0] for u in s['record']['units']]
            dup, gap = len(names) - len(set(names)), s['level'] - len(names)
            for key in ('all', '1' if s['place'] == 1 else None, f"level{min(max(s['level'], 7), 9)}"):
                if key:
                    rows[key].update(boards=1, short=s['level'] - len(set(names)), dup=dup, empty=max(0, gap), other=min(0, gap),
                                     boards_with_dup=int(dup > 0), boards_with_empty=int(gap > 0))
    out = {k: {x: round(c[x] / c['boards'], 4) for x in ('short', 'dup', 'empty', 'other', 'boards_with_dup', 'boards_with_empty')} | {'boards': c['boards']}
           for k, c in sorted(rows.items())}
    a = rows['all']
    part = {k: abs(a[k]) / (abs(a['dup']) + abs(a['empty']) + abs(a['other'])) for k in ('dup', 'empty', 'other')}
    top = max(part, key=part.get)
    return {'per_board': out, 'share_of_parts': {k: round(v, 4) for k, v in part.items()}, 'cause': top if part[top] > 0.5 else 'mixed'}


def parts(items):
    """아이템 묶음의 조각 수(조각 1, 완성 아이템 2. 소모품과 케인의 형태 아이템은 0)."""
    return sum(2 if i in item_builds else 1 if i in basic_items else 0 for i in items)


def items(finals):
    """확인만 하는 값: 끝난 단계마다 봇이 보드에 붙인 아이템과 놀리는 아이템(벤치 유닛에 붙은 것 + 아이템 칸)의 조각 수."""
    rows = defaultdict(Counter)
    for g in finals:
        for s in g['seats']:
            for key in (str(stage_of(s['last_slot'])), 'place1' if s['place'] == 1 else None):
                if key:
                    rows[key].update(boards=1, on_board=sum(parts(u[3]) for u in s['units']), idle=sum(parts(u[3]) for u in s['bench']) + parts(s['items']))
    return {k: {'boards': c['boards'], 'on_board': round(c['on_board'] / c['boards'], 2), 'idle': round(c['idle'] / c['boards'], 2)} for k, c in sorted(rows.items())}


def moved(base, new):
    """17절 읽기 (다): 16절 기록(base)과 규칙 후보를 켠 기록(new)의 읽기 (가) 칸을 견준다. 두 값의 차가 두 표준오차를 제곱해 더한 값의
    2배를 넘을 때만 움직였다고 하고, 움직인 칸은 실제와의 거리가 줄었으면 'toward', 늘었으면 'away'다."""
    def cell(b, n):
        moved = abs(n['sim'] - b['sim']) > 2 * (b['se'] ** 2 + n['se'] ** 2) ** 0.5
        return {'real': b['real'], 'base': b['sim'], 'new': n['sim'],
                'verdict': 'same' if not moved else 'toward' if abs(n['real'] - n['sim']) < abs(b['real'] - b['sim']) else 'away'}
    out = {'by_stage': {st: {k: cell(v, new['a']['by_stage'][st][k]) for k, v in row.items()} for st, row in base['a']['by_stage'].items()},
           'winner': {k: cell(v, new['a']['winner'][k]) for k, v in base['a']['winner'].items()},
           'ended_by_stage_5': cell(base['a']['ended_by_stage_5'], new['a']['ended_by_stage_5'])}
    dup = new['b']['per_board']['all']['boards_with_dup']
    out['boards_with_dup'] = {'base': base['b']['per_board']['all']['boards_with_dup'], 'new': dup,
                              'verdict': '대부분 없앴다' if dup < 0.15 else '일부만 없앴다' if dup <= 0.35 else '거의 못 없앴다'}
    out['items'] = {'base': base.get('items'), 'new': new.get('items')}
    if 'out_rounds' in base and 'out_rounds' in new:  # 19절: 탈락한 라운드별 레벨 8 몫과 4단계 레벨 7 이하 탈락 자리의 남은 골드
        b8, n8 = base['out_rounds']['level_8_up'], new['out_rounds']['level_8_up']
        out['out_rounds'] = {name: cell(b8[name], n8[name]) for name in b8 if name in n8}
        out['stage4_level7'] = {'real': base['out_rounds']['stage4_level7']['real'], 'base': base['out_rounds']['stage4_level7']['sim'],
                                'new': new['out_rounds']['stage4_level7']['sim']}
        if 'chosen' in base['out_rounds'] and 'chosen' in new['out_rounds']:  # 20절: 탈락한 라운드별로 선택받은 자를 든 몫
            bc, nc = base['out_rounds']['chosen'], new['out_rounds']['chosen']
            out['out_rounds_chosen'] = {name: cell(bc[name], nc[name]) for name in bc if name in nc}
    if 'chosen' in base and 'chosen' in new:
        out['chosen'] = {'base': base['chosen'], 'new': new['chosen']}
    return out


def ab(arm, none):
    """17절 읽기 (나): 넷 대 넷 실행에서 같은 시드의 대조 실행을 뺀 등수 차(양수면 규칙 자리가 낫다)와 판정."""
    from hra.spend_lesson import adjusted
    assert not arm['errors'] and not none['errors'] and arm['seed0'] == none['seed0'], '오류가 있거나 시드가 다르다'
    r = adjusted(arm, none)
    r['verdict'] = '세진다' if r['diff'] > 2 * r['se'] else '약해진다' if r['diff'] < -2 * r['se'] else '구별되지 않는다'
    r['raw'] = {'arm': [arm['diff'], arm['se']], 'none': [none['diff'], none['se']]}
    return r


def out_rounds(finals, real):
    """19절: 탈락한 라운드(4·5단계, 1등 빼고)마다 그때 레벨 8 이상이던 자리의 몫. 표준오차는 이항이다(분모는 그 라운드에 탈락한 자리 수).
    stage4_level7은 4단계에 레벨 7 이하로 탈락한 자리의 남은 골드 평균(gold)과 30골드 이상 몫(rich)이다."""
    rows = defaultdict(Counter)
    for g in finals:
        for s in g['seats']:
            if s['place'] > 1 and stage_of(s['last_slot']) in (4, 5):
                low = s['level'] < 8
                rows[round_name(slot_round(s['last_slot']))].update(seats=1, level_8_up=int(not low), seats_7=int(low), gold_7=s['gold'] * low,
                                                                    rich_7=int(low and s['gold'] >= 30), chosen=int(any(u[4] for u in s['units'])))

    def cell(c, r, key='level_8_up'):
        share = c[key] / c['seats']
        return {'real': round(r[key] / r['seats'], 4), 'sim': round(share, 4), 'se': round((share * (1 - share) / c['seats']) ** 0.5, 4), 'seats': c['seats']}

    def low7(by):
        cs = [c for name, c in by.items() if name.startswith('4-')]
        n = sum(c['seats_7'] for c in cs)
        return {'seats': n, 'gold': round(sum(c['gold_7'] for c in cs) / max(1, n), 2), 'rich': round(sum(c['rich_7'] for c in cs) / max(1, n), 4)}
    return {'level_8_up': {name: cell(c, real['by_round'][name]) for name, c in sorted(rows.items()) if name in real['by_round']},
            # 20절: 탈락한 라운드마다 그때 선택받은 자를 보드에 두었던 자리의 몫
            'chosen': {name: cell(c, real['by_round'][name], 'chosen') for name, c in sorted(rows.items()) if name in real['by_round']},
            'stage4_level7': {'real': low7(real['by_round']), 'sim': low7(rows)}}


def chosen_process(builds):
    """20절(봇만): 대전 때 선택받은 자를 든 자리의 몫(hold는 보드나 벤치, on_board는 보드. 단계별), 처음 산 단계의 몫(끝까지 안 산
    자리는 'never'), 자리당 판 선택받은 자 수."""
    hold, first, sold, seats = defaultdict(Counter), Counter(), 0, 0
    for g in builds:
        for f in g['fights']:
            for i in ((0,) if f['ghost'] else (0, 1)):
                s = f['board'][i]
                hold[stage_of(f['round'])].update(sides=1, hold=int(any(u[4] for u in s['units'] + s['bench'])), on_board=int(any(u[4] for u in s['units'])))
        for seat in g['rounds']:
            seats += 1
            got = [x['slot'] for x in seat if any(b.endswith('_c') for b in x['bought'])]
            first[str(stage_of(got[0])) if got else 'never'] += 1
            sold += sum(1 for x in seat for u in x['sold'] if u[2])
    return {'hold_by_stage': {str(st): {'sides': c['sides'], 'hold': round(c['hold'] / c['sides'], 4), 'on_board': round(c['on_board'] / c['sides'], 4)}
                              for st, c in sorted(hold.items())},
            'first_bought': {k: round(v / seats, 4) for k, v in sorted(first.items())}, 'sold_per_seat': round(sold / seats, 3)}


def copies(s):
    """끝 보드와 벤치의 5코스트 이름별 장수(1성 1장, 2성 3장, 3성 9장)."""
    c = Counter()
    for name, cost, stars, *_ in s['units'] + s['bench']:
        if cost == 5:
            c[name] += 3 ** (stars - 1)
    return c


def reading_c(finals, builds):
    rows = defaultdict(Counter)
    for g, b in zip(finals, builds):
        assert g['seed'] == b['seed']
        for s, rounds in zip(g['seats'], b['rounds']):
            late = [r for r in rounds if r['level'] >= 8]
            if not late:
                continue
            five = lambda names: sum(COST.get(n.split('_')[0]) == 5 for n in names)
            c = copies(s)
            top = max(c.values(), default=0)
            row = Counter(seats=1, rounds=len(late), shops=sum(r['shops'] for r in late), rolled_gold=2 * sum(r['rolls'] for r in late),
                          exp_gold=4 * sum(r['exp_buys'] for r in late), seen=sum(len(r['five_seen']) for r in late),
                          bought=sum(five(r['bought']) for r in late), sold=sum(five(x[0] for x in r['sold']) for r in late),
                          held_names=len(c), held_copies=sum(c.values()), **{f'top{min(top, 3)}': 1})
            for key in ('all', 'ended_stage_6_up' if stage_of(s['last_slot']) >= 6 else None, '1' if s['place'] == 1 else None):
                if key:
                    rows[key].update(row)
    out = {}
    for k, c in rows.items():
        n = c['seats']
        out[k] = {'seats': n, **{x: round(c[x] / n, 3) for x in ('rounds', 'shops', 'rolled_gold', 'exp_gold', 'seen', 'bought', 'sold', 'held_names', 'held_copies')},
                  'bought_of_seen': round(c['bought'] / max(1, c['seen']), 4), 'sold_of_bought': round(c['sold'] / max(1, c['bought']), 4),
                  'top_name_copies': {x: round(c[f'top{i}'] / n, 4) for i, x in enumerate(('0', '1', '2', '3_up'))}}
    return out


def reading_d(finals, builds):
    group = lambda place: next(i for i, g in enumerate(GROUPS) if place in g)
    curve, fights, fam = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for g, b in zip(finals, builds):
        where = {}
        for s, rounds in zip(g['seats'], b['rounds']):
            k = group(s['place'])
            where[s['pnum']] = k
            at = {r['slot']: r for r in rounds}
            for name, slot in STARTS.items():
                c = curve[k, name]
                c['seats'] += 1
                if slot in at:  # 그 칸까지 살아 있다. 탈락한 자리는 체력 0으로 세고 레벨·골드에서는 뺀다
                    c.update(alive=1, hp=at[slot]['hp'], level=at[slot]['level'], gold=at[slot]['gold'])
            f = family(s['record']['traits'])[0]
            fam[f].update(seats=1, place=s['place'], bottom2=int(s['place'] >= 7))
        for f in b['fights']:
            for i in ((0,) if f['ghost'] else (0, 1)):
                fights[where[f['pnum'][i]], stage_of(f['round'])].update(n=1, won=int(f['won'] == i + 1))
    names = ['-'.join(map(str, g)) for g in GROUPS]
    curves = {names[k]: {name: {'alive': round(c['alive'] / c['seats'], 4), 'hp_with_dead_as_0': round(c['hp'] / c['seats'], 2),
                                'level': round(c['level'] / max(1, c['alive']), 3), 'gold': round(c['gold'] / max(1, c['alive']), 2)}
                         for name in STARTS for c in [curve[k, name]]} for k in range(len(GROUPS))}
    gap = {names[k]: next((name for name in STARTS if curves[names[0]][name]['hp_with_dead_as_0'] - curves[names[k]][name]['hp_with_dead_as_0'] > 10), None)
           for k in range(1, len(GROUPS))}
    wins = {names[k]: {str(st): round(fights[k, st]['won'] / fights[k, st]['n'], 4) for st in range(2, 8) if fights[k, st]['n']} for k in range(len(GROUPS))}
    total = sum(c['seats'] for c in fam.values())
    families = {f: {'seats': c['seats'], 'share': round(c['seats'] / total, 4), 'mean_place': round(c['place'] / c['seats'], 3), 'bottom2': round(c['bottom2'] / c['seats'], 4)}
                for f, c in sorted(fam.items(), key=lambda x: -x[1]['seats'])}
    return {'curves': curves, 'first_stage_hp_gap_over_10': gap, 'pvp_win_rate_by_stage': wins, 'families': families}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--final')
    ap.add_argument('--build')
    ap.add_argument('--real')
    ap.add_argument('--out')
    ap.add_argument('--compare', nargs=2, metavar=('BASE', 'NEW'))
    ap.add_argument('--ab', nargs=2, metavar=('ARM', 'NONE'))
    a = ap.parse_args()
    load = lambda path: json.load(open(path, encoding='utf-8'))
    if a.compare or a.ab:
        res = moved(*map(load, a.compare)) if a.compare else ab(*map(load, a.ab))
        print(json.dumps(res, ensure_ascii=False, indent=1))
        if a.out:
            json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        raise SystemExit
    head = load(a.final)
    assert not head['errors'] and all(head.get('against', {'same': {}})['same'].values()), '셈 확인을 통과하지 못한 기록이다'
    finals = head['rows']
    with gzip.open(a.build, 'rt', encoding='utf-8') as f:
        builds = [json.loads(line) for line in f]
    real = load(a.real)['groups']['10.24']
    assert set(STAGE_KEYS) <= set(real['by_stage']['5'])
    res = {'kind': 'process_read', 'arm': head.get('arm'), 'games': len(finals), 'against': head.get('against'),
           'fights_not_matching_hp': len(head['fights_not_matching_hp']),
           'a': reading_a(finals, real), 'b': reading_b(finals), 'c': reading_c(finals, builds), 'd': reading_d(finals, builds),
           'items': items(finals), 'out_rounds': out_rounds(finals, real), 'chosen': chosen_process(builds), 'real_families_mean_place': {f: v['all']['mean_place'] for f, v in real['families'].items()}}
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ('arm', 'games', 'against', 'fights_not_matching_hp')}, ensure_ascii=False))
    print('first apart:', res['a']['first_apart'], '| unit shortfall cause:', res['b']['cause'])
