"""
계획 AI 빠른 검사(판을 돌리지 않는다).

실행: python -m hra.test_plan
"""
import numpy as np


def board_scores_count_value_traits_units_test():
    """사람 봇 덱 Chosen Duelists(완성, 모두 2성): 보드 값 3+3+5+8+5+11+14+14 = 63(1학기 값표), 발동한 특성 단계 10, 유닛 8."""
    from hra.score_rank import board_scores
    from meta.lobby import BOARDS
    from meta.pit import chosen_of
    b = next(b for b in BOARDS if b['name'] == 'Chosen Duelists')
    assert board_scores(b['units'], b['items'], chosen_of(b)[1]) == (63, 10, 8)


def trait_tiers_follow_the_simulator_for_every_trait_and_count_test():
    """발동한 특성 단계 수(tiers_of)는 시뮬레이터가 주는 단계와 같다: 모든 특성, 인원 0~10. 닌자는 정확히 1명이나 4명일 때만 켜진다
    (Simulator/origin_class.get_origin_class_tier). 2~3명을 한 단계로 세면 닌자가 꺼진 보드를 상태가 켜진 것으로 적고 특성 단계 보상을
    준다(audit/fidelity.md 50절 바)."""
    from Simulator import origin_class
    from Simulator.origin_class_stats import tiers
    from hra.score_rank import tiers_of
    assert [tiers_of({'ninja': n}) for n in range(5)] == [0, 1, 0, 0, 2]
    kept = origin_class.amounts
    try:
        for trait in tiers:
            for n in range(11):
                origin_class.amounts = {trait: {'blue': n}}
                assert tiers_of({trait: n}) == origin_class.get_origin_class_tier('blue', trait), (trait, n)
    finally:
        origin_class.amounts = kept


def rho_skips_constant_lists_test():
    """8명 보드끼리는 유닛 수 점수가 모두 같아 순위 상관을 낼 수 없다. 그때는 None이다."""
    from hra.score_rank import rho
    assert rho([8, 8, 8], [0.1, 0.5, 0.3]) is None
    assert rho([1, 2, 3], [10, 20, 30]) == 1.0


def plan_sizes_and_slices_test():
    from hra.plan_state import HEADS, MASK_SIZE, PLAN_SIZES, SLICES
    assert HEADS == ('place', 'hp', 'econ', 'synergy', 'units', 'value')
    assert PLAN_SIZES == (28, 3, 6) and MASK_SIZE == 37
    assert SLICES == ((0, 28), (28, 31), (31, 37))


def masks_hide_impossible_plans_test():
    """덱이 없으면(2-1) 「그대로」를 가리고, 덱이 있으면 지금 덱을 다시 고르는 칸을 가린다. 레벨은 9를 넘는 목표를 가린다."""
    from hra.plan_state import masks
    from meta.lobby import BOARDS
    m = masks(3, None)
    assert not m[0] and m[1:28].all() and m[28:31].all() and m[31:].all()
    m = masks(8, BOARDS[4])
    assert m[0] and not m[5] and m[28] and m[29] and not m[30]
    assert list(masks(9, BOARDS[0])[28:31]) == [True, False, False]


def decode_turns_numbers_into_a_plan_test():
    from hra.plan_state import decode
    from meta.lobby import BOARDS
    assert decode((0, 1, 3), 5, BOARDS[2]) == (BOARDS[2], 6, 20)
    assert decode((5, 0, 0), 4, None) == (BOARDS[4], 4, None)


def floor_index_picks_nearest_floor_test():
    from hra.plan_state import floor_index
    assert [floor_index(f) for f in (None, 50, 20, 10, 0, 35, 45, 60)] == [0, 1, 3, 4, 5, 2, 1, 1]


def rule_label_maps_one_round_of_rule_play_test():
    """규칙의 한 라운드 -> 계획 번호. 레벨은 올릴 단계 수(0~2, 9를 넘지 않게), 남길 골드는 가장 가까운 칸."""
    from hra.plan_state import rule_label
    from meta.lobby import BOARDS
    assert rule_label(None, BOARDS[3], 3, 4, None) == (4, 1, 0)      # 2-1 첫 덱, 레벨 4 목표, 리롤 없음
    assert rule_label(BOARDS[3], BOARDS[3], 6, 7, 20) == (0, 1, 3)   # 4-1: 그대로, 7로, 20 남기고
    assert rule_label(BOARDS[3], BOARDS[7], 5, 9, 0) == (8, 2, 5)    # 갈아타기, 두 단계로 자름, 다 쓰기
    assert rule_label(BOARDS[3], BOARDS[3], 8, 9, 50) == (0, 1, 1)   # 레벨 8은 한 단계까지만


def _player(units, bench=(), index=0, **attrs):
    """시뮬레이터 플레이어. units는 보드(구석 배치), bench는 벤치, attrs는 골드·체력·레벨 같은 값."""
    from analysis.battle import build_player, to_units
    from Simulator.pool import pool
    p = build_player(pool(), index, to_units(list(units)), 'corner')
    for u in to_units(list(bench)):
        p.add_to_bench(u)
    for k, v in attrs.items():
        setattr(p, k, v)
    return p


def state_counts_what_a_player_can_see_test():
    """2성 야스오(선택받은 결투가, 무한의 대검)·1성 피오라·3성 잭스가 보드에, 1성 칼리스타가 벤치에 있다. 살아 있는 상대
    다섯(체력 80·70·50·90·64, 레벨 6·6·5·7·6, 첫째가 2성 야스오를 든다), 죽은 상대 둘(2성 리 신을 든 쪽은 정찰에서 빠진다).
    목표 덱은 Chosen Duelists(4번), 고른 뒤 2라운드, 3-1(칸 9)."""
    from hra.plan_state import STATE_SIZE, state
    from meta.lobby import BOARDS
    me = _player([{'name': 'yasuo', 'stars': 2, 'items': ['infinity_edge'], 'chosen': 'duelist'},
                  {'name': 'fiora', 'stars': 1, 'items': []}, {'name': 'jax', 'stars': 3, 'items': []}],
                 bench=[{'name': 'kalista', 'stars': 1, 'items': []}],
                 gold=35, health=64, level=5, exp=10, win_streak=0, loss_streak=3)
    others = [_player([{'name': 'yasuo', 'stars': 2, 'items': []}], index=1, health=80, level=6)]
    others += [_player([{'name': 'garen', 'stars': 1, 'items': []}], index=i, health=h, level=lv)
               for i, h, lv in ((2, 70, 6), (3, 50, 5), (4, 90, 7), (5, 64, 6))]
    others += [_player([{'name': 'leesin', 'stars': 2, 'items': []}], index=6, health=0, level=9),
               _player([{'name': 'garen', 'stars': 1, 'items': []}], index=7, health=0, level=9)]
    x = state(me, others, BOARDS[4], 2, 9)
    assert x.shape == (STATE_SIZE,) == (153,) and x.dtype == np.float32
    # 내 상태: 칸/40, 체력/100, 골드/60, 레벨/9, 경험치 10/20, 연승/5, 연패/5, 살아 있는 상대/7
    # 내 보드: 보드 값 3+1+17=21 /120, 2성 1/9, 3성 1/9, 특성 단계(결투가 4 → 2, 추방자 1 → 1) 3/11, 유닛 3/9, 완성 1/10, 조각 0
    assert np.allclose(x[:15], [9 / 40, 0.64, 35 / 60, 5 / 9, 0.5, 0.0, 0.6, 5 / 7,
                                21 / 120, 1 / 9, 1 / 9, 3 / 11, 3 / 9, 0.1, 0.0]), x[:15]
    assert np.allclose(x[15:20], [0.0, 0.0, 0.0, 0.125, 0.0]), x[15:20]       # 0번 Chosen Dusks: 무한의 대검 하나 만들 수 있음
    assert np.allclose(x[35:40], [25 / 40, 0.3, 1.0, 0.0, 1.0]), x[35:40]     # 4번 Chosen Duelists: 몫 25, 남의 야스오 3장
    assert np.allclose(x[150:], [3 / 7, 6 / 9, 0.1]), x[150:]                 # 나보다 체력 많은 3명, 평균 레벨 6, 이력 2


