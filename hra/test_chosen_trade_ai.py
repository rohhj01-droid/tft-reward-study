"""hra/chosen_trade_ai.py 검사(hra/chosen_trade_design.md). 실행: python -m hra.test_chosen_trade_ai"""
import glob
import os
import random
import tempfile
from types import SimpleNamespace as Unit

import numpy as np
import torch

from meta.test_human_bot import SHOOTERS4
from meta.test_lobby import OPEN, SHARPSHOOTERS, deck_player
from Simulator.utils import x_y_to_1d_coord

ARM = 'nodup+free+low8+chosen+trade+reach9+five+keep4+fit+cheap+lowgold'
SELL, BUY, ROLL = 0, 1, 2
BAD = []  # 판을 돌리는 검사에서 규칙이 선택받은 자를 사거나 판 기록


def fixed(answers, arm=ARM):
    """고르기를 정해 둔 자리: answers에 없는 물음은 0(둔다 / 넘긴다 / 그만 굴린다)."""
    from hra.chosen_trade_ai import seat
    return type('Fixed', (seat(arm),), {'pick': lambda self, kind, s: answers.get(kind, 0)})


def policy(answers, player, board=SHARPSHOOTERS):
    pol = fixed(answers)(player.default_agent, board, [], random.Random(0))
    pol.macro_plan = lambda p, game_round: (p.level, 20, False)  # 레벨은 그대로, 20골드까지 굴리는 계획
    return pol


def chosen_vayne(gold=100):
    """진·베인·니달리 보드, 베인이 명사수 선택받은 자다."""
    p = deck_player(['jhin', 'vayne', 'nidalee'], gold=gold)
    u = p.board[1][0]
    u.chosen = p.chosen = 'sharpshooter'
    return p, u


def kinds(pol):
    return [c[1] for c in pol.choices]


def features_describe_the_question_and_the_chosen_in_question_test():
    """상태는 계획 AI의 153칸에 열네 칸을 더한다: 물음 셋(팔까, 살까, 더 굴릴까) + 대상 선택받은 자 아홉(코스트 ÷ 5, 별 ÷ 3, 아이템 수 ÷ 3,
    덱 유닛인가, 아이템 받는 유닛인가, 그 특성의 덱 유닛 수 ÷ 9, 지금 보드의 그 특성 인원 ÷ 9, 팔거나 사면 바뀌는 특성 단계 수 ÷ 3,
    덱이 받는 특성인가) + 규칙이 이 라운드에 굴릴 예정인가 + 1을 고른 뒤의 골드 ÷ 60."""
    from hra.chosen_trade_ai import SIZE
    from hra.plan_state import STATE_SIZE, state
    p, u = chosen_vayne()
    pol = policy({}, p)
    x = pol.features(p, SELL, u, 21)
    assert x.shape == (SIZE,) and SIZE == STATE_SIZE + 14
    assert np.allclose(x[:STATE_SIZE], state(p, [], SHARPSHOOTERS, 21, 21))
    # 베인: 1코스트 1성, 덱 유닛, 명사수 덱 유닛 다섯, 보드의 명사수 3 + 선택받은 자 1, 팔면 명사수 4 → 2로 한 단계 내려간다
    assert np.allclose(x[STATE_SIZE:], [1, 0, 0, 0.2, 1 / 3, 0, 1, 0, 5 / 9, 4 / 9, 1 / 3, 1, 1, 101 / 60])
    u.chosen = p.chosen = False
    offer = Unit(name='irelia', stars=2, items=[], chosen='enlightened')  # 덱 밖 3코스트. 사면 깨달은 자 2로 한 단계 켜진다
    assert np.allclose(pol.features(p, BUY, offer, 21)[STATE_SIZE:], [0, 1, 0, 0.6, 2 / 3, 0, 0, 0, 0, 0, 1 / 3, 0, 1, 91 / 60])
    assert np.allclose(pol.features(p, ROLL, None, 21)[STATE_SIZE:], [0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 98 / 60])
    holder = Unit(name='jhin', stars=2, items=['infinity_edge'], chosen='cultist')  # 진은 아이템 받는 유닛, 광신도는 덱이 받는 특성이 아니다
    assert np.allclose(pol.features(p, BUY, holder, 21)[STATE_SIZE + 3:STATE_SIZE + 12], [0.8, 2 / 3, 1 / 3, 1, 1, 1 / 9, 1 / 9, 0, 0])
    none = policy({}, p, board=None)  # 덱을 정하기 전에는 덱 칸이 0이다
    assert np.allclose(none.features(p, BUY, offer, 2)[STATE_SIZE + 6:STATE_SIZE + 9], [0, 0, 0])
    assert none.features(p, BUY, offer, 2)[STATE_SIZE + 11] == 0


