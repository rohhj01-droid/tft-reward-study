"""hra/chosen_ai.py 검사(audit/fidelity.md 38절). 실행: python -m hra.test_chosen_ai"""
import glob
import os
import random
import tempfile

import numpy as np
import torch

from meta.test_human_bot import SHOOTERS4, full_board
from meta.test_lobby import OPEN, SHARPSHOOTERS, deck_player

ARM = 'nodup+free+low8+chosen+trade+reach9+five+keep4+fit+cheap+lowgold'


def features_add_five_chosen_cells_to_the_plan_state_test():
    """상태는 계획 AI의 153칸에 다섯 칸을 더한다: 선택받은 자를 들었나, 그 코스트 ÷ 5, 덱 유닛의 것인가, 아이템 받는 유닛의 것인가,
    지금 상점의 덱 밖 선택받은 자 가운데 가장 비싼 것의 코스트 ÷ 5."""
    from hra.chosen_ai import SIZE, seat
    from hra.plan_state import STATE_SIZE, state
    p = deck_player(['jhin', 'vayne', 'nidalee'])
    u = next(u for row in p.board for u in row if u and u.name == 'vayne')
    u.chosen = p.chosen = 'sharpshooter'
    pol = seat(ARM)(p.default_agent, None, [], random.Random(0))
    pol.set_board(SHARPSHOOTERS)
    x = pol.features(p, ['irelia_enlightened_c', 'vayne', 'garen', 'katarina_warlord_c', 'fiora'], 21)
    assert x.shape == (SIZE,) and SIZE == STATE_SIZE + 5
    assert np.allclose(x[:STATE_SIZE], state(p, [], SHARPSHOOTERS, 21, 21))  # 덱을 고른 뒤 21라운드(처음부터 들었다)
    assert np.allclose(x[STATE_SIZE:], [1, 0.2, 1, 0, 0.6])  # 베인(1코스트, 덱 유닛, 아이템 받지 않음), 상점의 덱 밖 3코스트(이렐리아·카타리나)
    u.name, u.chosen = 'jhin', 'sharpshooter'
    assert np.allclose(pol.features(p, ['fiora'] * 5, 21)[STATE_SIZE:], [1, 0.8, 1, 1, 0])  # 진은 아이템 받는 유닛이다
    u.chosen = p.chosen = False
    assert np.allclose(pol.features(p, ['jinx_fortune_c'] * 5, 21)[STATE_SIZE:], [0, 0, 0, 0, 0])  # 덱 유닛의 것은 마지막 칸에 안 센다


def waiting_skips_off_deck_chosen_only_on_level_eight_normal_decks_test():
    """「기다린다」(0)면 보통 덱이 레벨 8일 때 덱 밖 선택받은 자를 사지 않는다. 사람 봇의 사기와 빈자리 채우기 둘 다다. 덱 유닛의 것은
    산다. 「지금 산다」(1)와 레벨 9는 규칙 그대로다."""
    from hra.chosen_ai import seat

    def policy(wait):  # 가짜 플레이어라 교과서 손잡이가 적은 팔을 쓴다(36절 검사와 같은 손잡이)
        pol = seat('chosen+trade+fit+cheap')(None, None, [], random.Random(0))
        pol.set_board(SHARPSHOOTERS)
        pol.mode, pol.last_round, pol.wait = 'win', 21, wait
        return pol

    def player(level=8):
        p = full_board(SHOOTERS4, bench_names=())
        p.health, p.gold, p.level = 30, 30, level
        return p

    def shop(unit):
        return ['fiora', unit, 'fiora', 'fiora', 'fiora']
    assert policy(False).buy(player(), shop('irelia_enlightened_c'), OPEN) == '3_1'  # 지금 산다: 21절 규칙대로 덱 밖 3코스트를 든다
    assert policy(True).buy(player(), shop('irelia_enlightened_c'), OPEN) is None  # 기다린다
    assert policy(True).buy(player(), shop('jinx_fortune_c'), OPEN) == '3_1'  # 덱 유닛의 것은 산다
    assert policy(True).buy(player(9), shop('irelia_enlightened_c'), OPEN) == '3_1'  # 레벨 9는 규칙 그대로
    r = deck_player(SHOOTERS4, [], gold=30)
    r.level, r.health, r.max_units = 8, 30, 5  # 빈자리 하나, 빈 벤치: 기본 봇 규칙(빈자리 채우기)이 상점 앞 칸부터 산다
    for wait, want in ((True, '3_1'), (False, '3_0')):
        pol = seat(ARM)(r.default_agent, SHARPSHOOTERS, [], random.Random(0))
        pol.wait, pol.asked = wait, 21  # 이 라운드는 이미 골랐다
        assert pol(r, ['irelia_enlightened_c', 'fiora', 'fiora', 'fiora', 'fiora'], 21, OPEN) == want