def finish_without_a_decision_does_nothing_test():
    """판단 없이 끝난 자리(2-1 전 탈락)는 경험이 없고, finish를 두 번 불러도 한 번만 닫는다."""
    from hra.plan_bot import Recorder
    r = Recorder()
    r.start_recording()
    r.current_plan = lambda player: None
    me = _player([{'name': 'garen', 'stars': 1, 'items': []}])
    r.finish(me, 8)
    r.finish(me, 8)
    assert r.transitions == [] and r.finished


def plan_net_outputs_six_heads_by_37_cells_test():
    import torch
    from hra.plan_net import PlanNet
    assert tuple(PlanNet()(torch.zeros(4, 153)).shape) == (4, 6, 37)


def masked_choice_never_picks_a_hidden_cell_test():
    """가중합으로 고르든 무작위로 고르든(탐험 몫 100%) 가린 칸은 고르지 않는다. 2-1에 「그대로」를 고르면 덱 없이 판이 돈다."""
    import random
    import torch
    from hra.plan_net import PlanNet, choose, weights
    from hra.plan_state import masks
    from meta.lobby import BOARDS
    torch.manual_seed(0)
    net, w, rng = PlanNet(), weights('both', 0.1), random.Random(0)
    for level, deck in ((3, None), (8, BOARDS[4]), (9, BOARDS[0])):
        m = masks(level, deck)
        for eps in ((0, 0, 0), (1, 1, 1)):
            for _ in range(300):
                d, lv, fl = choose(net, np.zeros(153, np.float32), m, w, eps, rng)
                assert m[d] and m[28 + lv] and m[31 + fl], (level, eps, d, lv, fl)


def exploration_rate_is_per_branch_test():
    """덱 갈래만 탐험 몫 100%, 나머지 0%면 레벨·남길 골드는 늘 가중합 선택과 같고 덱은 여러 칸이 나온다."""
    import random
    import torch
    from hra.plan_net import PlanNet, choose, weights
    from hra.plan_state import masks
    torch.manual_seed(1)
    net, w, rng, m = PlanNet(), weights('none', 0.1), random.Random(1), masks(5, None)
    s = np.full(153, 0.3, np.float32)
    greedy = choose(net, s, m, w)
    picks = [choose(net, s, m, w, (1, 0, 0), rng) for _ in range(200)]
    assert all(p[1:] == greedy[1:] for p in picks) and len({p[0] for p in picks}) > 10


def weights_follow_config_test():
    from hra.plan_net import weights
    assert weights('none', 0.1) == {'place': 1.0, 'hp': 1.0, 'econ': 0.3, 'synergy': 0.0, 'units': 0.0, 'value': 0.0}
    assert weights('both', 0.3)['synergy'] == weights('both', 0.3)['units'] == 0.3
    assert weights('units', 0.1)['synergy'] == 0.0 and weights('synergy', 0.1)['units'] == 0.0


def plan_net_save_load_and_flip_rate_test():
    """저장했다 불러온 신경망은 같은 값과 같은 선택을 낸다. 보조 갈래 가중치가 0이면 보조 갈래가 뒤집는 판단은 없다."""
    import os
    import tempfile
    import torch
    from hra.plan_net import PlanNet, flip_rate, load, save, weights
    from hra.plan_state import masks
    net, w = PlanNet(), weights('both', 0.1)
    path = os.path.join(tempfile.mkdtemp(), 'net.pt')
    save(net, path, w, config='both', seed=1, games=0)
    net2, w2, meta = load(path)
    x = torch.rand(16, 153)
    assert torch.equal(net(x), net2(x)) and w2 == w and meta == {'config': 'both', 'seed': 1, 'games': 0}
    states = np.random.default_rng(0).random((50, 153)).astype(np.float32)
    ms = np.stack([masks(5, None)] * 50)
    assert flip_rate(net, states, ms, weights('none', 0.3)) == 0.0
    assert 0.0 <= flip_rate(net, states, ms, weights('both', 5.0)) <= 1.0


def _bandit_transition(d, s, m):
    """판단 한 번에 끝나는 판의 경험: 덱 3번이면 등수 +1, 아니면 -1."""
    return (s, m, np.array([d, 0, 0]), np.array([1.0 if d == 3 else -1.0, 0, 0, 0, 0, 0], np.float32),
            np.zeros(153, np.float32), True, np.ones(37, bool))


def replay_wraps_around_test():
    from hra.plan_learn import Replay
    r = Replay(3)
    s, m = np.zeros(153, np.float32), np.ones(37, bool)
    for d in range(5):
        r.add(_bandit_transition(d, s, m))
    assert len(r) == 3 and sorted(r.a[:, 0].tolist()) == [2, 3, 4]
    back = Replay.from_arrays(r.arrays())
    assert len(back) == 3 and np.array_equal(back.a, r.a)


def td_loss_learns_a_one_round_bandit_test():
    """무작위로 고른 경험 600개로 배우면 가중합 선택이 등수 +1을 주는 덱 3번이다."""
    import torch
    from hra.plan_learn import Replay, learn_step
    from hra.plan_net import PlanNet, choose, weights
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    s, m = np.full(153, 0.5, np.float32), np.ones(37, bool)
    m[0] = False
    replay = Replay(1000)
    for _ in range(600):
        replay.add(_bandit_transition(int(rng.integers(1, 28)), s, m))
    net, target, w = PlanNet(), PlanNet(), weights('none', 0.1)
    target.load_state_dict(net.state_dict())
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    for _ in range(400):
        learn_step(net, target, opt, w, batch=replay.sample(64, rng))
    assert choose(net, s, m, w)[0] == 3


def margin_loss_makes_demo_choices_win_test():
    """여백 손실로 상태 다섯 개의 정답 계획을 외운다(보상은 모두 0)."""
    import torch
    from hra.plan_learn import Replay, learn_step
    from hra.plan_net import PlanNet, choose, weights
    torch.manual_seed(2)
    rng = np.random.default_rng(2)
    states = rng.random((5, 153)).astype(np.float32)
    labels = [(4, 1, 2), (9, 0, 5), (17, 2, 0), (1, 1, 1), (26, 0, 3)]
    demos = Replay(10)
    for s, a in zip(states, labels):
        demos.add((s, np.ones(37, bool), np.array(a), np.zeros(6, np.float32), np.zeros(153, np.float32), True,
                   np.ones(37, bool)))
    net, target, w = PlanNet(), PlanNet(), weights('none', 0.1)
    target.load_state_dict(net.state_dict())
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    for _ in range(300):
        learn_step(net, target, opt, w, demo=demos.sample(5, rng))
    assert [choose(net, s, np.ones(37, bool), w) for s in states] == labels


