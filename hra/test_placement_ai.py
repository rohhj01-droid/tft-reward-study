"""
배치 AI 검사(hra/placement_ai.py). 마지막 검사는 싸움을 실제로 돌린다(3초쯤).

실행: python -m hra.test_placement_ai
"""
import random

from hra.placement_ai import candidates, choose, gain, human_rows

BOARD = {'a': (3, 3), 'b': (2, 3), 'c': (4, 3), 'd': (0, 0), 'e': (1, 0), 'f': (6, 0), 'g': (5, 1), 'h': (3, 2)}
NAMES = dict(a='garen', b='sett', c='jax', d='ashe', e='jinx', f='vayne', g='zilean', h='elise')
ANY = {u: {0, 1, 2, 3} for u in BOARD}


def candidates_only_move_units_test():
    """후보마다 유닛은 그대로이고 자리만 다르다. 판 밖이거나 겹친 자리가 없고, 같은 배치는 한 번만 나온다. 지금 배치와 그 좌우를 뒤집은
    배치는 늘 들어 있다."""
    for seed in range(20):
        found = candidates(BOARD, ANY, 60, random.Random(seed))
        assert len(found) == 60 and found[0] == BOARD and {u: (6 - x, y) for u, (x, y) in BOARD.items()} in found
        assert len({tuple(sorted(c.items())) for c in found}) == 60
        for c in found:
            assert set(c) == set(BOARD) and len(set(c.values())) == len(BOARD)
            assert all(0 <= x < 7 and 0 <= y < 4 for x, y in c.values())


def a_full_board_still_has_candidates_test():
    """빈칸이 거의 없거나 유닛이 하나뿐이어도 후보를 만들고, 만들 수 있는 것보다 많이 달라고 해도 멈춘다."""
    full = {i: (i % 7, i // 7) for i in range(28)}
    assert len(candidates(full, {i: {0, 1, 2, 3} for i in full}, 30, random.Random(0))) == 30
    alone = candidates({'a': (3, 0)}, {'a': {0}}, 30, random.Random(0))
    assert sorted(c['a'] for c in alone) == [(x, 0) for x in range(7)]


def units_stay_in_the_rows_people_use_test():
    """사람이 놓는 틀(human_rows): 유닛은 사람이 그 챔피언을 세우는 줄이나 지금 선 줄에만 선다. 애쉬는 맨 뒷줄에만, 가렌은 뒤에서
    둘째 줄만 빼고, 파이크는 네 줄 모두에 세운다(영상의 배치 690개)."""
    assert human_rows({'x': 'ashe', 'y': 'garen', 'z': 'pyke'}, {'x': (0, 0), 'y': (3, 3), 'z': (3, 1)}) == {
        'x': {0}, 'y': {0, 2, 3}, 'z': {0, 1, 2, 3}}
    assert human_rows({'x': 'ashe'}, {'x': (0, 2)}) == {'x': {0, 2}}
    rows = human_rows(NAMES, BOARD)
    for seed in range(20):
        assert all(y in rows[u] for c in candidates(BOARD, rows, 60, random.Random(seed)) for u, (_, y) in c.items())


def same_seed_same_answer_and_never_more_fights_than_asked_test():
    """같은 씨앗이면 같은 배치를 고르고, 미리 싸워 보는 횟수는 시킨 만큼을 안 넘는다. 재는 쪽은 고를 때 쓴 난수를 안 쓴다."""
    used = []

    def play(at, seed):
        used.append(seed)
        return float(random.Random(f'{sorted(at.items())}{seed}').random() < .5)
    for runs in (40, 100, 300, 1000):
        used.clear()
        first = choose(BOARD, ANY, play, runs, 7)
        assert .8 * runs <= len(used) <= runs, (runs, len(used))
        chosen = set(used)
        used.clear()
        assert choose(BOARD, ANY, play, runs, 7) == first
        used.clear()
        gain(BOARD, first, play, 50)
        assert not chosen & set(used)


def the_ruler_reads_zero_when_placement_does_nothing_test():
    """싸움이 동전 던지기라면 고른 배치의 이득은 0이다. 고를 때 쓴 난수로 다시 재면 이득이 있는 것처럼 보인다(운이 좋은 배치를
    골랐으므로). 재는 난수를 따로 두는 까닭이다."""
    fresh, reused = [], []
    for k in range(150):
        seen = {}

        def play(at, seed):
            at = tuple(sorted(at.items()))
            won = float(random.Random(f'{k}{at}{seed}').random() < .5)
            seen.setdefault(at, []).append(won)
            return won
        best = choose(BOARD, ANY, play, 100, k)
        reused.append(sum(seen[tuple(sorted(best.items()))]) / len(seen[tuple(sorted(best.items()))]) - .5)
        fresh.append(gain(BOARD, best, play, 50))
    assert abs(sum(fresh) / 150) < .03, sum(fresh) / 150  # 표준오차 .008
    assert sum(reused) / 150 > .1, sum(reused) / 150


def it_finds_the_placement_that_wins_test():
    """이기는 몫이 「a와 b가 떨어진 칸 수」로 정해지면(한 칸이면 .22, 여섯 칸이면 .82) 둘을 멀리 떼어 놓는다."""
    def play(at, seed):
        return float(random.Random(f'{sorted(at.items())}{seed}').random() < .1 + .12 * abs(at['a'][0] - at['b'][0]))
    apart = [abs(c['a'][0] - c['b'][0]) for c in (choose(BOARD, ANY, play, 1000, seed) for seed in range(5))]
    assert sum(apart) / 5 >= 4, apart


def fight(ours, theirs, at, far, seed):
    """작은 보드의 싸움 한 번: 이기면 1, 비기면 .5, 지면 0. 유닛은 (이름, 별), 자리는 제 보드의 칸이다."""
    from analysis import battle
    from Simulator import champion, config
    random.seed(seed)
    battle.POSITIONS.update(ours=lambda units: at, theirs=lambda units: far)
    base = battle.pool()
    a, b = (battle.build_player(base, i, battle.to_units([dict(name=n, stars=s) for n, s in side]), place)
            for i, (side, place) in enumerate(((ours, 'ours'), (theirs, 'theirs'))))
    a.opponent, b.opponent = b, a
    config.WARLORD_WINS.update(blue=0, red=0)
    return {1: 1., 2: 0., 0: .5}[champion.run(champion.champion, a, b, 0)[0]]


def the_exile_is_left_alone_test():
    """추방자는 옆 칸에 같은 편이 없어야 보호막을 받는다(audit/placement_rules.md T1, 글과 같다). 야스오 옆에 리산드라가 붙어 있으면
    잭스에게 거의 지고, 떨어지면 이긴다(가능한 배치를 다 돌리면 붙은 것 .12, 떨어진 것 .75). 고른 배치에서 둘은 떨어져 있다."""
    from Simulator import field
    start = {'yasuo': (3, 3), 'lissandra': (2, 3)}

    def play(at, seed):
        return fight((('yasuo', 2), ('lissandra', 1)), (('jax', 2),), (at['yasuo'], at['lissandra']), ((3, 3),), seed)
    best = choose(start, {u: {0, 1, 2, 3} for u in start}, play, 100)
    (x, y), (a, b) = best['yasuo'], best['lissandra']
    assert field.distance({'x': x, 'y': y}, {'x': a, 'y': b}, False) > 1, best
    assert gain(start, best, play, 20) > .5  # 200번이면 +.9쯤. 20번은 흔들려서 .75도 나온다


if __name__ == '__main__':
    for name in [n for n in list(globals()) if n.endswith('_test')]:
        globals()[name]()
        print('PASS', name)