def choose_takes_the_larger_weighted_value_among_allowed_choices_test():
    """고르기는 보상 갈래 값을 가중합(등수 1, 체력 1, 이자·시너지·유닛 수 0.3, 보드 세기 0)해서 가리지 않은 쪽 가운데 큰 것이다."""
    from hra.chosen_ai import ChoiceNet, SIZE, choose
    net = ChoiceNet()
    with torch.no_grad():
        for p in net.parameters():
            p.zero_()
        net.body[-1].bias.view(-1, 2)[0] = torch.tensor([1.0, 0.0])  # 등수 갈래: 기다린다 1
        net.body[-1].bias.view(-1, 2)[1] = torch.tensor([0.0, 0.5])  # 체력 갈래: 지금 산다 0.5
        net.body[-1].bias.view(-1, 2)[5] = torch.tensor([0.0, 9.0])  # 보드 세기 갈래는 가중치 0
    s = np.zeros(SIZE, np.float32)
    assert choose(net, s, np.array([True, True])) == 0
    assert choose(net, s, np.array([False, True])) == 1


def fit_learns_the_choice_with_the_better_place_test():
    """모은 경험으로 배우면 등수 보상이 큰 고르기를 고른다(끝 경험 둘: 기다리면 8등, 지금 사면 1등). 가린 칸은 고르지 않는다."""
    from hra.chosen_ai import SIZE, choose, fit
    n = 512
    rng = np.random.default_rng(0)
    s = rng.random((n, SIZE), dtype=np.float32)
    a = np.arange(n) % 2
    r = np.zeros((n, 6), np.float32)
    r[:, 0] = np.where(a == 1, 1.0, -1.0)
    arrays = {'s': s, 'm': np.ones((n, 2), bool), 'a': a, 'r': r, 's2': np.zeros((n, SIZE), np.float32),
              'd': np.ones(n, np.float32), 'm2': np.ones((n, 2), bool)}
    net, losses = fit(arrays, updates=300, seed=0)
    assert losses[-1] < losses[0]
    assert all(choose(net, s[i], np.array([True, True])) == 1 for i in range(20))


def collect_plays_games_writes_chunks_and_skips_finished_chunks_test():
    """collect: 여덟 자리 모두 무작위로 고르는 판을 돌려 경험을 판 묶음 파일에 적는다. 레벨 8 전에는 고르지 않고, 「기다린다」는 보통 덱이
    레벨 8일 때만 가리지 않는다. 다시 부르면 끝난 묶음은 건너뛴다. 신경망을 주면(spend_lesson --net) 수업 자리는 신경망으로 고르고 고른
    기록을 남긴다."""
    from hra.chosen_ai import SIZE, ChoiceNet, collect, save
    from hra.spend_lesson import lesson_game
    with tempfile.TemporaryDirectory() as d:
        collect(ARM, games=2, jobs=1, seed0=990200, out=d, chunk=1)
        files = sorted(glob.glob(os.path.join(d, 'chunk_*.npz')))
        assert len(files) == 2
        with np.load(files[0]) as f:  # 열어 둔 채면 Windows에서 임시 폴더를 못 지운다
            z = {k: f[k] for k in ('s', 'm', 'a', 'd')}
        assert z['s'].shape[1] == SIZE and z['m'].shape[1] == 2 and len(z['a']) == len(z['s']) > 0
        assert all(z['a'][~z['m'][:, 0]] == 1)  # 「기다린다」를 가린 판단은 늘 「지금 산다」
        assert z['m'][:, 0].any() and z['d'].sum() >= 1
        assert (z['s'][:, 3] * 9 >= 8 - 1e-6).all()  # 레벨 8 전에는 고르지 않는다(상태 4번째 칸 = 레벨 ÷ 9)
        stamp = [os.path.getmtime(f) for f in files]
        collect(ARM, games=2, jobs=1, seed0=990200, out=d, chunk=1)
        assert [os.path.getmtime(f) for f in files] == stamp
        path = os.path.join(d, 'net.pt')
        save(ChoiceNet(), path, seed=0)
        seed, rows, err = lesson_game((990201, ARM, False, path))
        assert err is None and sum('choices' in r for r in rows) == 4
        for r in rows:
            for c in r.get('choices', []):
                assert c[1] >= 8 and c[-1] in (0, 1) and (c[-2] or c[-1] == 1)
        seed, rows, err = lesson_game((990201, ARM))
        assert err is None and not any('choices' in r for r in rows)


def spend_lesson_command_line_gives_the_net_seats_their_records_test():
    """명령줄(python -m hra.spend_lesson --net)로 돌려도 수업 자리 넷이 신경망 자리이고 고른 기록이 남는다. 그렇게 돌리면 일꾼은 이 도구를
    __main__의 사본으로 읽으므로, 신경망 자리가 다른 사본의 수업 자리 목록에 들어가면 자리 기록이 어긋난다."""
    import json
    import subprocess
    import sys
    from hra.chosen_ai import ChoiceNet, save
    with tempfile.TemporaryDirectory() as d:
        path, out = os.path.join(d, 'net.pt'), os.path.join(d, 'b.json')
        save(ChoiceNet(), path, seed=0)
        subprocess.run([sys.executable, '-m', 'hra.spend_lesson', '--arm', ARM, '--net', path, '--games', '1', '--jobs', '1',
                        '--seed0', '990201', '--out', out], check=True, capture_output=True)
        rows = json.load(open(out, encoding='utf-8'))['rows'][0]
        assert len(rows) == 8 and sum(r['lesson'] for r in rows) == 4
        assert all(('choices' in r) == r['lesson'] for r in rows)


if __name__ == '__main__':
    for name, test in list(globals().items()):
        if name.endswith('_test'):
            test()
            print('PASS', name)
