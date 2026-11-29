"""충실도 성적표(audit/fidelity.md) 12절: 레벨 9 관문 규칙 후보(meta/human_macro.nine_plan의 팔)를 여덟 자리 모두에 켜고 ⑤를 잰다.

hra.evaluate meta와 같은 판(시드 720000부터)을 같은 셈으로 센다. 다른 점은 자리가 교과서('rule') 대신 hra.spend_lesson의
팔 자리라는 것뿐이다. 팔 none은 교과서 그대로라 hra.evaluate meta와 같은 값이 나와야 한다(--check가 함께 돌려 견준다).
13절부터는 등수마다 끝 보드도 센다(by_place, 실제 판 기록의 등수별 셈과 같은 칸).
15절부터는 끝 레벨(7 이하, 8, 9)마다도 센다(by_level). --floor9를 주면 팔 자리에 교과서 손잡이 floor_9(레벨 9에서 남길 골드)를 더 켠다.

    TEXTBOOK=era ACTIONS_PER_TURN=60 python -m audit.fidelity_nine fast --games 400 --jobs 2 --out <파일>
    TEXTBOOK=era ACTIONS_PER_TURN=60 python -m audit.fidelity_nine none --games 4 --jobs 1 --check
"""
import argparse
import json
import statistics
from collections import Counter

import Simulator.pool
from hra.evaluate import SEED_META, SIX, sim_order
from hra.plan_bot import environment, pinned_pool, safe_play
from hra.spend_lesson import MADE, lesson
from meta.human_macro import NINE_ARMS
from meta.lobby import N_PLAYERS
from meta.play_stats import family_table, real_families
from meta.real_boards import spearman


def seat(arm, floor9):
    """15절: 팔 자리에 교과서 손잡이 floor_9(레벨 9에서 남길 골드를 이 값 아래로)를 얹는다. None이면 팔 자리 그대로."""
    base = lesson(arm)
    if floor9 is None:
        return base

    class Floor9(base):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.knobs['floor_9'] = floor9
    return Floor9


def game(job):
    """(시드, 팔 또는 None, floor_9) -> (자리마다 등수·보드·덱·갈아탄 수, 오류). hra.evaluate.meta_game과 같다."""
    seed, arm, floor9 = job
    MADE.clear()  # 팔 자리가 판마다 쌓이지 않게(hra.spend_lesson.lesson_game과 같다)
    out, err = safe_play(seed, [seat(arm, floor9)] * N_PLAYERS)
    if out is None:
        return [], err
    return [{'place': s['place'], 'board': s['board'], 'deck': s['deck'], 'switches': s['switches']} for s in out['seats']], None


def board_counts(boards):
    """끝 보드 묶음 -> 셈. 실제 기록처럼 같은 이름의 유닛은 한 장으로 센다(별은 큰 쪽)."""
    c = Counter()
    for b in boards:
        units = {}
        for name, cost, stars, _ in b['units']:
            units[name] = max(units.get(name, (cost, 0)), (cost, stars))
        c['level_9'] += b['level'] >= 9
        c['units'] += len(units)
        c['three'] += sum(s >= 3 for _, s in units.values())
        for key, k in (('five', 5), ('four', 4)):
            c[key] += sum(cost == k for cost, _ in units.values())
            c[key + '_two'] += sum(cost == k and s >= 2 for cost, s in units.values())
    return c


def by_place(players):
    """13절: 등수마다 끝 보드(탈락할 때 보드)를 meta/real_games.py의 실제 쪽 by_place와 같은 칸으로 센다."""
    out = {}
    for place in range(1, N_PLAYERS + 1):
        boards = [s['board'] for s in players if s['place'] == place]
        c = board_counts(boards)
        n = len(boards)
        out[str(place)] = {'boards': n, 'level_9': c['level_9'] / n, 'units_per_board': c['units'] / n, 'five_per_board': c['five'] / n,
                           'five_two_star_per_board': c['five_two'] / n, 'five_two_star_share': c['five_two'] / max(1, c['five']),
                           'four_two_star_share': c['four_two'] / max(1, c['four']), 'three_star_per_board': c['three'] / n}
    return out


