"""충실도 성적표(audit/fidelity.md) 16절: 교과서 여덟 자리 판을 다시 돌리면서 과정을 적는다. 판 자체는 바꾸지 않는다
(15절 실행 1과 같은 판, 시드 720000부터. --against가 등수별·끝 레벨별 셈이 그 결과 파일과 같은지 본다).

두 파일에 따로 적는다.
- 끝 보드(--final, JSON): 자리마다 등수, 덱, 끝난 칸, 그리고 끝 상태(아래 「상태」). 탈락한 자리는 탈락할 때, 1등은 판이 끝날 때다.
- 빌드업(--build, gzip으로 묶은 JSON 줄, 한 줄이 한 판): 자리마다 라운드 기록과, 대전마다 두 쪽의 상태·결과·피해.
  라운드 기록 = 칸, 라운드를 시작할 때의 레벨·골드·체력·경험치·연속(연승은 +, 연패는 -), 본 상점 수, 리롤 수, 경험치를 산 수,
  산 것(상점에 적힌 이름 그대로), 판 것([이름, 별, 선택받은 자 특성]), 상점에 뜬 5코스트, 상점에 뜬 선택받은 자.
  대전 기록은 meta/inversion/board4.py의 틀을 그대로 쓰고(판 끝까지) 'board' 자리에 상태를 넣는다.

상태 = {'level', 'gold', 'hp', 'units': 보드 유닛마다 [이름, 코스트, 별, 아이템들, 선택받은 자 특성, 칸 x, 칸 y],
'bench': 벤치 유닛마다 [이름, 코스트, 별, 아이템들, 선택받은 자 특성], 'items': 아이템 칸에 남은 아이템, 'traits': 켜진 특성 {이름: [인원, 단계]}}.
칸은 시뮬레이터 보드의 x(0~6)·y(0~3)다.

    TEXTBOOK=era ACTIONS_PER_TURN=60 python -m audit.fidelity_process --games 400 --jobs 2 --final F.json --build B.jsonl.gz \
        --against results/plan_eval_meta_nine-none_cap60_era_chosen35_fix4_levels.json
    python -m audit.fidelity_process --show B.jsonl.gz 720000 0   (적어 둔 기록에서 한 판 한 자리의 빌드업을 찍어 본다)
17절부터: --arm을 주면 여덟 자리 모두 그 수업 팔(hra.spend_lesson의 팔 이름, 예: nodup)이다. --partial을 주면 끝난 판마다 그 파일에
한 줄씩 적고, 다시 부르면 적힌 판은 건너뛴다(전원이 빠져 꺼져도 이어 간다).
"""
import argparse
import gzip
import json
import os
import statistics

os.environ['BOARD4_ROUNDS'] = '0,99'  # board4는 가져올 때 이 값을 읽는다(판 끝까지 적기). 일꾼도 이 모듈을 다시 가져오므로 같은 값을 본다
import meta.inversion.board4 as b4  # noqa: E402
import Simulator.pool  # noqa: E402
import hra.spend_lesson as sl  # noqa: E402
from audit.fidelity_nine import by_level, by_place  # noqa: E402
from hra.evaluate import SEED_META  # noqa: E402
from hra.plan_bot import environment, pinned_pool  # noqa: E402
from meta.lobby import board_record  # noqa: E402
from meta.real_games import round_name, slot_round  # noqa: E402
from Simulator.stats import COST  # noqa: E402


def unit(u, *xy):
    return [u.name, u.cost, u.stars, list(u.items), u.chosen or None, *xy]


def state(p):
    return {'level': p.level, 'gold': p.gold, 'hp': p.health,
            'units': [unit(u, x, y) for x, col in enumerate(p.board) for y, u in enumerate(col) if u],
            'bench': [unit(u) for u in p.bench if u], 'items': [i for i in p.item_bench if i],
            'traits': {t: [p.team_composition[t], v] for t, v in p.team_tiers.items() if v}}


def side(p):
    """board4.side와 같은 여섯 값. 마지막 값(보드)만 상태로 바꿨다."""
    pol = b4.POL.get(p.player_num)
    deck = pol.board['name'] if pol is not None and pol.board else None
    return deck, getattr(pol, 'mode', None), p.level, p.health, {t: v for t, v in p.team_tiers.items() if v}, state(p)


_call = sl.Lesson.__call__  # board4가 얹은 것(자리 번호를 적는다)