def _fake_demos(n, seed=0):
    """정답이 상태 첫 칸으로 정해지는 가짜 따라 하기 자료(덱 = 1 + 첫 칸을 27칸으로 나눈 번호, 레벨 0, 남길 골드 1)."""
    rng = np.random.default_rng(seed)
    s = rng.random((n, 153)).astype(np.float32)
    deck = 1 + (s[:, 0] * 27).astype(int).clip(0, 26)
    return {'s': s, 'm': np.ones((n, 37), bool), 'a': np.stack([deck, np.zeros(n, int), np.ones(n, int)], 1),
            'r': np.zeros((n, 5), np.float32), 's2': np.zeros((n, 153), np.float32), 'd': np.ones(n, bool),
            'm2': np.ones((n, 37), bool), 'game': np.arange(n) // 10}


def split_by_game_keeps_games_whole_test():
    """같은 판의 경험은 학습과 점검 중 한쪽에만 간다. 20판(판마다 10개) 중 10%인 2판을 떼어 둔다.
    상태 첫 칸은 경험마다 다른 무작위 값이라 그 값으로 경험의 판을 찾는다."""
    from hra.pretrain import split_by_game
    data = _fake_demos(200)
    game_of = {float(v): int(g) for v, g in zip(data['s'][:, 0], data['game'])}
    train, test = split_by_game(data, held=0.1, seed=0)
    test_games = {game_of[float(v)] for v in test['s'][:, 0]}
    train_games = {game_of[float(v)] for v in train['s'][:, 0]}
    assert len(test['s']) == 20 and len(train['s']) == 180
    assert len(test_games) == 2 and not test_games & train_games


def pretrain_learns_a_simple_rule_test():
    """가짜 자료 300개를 데우면 셋 다 맞는 비율이 0.9를 넘는다."""
    from hra.plan_net import weights
    from hra.pretrain import agreement, pretrain
    data = _fake_demos(300)
    w = weights('none', 0.1)
    net, _, _ = pretrain(data, w, steps=1500, seed=0)
    assert agreement(net, data, w)['all'] > 0.9


def eps_shrinks_per_branch_test():
    """탐험 몫은 덱 3%→1%, 레벨·남길 골드 15%→5%로 학습 판 수에 따라 곧게 준다."""
    from hra.selfplay import eps_at
    assert np.allclose(eps_at(0, 100), (0.03, 0.15, 0.15))
    assert np.allclose(eps_at(50, 100), (0.02, 0.10, 0.10))
    assert np.allclose(eps_at(200, 100), (0.01, 0.05, 0.05))


def best_checkpoint_only_moves_up_test():
    """최고 저장본은 처음이거나 더 나은 점검 결과로만 바뀐다. 점검이 모두 실패해 값이 없으면(nan) 안 바뀐다."""
    from hra.selfplay import is_better
    assert is_better(0.1, None) and is_better(0.3, 0.2)
    assert not is_better(0.1, 0.2) and not is_better(float('nan'), 0.2) and not is_better(float('nan'), None)


def greedy_planner_reloads_a_rewritten_file_test():
    """같은 경로에 신경망을 새로 저장하면(자기 대전 중간 점검의 latest처럼) 평가 계획기도 새 신경망을 쓴다. 예전에는 경로만으로
    기억해서 첫 점검 뒤의 점검이 모두 첫 점검 때의 신경망을 다시 쟀다."""
    import os
    import tempfile
    import torch
    from hra.evaluate import greedy_planner
    from hra.plan_net import PlanNet, save, weights
    path = os.path.join(tempfile.mkdtemp(), 'latest.pt')
    s, m = np.zeros(153, np.float32), np.ones(37, bool)
    for deck in (1, 2):
        net = PlanNet()
        with torch.no_grad():
            net.out.weight.zero_()
            net.out.bias.zero_()
            net.out.bias[deck] = 10.0  # 등수 갈래의 덱 칸 하나만 크게
        save(net, path, weights('none', 0.1))
        os.utime(path, (deck * 1000, deck * 1000))  # 두 저장이 같은 시각 눈금에 겹치지 않게
        assert greedy_planner(path)(s, m)[0] == deck


def round_rewards_match_hand_counted_values_test():
    """라운드 보상 다섯 갈래를 손으로 센 값과 맞춘다(설계 7절). 라운드 시작 체력 70이 55가 되면 -15/20 = -0.75, 골드 35로
    라운드 시작 수입을 받으면 이자 3이라 3/5 = 0.6, 보드가 야스오·피오라·가렌이면 켜진 특성 단계는 결투가 2명과 추방자 1명으로
    2단계라 2/11, 유닛 3명은 3/9, 보드 값은 1코스트 2성 3 + 1성 둘 2 = 5라 5/120이다. 등수 보상은 판 중에는 0이고 끝 표시는
    없다. 3등으로 탈락하면 마지막 경험에 1 - 2·2/7이 붙고 끝 표시가 서며 이자는 0이다."""
    from hra.plan_bot import Recorder
    me = _player([{'name': 'yasuo', 'stars': 2, 'items': []}, {'name': 'fiora', 'stars': 1, 'items': []},
                  {'name': 'garen', 'stars': 1, 'items': []}], gold=35, health=55)
    me.gold_income(5)  # 라운드 시작 수입: 감싼 함수가 그때의 이자(35 -> 3)를 적어 둔다
    assert me.last_interest == 3 and me.gold == 35 + 5 + 3
    r = Recorder()
    r.start_recording()
    r.current_plan = lambda player: (4, 1, 2)
    s, m = np.zeros(153, np.float32), np.ones(37, bool)
    r.pending = (s, m, (4, 1, 2), 70, 9)
    r.close(me, (4, 1, 2), s, m, False)
    assert np.allclose(r.transitions[-1][3], [0.0, -0.75, 0.6, 2 / 11, 3 / 9, 5 / 120]) and not r.transitions[-1][5]
    r.pending = (s, m, (4, 1, 2), 55, 10)
    r.finish(me, 3)
    assert np.allclose(r.transitions[-1][3], [1 - 2 * 2 / 7, 0.0, 0.0, 2 / 11, 3 / 9, 5 / 120]) and r.transitions[-1][5]


def pinned_pool_gives_workers_the_same_hash_seed_test():
    """일꾼 풀은 해시 시드를 고정한다(meta/lobby와 같은 까닭: 시뮬레이터가 집합·사전을 도는 순서가 문자열 해시에 따라
    프로세스마다 달라진다). 따로 띄운 두 풀의 일꾼이 같은 문자열에 같은 해시를 낸다. 고정하지 않으면 프로세스마다 다른
    무작위 시드를 받아 거의 늘 다르다."""
    from hra.plan_bot import pinned_pool
    hashes = []
    for _ in range(2):
        with pinned_pool(1) as p:
            hashes.append(p.apply(hash, ('plan',)))
    assert hashes[0] == hashes[1]


def cli_defaults_follow_the_chosen_weight_test():
    """명령줄 기본 보조 가중치는 사전 시험에서 고른 0.3이다(--aux-w 없이 둘 다 켬을 돌려도 같은 실험이 되게)."""
    from hra.pretrain import parser as pretrain_parser
    from hra.selfplay import parser as selfplay_parser
    assert selfplay_parser().parse_args(['--config', 'both']).aux_w == 0.3
    assert pretrain_parser().parse_args(['--config', 'both']).aux_w == 0.3


def missing_inputs_are_reported_test():
    """자기 대전의 데우기 신경망(--warm)과 따라 하기 자료(--demos): 직접 준 파일이 없으면 오류이고, 기본 경로에 없으면
    경고를 내고 없이 간다(데우기 없음은 무작위 초기값, 자료 없음은 여백 손실 없음). 둘 다 말없이 넘어가지 않는다."""
    import os
    import tempfile
    from hra.selfplay import inputs
    root = tempfile.mkdtemp()
    try:
        inputs('none', os.path.join(root, 'no.pt'), None, root)
        assert False, '없는 파일을 직접 줬는데 넘어갔다'
    except FileNotFoundError:
        pass
    warm, demos, warnings = inputs('none', None, None, root)
    assert warm is None and demos is None and len(warnings) == 2
    os.makedirs(os.path.join(root, 'checkpoints'))
    open(os.path.join(root, 'checkpoints', 'plan_warm_none.pt'), 'wb').close()
    warm, demos, warnings = inputs('none', None, None, root)
    assert warm == os.path.join(root, 'checkpoints', 'plan_warm_none.pt') and demos is None and len(warnings) == 1


def greedy_planner_pins_one_torch_thread_test():
    """평가 계획기는 일꾼 안에서 torch 스레드를 하나로 둔다(일꾼 7개가 저마다 스레드 여덟을 돌리면 서로 기다리느라 느려진다.
    자기 대전 일꾼과 같다)."""
    import os
    import tempfile
    import torch
    from hra.evaluate import greedy_planner
    from hra.plan_net import PlanNet, save, weights
    torch.set_num_threads(2)
    path = os.path.join(tempfile.mkdtemp(), 'net.pt')
    save(PlanNet(), path, weights('none', 0.3))
    greedy_planner(path)
    assert torch.get_num_threads() == 1


def pruning_policy_files_survives_an_open_file_test():
    """일꾼이 아직 읽고 있는 정책 파일은 지우지 못해도(Windows PermissionError) 본체가 죽지 않고 나머지를 지운다."""
    import os
    import tempfile
    from hra.selfplay import prune_policies
    d = tempfile.mkdtemp()
    paths = []
    for i in range(7):
        p = os.path.join(d, f'x_policy_v0_{i}.pt')
        open(p, 'wb').write(b'x')
        os.utime(p, (1000 + i, 1000 + i))
        paths.append(p)
    with open(paths[0], 'rb'):
        prune_policies(d, 'x', 5)
    remaining = os.listdir(d)
    assert os.path.basename(paths[1]) not in remaining and all(os.path.basename(p) in remaining for p in paths[2:])


def finished_run_is_not_restarted_test():
    """끝난 실행(저장된 판 수가 목표와 같음)에 같은 명령을 다시 내리면 바로 돌려주고 정책 파일을 새로 쓰지 않는다."""
    import os
    import tempfile
    import torch
    from hra.plan_net import PlanNet
    from hra.selfplay import train
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, 'checkpoints'))
    net = PlanNet()
    opt = torch.optim.Adam(net.parameters())
    torch.save({'net': net.state_dict(), 'target': net.state_dict(), 'opt': opt.state_dict(), 'games': 5, 'best': 0.1,
                'updates': 40}, os.path.join(root, 'checkpoints', 'plan_none_s9.pt'))
    assert train('none', 0.3, seed=9, games=5, jobs=1, root=root) == {'games': 5, 'best': 0.1}
    assert not [f for f in os.listdir(os.path.join(root, 'checkpoints')) if 'policy' in f]