def level_name(level):
    return '9' if level >= 9 else '8' if level == 8 else '<=7'


def by_level(players):
    """15절: 끝 레벨(7 이하, 8, 9)마다 보드 수와 5코스트·2성 5코스트 수. 모든 자리('all')와 1등('1'). meta/real_games.py와 같은 칸."""
    out = {}
    for group, rows in (('all', players), ('1', [s for s in players if s['place'] == 1])):
        out[group] = {}
        for name in ('<=7', '8', '9'):
            c = board_counts([s['board'] for s in rows if level_name(s['board']['level']) == name])
            out[group][name] = {'boards': sum(level_name(s['board']['level']) == name for s in rows), 'five': c['five'], 'five_two': c['five_two']}
    return out


def meta_arm(arm, games, jobs, floor9=None):
    """hra.evaluate.meta와 같은 셈(그 함수의 몸통을 옮겼다)."""
    with pinned_pool(jobs) as p:
        results = p.map(game, [(SEED_META + k, arm, floor9) for k in range(games)])
    players = [row for rows, _ in results for row in rows]
    table = family_table(players)  # (계열, 몫, 평균 등수)
    mine = {f: place for f, _, place in table}
    real = {f: place for f, _, place in real_families()}
    sim = sim_order()
    common = [f for f in SIX if f in mine and f in real]
    common_sim = [f for f in SIX if f in mine and f in sim]
    winners = [p['board'] for p in players if p['place'] == 1]
    fives = [u for b in winners for u in b['units'] if u[1] == 5]
    return {'families': [[f, share, place] for f, share, place in table],
            'rho_real': spearman([-mine[f] for f in common], [-real[f] for f in common]) if len(common) > 2 else None,
            'rho_sim': spearman([-mine[f] for f in common_sim], [sim[f] for f in common_sim]) if len(common_sim) > 2 else None,
            'families_compared': common, 'switches': statistics.mean(p['switches'] for p in players),
            'winner_level9': sum(b['level'] >= 9 for b in winners) / len(winners) if winners else None,
            'winner_five_two_star': sum(u[2] >= 2 for u in fives) / len(fives) if fives else None,
            'errors': [e for _, e in results if e], 'by_place': by_place(players), 'by_level': by_level(players)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('arm', choices=(*NINE_ARMS, 'none'))
    ap.add_argument('--games', type=int, default=400)
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--out', default=None)
    ap.add_argument('--check', action='store_true', help='hra.evaluate meta를 같은 판으로 돌려 값이 같은지 본다(팔 none일 때)')
    ap.add_argument('--floor9', type=int, default=None, help='15절: 레벨 9에서 남길 골드(교과서 손잡이 floor_9)')
    a = ap.parse_args()
    arm = None if a.arm == 'none' else a.arm
    res = meta_arm(arm, a.games, a.jobs, a.floor9)
    print(json.dumps({k: v for k, v in res.items() if k not in ('families', 'by_place', 'by_level')}, ensure_ascii=False))
    assert res['by_place']['1']['level_9'] == res['winner_level9']  # 등수별 셈의 1등 줄은 1등 셈과 같은 보드를 센다
    if a.check:
        from hra.evaluate import meta
        ref = meta(None, a.games, a.jobs)
        assert all(ref[k] == res[k] for k in ref), {k: (ref[k], res[k]) for k in ref if ref[k] != res[k]}
        print('check: hra.evaluate meta와 같다')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump({'kind': 'meta_nine', 'arm': a.arm, 'floor_9': a.floor9, 'games': a.games, **environment(),
                       'chosen_shop_chance': getattr(Simulator.pool, 'CHOSEN_SHOP_CHANCE', 0.5), **res}, f, ensure_ascii=False, indent=1)
        print(f'저장: {a.out}')