def deck_wants_the_meta_list_or_the_trait_in_its_name_test():
    """덱이 받는 특성: 메타 덱 다섯(meta/decks_1024.py)으로 분류되는 덱은 BunnyMuffins 10.24b 목록, 나머지는 덱 이름의 특성이다."""
    from hra.chosen_trade_ai import wanted_traits
    from meta.lobby import BOARDS
    by_name = {b['name']: b for b in BOARDS}
    assert wanted_traits(by_name['Chosen Dusks']) == {'dusk', 'mystic', 'sharpshooter', 'keeper'}
    assert wanted_traits(by_name['Chosen Divines']) == {'divine', 'adept', 'hunter'}
    assert wanted_traits(by_name['Chosen Cultists']) == {'cultist'}
    assert wanted_traits(SHARPSHOOTERS) == {'sharpshooter'}
    assert wanted_traits(None) == set()


def will_roll_counts_the_gold_left_after_levelling_test():
    """「규칙이 이 라운드에 굴릴 예정인가」는 계획대로 경험치를 먼저 산 뒤에도 남길 골드보다 2 이상 많은가다."""
    p = deck_player(['jhin'], gold=30)
    pol = policy({}, p)
    p.level, p.exp = 7, 0
    need = p.level_costs[7]
    pol.macro_plan = lambda q, game_round: (8, 20, False)  # 레벨 8로 올리고 20골드까지 굴린다
    p.gold = 22 + 4 * -(-need // 4)
    assert pol.will_roll(p)
    p.gold -= 1
    assert not pol.will_roll(p)
    pol.macro_plan = lambda q, game_round: (7, None, False)  # 굴리지 않는 계획
    p.gold = 100
    assert not pol.will_roll(p)


def sell_is_asked_once_a_round_first_and_never_for_three_stars_test():
    """「팔까」는 선택받은 자를 들고 있으면 라운드의 첫 행동 때 한 번 묻고, 「판다」면 그 자리에서 판다. 3성은 묻지 않는다."""
    p, u = chosen_vayne()
    pol = policy({SELL: 1}, p)
    assert pol(p, ['fiora'] * 5, 21, OPEN) == f'4_{x_y_to_1d_coord(1, 0)}'
    assert kinds(pol) == [SELL] and pol.choices[0][-3:] == ['vayne', 'sharpshooter', 1]
    p, u = chosen_vayne()
    pol = policy({}, p)
    acts = [pol(p, ['fiora'] * 5, 21, OPEN) for _ in range(5)]
    assert not any(a.startswith('4_') for a in acts) and kinds(pol).count(SELL) == 1  # 「둔다」: 같은 라운드에 다시 묻지 않는다
    pol(p, ['fiora'] * 5, 22, OPEN)
    assert kinds(pol).count(SELL) == 2  # 다음 라운드에 다시 묻는다
    p, u = chosen_vayne()
    u.stars = 3
    pol = policy({SELL: 1}, p)
    assert not pol(p, ['fiora'] * 5, 21, OPEN).startswith('4_') and SELL not in kinds(pol)


def a_question_switched_off_is_always_answered_no_test():
    """TRADE_OFF로 끈 물음은 늘 0을 고른다(45절 확인 실행의 「팔까」 끔, 「더 굴릴까」 끔). 다른 물음은 그대로이고, 모르는 이름은 오류다."""
    from hra import chosen_trade_ai as t
    assert t.OFF == frozenset() and t.off('sell') == {SELL} and t.off('sell+roll') == {SELL, ROLL}
    try:
        t.off('sel')
    except ValueError:
        pass
    else:
        raise AssertionError('모르는 이름을 받았다')
    old = t.RANDOM, t.OFF
    t.RANDOM = (1.0, 1.0, 1.0)  # 신경망 없는 자리가 늘 1을 고르게 한다

    def first():
        p, u = chosen_vayne()
        pol = t.seat(ARM)(p.default_agent, SHARPSHOOTERS, [], random.Random(0))
        pol.macro_plan = lambda p, game_round: (p.level, 20, False)
        return pol(p, ['fiora'] * 5, 21, OPEN), pol
    try:
        act, pol = first()
        assert act.startswith('4_') and pol.choices[0][1] == SELL and pol.choices[0][-1] == 1  # 끄지 않으면 판다
        t.OFF = t.off('sell')
        act, pol = first()
        assert not act.startswith('4_') and pol.choices[0][1] == SELL and pol.choices[0][-1] == 0
        assert pol.pick(BUY, None) == 1 and pol.pick(ROLL, None) == 1
    finally:
        t.RANDOM, t.OFF = old


def buy_is_asked_once_a_shop_and_rules_never_buy_a_chosen_test():
    """「살까」는 선택받은 자가 없고 상점에 살 수 있는 선택받은 자가 떴으면 그 상점에 한 번 묻는다. 「산다」면 그 자리에서 사고, 「넘긴다」면
    어느 규칙으로도 사지 않는다(덱 유닛의 것, 덱을 정하기 전 처음 본 것, 빈자리 채우기)."""
    def player():
        p = deck_player(['jhin', 'vayne', 'nidalee'], gold=30)
        p.level = 8
        return p
    shop = ['fiora', 'irelia_enlightened_c', 'fiora', 'fiora', 'fiora']
    p = player()
    pol = policy({BUY: 1}, p)
    assert pol(p, shop, 21, OPEN) == '3_1' and kinds(pol) == [BUY]
    assert pol.choices[0][-3:] == ['irelia', 'enlightened', 1]
    # 덱 밖 것, 덱 유닛의 것, 덱을 정하기 전(1단계)에 처음 본 2코스트
    for offer, board, game_round in (('irelia_enlightened_c', SHARPSHOOTERS, 21), ('jinx_fortune_c', SHARPSHOOTERS, 21),
                                     ('teemo_spirit_c', None, 2)):
        p = player()
        pol = policy({}, p, board)
        acts = [pol(p, ['fiora', offer, 'fiora', 'fiora', 'fiora'], game_round, OPEN) for _ in range(6)]
        assert '3_1' not in acts and kinds(pol).count(BUY) == 1, (offer, acts)
    p = player()
    p.gold = 8  # 3코스트 선택받은 자는 9골드다: 못 사면 묻지 않는다
    pol = policy({BUY: 1}, p)
    assert pol(p, shop, 21, OPEN) != '3_1' and BUY not in kinds(pol)
    p, u = chosen_vayne(gold=30)  # 들고 있으면 묻지 않는다
    pol = policy({BUY: 1}, p)
    assert pol(p, shop, 21, OPEN) != '3_1' and BUY not in kinds(pol)
    r = deck_player(SHOOTERS4, [], gold=30)
    r.level, r.health, r.max_units = 8, 30, 5  # 빈자리 하나, 빈 벤치: 기본 봇 규칙(빈자리 채우기)이 상점 앞 칸부터 산다
    pol = policy({}, r)
    assert pol(r, ['irelia_enlightened_c', 'fiora', 'fiora', 'fiora', 'fiora'], 21, OPEN) == '3_1'


def roll_is_asked_when_the_rule_stops_without_a_chosen_test():
    """「더 굴릴까」는 선택받은 자가 없고 규칙이 할 일을 다 했을 때(굴리기를 멈췄을 때) 상점마다 한 번 묻는다. 「굴린다」면 굴리고, 새 상점이라
    다시 묻는다. 선택받은 자를 들고 있거나 골드가 2 미만이면 묻지 않는다."""
    def run(answers, gold, chosen=False):
        p, u = chosen_vayne(gold) if chosen else (deck_player(['jhin', 'vayne', 'nidalee'], gold=gold), None)
        pol = policy(answers, p)
        return [pol(p, ['fiora'] * 5, 21, OPEN) for _ in range(30)], pol
    acts, pol = run({ROLL: 1}, 10)  # 10골드: 계획(20골드까지 굴린다)으로는 굴리지 않는다
    assert acts.count('2') == kinds(pol).count(ROLL) >= 2
    acts, pol = run({}, 10)
    assert '2' not in acts and kinds(pol).count(ROLL) == 1  # 「그만」: 같은 상점에서 다시 묻지 않는다
    acts, pol = run({ROLL: 1}, 1)
    assert '2' not in acts and ROLL not in kinds(pol)
    acts, pol = run({ROLL: 1, SELL: 0}, 10, chosen=True)
    assert '2' not in acts and ROLL not in kinds(pol)


def the_roll_the_ai_chose_goes_through_the_rule_chain_test():
    """「굴린다」는 규칙 사슬 안에서(돈 쓰는 규칙 바로 앞에서) 나온다. 그래서 수업 자리의 호출을 감싸서 적는 도구(audit/fidelity_process의
    과정 기록)와 수업 자리가 세는 「레벨 8부터 굴린 횟수」가 AI가 굴린 것도 한 번씩 센다."""
    from hra import spend_lesson
    p = deck_player(['jhin', 'vayne', 'nidalee'], gold=10)
    p.level = 8
    pol = policy({ROLL: 1}, p)
    seen, inner = [], spend_lesson.Lesson.__call__
    spend_lesson.Lesson.__call__ = lambda self, *a: seen.append(inner(self, *a)) or seen[-1]
    try:
        acts = [pol(p, ['fiora'] * 5, 21, OPEN) for _ in range(30)]
    finally:
        spend_lesson.Lesson.__call__ = inner
    assert seen == acts and acts.count('2') >= 2 and pol.rolls8 == acts.count('2')


def bench_cleanup_sells_another_unit_instead_of_the_chosen_test():
    """벤치 정리 규칙이 선택받은 자를 고르면 선택받은 자가 아닌 벤치 유닛 가운데 값이 가장 작은 것을 대신 판다(파는 것은 AI가 고른다)."""
    from hra.spend_lesson import lesson
    bench = ['irelia', 'nidalee', 'vayne', 'jarvaniv', 'teemo', 'kennen', 'jinx', 'jhin', 'riven']
    def player():
        p = deck_player(['azir'], bench, gold=0)
        p.bench[0].chosen = p.chosen = 'enlightened'
        return p
    p = player()
    rule = lesson(ARM)(p.default_agent, SHARPSHOOTERS, [], random.Random(0))
    rule.last_round = 21
    assert rule.sell(p) == '4_28'  # 규칙 그대로면 벤치 첫 칸의 선택받은 자를 판다
    p = player()
    assert policy({}, p).sell(p) == '4_29'


def item_transfer_rule_skips_the_chosen_test():
    """캐리 아이템을 옮기려고 덱 밖 유닛을 파는 규칙(meta/human_items.transfer_action)은 이 자리에서 선택받은 자를 건너뛰고 다음 유닛을
    본다(파는 것은 AI가 고른다). 수업 자리는 그대로다."""
    from hra.chosen_trade_ai import seat
    from hra.spend_lesson import lesson
    from meta.human_items import transfer_action
    from meta.test_human_bot import item_player
    guest = Unit(name='garen', stars=2, items=['guardian_angel'], chosen='warlord')
    other = Unit(name='fiora', stars=1, items=['infinity_edge'], chosen=False)
    p = item_player([Unit(name='jhin', stars=2, items=[], chosen=False), guest], [], bench_units=[other])
    assert transfer_action(p, SHARPSHOOTERS) == '4_4'
    assert transfer_action(p, SHARPSHOOTERS, keep_chosen=True) == '4_28'
    other.items = []
    assert transfer_action(p, SHARPSHOOTERS, keep_chosen=True) is None
    assert seat(ARM).keep_chosen and not lesson(ARM).keep_chosen


def rewards_add_up_over_rounds_and_discount_only_between_rounds_test():
    """한 라운드 안의 고르기 사이에는 보상도 할인도 없다. 라운드가 넘어갈 때 그 라운드의 보상(hra/plan_bot.Recorder와 같은 여섯 갈래)이
    미뤄 둔 고르기에 붙고 할인 0.98이 걸린다. 고르기가 없던 라운드의 보상도 할인해서 더한다. 끝 고르기에는 등수 보상과 끝 표시가 붙는다."""
    from hra.chosen_trade_ai import SIZE
    p, u = chosen_vayne()
    pol = policy({}, p)
    p.health = 100
    pol.settle(p)  # 라운드 10의 첫 행동
    pol.ask(SELL, p, 10, u)
    pol.ask(ROLL, p, 10, None)
    p.health, p.last_interest = 90, 3
    pol.settle(p)  # 라운드 11: 체력 10을 잃고 이자 3을 받았다
    p.last_interest = 2
    pol.settle(p)  # 라운드 12: 라운드 11에는 고르기가 없었다
    pol.ask(BUY, p, 12, Unit(name='irelia', stars=2, items=[], chosen='enlightened'))
    p.health = 70
    pol.finish(p, 3)
    t = pol.transitions
    assert len(t) == 3 and [len(x) for x in t] == [8, 8, 8]
    s, m, a, r, s2, d, m2, g = t[0]
    assert not r.any() and g == 1.0 and not d and np.allclose(s2, t[1][0]) and s.shape == (SIZE,) and list(m) == [True, True]
    s, m, a, r, s2, d, m2, g = t[1]
    assert np.isclose(r[1], -0.5) and np.isclose(r[2], 0.6 + 0.98 * 0.4) and np.isclose(g, 0.98 ** 2) and not d
    assert np.isclose(r[4], (1 + 0.98) * 3 / 9)  # 보드 유닛 셋
    s, m, a, r, s2, d, m2, g = t[2]
    assert d and np.isclose(r[0], 1 - 2 * 2 / 7) and np.isclose(r[1], -1.0) and r[2] == 0 and not s2.any()


def td_loss_uses_the_discount_of_each_experience_test():
    """배우기(hra/chosen_ai.td_loss)는 경험마다 적힌 할인(g)을 쓴다. 없으면 예전처럼 0.98이다."""
    from hra.chosen_ai import ChoiceNet, td_loss
    from hra.chosen_trade_ai import SIZE
    net, target = ChoiceNet(size=SIZE), ChoiceNet(size=SIZE)
    with torch.no_grad():
        for q in (net, target):
            for w in q.parameters():
                w.zero_()
        target.body[-1].bias.view(-1, 2)[0] = torch.tensor([1.0, 1.0])  # 등수 갈래의 다음 값 1
    b = {'s': torch.zeros(4, SIZE), 'a': torch.zeros(4, dtype=torch.int64), 'r': torch.zeros(4, 6),
         's2': torch.zeros(4, SIZE), 'd': torch.zeros(4), 'm2': torch.ones(4, 2, dtype=torch.bool)}
    assert np.isclose(td_loss(net, target, b).item(), 0.5 * 0.98 ** 2 / 5)  # 다섯 갈래 평균(보드 세기 갈래는 가중치 0이라 뺀다)
    assert np.isclose(td_loss(net, target, dict(b, g=torch.full((4,), 0.5))).item(), 0.5 * 0.5 ** 2 / 5)


def unit_at(player, spot):
    if spot >= 28:
        return player.bench[spot - 28]
    return next(u for x, row in enumerate(player.board) for y, u in enumerate(row) if x_y_to_1d_coord(x, y) == spot)


def spy(answers):
    """규칙이 선택받은 자를 사거나 팔면 BAD에 적는 자리. AI가 그 호출에서 「산다」「판다」를 고른 것은 뺀다."""
    base = fixed(answers)

    def call(self, player, shop, game_round, mask):
        n = len(self.choices)
        act = base.__call__(self, player, shop, game_round, mask)
        said = {c[1] for c in self.choices[n:] if c[-1] == 1}
        if act.startswith('3_') and shop[int(act[2:])].endswith('_c') and BUY not in said:
            BAD.append(('buy', game_round, act))
        if act.startswith('4_') and unit_at(player, int(act[2:])).chosen and SELL not in said:
            BAD.append(('sell', game_round, act))
        self.held = self.held or bool(player.chosen)
        return act
    return type('Spy', (base,), {'__call__': call, 'held': False})


def rules_never_buy_or_sell_a_chosen_in_whole_games_test():
    """판을 통째로 돌려도 규칙은 선택받은 자를 사거나 팔지 않는다. 늘 「넘긴다」면 아무도 선택받은 자를 들지 않고, 늘 「산다 / 둔다」면 든
    선택받은 자가 끝까지 팔리지 않는다."""
    from hra import spend_lesson
    from hra.plan_bot import safe_play
    for answers, hold in (({}, False), ({BUY: 1}, True)):
        BAD.clear()
        spend_lesson.MADE.clear()
        out, err = safe_play(990301, [spy(answers)] * 8)
        assert err is None and not BAD, (err, BAD[:5])
        assert any(pol.held for pol in spend_lesson.MADE) == hold
        assert all(len(s['transitions']) > 0 for s in out['seats'])


def without_any_chosen_the_seat_plays_the_rule_game_test():
    """상점에 선택받은 자가 한 번도 안 뜨는 판에서 「그만 굴린다」만 고르면 37절 규칙 자리와 똑같은 판이 된다(선택받은 자와 무관한 규칙은
    건드리지 않았다)."""
    import Simulator.pool as pool
    from hra.plan_bot import safe_play
    from hra.spend_lesson import lesson
    old = pool.CHOSEN_SHOP_CHANCE, getattr(pool, 'CHOSEN_GUARANTEE_ROUND', None)
    pool.CHOSEN_SHOP_CHANCE, pool.CHOSEN_GUARANTEE_ROUND = 0, -1
    try:
        games = [safe_play(990302, [cls] * 8) for cls in (lesson(ARM), fixed({}))]
    finally:
        pool.CHOSEN_SHOP_CHANCE, pool.CHOSEN_GUARANTEE_ROUND = old
    assert all(err is None for _, err in games)
    rule, ai = ([(s['place'], s['deck'], s['board']) for s in out['seats']] for out, _ in games)
    assert rule == ai


def collect_train_and_measure_run_end_to_end_test():
    """collect: 여덟 자리 모두 무작위로 고르는 판을 돌려 경험을 판 묶음 파일에 적는다(다시 부르면 끝난 묶음은 건너뛴다). train: 그 경험으로
    신경망을 배워 적는다. 그 신경망을 주면 collect는 신경망으로 고르는 판을 모으고, hra.spend_lesson의 --net은 수업 자리 넷을 이 자리로 쓴다."""
    from hra.chosen_trade_ai import SIZE, collect, train
    from hra.plan_state import STATE_SIZE
    from hra.spend_lesson import lesson_game
    with tempfile.TemporaryDirectory() as d:
        data, path = os.path.join(d, 'random'), os.path.join(d, 'net.pt')
        collect(ARM, games=2, jobs=1, seed0=990310, out=data, chunk=1)
        files = sorted(glob.glob(os.path.join(data, 'chunk_*.npz')))
        assert len(files) == 2
        with np.load(files[0]) as f:  # 열어 둔 채면 Windows에서 임시 폴더를 못 지운다
            z = {k: f[k] for k in ('s', 'm', 'a', 'r', 's2', 'd', 'm2', 'g')}
        kind = z['s'][:, STATE_SIZE:STATE_SIZE + 3]
        assert z['s'].shape[1] == SIZE and (kind.sum(1) == 1).all() and kind.sum(0).all()  # 세 물음이 모두 나온다
        assert set(z['a']) == {0, 1} and z['d'].sum() == 8  # 여덟 자리의 끝
        same_round = z['g'] == 1
        assert same_round.any() and not z['r'][same_round & (z['d'] == 0)].any()
        assert np.allclose(np.log(z['g']) / np.log(0.98), np.round(np.log(z['g']) / np.log(0.98)))  # 할인은 0.98의 라운드 수 제곱
        stamp = [os.path.getmtime(f) for f in files]
        collect(ARM, games=2, jobs=1, seed0=990310, out=data, chunk=1)
        assert [os.path.getmtime(f) for f in files] == stamp
        train([data], seed=0, out=path, updates=20)
        meta = torch.load(path, map_location='cpu', weights_only=True)['meta']
        assert meta['kind'] == 'trade' and set(meta['yes_share']) == {'sell', 'buy', 'roll'}
        more = os.path.join(d, 'more')
        collect(ARM, games=1, jobs=1, seed0=990320, out=more, net=path, explore=0.2, chunk=1)
        assert len(glob.glob(os.path.join(more, 'chunk_*.npz'))) == 1
        seed, rows, err = lesson_game((990311, ARM, False, path))
        assert err is None and sum('choices' in r for r in rows) == 4
        assert all(c[1] in (SELL, BUY, ROLL) and c[-1] in (0, 1) for r in rows for c in r.get('choices', []))
        # agree: 신경망들이 같은 상태에서 같은 것을 고른 몫을 적는다(같은 신경망 둘이면 1)
        from hra.chosen_trade_ai import agree
        other = os.path.join(d, 'net2.pt')
        train([data], seed=1, out=other, updates=20)
        res = agree([path, other], [data], os.path.join(d, 'agree.json'))
        assert res['states'] == meta['transitions'] and 0 <= res['all_same'] <= 1 and set(res['by_kind']) == {'sell', 'buy', 'roll'}
        assert agree([path, path], [data], os.path.join(d, 'agree_same.json'))['all_same'] == 1.0
        # 끝 보드·과정 기록 도구(audit/fidelity_process)가 여덟 자리 모두 신경망인 판을 적는다. AI가 굴린 것도 굴린 횟수에 든다
        from audit import fidelity_process  # 읽으면 수업 자리의 호출을 감싼다(이 검사가 끝이라 뒤에 영향이 없다)
        from hra import spend_lesson
        seed, final, build, err = fidelity_process.game((990312, ARM, path))
        assert err is None and len(final) == 8 and len(build['rounds']) == 8
        rolled = sum(c[1] == ROLL and c[-1] == 1 for pol in spend_lesson.MADE for c in pol.choices)
        assert sum(r['rolls'] for seat in build['rounds'] for r in seat) >= rolled


if __name__ == '__main__':
    for name, test in list(globals().items()):
        if name.endswith('_test'):
            test()
            print('PASS', name)