def margin_weight_fades_to_zero_by_margin_until_test():
    """여백 손실 가중치(여백 떼기 시험): 줄이는 판 수 N을 주면 0판에서 1, N/2판에서 0.5, N판부터 0. 주지 않으면 늘 1
    (여섯 실행과 같은 학습 규칙)."""
    from hra.selfplay import margin_weight
    assert margin_weight(0, 1000) == 1.0
    assert margin_weight(500, 1000) == 0.5
    assert margin_weight(1000, 1000) == 0.0
    assert margin_weight(1500, 1000) == 0.0
    assert margin_weight(7000, None) == 1.0


def cli_margin_until_reaches_train_test():
    """--margin-until은 기본이 없음(여백 손실을 끝까지 건다)이고, 주면 그 판 수가 그대로 train까지 간다."""
    import sys
    import hra.selfplay as sp
    got, real = {}, sp.train
    sp.train = lambda *a, **k: got.update(k) or {'games': 0, 'best': None}
    try:
        sys.argv = ['selfplay', '--config', 'none', '--games', '0', '--jobs', '1']
        sp.main()
        assert got['margin_until'] is None
        sys.argv += ['--margin-until', '1000']
        sp.main()
        assert got['margin_until'] == 1000
        assert got['resume_dir'] is None  # 경험 더미 저장 폴더: 주지 않으면 checkpoints 폴더
        sys.argv += ['--resume-dir', 'D:/resume']
        sp.main()
        assert got['resume_dir'] == 'D:/resume'
    finally:
        sp.train = real


def margin_loss_branch_weights_test():
    """여백 손실의 갈래별 가중치(여백 떼기 시험 2차, 덱 갈래만 여백을 남기는 데 쓴다): 셋 다 0이면 0이고, 갈래 하나씩 켠
    셋의 합이 셋 다 켠 값(기본)과 같다."""
    import torch
    from hra.plan_learn import Replay, margin_loss
    from hra.plan_net import PlanNet, weights
    torch.manual_seed(3)
    rng = np.random.default_rng(3)
    demos = Replay(10)
    for s, a in zip(rng.random((5, 153)).astype(np.float32), [(4, 1, 2), (9, 0, 5), (17, 2, 0), (1, 1, 1), (26, 0, 3)]):
        demos.add((s, np.ones(37, bool), np.array(a), np.zeros(6, np.float32), np.zeros(153, np.float32), True,
                   np.ones(37, bool)))
    net, w, batch = PlanNet(), weights('none', 0.1), demos.sample(5, rng)
    full = margin_loss(net, batch, w).item()
    assert margin_loss(net, batch, w, lam=(0.0, 0.0, 0.0)).item() == 0.0
    parts = [margin_loss(net, batch, w, lam=tuple(float(i == j) for j in range(3))).item() for i in range(3)]
    assert all(p > 0 for p in parts) and abs(sum(parts) - full) < 1e-5
    assert margin_loss(net, batch, w, lam=(1.0, 1.0, 1.0)).item() == full