def call(self, player, shop, game_round, mask):
    if game_round != self.last_round:  # 라운드의 첫 호출. 교과서가 last_round를 바꾸기 전에 본다
        if not hasattr(self, 'proc'):
            self.proc = []
        self.proc.append({'slot': game_round, 'level': player.level, 'gold': player.gold, 'hp': player.health, 'exp': player.exp,
                          'streak': player.win_streak - player.loss_streak, 'shops': 0, 'rolls': 0, 'exp_buys': 0,
                          'bought': [], 'sold': [], 'five_seen': [], 'chosen_seen': []})
        self.fresh = True
    r = self.proc[-1]
    if self.fresh:  # 새 상점(라운드 시작이거나 방금 리롤했다)
        self.fresh = False
        r['shops'] += 1
        r['five_seen'] += [n for n in shop if COST.get(n.split('_')[0]) == 5]
        r['chosen_seen'] += [n for n in shop if n.endswith('_c')]
    act = _call(self, player, shop, game_round, mask)
    if act == '1':
        r['exp_buys'] += 1
    elif act == '2':
        r['rolls'] += 1
        self.fresh = True
    elif act.startswith('3_'):
        r['bought'].append(shop[int(act[2:])])
    elif act.startswith('4_'):
        k = int(act[2:])
        u = player.bench[k - 28] if k >= 28 else player.board[k // 4][k % 4]
        r['sold'].append([u.name, u.stars, u.chosen or None])
    self.player = player
    return act


b4.side, sl.Lesson.__call__ = side, call


def game(job):
    """(시드, 팔 또는 None[, 신경망]) -> (시드, 끝 보드 기록(자리마다), 빌드업 기록, 오류). 팔이 None이면 board4.game과 같은 판이다.
    신경망을 주면 여덟 자리의 선택받은 자 고르기를 맡긴다."""
    seed, arm, net = (*job, None)[:3]
    b4.FIGHTS.clear()
    b4.POL.clear()
    _, rows, err = sl.lesson_game((seed, arm, True, net))
    if err is not None:
        return seed, None, None, err
    for row, pol in zip(rows, sl.MADE):
        row['pnum'] = pol.pnum
    out = {'rows': rows, 'fights': list(b4.FIGHTS)}
    final = [{'pnum': row['pnum'], 'place': row['place'], 'deck': row['deck'], 'switches': pol.switches, 'last_slot': row['curve'][-1][0],
              **state(pol.player), 'record': board_record(pol.player)} for row, pol in zip(out['rows'], sl.MADE)]
    try:
        fights_ok = b4.consistent(out['rows'], out['fights'])
    except AssertionError as e:  # 대전 기록이 체력 변화와 안 맞는 판(비김 피해를 고친 시뮬레이터에서는 비긴 대전이 그럴 수 있다)
        fights_ok = f'AssertionError: {e}'
    build = {'seed': seed, 'pnum': [s['pnum'] for s in final], 'place': [s['place'] for s in final],
             'rounds': [pol.proc for pol in sl.MADE], 'fights': out['fights'], 'fights_ok': fights_ok}
    return seed, final, build, None


def counts(finals):
    """끝 보드 기록 -> audit.fidelity_nine과 같은 등수별·끝 레벨별 셈. 15절 실행 1의 결과 파일과 견주는 값이다."""
    players = [{'place': s['place'], 'board': s['record'], 'deck': s['deck'], 'switches': s['switches']} for g in finals for s in g['seats']]
    winners = [p['board'] for p in players if p['place'] == 1]
    return {'switches': statistics.mean(p['switches'] for p in players), 'winner_level9': sum(b['level'] >= 9 for b in winners) / len(winners),
            'by_place': by_place(players), 'by_level': by_level(players)}


def lines(path):
    """이어 하기 파일의 온전한 줄들. 쓰다가 꺼져 깨진 줄은 건너뛴다(그 판은 다시 돌린다)."""
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    pass


def run(games, jobs, final_path, build_path, against, arm=None, partial=None, net=None):
    seeds = [SEED_META + k for k in range(games)]
    partial = partial or build_path + '.partial'
    done = {row[0] for row in lines(partial)}
    todo = [(s, arm, net) for s in seeds if s not in done]
    if todo:
        with pinned_pool(jobs) as p, open(partial, 'a', encoding='utf-8') as f:
            for row in p.imap_unordered(game, todo):
                f.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
                f.flush()
    finals, errors, bad, seen = [], [], [], set()
    with gzip.open(build_path, 'wt', encoding='utf-8') as f:
        for seed, final, build, err in sorted(lines(partial), key=lambda row: row[0]):  # 시드 순서로 적는다(이어 하기 파일은 끝난 순서다)
            if seed in seen or seed not in seeds:
                continue
            seen.add(seed)
            if err is not None:
                errors.append([seed, err])
                continue
            finals.append({'seed': seed, 'seats': final})
            if isinstance(build['fights_ok'], str):
                bad.append([seed, build['fights_ok']])
            f.write(json.dumps(build, ensure_ascii=False, separators=(',', ':')) + '\n')
    assert len(seen) == games, (len(seen), games)
    head = {'kind': 'process_final', 'arm': arm, 'net': net and os.path.basename(net), 'games': games, **environment(),
            'chosen_shop_chance': Simulator.pool.CHOSEN_SHOP_CHANCE,
            'errors': errors, 'fights_not_matching_hp': bad}
    if against:
        ref, mine = json.load(open(against, encoding='utf-8')), counts(finals)
        same = {k: ref[k] == mine[k] for k in mine}
        same['environment'] = all(ref[k] == head[k] for k in ('games', 'actions_per_turn', 'textbook', 'chosen_shop_chance')) and ref['errors'] == errors
        head['against'] = {'file': os.path.basename(against), 'same': same}
    with open(final_path, 'w', encoding='utf-8') as f:
        json.dump({**head, 'rows': finals}, f, ensure_ascii=False, separators=(',', ':'))
    return head


def show(path, seed, pnum):
    """적어 둔 빌드업에서 한 판 한 자리를 찍는다."""
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        g = next(g for g in map(json.loads, f) if g['seed'] == seed)
    i = g['pnum'].index(pnum)
    fights = {f['round']: (f, k) for f in g['fights'] for k in ((0,) if f['ghost'] else (0, 1)) if f['pnum'][k] == pnum}
    print(f"시드 {seed} 자리 {pnum}: {g['place'][i]}등")
    for r in g['rounds'][i]:
        print(f"{round_name(slot_round(r['slot'])):>4} 레벨 {r['level']} 골드 {r['gold']:>3} 체력 {r['hp']:>3} 연속 {r['streak']:+d} | 상점 {r['shops']} 리롤 {r['rolls']} "
              f"경험치 {r['exp_buys']} | 삼 {r['bought']} 팖 {[s[0] for s in r['sold']]} | 5코스트 뜸 {r['five_seen']}")
        if r['slot'] in fights:
            f, k = fights[r['slot']]
            b = f['board'][k]
            print(f"       대전: {'이김' if f['won'] == k + 1 else '비김' if f['won'] == 0 else '짐'} 피해 {f['damage']} 남은 골드 {b['gold']} | "
                  + ' '.join(f"{n}{'*' * s}@{x},{y}{'[' + ','.join(it) + ']' if it else ''}" for n, _, s, it, _, x, y in b['units']))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--games', type=int, default=400)
    ap.add_argument('--jobs', type=int, default=2)
    ap.add_argument('--final')
    ap.add_argument('--build')
    ap.add_argument('--arm', default='none', help='여덟 자리 모두에 켤 수업 팔(hra.spend_lesson의 팔 이름). none이면 교과서 그대로')
    ap.add_argument('--net', help='여덟 자리의 선택받은 자 고르기를 이 신경망에 맡긴다(hra/chosen_trade_ai.py나 hra/chosen_ai.py의 저장 파일)')
    ap.add_argument('--partial', help='끝난 판마다 한 줄씩 적는 이어 하기 파일(기본: 빌드업 파일 이름 + .partial)')
    ap.add_argument('--against', help='같은 판의 audit.fidelity_nine 결과 파일(등수별·끝 레벨별 셈이 같은지 본다)')
    ap.add_argument('--show', nargs=3, metavar=('BUILD', 'SEED', 'PNUM'))
    a = ap.parse_args()
    if a.show:
        show(a.show[0], int(a.show[1]), int(a.show[2]))
    else:
        head = run(a.games, a.jobs, a.final, a.build, a.against, None if a.arm == 'none' else a.arm, a.partial, a.net)
        print(json.dumps(head, ensure_ascii=False))
        assert not a.against or all(head['against']['same'].values()), '15절 실행 1과 셈이 다르다'