def margin_weights_keep_deck_test():
    """갈래(덱, 레벨, 남길 골드)별 여백 가중치: 기본은 셋이 margin_weight와 같고, 덱 갈래 유지면 덱은 늘 1이고 레벨·남길
    골드만 줄어든다."""
    from hra.selfplay import margin_weights
    assert margin_weights(500, 1000) == (0.5, 0.5, 0.5)
    assert margin_weights(500, 1000, keep_deck=True) == (1.0, 0.5, 0.5)
    assert margin_weights(1500, 1000, keep_deck=True) == (1.0, 0.0, 0.0)
    assert margin_weights(1500, None, keep_deck=True) == (1.0, 1.0, 1.0)



def margin_loss_takes_per_sample_branch_weights_test():
    """여백 손실의 갈래 가중치는 판단마다 줄 수도 있다(2·3단계 기초 가르치기: 4-1 전 따라 하기 판단만 레벨·남길 골드 여백을
    남긴다). 모두 같은 값이면 숫자 하나를 준 것과 같고, 판단 하나의 가중치를 0으로 하면 그 판단이 빠진다."""
    import torch
    from hra.plan_learn import Replay, margin_loss
    from hra.plan_net import PlanNet, weights
    torch.manual_seed(5)
    rng = np.random.default_rng(5)
    demos = Replay(10)
    for s, a in zip(rng.random((4, 153)).astype(np.float32), [(4, 1, 2), (9, 0, 5), (17, 2, 0), (1, 1, 1)]):
        demos.add((s, np.ones(37, bool), np.array(a), np.zeros(6, np.float32), np.zeros(153, np.float32), True,
                   np.ones(37, bool)))
    net, w = PlanNet(), weights('none', 0.1)
    batch = {k: torch.as_tensor(getattr(demos, k)[:4]) for k in ('s', 'm', 'a')}
    same = margin_loss(net, batch, w, lam=(1.0, torch.full((4,), 0.5), torch.full((4,), 0.5))).item()
    assert abs(same - margin_loss(net, batch, w, lam=(1.0, 0.5, 0.5)).item()) < 1e-6
    keep = torch.tensor([1.0, 1.0, 1.0, 0.0])
    part = margin_loss(net, batch, w, lam=(0.0, keep, 0.0)).item()
    first3 = {k: v[:3] for k, v in batch.items()}
    assert abs(part - margin_loss(net, first3, w, lam=(0.0, 1.0, 0.0)).item() * 3 / 4) < 1e-6


def demo_margin_weights_keep_basics_before_round_test():
    """--margin-keep-before R: 따라 하기 판단 가운데 라운드 R 전(상태 첫 칸 = 라운드 ÷ 40)인 것은 레벨·남길 골드 여백이 늘 1이고,
    R부터는 margin_weights대로 줄어든다. 덱 갈래는 margin_weights 그대로다. R이 없으면 margin_weights와 같다."""
    import torch
    from hra.selfplay import demo_margin_weights
    s = torch.zeros((3, 153))
    s[:, 0] = torch.tensor([10, 14, 15]) / 40  # 3-2, 3-6(4-1 전), 4-1
    deck, level, floor_ = demo_margin_weights(1500, 1000, True, s, 15)
    assert deck == 1.0
    assert level.tolist() == [1.0, 1.0, 0.0] and floor_.tolist() == [1.0, 1.0, 0.0]
    deck, level, floor_ = demo_margin_weights(500, 1000, True, s, 15)
    assert level.tolist() == [1.0, 1.0, 0.5] and floor_.tolist() == [1.0, 1.0, 0.5]
    assert demo_margin_weights(1500, 1000, True, s, None) == (1.0, 0.0, 0.0)


def cli_margin_keep_before_reaches_train_test():
    """--margin-keep-before는 기본이 없음(B와 같다)이고, 주면 그 라운드가 그대로 train까지 간다."""
    import sys
    import hra.selfplay as sp
    got, real = {}, sp.train
    sp.train = lambda *a, **k: got.update(k) or {'games': 0, 'best': None}
    try:
        sys.argv = ['selfplay', '--config', 'none', '--games', '0', '--jobs', '1', '--margin-until', '1000']
        sp.main()
        assert got['margin_keep_before'] is None
        sys.argv += ['--margin-keep-before', '15']
        sp.main()
        assert got['margin_keep_before'] == 15
    finally:
        sp.train = real

def cli_margin_keep_deck_reaches_train_test():
    """--margin-keep-deck은 기본이 꺼짐이고, 주면 그대로 train까지 간다."""
    import sys
    import hra.selfplay as sp
    got, real = {}, sp.train
    sp.train = lambda *a, **k: got.update(k) or {'games': 0, 'best': None}
    try:
        sys.argv = ['selfplay', '--config', 'none', '--games', '0', '--jobs', '1', '--margin-until', '1000']
        sp.main()
        assert got['margin_keep_deck'] is False
        sys.argv += ['--margin-keep-deck']
        sp.main()
        assert got['margin_keep_deck'] is True
    finally:
        sp.train = real


def agree_summary_counts_branch_disagreements_test():
    """일치율 요약은 갈래별 일치율과 함께 레벨·남길 골드 갈래의 어긋난 짝(규칙 → AI, 횟수)도 센다
    (여백 떼기 시험 2차: 여백을 뗀 레벨·골드 갈래가 어느 쪽으로 달라졌는지 보려고)."""
    from hra.evaluate import agree_summary
    from meta.lobby import BOARDS
    pairs = [((0, 0, 0), (0, 0, 0)), ((0, 1, 2), (0, 2, 2)), ((3, 0, 1), (0, 0, 5)), ((0, 1, 2), (0, 2, 5))]
    s = agree_summary(pairs)
    assert (s['deck'], s['level'], s['floor'], s['all'], s['decisions']) == (0.75, 0.5, 0.5, 0.25, 4)
    assert s['deck_disagreements'] == [[BOARDS[2]['name'], 'keep', 1]]
    assert s['level_disagreements'] == [['+1', '+2', 2]]
    assert s['floor_disagreements'] == [['50', '0', 1], ['30', '0', 1]]
    assert s['errors'] == []


def econ_weight_knob_test():
    """이자 가중치는 기본 0.3이고, econ_w를 주면 그 값이다(이자 가설 대조: 이자 갈래를 끄고 다시 학습한다)."""
    from hra.plan_net import weights
    assert weights('none', 0.3)['econ'] == 0.3
    assert weights('none', 0.3, econ_w=0.0) == {'place': 1.0, 'hp': 1.0, 'econ': 0.0, 'synergy': 0.0, 'units': 0.0,
                                               'value': 0.0}


def cli_econ_w_reaches_train_test():
    """--econ-w는 기본 0.3이고, 주면 그대로 train까지 간다."""
    import sys
    import hra.selfplay as sp
    got, real = {}, sp.train
    sp.train = lambda *a, **k: got.update(k) or {'games': 0, 'best': None}
    try:
        sys.argv = ['selfplay', '--config', 'none', '--games', '0', '--jobs', '1']
        sp.main()
        assert got['econ_w'] == 0.3
        sys.argv += ['--econ-w', '0']
        sp.main()
        assert got['econ_w'] == 0.0
    finally:
        sp.train = real


def board_value_head_and_value_config_test():
    """보드 세기 갈래(설계 4절, 2026-10-31 진행 보상 실험): 보상 갈래 여섯째는 그 라운드에 싸운 보드의 값(비용·별 값 표의 합 ÷ 120,
    상태의 9번째 칸과 같은 셈)이고, 'value' 설정에서만 aux_w를 받는다."""
    from hra.plan_net import weights
    from hra.plan_state import HEADS, VALUE_INDEX, board_value
    assert HEADS[-1] == 'value' and VALUE_INDEX == 8
    me = _player([{'name': 'yasuo', 'stars': 2, 'items': []}, {'name': 'fiora', 'stars': 1, 'items': []}])
    from hra.plan_state import board_units
    assert board_value(board_units(me)) == (3 + 1) / 120
    assert weights('value', 0.3) == {'place': 1.0, 'hp': 1.0, 'econ': 0.3, 'synergy': 0.0, 'units': 0.0, 'value': 0.3}
    assert all(weights(c, 0.3)['value'] == 0.0 for c in ('none', 'synergy', 'units', 'both'))


def old_five_head_checkpoint_loads_and_chooses_the_same_test():
    """보드 세기 갈래를 더하기 전의 다섯 갈래 저장본(가중치 사전에 'value'가 없다)도 그대로 불러 같은 선택을 낸다(평가·탐침이 옛
    저장본을 다시 잴 수 있게)."""
    import os
    import tempfile
    import torch
    from hra.plan_net import PlanNet, choose, load, save
    from hra.plan_state import masks
    torch.manual_seed(3)
    old = PlanNet(heads=5)
    w5 = {'place': 1.0, 'hp': 1.0, 'econ': 0.3, 'synergy': 0.0, 'units': 0.0}
    path = os.path.join(tempfile.mkdtemp(), 'old.pt')
    torch.save({'args': {'hidden': 256}, 'state_dict': old.state_dict(), 'weights': w5, 'meta': {}}, path)  # 옛 저장 모양
    net, w, _ = load(path)
    m, rng = masks(6, None), np.random.default_rng(3)
    for _ in range(20):
        s = rng.random(153).astype(np.float32)
        assert choose(net, s, m, w) == choose(old, s, m, w5)
    assert tuple(net(torch.zeros(2, 153)).shape) == (2, 5, 37)


def widen_keeps_old_heads_and_zeros_the_new_one_test():
    """다섯 갈래 데우기 신경망을 여섯 갈래로 넓히면 앞 다섯 갈래 값은 그대로고 새 갈래 값은 0이라, 보드 세기 가중치를 줘도 처음
    선택은 데우기 신경망과 같다."""
    import torch
    from hra.plan_net import PlanNet, choose, weights, widen
    from hra.plan_state import masks
    torch.manual_seed(4)
    old = PlanNet(heads=5)
    wide = widen(old, 6)
    x = torch.rand(8, 153)
    assert torch.allclose(wide(x)[:, :5], old(x), atol=1e-6) and torch.count_nonzero(wide(x)[:, 5]) == 0
    m, s = masks(6, None), np.random.default_rng(4).random(153).astype(np.float32)
    assert choose(wide, s, m, weights('value', 0.3)) == choose(old, s, m, weights('none', 0.3))
    assert widen(wide, 6) is wide


def demos_without_value_get_board_value_from_states_test():
    """보드 세기 갈래 전의 따라 하기 자료(보상 다섯 칸)는 불러올 때 여섯째 칸을 채운다: 판 중 경험은 다음 상태의 보드 값 칸,
    끝 경험(다음 상태가 0)은 그 상태의 보드 값 칸(끝 보드 대신 마지막 라운드 시작 보드로 근사)."""
    from hra.plan_learn import Replay, with_value
    n = 4
    s, s2 = np.zeros((n, 153), np.float32), np.zeros((n, 153), np.float32)
    s[:, 8], s2[:, 8] = [0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.0]
    arrays = {'s': s, 'm': np.ones((n, 37), bool), 'a': np.zeros((n, 3), int), 'r': np.ones((n, 5), np.float32),
              's2': s2, 'd': np.array([0, 0, 0, 1], np.float32), 'm2': np.ones((n, 37), bool), 'game': np.zeros(n)}
    out = with_value(arrays)
    assert out['r'].shape == (n, 6) and np.allclose(out['r'][:, :5], 1.0)
    assert np.allclose(out['r'][:, 5], [0.5, 0.6, 0.7, 0.4]) and 'game' in out
    assert with_value(out)['r'].shape == (n, 6)
    replay = Replay.from_arrays(arrays)
    assert np.allclose(replay.r[:, 5], [0.5, 0.6, 0.7, 0.4])


def flip_rate_counts_the_value_head_test():
    """보조 갈래가 뒤집는 비율은 보드 세기 갈래도 보조 갈래로 센다: 보드 세기 갈래만 값이 있는 신경망은 'value' 설정에서 모든
    판단이 뒤집히고 'none'에서는 하나도 안 뒤집힌다."""
    import torch
    from hra.plan_net import PlanNet, flip_rate, weights
    from hra.plan_state import masks
    net = PlanNet()
    with torch.no_grad():
        net.out.weight.zero_()
        net.out.bias.zero_()
        net.out.bias[5 * 37 + 7] = 1.0  # 보드 세기 갈래의 덱 7번 칸
    states = np.random.default_rng(5).random((10, 153)).astype(np.float32)
    ms = np.stack([masks(5, None)] * 10)
    assert flip_rate(net, states, ms, weights('value', 0.3)) == 1.0
    assert flip_rate(net, states, ms, weights('none', 0.3)) == 0.0


def cli_value_config_reaches_train_and_warm_start_widens_test():
    """--config value는 명령줄에서 train까지 가고, train은 다섯 갈래 데우기 파일을 여섯 갈래로 넓혀 받는다(판 0개면 데우기만 하고
    돌려준다)."""
    import os
    import sys
    import tempfile
    import torch
    import hra.selfplay as sp
    from hra.plan_net import PlanNet, save, weights
    got, real = {}, sp.train
    sp.train = lambda *a, **k: got.update(config=a[0]) or {'games': 0, 'best': None}
    try:
        sys.argv = ['selfplay', '--config', 'value', '--games', '0', '--jobs', '1', '--warm', 'x', '--demos', 'y']
        try:
            sp.main()
        except SystemExit:  # 없는 파일이면 parser가 멈춘다. 설정 이름은 그 전에 통과해야 한다
            pass
        sys.argv = ['selfplay', '--config', 'value', '--games', '0', '--jobs', '1']
        sp.main()
        assert got['config'] == 'value'
    finally:
        sp.train = real
    root = tempfile.mkdtemp()
    warm = os.path.join(root, 'warm5.pt')
    save(PlanNet(heads=5), warm, weights('none', 0.3))
    assert sp.train('value', 0.3, seed=1, games=0, jobs=1, warm=warm, root=root) == {'games': 0, 'best': None}


def value_head_learns_only_when_weighted_test():
    """보드 세기 갈래는 가중치가 0이면 배우지 않는다(값 손실에서 빠진다): 그래야 'none'·'both' 같은 다른 설정이 보드 세기 갈래를
    더하기 전과 똑같이 배운다(공유 층에 새 갈래의 기울기가 안 들어간다). 'value' 설정에서는 배운다."""
    import torch
    from hra.plan_learn import Replay, td_loss
    from hra.plan_net import PlanNet, weights
    torch.manual_seed(6)
    rng = np.random.default_rng(6)
    replay = Replay(64)
    for _ in range(64):
        replay.add((rng.random(153).astype(np.float32), np.ones(37, bool), np.array([1, 0, 0]),
                    np.array([0, -0.1, 0.2, 0.1, 0.5, 0.3], np.float32), rng.random(153).astype(np.float32), False,
                    np.ones(37, bool)))
    batch = replay.sample(64, rng)
    rows = slice(5 * 37, 6 * 37)
    for config, learns in (('none', False), ('both', False), ('value', True)):
        net, target = PlanNet(), PlanNet()
        target.load_state_dict(net.state_dict())
        td_loss(net, target, batch, weights(config, 0.3)).backward()
        moved = bool(torch.count_nonzero(net.out.weight.grad[rows]))
        assert moved == learns, config
        assert torch.count_nonzero(net.out.weight.grad[:5 * 37]) > 0


def none_config_learns_like_a_five_head_net_test():
    """'none'·'both'처럼 보드 세기 가중치가 0인 설정에서는, 다섯 갈래 데우기 신경망을 넓힌 여섯 갈래 신경망이 다섯 갈래 신경망과 같은
    걸음을 밟는다(앞 다섯 갈래와 공유 층이 같게 움직이고 새 갈래는 0 그대로): 진행 보상 실험의 B 조건을 보드 세기 갈래 전 실행과
    나란히 놓을 수 있는 까닭."""
    import torch
    from hra.plan_learn import Replay, learn_step
    from hra.plan_net import PlanNet, weights, widen
    torch.manual_seed(7)
    rng = np.random.default_rng(7)
    replay = Replay(64)
    for _ in range(64):
        replay.add((rng.random(153).astype(np.float32), np.ones(37, bool), np.array([int(rng.integers(1, 28)), 1, 2]),
                    rng.random(6).astype(np.float32), rng.random(153).astype(np.float32), bool(rng.random() < 0.1),
                    np.ones(37, bool)))
    old, old_t = PlanNet(heads=5), PlanNet(heads=5)
    old_t.load_state_dict(old.state_dict())
    wide, wide_t = widen(old, 6), widen(old_t, 6)
    opt_o, opt_w = torch.optim.Adam(old.parameters(), lr=1e-3), torch.optim.Adam(wide.parameters(), lr=1e-3)
    for config in ('none', 'both'):
        w = weights(config, 0.3)
        for k in range(5):
            batch = replay.sample(32, np.random.default_rng(k))
            learn_step(old, old_t, opt_o, w, batch=batch, demo=batch, lam=(1.0, 0.5, 0.5))
            learn_step(wide, wide_t, opt_w, w, batch=batch, demo=batch, lam=(1.0, 0.5, 0.5))
    x = torch.rand(8, 153)
    assert torch.allclose(wide(x)[:, :5], old(x), atol=1e-5) and torch.count_nonzero(wide(x)[:, 5]) == 0


def frame_probe_puts_rule_plan_in_plan_cells_and_holds_it_test():
    """계획 틀 탐침(meta/inversion/probe_frame.py): 규칙의 (목표 레벨, 남길 골드, 경험치 우선)을 따라 하기 정답과 같은 식으로
    계획 칸(레벨 그대로/+1/+2, 남길 골드 6칸)에 넣고, 라운드 안에서는 그 라운드 첫 판단을 지킨다(계획 AI처럼 라운드마다 한 번)."""
    from types import SimpleNamespace
    from hra.plan_bot import PlanPolicy
    saved = PlanPolicy.macro
    try:
        from meta.inversion.probe_frame import frame_macro, frame_plan
    finally:
        PlanPolicy.macro = saved  # 탐침 모듈은 읽힐 때 PlanPolicy.macro를 바꾼다. 다른 검사에 번지지 않게 되돌린다
    assert frame_plan(7, 30, 8, 20, False) == (8, 20)
    assert frame_plan(7, 30, 8, 25, False) == (8, 30)    # 가장 가까운 칸, 같으면 앞 칸
    assert frame_plan(7, 30, 10, None, False) == (9, None)  # 레벨은 +2까지, None은 리롤 안 함
    assert frame_plan(7, 30, 5, 0, False) == (7, 0)      # 지금 레벨 아래 목표는 그대로
    assert frame_plan(8, 60, 8, 50, True) == (9, 50)     # 경험치 우선은 목표 9(따라 하기 정답과 같음)
    assert frame_plan(8, 40, 8, 50, True) == (8, 50)     # 골드 54 아래면 경험치 우선 없음
    plans = iter([(8, 50, False), (9, 0, False)])
    seat = SimpleNamespace(target=8, macro_plan=lambda player, game_round: next(plans))
    p = SimpleNamespace(level=7, gold=60)
    assert frame_macro(seat, p, 10) == '1'  # 목표 8까지 경험치
    p.level = 8
    assert frame_macro(seat, p, 10) == '2'  # 같은 라운드: 첫 계획(남길 골드 50)을 지켜 52 이상이면 리롤
    p.gold = 51
    assert frame_macro(seat, p, 10) == '0'  # 규칙을 다시 묻지 않는다(두 번째 답은 다음 라운드 몫)
    assert frame_macro(seat, p, 11) == '1'  # 새 라운드: 규칙의 새 목표 9



def level_probe_takes_rule_level_cell_and_net_floor_test():
    """학습 몫 가르기 탐침(meta/inversion/probe_level.py): 레벨은 계획 틀 탐침과 같은 식으로 규칙의 목표를 계획 칸에 넣어 그
    라운드 첫 판단을 지키고, 남길 골드는 계획기가 라운드 시작에 고른 값(self.floor)을 쓴다."""
    from types import SimpleNamespace
    from hra.plan_bot import PlanPolicy
    saved = PlanPolicy.macro
    try:
        from meta.inversion.probe_level import level_macro
    finally:
        PlanPolicy.macro = saved  # 탐침 모듈은 읽힐 때 PlanPolicy.macro를 바꾼다. 다른 검사에 번지지 않게 되돌린다
    plans = iter([(8, 0, False), (9, 0, False)])
    seat = SimpleNamespace(target=7, floor=50, macro_plan=lambda player, game_round: next(plans))
    p = SimpleNamespace(level=7, gold=60)
    assert level_macro(seat, p, 10) == '1'  # 규칙 목표 8까지 경험치(계획기의 목표 7은 안 쓴다)
    p.level = 8
    assert level_macro(seat, p, 10) == '2'  # 남길 골드는 계획기의 50: 52 이상이면 리롤
    p.gold = 51
    assert level_macro(seat, p, 10) == '0'  # 규칙의 0이 아니라 계획기의 50을 지키고, 규칙을 다시 묻지 않는다
    seat.floor = None
    assert level_macro(seat, p, 11) == '1'  # 새 라운드: 규칙의 새 목표 9
    p.level = 9
    assert level_macro(seat, p, 11) == '0'  # 계획기가 리롤 안 함을 골랐으면 리롤하지 않는다


def gold_probe_takes_net_level_and_rule_floor_cell_test():
    """반대 순서 탐침(meta/inversion/probe_gold.py): 레벨은 계획기가 라운드 시작에 고른 목표(self.target)를 쓰고, 남길 골드만
    계획 틀 탐침과 같은 식으로 규칙의 남길 골드를 계획 칸에 넣어 그 라운드 첫 판단을 지킨다."""
    from types import SimpleNamespace
    from hra.plan_bot import PlanPolicy
    saved = PlanPolicy.macro
    try:
        from meta.inversion.probe_gold import gold_macro
    finally:
        PlanPolicy.macro = saved  # 탐침 모듈은 읽힐 때 PlanPolicy.macro를 바꾼다. 다른 검사에 번지지 않게 되돌린다
    plans = iter([(9, 0, False), (8, None, False)])
    seat = SimpleNamespace(target=8, floor=50, macro_plan=lambda player, game_round: next(plans))
    p = SimpleNamespace(level=7, gold=60)
    assert gold_macro(seat, p, 10) == '1'  # 계획기의 목표 8까지 경험치
    p.level = 8
    assert gold_macro(seat, p, 10) == '2'  # 규칙 목표 9가 아니라 계획기의 8에서 멈추고, 남길 골드는 규칙의 0: 2 이상이면 리롤
    p.gold = 10
    assert gold_macro(seat, p, 10) == '2'  # 계획기의 50이 아니라 규칙의 0을 지키고, 규칙을 다시 묻지 않는다
    p.gold = 60
    assert gold_macro(seat, p, 11) == '0'  # 새 라운드: 규칙이 리롤 안 함을 골랐으면 계획기의 50이 있어도 리롤하지 않는다
    seat.target = 9
    assert gold_macro(seat, p, 11) == '1'  # 레벨은 계속 계획기의 목표를 따른다


def early_probe_takes_rule_level_cell_only_before_4_1_test():
    """레벨 손해 단계 가르기 탐침(meta/inversion/probe_early.py): 4-1(라운드 15) 전에는 레벨만 탐침과 같고(규칙의 목표 레벨을
    계획 칸에 넣어 그 라운드 첫 판단을 지키고, 남길 골드는 계획기의 값), 4-1부터는 본래처럼 계획기의 목표 레벨과 남길 골드를 쓴다."""
    from types import SimpleNamespace
    from hra.plan_bot import PlanPolicy
    saved = PlanPolicy.macro
    try:
        from meta.inversion.probe_early import LATE_ROUND, early_macro
    finally:
        PlanPolicy.macro = saved
    assert LATE_ROUND == 15  # 4-1(2-1이 3, 5-1이 21)
    plans = iter([(8, 0, False)])
    seat = SimpleNamespace(target=7, floor=50, macro_plan=lambda player, game_round: next(plans))
    p = SimpleNamespace(level=7, gold=60)
    assert early_macro(seat, p, 14) == '1'  # 3-7: 계획기의 목표 7이 아니라 규칙 목표 8까지 경험치
    p.level = 8
    assert early_macro(seat, p, 14) == '2'  # 남길 골드는 계획기의 50: 52 이상이면 리롤
    p.level = 7
    assert early_macro(seat, p, 15) == '2'  # 4-1: 계획기의 목표 7이라 경험치를 안 사고, 규칙을 다시 묻지 않는다
    seat.target = 8
    assert early_macro(seat, p, 15) == '1'  # 4-1부터는 계획기의 목표를 따른다


def late_probe_takes_rule_cells_only_from_4_1_test():
    """기초의 남은 학습 몫 단계 가르기 탐침(meta/inversion/probe_late.py): 4-1(라운드 15) 전에는 본래처럼 계획기의 목표 레벨과 남길
    골드를 쓰고, 4-1부터는 틀 탐침과 같다(규칙의 목표 레벨·남길 골드를 계획 칸에 넣어 그 라운드 첫 판단을 지킨다)."""
    from types import SimpleNamespace
    from hra.plan_bot import PlanPolicy
    saved = PlanPolicy.macro
    try:
        from meta.inversion.probe_late import LATE_ROUND, late_macro
    finally:
        PlanPolicy.macro = saved
    assert LATE_ROUND == 15  # 4-1(2-1이 3, 5-1이 21)
    plans = iter([(8, 0, False)])
    seat = SimpleNamespace(target=7, floor=50, macro_plan=lambda player, game_round: next(plans))
    p = SimpleNamespace(level=7, gold=60)
    assert late_macro(seat, p, 14) == '2'  # 3-7: 규칙 목표 8이 아니라 계획기의 목표 7이라 경험치를 안 사고, 규칙을 묻지 않는다
    seat.target = 8
    assert late_macro(seat, p, 14) == '1'  # 4-1 전에는 계획기의 목표를 따른다
    seat.target = 7
    assert late_macro(seat, p, 15) == '1'  # 4-1: 계획기의 목표 7이 아니라 규칙 목표 8까지 경험치
    p.level, p.gold = 8, 10
    assert late_macro(seat, p, 15) == '2'  # 계획기의 50이 아니라 규칙의 남길 골드 0을 지키고, 규칙을 다시 묻지 않는다


def rule_probe_seats_rule_bots_in_ai_seats_test():
    """대조 탐침(meta/inversion/probe_rule.py): probe_heads와 같은 판을 돌리되 AI 자리에도 규칙 기록기('record')를 앉힌다. 자리
    뽑기만으로 생기는 등수 차를 재는 대조 실행이다."""
    import sys
    from meta.inversion.probe_rule import rule_planner
    heads = sys.modules['probe_heads']  # 탐침 모듈은 같은 폴더의 probe_heads를 이 이름으로 읽는다
    assert rule_planner('없는 신경망.pt', ()) == 'record'  # 신경망을 읽지 않는다
    assert heads.planner_for is rule_planner  # 판을 돌리는 쪽이 이 계획기를 쓴다(다른 검사는 planner_for를 쓰지 않는다)


def environment_names_the_action_cap_and_textbook_test():
    """기록에 적는 환경(hra/plan_bot.environment): 시뮬레이터의 한 라운드 행동 상한과 교과서 손잡이. 둘 다 환경 변수로 정해져 모듈을
    읽을 때 굳으므로 새 프로세스에서 본다. 탐침·따라 하기 자료·학습 곡선이 이 값을 적고, 판정 스크립트가 서로 같은지 본다."""
    import json
    import os
    import subprocess
    import sys
    code = 'import json; from hra.plan_bot import environment; print(json.dumps(environment()))'

    def run(**extra):
        env = {k: v for k, v in os.environ.items() if k not in ('TEXTBOOK', 'ACTIONS_PER_TURN')}
        out = subprocess.run([sys.executable, '-c', code], env={**env, **extra}, capture_output=True, text=True, check=True).stdout
        return json.loads(out.splitlines()[-1])
    assert run() == {'actions_per_turn': 15, 'textbook': {'spend': None, 'lose_5': False}}
    assert run(TEXTBOOK='era', ACTIONS_PER_TURN='30') == {'actions_per_turn': 30, 'textbook': {'spend': 'era', 'lose_5': False}}

if __name__ == '__main__':
    import sys
    for name in sys.argv[1:] or [n for n in list(globals()) if n.endswith('_test')]:
        globals()[name]()
        print('PASS', name)
