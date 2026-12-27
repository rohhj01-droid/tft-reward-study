"""
사람 봇(meta/human_bot.py) 검사.

실행: python -m meta.test_human_bot
"""
import random
from types import SimpleNamespace as Unit

from Simulator.item_stats import item_builds
from meta.test_lobby import OPEN, SHARPSHOOTERS, deck_player

FULL = [[1] * 37 for _ in range(60)]  # 상점·아이템을 모두 허락하는 마스크(mask[47 + i][0], mask[37 + 칸][유닛 칸])


def attach_human_takes_over_from_round_one_test():
    """사람 봇은 1라운드부터 정책을 맡는다(덱 봇은 11라운드까지 기본 봇이었다)."""
    from meta.human_bot import attach_human
    p = deck_player(['jhin'])
    policy = attach_human(p, [], random.Random(0), board=SHARPSHOOTERS)
    assert p.default_policy(1, ['garen', 'vayne', 'garen', 'garen', 'garen'], OPEN) == '3_1'
    assert policy.choose_decks is False and policy.switches == 0


def human_bot_puts_ranged_carry_in_back_corner_test():
    """자리 맞추기는 구석 배치다(analysis.battle.corner_positions): 원거리는 뒷줄 구석부터 아이템 많은 순, 근접은 앞줄
    가운데부터. 자리가 맞으면 아무것도 하지 않는다."""
    from Simulator.utils import x_y_to_1d_coord
    from meta.human_bot import attach_human
    p = deck_player(['garen', 'jinx'])  # 가렌 (0, 0), 징크스 (1, 0)
    policy = attach_human(p, [], random.Random(0), board=SHARPSHOOTERS)
    assert policy.reposition(p, 12) == f'5_{x_y_to_1d_coord(0, 0)}_{x_y_to_1d_coord(3, 3)}'  # 근접은 앞줄 가운데로
    p = deck_player(['jinx'])  # 원거리 하나가 이미 뒷줄 구석 (0, 0)
    policy = attach_human(p, [], random.Random(0), board=SHARPSHOOTERS)
    assert policy.reposition(p, 12) is None


def reposition_does_not_swap_equal_units_test():
    """이름·별·아이템 수가 같은 유닛끼리는 자리를 맞바꾸지 않고, 이름·별이 같으면 아이템이 많은 쪽이 앞 순서다. 예전에는
    둘의 순서가 보드 칸 순서로 정해져서, 맞바꾸면 순서가 뒤집혀 같은 맞바꾸기를 라운드마다 8번까지 되풀이했다(최종 검토:
    3판 628 플레이어-라운드에 211번). 근접 첫 자리는 (3, 3), 둘째는 (2, 3)이고 칸은 (2, 3)부터 센다."""
    from meta.human_bot import HumanPolicy
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    p = item_player([], [])
    p.board[3][3], p.board[2][3] = plain(['garen', 'garen'])
    assert policy.reposition(p, 12) is None
    p.board[3][3].items = ['bf_sword']  # 아이템이 많은 가렌이 첫 자리에 있다
    assert policy.reposition(p, 13) is None


def item_player(board_units, item_bench, bench_units=()):
    """보드 x칸 0줄에 유닛을 놓은 가짜 플레이어. x번째 유닛의 칸 번호는 4x다."""
    board = [[None] * 4 for _ in range(7)]
    for x, u in enumerate(board_units):
        board[x][0] = u
    return Unit(board=board, bench=list(bench_units) + [None] * (9 - len(bench_units)),
                item_bench=list(item_bench) + [None] * (10 - len(item_bench)))


GA = item_builds['guardian_angel']
NO_TANK_DECK = {'name': 'x', 'tier': 'B', 'slow': False, 'units': ['jhin', 'vayne'], 'items': {'jhin': ['infinity_edge']}}


def builds_carry_item_on_carrier_test():
    """목표 덱 추천 아이템의 두 조각이 다 있으면 캐리에게 첫 조각을 올린다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='jhin', stars=2, items=[]), Unit(name='garen', stars=1, items=[])], [GA[1], GA[0]])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) == '6_0_1'


def uses_champion_duplicator_on_one_star_carry_test():
    """아이템 칸의 복제기는 1성인 덱 캐리에게 쓴다(사본이 둘이면 그쪽 먼저, 같으면 비싼 쪽). 1성 캐리가 없으면 1성인 덱 유닛 중 비싼
    쪽(5코스트)에게 쓰고, 그것도 없거나 벤치가 꽉 찼으면 들고 있는다. 2026-10-28 진단(200판): 1등 보드 60%가 복제기를 안 쓴 채
    끝났고, 황혼 자리의 88%는 1성 4코스트를 들고 있었다."""
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')  # 캐리 진(4코스트)·리븐(4코스트)
    one = lambda name: Unit(name=name, stars=1, items=[], chosen=False)
    p = item_player([one('jhin'), one('riven')], ['champion_duplicator'], bench_units=[one('riven')])
    assert item_action(p, dusks, 'win', 20, FULL) == '6_4_0'  # 리븐은 사본이 둘이라 복제기 하나로 2성
    p = item_player([one('jhin'), Unit(name='riven', stars=2, items=[], chosen=False)], ['champion_duplicator'])
    assert item_action(p, dusks, 'win', 20, FULL) == '6_0_0'  # 1성 캐리는 진뿐
    p = item_player([Unit(name='jhin', stars=2, items=[], chosen=False), one('zilean')], ['champion_duplicator'])
    assert item_action(p, dusks, 'win', 20, FULL) == '6_4_0'  # 1성 캐리가 없으면 1성 5코스트
    p = item_player([one('jhin')], ['champion_duplicator'], bench_units=plain(['garen'] * 9))
    assert item_action(p, dusks, 'win', 20, FULL) is None  # 벤치가 꽉 차면 사본을 못 만든다

def finishes_started_item_test():
    """조각 하나를 든 유닛이 있고 합칠 조각이 아이템 칸에 있으면 마저 올린다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='jhin', stars=2, items=[GA[0]])], [GA[1]])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) == '6_0_0'


def carry_item_goes_to_holder_when_carrier_absent_test():
    """캐리가 없으면 보드의 덱 밖 유닛 중 별이 가장 높은 유닛(맡아 둘 유닛)에게 만든다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='vayne', stars=1, items=[]), Unit(name='garen', stars=2, items=[])], [GA[0], GA[1]])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) == '6_4_0'


def holds_components_without_holder_test():
    """캐리도 맡아 둘 유닛(덱 밖 유닛)도 없고 조각이 4개 이하면 들고 있는다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='vayne', stars=1, items=[]), Unit(name='teemo', stars=1, items=[])], [GA[0], GA[1]])
    assert item_action(p, SHARPSHOOTERS, 'lose', 12, FULL) is None


def gives_completed_item_to_carrier_test():
    """아이템 칸의 완성 아이템(맡긴 유닛을 팔아 돌아온 것)은 캐리에게 준다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='garen', stars=2, items=[]), Unit(name='jhin', stars=2, items=[])], ['infinity_edge'])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) == '6_4_0'


def win_mode_slams_defensive_item_on_one_cost_frontliner_test():
    """연승형은 2~3단계에 앞줄 유닛이면 1코스트 2성에게도 방어 아이템을 만든다(유저 제안)."""
    from meta.human_items import item_action
    p = item_player([Unit(name='garen', stars=2, items=[])], list(item_builds['sunfire_cape']))
    assert item_action(p, NO_TANK_DECK, 'win', 5, FULL) == '6_0_0'


def lose_mode_holds_defensive_components_test():
    """연패형은 방어 아이템을 미리 만들지 않는다(조각 4개 이하)."""
    from meta.human_items import item_action
    p = item_player([Unit(name='garen', stars=2, items=[])], list(item_builds['sunfire_cape']))
    assert item_action(p, NO_TANK_DECK, 'lose', 5, FULL) is None


def builds_something_with_more_than_four_components_test():
    """조각이 5개 이상이면 연패형이어도 하나를 만든다. 덱 아이템(무한의 대검)도 방어 아이템도 안 되는 조각들이라
    4번 규칙(아무 완성 아이템)을 탄다."""
    from meta.human_items import item_action
    comps = ['bf_sword', 'recurve_bow', 'needlessly_large_rod', 'tear_of_the_goddess', 'giants_belt']
    p = item_player([Unit(name='garen', stars=2, items=[])], comps)
    assert item_action(p, NO_TANK_DECK, 'lose', 12, FULL).startswith('6_0_')


def slams_leftover_components_from_stage_four_test():
    """4단계(4-1)부터는 남는 조각을 들고 있지 않고 짝이 맞으면 바로 완성 아이템으로 만든다(1단계 측정 뒤 유저 결정,
    2026-10-09). 3단계까지는 4개까지 들고 있는다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='garen', stars=2, items=[])], ['bf_sword', 'needlessly_large_rod'])
    assert item_action(p, NO_TANK_DECK, 'lose', 15, FULL).startswith('6_0_')
    assert item_action(p, NO_TANK_DECK, 'lose', 12, FULL) is None


def leftover_items_go_to_carrier_test():
    """남는 조각으로 만든 아이템(덱 아이템도 방어 아이템도 아닌 것)은 캐리에게 준다(설계 5절 3번 「캐리나 맡아 둘 유닛에게」).
    별이 더 높은 덱 밖 유닛이 있어도 보드의 캐리가 먼저다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='garen', stars=2, items=[]), Unit(name='jhin', stars=1, items=[])],
                    ['bf_sword', 'needlessly_large_rod'])
    assert item_action(p, SHARPSHOOTERS, 'lose', 15, FULL).startswith('6_4_')


def does_not_start_item_on_unit_holding_component_test():
    """조각을 든 유닛에는 새로 만들지 않는다. 캐리가 주걱 하나를 들고 있으면 맡아 둘 유닛에게 만든다."""
    from meta.human_items import item_action
    p = item_player([Unit(name='jhin', stars=2, items=['spatula']), Unit(name='garen', stars=1, items=[])], [GA[0], GA[1]])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) == '6_4_0'


def ignores_consumables_test():
    """아이템 칸이 소모품으로만 차 있으면 아무것도 하지 않는다(Review Focus)."""
    from meta.human_items import item_action
    p = item_player([Unit(name='jhin', stars=2, items=[])], ['champion_duplicator'] * 10)
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) is None


def gives_item_to_higher_star_copy_test():
    """캐리가 두 장(1성, 2성) 있으면 별이 높은 쪽에 준다(Review Focus)."""
    from meta.human_items import item_action
    p = item_player([Unit(name='jhin', stars=1, items=[]), Unit(name='jhin', stars=2, items=[])], ['infinity_edge'])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) == '6_4_0'


def never_gives_items_to_summons_test():
    """모래 병사 같은 소환물에는 아이템을 주지 않는다(Review Focus)."""
    from meta.human_items import item_action
    p = item_player([Unit(name='sandguard', stars=1, items=[])], ['infinity_edge'])
    assert item_action(p, SHARPSHOOTERS, 'win', 12, FULL) is None


def human_policy_places_items_before_leveling_test():
    """살 것도 바꿀 것도 없으면 레벨·리롤보다 아이템을 먼저 한다."""
    import Simulator.champion as cm
    from meta.human_bot import attach_human
    p = deck_player(['jhin'], gold=50)
    p.item_bench[0], p.item_bench[1] = GA[0], GA[1]
    attach_human(p, [], random.Random(0), board=SHARPSHOOTERS)
    assert p.default_policy(12, ['garen'] * 5, FULL) == f'6_{0}_0'


K = {'win_threshold': 2, 'lose_hp': 50, 'keep': 50, 'floor_41': 20, 'floor_45': 10, 'hp_low': 40, 'hp_all_in': 20}


def plan_follows_design_curves_test():
    """설계 3·4절의 레벨 곡선과 남길 골드. 칸: 2-1 = 3, 2-5 = 6, 3-1 = 9, 3-2 = 10, 4-1 = 15, 4-5 = 18, 5-1 = 21."""
    from meta.human_macro import plan
    cases = [
        ((3, 3, 90, 'win', False, None, False, False), (4, 50)),     # 연승형 2-1에 4, 넘는 몫은 리롤
        ((6, 4, 90, 'win', False, None, False, False), (5, 50)),     # 연승형 2-5에 5
        ((9, 5, 90, 'win', False, None, False, False), (6, 50)),     # 연승형 3-1에 6
        ((6, 4, 90, 'lose', False, None, False, False), (4, None)),  # 연패형은 모으기만
        ((12, 6, 60, 'lose', True, None, False, False), (6, 50)),    # 보드를 세운 다음 라운드부터는 다시 모은다
        ((15, 7, 60, 'win', False, None, False, False), (7, 20)),    # 4-1에 7, 안정이 아니면 그 라운드에 20까지
        ((16, 7, 60, 'win', False, None, False, False), (7, 50)),    # 4-1 다음 라운드는 안정이 아니어도 50을 지킨다
        ((15, 7, 60, 'win', False, None, False, True), (7, 50)),     # 안정이면 50을 지킨다
        ((18, 8, 60, 'win', False, None, False, False), (8, 10)),    # 4-5에 8, 안정이 아니면 그 라운드에 10까지
        ((19, 8, 60, 'win', False, None, False, False), (8, 50)),    # 4-5 다음 라운드도 50을 지킨다
        ((9, 5, 90, 'win', False, 5, False, False), (5, 50)),        # 느린 리롤(1코스트 캐리)은 5에 머문다
        ((15, 6, 60, 'win', False, 7, False, False), (7, None)),     # 3코스트 캐리는 7까지 올리고 그다음 리롤
        ((12, 6, 60, 'win', False, 6, True, False), (8, 50)),        # 캐리가 3성이면 8로
        ((16, 7, 35, 'win', False, None, False, True), (7, 10)),     # 4단계 체력 40 아래면 10까지
        ((16, 7, 15, 'win', False, None, False, True), (7, 0)),      # 20 아래면 다 쓴다
    ]
    for args, expected in cases:
        assert plan(*args, K) == expected, (args, plan(*args, K), expected)
    # 연패형이 보드를 세우는 라운드(3-2 또는 체력 50 아래가 된 라운드)에만 20까지 리롤한다
    assert plan(10, 4, 60, 'lose', True, None, False, False, K, rebuild_now=True) == (6, 20)


def plan_hp3_moves_the_stage_4_health_rule_to_stage_3_test():
    """손잡이 hp3: 4단계부터 걸던 체력 규칙(40 아래 10까지, 20 아래 다 씀)을 3단계(3-1, 칸 9)부터 건다. 끄면 3단계는 50을 지킨다."""
    from meta.human_macro import plan
    on = dict(K, hp3=True)
    assert plan(11, 6, 35, 'win', False, None, False, False, K) == (6, 50)     # 끄면 3-3에 체력 35여도 50을 지킨다
    assert plan(11, 6, 35, 'win', False, None, False, False, on) == (6, 10)    # 켜면 10까지
    assert plan(11, 6, 15, 'win', False, None, False, False, on) == (6, 0)     # 20 아래면 다 쓴다
    assert plan(11, 6, 40, 'win', False, None, False, False, on) == (6, 50)    # 40은 그대로
    assert plan(9, 6, 39, 'win', False, None, False, False, on) == (6, 10)     # 3-1부터
    assert plan(8, 5, 35, 'win', False, None, False, False, on) == (5, 50)     # 2단계는 그대로
    assert plan(12, 6, 35, 'lose', True, None, False, False, on) == (6, 10)    # 보드를 세운 연패형도
    assert plan(12, 6, 35, 'win', False, 6, False, False, on) == (6, 10)       # 느린 리롤 덱도(4단계와 같다)
    assert plan(16, 7, 35, 'win', False, None, False, True, on) == plan(16, 7, 35, 'win', False, None, False, True, K) == (7, 10)  # 4단계는 같다


def action_spends_in_order_test():
    """목표 레벨까지 경험치 → 5단계 레벨 8에서 안정이면 50 넘는 몫을 경험치(9로) → 남길 골드까지 리롤."""
    from meta.human_macro import action
    assert action(30, 6, 7, 20, False) == '1'
    assert action(60, 8, 8, 50, True) == '1'
    assert action(53, 8, 8, 50, True) == '2'
    assert action(21, 7, 7, 20, False) == '0'
    assert action(80, 9, 8, 50, True) == '2'


def early_mode_and_board_state_test():
    """초반 전략은 2-3에 첫 대전 성적으로 고른다(2연승 이상이면 연승형, 유저 결정 2026-10-09). 안정과 캐리 3성도 본다."""
    from meta.human_macro import carry3, early_mode, stable
    winning, mixed = item_player([], []), item_player([], [])
    winning.win_streak, mixed.win_streak = 2, 1
    assert early_mode(winning, K) == 'win' and early_mode(mixed, K) == 'lose'
    half = item_player([Unit(name='jhin', stars=1, items=[]), Unit(name='riven', stars=2, items=[])], [])
    both = item_player([Unit(name='jhin', stars=2, items=[]), Unit(name='riven', stars=2, items=[])], [])
    assert not stable(half, SHARPSHOOTERS) and stable(both, SHARPSHOOTERS)
    brawlers = {'name': 'b', 'tier': 'A', 'slow': False, 'units': ['ashe', 'sett'],
                'items': {'ashe': ['a', 'b', 'c'], 'sett': ['d', 'e', 'f']}}
    assert stable(item_player([Unit(name='ashe', stars=2, items=[]), Unit(name='sett', stars=1, items=[])], []), brawlers)
    ninja = {'name': 'n', 'tier': 'S', 'slow': True, 'units': ['zed', 'akali'],
             'items': {'zed': ['a', 'b', 'c'], 'akali': ['d', 'e', 'f']}}
    assert carry3(item_player([Unit(name='zed', stars=3, items=[])], []), ninja)
    assert not carry3(item_player([Unit(name='akali', stars=3, items=[])], []), ninja)


def update_mode_switches_and_rebuilds_test():
    """2-3에 전략을 정하고(그 전에는 정하지 않는다), 연승형이 2~3단계에 두 번 연달아 지면 연패형으로, 연패형은 3-2나
    체력 50 아래에서 보드를 세운다. 보드를 세운 라운드를 기억한다(그 라운드에만 리롤)."""
    from meta.human_bot import HumanPolicy
    p = item_player([Unit(name='garen', stars=2, items=[]), Unit(name='vayne', stars=2, items=[])], [])
    p.loss_streak, p.win_streak, p.health = 0, 2, 90
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    policy.update_mode(p, 4)
    assert policy.mode is None
    policy.update_mode(p, 5)
    assert policy.mode == 'win'
    p.loss_streak, p.win_streak = 2, 0
    policy.update_mode(p, 8)
    assert policy.mode == 'lose' and not policy.rebuilt
    policy.update_mode(p, 10)
    assert policy.rebuilt and policy.rebuilt_at == 10


def curve_table_splits_by_deck_style_test():
    """레벨 곡선은 덱 스타일별로도 낸다. 가이드 레벨은 보통 덱으로만 판정한다(유저 결정 2026-10-09).
    연패형 골드는 보드를 세우기 전인 3-2 시작 때도 본다."""
    from meta.play_stats import curve_table
    curve = [(16, 7, 30, 50, 'win', False), (16, 5, 60, 50, 'win', True)]
    assert [r['level'] for r in curve_table([curve], style=False)] == [7]
    assert [r['level'] for r in curve_table([curve], style=True)] == [5]
    assert [r['level'] for r in curve_table([curve])] == [6]
    assert curve_table([[(10, 4, 52, 60, 'lose', False)]], 'lose')[0]['when'] == '3-2 시작'


def transfer_sells_holder_of_carry_item_test():
    """캐리가 보드에 있고 자리가 있는데 덱 밖 유닛(보드나 벤치)이 그 캐리의 추천 아이템을 들고 있으면 그 유닛을 판다(유저
    결정 2026-10-09). 팔면 아이템이 아이템 칸으로 돌아오고 1번 규칙이 캐리에게 준다. 캐리 아이템이 아니거나 아이템 칸에
    자리가 모자라면 팔지 않는다(시뮬레이터는 자리가 모자라면 팔지 못한다). 캐리가 이미 든 고유 아이템은 못 받으니 그 때문에
    보드 유닛을 팔지는 않는다. 벤치 유닛은 판다(보드가 약해지지 않고 아이템이 돌아온다, audit/fidelity.md 48절)."""
    from meta.human_items import transfer_action
    holder = Unit(name='garen', stars=2, items=['guardian_angel'])
    p = item_player([Unit(name='jhin', stars=2, items=[]), holder], [])
    assert transfer_action(p, SHARPSHOOTERS) == '4_4'
    holder.items = ['warmogs_armor']
    assert transfer_action(p, SHARPSHOOTERS) is None
    holder.items = ['guardian_angel']
    p.item_bench = ['bf_sword'] * 10
    assert transfer_action(p, SHARPSHOOTERS) is None
    bench = item_player([Unit(name='jhin', stars=2, items=[])], [],
                        bench_units=[Unit(name='garen', stars=1, items=['infinity_edge'])])
    assert transfer_action(bench, SHARPSHOOTERS) == '4_28'
    holder.items, p.board[0][0].items, p.item_bench = ['infinity_edge'], ['infinity_edge', 'guardian_angel'], [None] * 10
    assert transfer_action(p, SHARPSHOOTERS) is None  # 무한의 대검은 한 유닛에 하나다
    bench.board[0][0].items = ['infinity_edge']
    assert transfer_action(bench, SHARPSHOOTERS) == '4_28'  # 벤치 유닛이면 판다
    holder.items = ['guardian_angel']
    assert transfer_action(p, SHARPSHOOTERS) == '4_4'  # 수호 천사는 둘도 들 수 있어 지금처럼 옮긴다


def unique_item_goes_to_the_carry_without_it_test():
    """캐리 둘이 같은 고유 아이템을 추천받으면(사냥꾼 덱의 킨드레드와 애쉬는 둘 다 무한의 대검) 별이 낮아도 아직 없는 캐리에게 준다.
    이미 든 캐리는 시뮬레이터가 거절한다(audit/fidelity.md 48절). 둘 다 들었으면 예전처럼 별이 높은 쪽이다."""
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    hunters = next(b for b in BOARDS if b['name'] == 'Chosen Hunters')
    kindred, ashe = Unit(name='kindred', stars=2, items=['infinity_edge']), Unit(name='ashe', stars=1, items=[])
    act = lambda items: item_action(item_player([kindred, ashe], items), hunters, 'win', 12, FULL)
    assert act(['infinity_edge']) == '6_4_0'
    assert act(['bf_sword', 'sparring_gloves']) == '6_4_0'  # 만들 때도 같다
    ashe.items = ['infinity_edge']
    assert act(['infinity_edge']) == '6_0_0'
    kindred.items, ashe.items = [], []
    assert act(['infinity_edge']) == '6_0_0'


def emblem_is_made_when_it_raises_a_trait_level_test():
    """주걱으로 특성 아이템 만들기(손잡이 emblem, audit/fidelity.md 49절). 지금 보드에서 그 하나로 특성 단계가 오르고 목표 덱의 유닛만 선
    보드에서도 그 하나로 단계가 오르면 만든다(둘째 조건은 아래 검사). 주걱을 먼저 올리고 다음 행동에 조각을 올린다. 받는 유닛은 그 특성이 없는
    보드 유닛 가운데 덱 유닛, 추천 아이템 자리를 막지 않는 유닛, 아이템이 많은 유닛 순서다. 황혼은 2, 4, 6명에서 오르고 황혼 덱의 캐리 진은
    추천 아이템이 둘이다."""
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    rod = ['spatula', 'needlessly_large_rod']
    act = lambda names, items, deck=dusks, knobs={'emblem': True}, held={}: item_action(
        item_player([Unit(name=n, stars=1, items=list(held.get(n, [])), chosen=False) for n in names], items), deck, 'win', 12, FULL, knobs)
    three = ['vayne', 'thresh', 'riven', 'aatrox', 'jhin']  # 황혼 셋 + 황혼이 아닌 덱 유닛 둘(칸 12, 16)
    assert act(three, rod, held={'jhin': ['infinity_edge']}) == '6_16_0'  # 아이템이 많은 진에게 주걱부터
    assert act(three, ['needlessly_large_rod'], held={'jhin': ['infinity_edge', 'spatula']}) == '6_16_0'  # 다음 행동에 조각
    assert act(three, rod, held={'jhin': ['infinity_edge', 'giant_slayer']}) == '6_12_0'  # 진의 남은 자리는 최후의 속삭임 몫이다
    assert act(three, rod, knobs={}) is None  # 끄면 만들지 않는다
    assert act(['vayne', 'thresh', 'aatrox', 'jhin'], rod) is None  # 황혼 둘에 하나를 더해도 단계가 안 오른다
    assert act(['garen', 'vi', 'aatrox', 'jhin'], ['spatula', 'giants_belt']) is None  # 총사령관 셋이 되지만 황혼 덱이 안 쓰는 특성이다
    assert act(['garen', 'vi', 'aatrox', 'jhin'], ['spatula', 'giants_belt'], deck=None) is None  # 덱이 없으면 만들지 않는다
    assert act(['vayne', 'thresh', 'riven', 'garen'], rod) == '6_12_0'  # 황혼 유닛은 못 받는다. 덱 유닛이 없으면 덱 밖 유닛에게
    assert act(three, ['needlessly_large_rod'], held={'aatrox': ['spatula']}) == '6_12_0'  # 주걱을 들고 온 유닛에 마저 만든다
    assert act(three, ['needlessly_large_rod'], held={'thresh': ['spatula']}) is None  # 황혼 유닛이 든 주걱으로는 못 만든다


def emblem_must_also_raise_the_level_on_the_target_deck_test():
    """좋은 특성의 둘째 조건(작은 시험 뒤에 고침, audit/fidelity.md 49절): 목표 덱의 유닛만 선 보드에서도 그 하나로 단계가 올라야 한다.
    선택받은 자가 덱 유닛이면 그 특성을 하나 더 센다. 예전 조건(덱에 그 특성 유닛이 첫 기준 - 1명 이상)으로는 끝 보드에서 꺼지거나 단계를
    못 올리는 것을 만들었다. 덱이 그 특성 아이템을 추천한 유닛(총사령관 덱의 파이크)이 먼저 받는다."""
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    warlords = next(b for b in BOARDS if b['name'] == 'Chosen Warlords')
    knobs = {'emblem': True}
    p = item_player(plain(['thresh', 'vayne', 'jhin']), ['spatula', 'chain_vest'])  # 선봉대 1 -> 2로 오르지만 덱은 선봉대 둘이라 2 -> 3
    assert item_action(p, dusks, 'win', 12, FULL, knobs) is None
    p = item_player(plain(['vayne', 'thresh', 'aatrox', 'jhin']), ['spatula', 'needlessly_large_rod'])
    p.board[1][0].chosen = p.chosen = 'dusk'  # 황혼 2 + 선택받은 자 = 3 -> 4로 오르지만 덱은 5 + 1 = 6이라 7이 돼도 그대로다
    assert item_action(p, dusks, 'win', 12, FULL, knobs) is None
    seven = ['garen', 'nidalee', 'jarvaniv', 'vi', 'katarina', 'xinzhao', 'azir', 'pyke']  # 총사령관 일곱 + 파이크(칸 1)
    p = full_board(seven, chosen=('garen',))  # 총사령관 7 + 선택받은 자 = 8 -> 9, 덱도 8 -> 9
    p.item_bench = ['spatula', 'giants_belt'] + [None] * 8
    assert item_action(p, warlords, 'win', 30, FULL, knobs) == '6_1_0'
    p = full_board(seven)  # 선택받은 자가 없으면 7 -> 8이라 안 만든다
    p.item_bench = ['spatula', 'giants_belt'] + [None] * 8
    assert item_action(p, warlords, 'win', 30, FULL, knobs) is None


def trait_table_counts_an_emblem_on_either_copy_test():
    """같은 이름이 보드에 둘이면 특성은 한 번만 세지만 상징 아이템은 어느 장이 들었든 센다(시뮬레이터 team_origin_class와 같다). 예전에는
    이름으로 묶어서 뒤 장의 아이템만 보았다(audit/fidelity.md 49절)."""
    from Simulator.item_stats import trait_items
    from meta.human_five import trait_table
    twins = [Unit(name='garen', items=[trait_items['dusk']], chosen=False), Unit(name='garen', items=[], chosen=False)]
    assert trait_table(twins) == {'warlord': 1, 'vanguard': 1, 'dusk': 1}
    assert trait_table(twins[::-1]) == {'warlord': 1, 'vanguard': 1, 'dusk': 1}


def board_score_moves_emblems_with_their_holders_test():
    """보드 점수 셈(improvement)은 내리는 유닛이 든 상징을 빼고 올리는 유닛이 든 상징을 더한다(검토에서 찾음, audit/fidelity.md 49절). 예전에는
    유닛 특성만 더하고 빼서, 상징을 든 유닛을 내려도 그 특성이 남는 줄 알았다. 그래서 4-1 전 후반 덱에서 「가장 센 보드」 규칙이 상징 든 유닛을
    내리면 「겹친 이름」 규칙(특성을 처음부터 다시 센다)이 도로 올려서, 한 턴의 60행동을 같은 두 유닛을 맞바꾸는 데 다 썼다. 사교도 덱, 레벨 4:
    칼리스타가 선봉대 상징을 들어 아트록스와 선봉대 2를 켰고, 벤치에 카시오페아가 왔다."""
    from Simulator.item_stats import trait_items
    from Simulator.observation.token.action import ActionToken
    from meta.human_bot import KNOBS, HumanPolicy, improvement
    from meta.human_five import active_of, trait_table
    from meta.lobby import BOARDS
    board = plain(['kalista', 'aatrox', 'aatrox', 'lux'])
    board[0].items = [trait_items['vanguard']]
    for cand in plain(['cassiopeia']) + [Unit(name='nidalee', stars=3, items=[trait_items['duelist']], chosen=False)]:
        _, gain, out = improvement(board, cand, KNOBS, set(), room=False)
        after = [u for u in board if u is not out] + [cand]
        assert gain == active_of(trait_table(after)) - active_of(trait_table(board)), (cand.name, out.name, gain)
    p = deck_player(['kalista', 'aatrox', 'aatrox', 'lux'], bench_units=['cassiopeia'])
    p.board[3][0].stars, p.board[0][0].items, p.level = 2, [trait_items['vanguard']], 4
    policy = HumanPolicy(p.default_agent, next(b for b in BOARDS if b['name'] == 'Dusk Cultists'), [], random.Random(0), {'no_dup': True})
    for _ in range(60):
        act = policy(p, [' '] * 5, 10, ActionToken(p).fetch_action_mask().reshape(55, 38))
        if not act.startswith('5_'):
            break
        p.move_champ_action(*(int(v) for v in act.split('_')[1:]))
    assert not act.startswith('5_') and p.bench[0].name == 'cassiopeia'  # 자리만 고르고 턴을 넘긴다. 예전에는 60행동 내내 맞바꿨다


def board_score_counts_the_extra_trait_of_a_chosen_candidate_test():
    """보드 점수 셈(improvement)은 올리는 유닛이 선택받은 자이면 그 특성을 하나 더 센다. 처음부터 세는 쪽(trait_table, 시뮬레이터와 같은 셈)이
    그렇게 세기 때문이다(audit/fidelity.md 50절). 예전에는 유닛 특성만 더해서, 선택받은 자를 올려 특성이 켜지거나 한 단계 오르는 것을 몰랐다:
    결투가가 없는 보드에 결투가 선택받은 자 피오라를 올리면 결투가 2가 켜지는데 이득을 0으로 보았다. 4-1 전에 덱 밖 선택받은 자를 사고 올릴지,
    누구를 내릴지가 이 셈에 달려 있다. 셋째 보기는 같은 이름(야스오)이 이미 보드에 있어 유닛 특성은 다시 안 세고 선택받은 자 몫만 는다."""
    from meta.human_bot import KNOBS, improvement
    from meta.human_five import active_of, trait_table
    fiora, yasuo = (Unit(name=n, stars=2, items=[], chosen='duelist') for n in ('fiora', 'yasuo'))
    for names, cand in ((['garen', 'vayne', 'nidalee', 'lux'], fiora), (['fiora', 'garen', 'vayne', 'lux'], yasuo),
                        (['yasuo', 'garen', 'vayne', 'lux'], yasuo)):
        board = plain(names)
        for room in (True, False):
            _, gain, out = improvement(board, cand, KNOBS, set(), room=room)
            after = [u for u in board if u is not out] + [cand]
            assert gain == active_of(trait_table(after)) - active_of(trait_table(board)), (names, room, out and out.name, gain)
    # 빈자리가 없을 때: 가렌(값 1)을 내리고 피오라 2성(값 3)을 올리면 결투가 2가 켜져 점수가 2 + 2 × syn_point 오른다
    (score, _), syn, out = improvement(plain(['garen', 'vayne', 'nidalee', 'lux']), fiora, KNOBS, set(), room=False)
    assert (out.name, syn, score) == ('garen', 2, 2 + 2 * KNOBS['syn_point'])


def board_score_counts_ninjas_only_at_exactly_one_or_four_test():
    """보드 점수의 「켜진 특성의 인원」(active_of)은 시뮬레이터가 단계를 주는 특성만 센다. 닌자는 정확히 1명이나 4명일 때만 켜진다
    (Simulator/origin_class.get_origin_class_tier). 2명, 3명을 켜진 것으로 세면 닌자가 하나인 보드에 둘째 닌자를 올리는 것을 특성이
    느는 것으로 본다(audit/fidelity.md 50절 라)."""
    from Simulator import origin_class
    from Simulator.origin_class_stats import tiers
    from meta.human_bot import KNOBS, improvement
    from meta.human_five import active_of
    assert [active_of({'ninja': n}) for n in range(5)] == [0, 1, 0, 0, 4]
    kept = origin_class.amounts
    try:
        for trait in tiers:  # 모든 특성과 인원: 점수 셈이 세는가 = 시뮬레이터가 단계를 주는가
            for n in range(11):
                origin_class.amounts = {trait: {'blue': n}}
                on = origin_class.get_origin_class_tier('blue', trait) > 0
                assert active_of({trait: n}) == (n if on else 0), (trait, n)
    finally:
        origin_class.amounts = kept
    kennen = Unit(name='kennen', stars=1, items=[], chosen=False)
    assert improvement(plain(['zed', 'garen', 'vayne', 'lux']), kennen, KNOBS, set(), room=True)[1] == -1  # 닌자 둘이 되면 제드의 닌자가 꺼진다
    assert improvement(plain(['zed', 'akali', 'shen', 'lux']), kennen, KNOBS, set(), room=True)[1] == 4  # 넷째 닌자가 와야 닌자 4가 켜진다


def emblem_keeps_the_slot_for_a_second_copy_of_a_recommended_item_test():
    """추천 아이템에 같은 것이 둘이면 둘 다 만들 몫으로 센다(검토에서 찾음, audit/fidelity.md 49절). 깨달은 자 요술사 덱의 나미는 루덴의 메아리 둘과
    수은 장식띠를 추천받는다. 루덴 하나와 수은을 든 나미의 남은 한 자리는 둘째 루덴 몫이라 상징은 다른 유닛(탈론, 칸 1)이 받는다. 예전에는 「든
    아이템에 그 이름이 있나」로만 봐서 남은 추천이 없다고 보고 나미(칸 4)에게 줬다. 결투가는 지금 보드와 덱 모두 피오라 하나라 1 -> 2로 오른다."""
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    mages = next(b for b in BOARDS if b['name'] == 'Enlightened Mages')
    p = full_board(mages['units'])
    p.board[1][0].items = ['ludens_echo', 'quicksilver']
    p.item_bench = ['spatula', 'recurve_bow'] + [None] * 8
    assert item_action(p, mages, 'win', 23, FULL, {'emblem': True}) == '6_1_0'


def emblem_counts_the_emblems_already_owned_on_the_target_deck_test():
    """좋은 특성의 둘째 조건(덱 유닛만 선 보드에서도 단계가 오른다)은 이미 가진 상징도 센다(검토에서 찾음, audit/fidelity.md 49절). 황혼 덱은 황혼
    유닛이 다섯이라 상징 하나면 6으로 오른다. 유닛이 황혼 상징을 이미 들었거나 칸에 하나가 있으면 덱은 6이고, 하나 더해도 7이라 그대로다.
    예전에는 가진 상징을 안 세서 둘째 황혼 상징을 만들었다(두 보기 모두 지금 보드에서는 그 하나로 단계가 오른다: 5 -> 6, 3 -> 4)."""
    from Simulator.item_stats import trait_items
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = item_player(plain(['vayne', 'thresh', 'riven', 'cassiopeia', 'aatrox', 'jhin', 'zilean']), ['spatula', 'needlessly_large_rod'])
    p.board[4][0].items = [trait_items['dusk']]  # 아트록스가 들었다
    assert item_action(p, dusks, 'win', 23, FULL, {'emblem': True}) is None
    p = item_player(plain(['vayne', 'thresh', 'riven', 'aatrox', 'jhin']), [trait_items['dusk'], 'spatula', 'needlessly_large_rod'])
    assert item_action(p, dusks, 'win', 23, FULL, {'emblem': True}) is None  # 칸의 완성 상징은 남는 아이템 규칙이 올린다


def assassin_emblem_goes_to_a_long_range_unit_last_test():
    """암살자 상징은 사거리 4 유닛(진 같은 원거리 딜러)을 맨 나중에 고른다(검토에서 찾음, audit/fidelity.md 49절). 암살자는 싸움이 시작되면 적
    뒷줄로 뛰어든다. 실제 끝 보드의 암살자 상징 5,204개 가운데 사거리 4 유닛이 든 것은 6.0%(진 1.4%)인데, 아이템이 많은 유닛부터 주던 봇은
    19%였다. 주걱으로 만들 때도, 칸의 완성 상징을 올릴 때(손잡이 spare)도 같다. 사교도 덱: 무한의 대검을 든 진(칸 24) 대신 질리언(칸 1)."""
    from Simulator.item_stats import trait_items
    from meta.human_items import item_action
    from meta.lobby import BOARDS
    cultists = next(b for b in BOARDS if b['name'] == 'Chosen Cultists')

    def act(bench, knobs):
        p = full_board(cultists['units'])
        p.board[6][0].items = ['infinity_edge']
        p.item_bench = bench + [None] * (10 - len(bench))
        return item_action(p, cultists, 'win', 23, FULL, knobs)
    assert act(['spatula', 'sparring_gloves'], {'emblem': True}) == '6_1_0'
    assert act([trait_items['assassin']], {'spare': 'stage4'}) == '6_1_0'
    assert act([trait_items['dusk']], {'spare': 'stage4'}) == '6_24_0'  # 다른 상징은 그대로 아이템이 많은 유닛에게


def bench_copy_with_items_is_swapped_in_or_sold_test():
    """벤치에 남은 장의 아이템(손잡이 copy_items, audit/fidelity.md 49절). 벤치 유닛이 아이템을 들었고 보드에 같은 이름 유닛이 서 있으면: 보드 장이
    선택받은 자가 아니고, 벤치 장의 별이 더 높거나 별이 같고 아이템이 더 많으면 빈손인 보드 장과는 자리를 바꾸고 아이템 든 보드 장은 판다(빈자리는
    보드 채우기가 메운다). 그 밖이면 벤치 장을 판다(아이템이 칸으로
    돌아온다). 아이템 칸에 자리가 있을 때만 팔고, 선택받은 자는 팔지 않는다. 느린 리롤 덱이 3성으로 모으는 캐리(가장 싼 캐리)의 2성 사본도
    팔지 않는다(세 장을 잃는다). 1성 사본과 1성 짝은 판다: 안 팔아 봐도 3성 완성은 늘지 않고 아이템 든 장만 벤치에 남았다(49절 셋째 시험)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    jhin = lambda stars, items, chosen=False: Unit(name='jhin', stars=stars, items=items, chosen=chosen)
    act = lambda on, off, bench=(): policy.copy_items(item_player([on], list(bench), [off]))
    assert act(jhin(2, [], 'sharpshooter'), jhin(2, ['infinity_edge'])) == '4_28'  # 보드 장이 선택받은 자면 벤치 장을 판다
    assert act(jhin(1, []), jhin(1, ['infinity_edge'])) == '5_0_28'  # 별이 같은 여느 장이면 자리를 바꾼다
    assert act(jhin(2, []), jhin(1, ['bf_sword'])) == '4_28'  # 보드 장의 별이 더 높으면 판다(조각 하나여도)
    assert act(jhin(2, ['infinity_edge', 'last_whisper']), jhin(2, ['guardian_angel'])) == '4_28'  # 보드 장이 더 들었으면 판다
    assert act(jhin(2, [], 'sharpshooter'), jhin(2, ['infinity_edge']), bench=['bf_sword'] * 10) is None  # 칸에 자리가 없다
    assert act(jhin(3, []), jhin(2, ['infinity_edge'], 'sharpshooter')) is None  # 선택받은 자는 팔지 않는다
    assert act(jhin(2, []), jhin(2, ['thieves_gloves', 'bf_sword', 'bf_sword'])) == '5_0_28'  # 도적의 장갑이 빌려준 둘은 안 센다
    assert act(Unit(name='vayne', stars=1, items=[], chosen=False), jhin(1, ['infinity_edge'])) is None  # 보드에 같은 이름이 없다
    assert act(jhin(1, []), jhin(1, [])) is None  # 아이템이 없다
    assert act(jhin(1, []), jhin(2, ['bf_sword'])) == '5_0_28'  # 벤치 장의 별이 더 높으면 올린다
    assert act(jhin(1, ['infinity_edge', 'last_whisper']), jhin(2, ['bf_sword'])) == '4_0'  # 별 낮은 보드 장이 아이템을 들었으면 그 장을 판다
    assert act(jhin(2, ['bf_sword']), jhin(2, ['infinity_edge', 'last_whisper'])) == '4_0'  # 별이 같고 보드 장이 덜 들었을 때도
    assert act(jhin(1, ['infinity_edge']), jhin(2, ['bf_sword']), bench=['bf_sword'] * 10) is None  # 칸에 자리가 없으면 그대로 둔다
    assert act(jhin(1, ['infinity_edge']), jhin(1, ['bf_sword'])) == '4_28'  # 1성 두 장(2성을 만드는 짝)이어도 판다
    policy = HumanPolicy(None, next(b for b in BOARDS if b['name'] == 'Ninja Shades'), [], random.Random(0))  # 느린 리롤 덱, 가장 싼 캐리는 제드
    unit = lambda name, stars, items: Unit(name=name, stars=stars, items=items, chosen=False)
    assert act(unit('zed', 2, []), unit('zed', 1, ['recurve_bow'])) == '4_28'  # 1성 사본은 3성으로 모으는 캐리여도 판다
    assert act(unit('zed', 2, ['bf_sword']), unit('zed', 2, ['recurve_bow'])) is None  # 그 캐리의 2성 사본은 팔지 않는다
    assert act(Unit(name='zed', stars=2, items=[], chosen='ninja'), unit('zed', 2, ['recurve_bow'])) is None  # 보드 장이 선택받은 자여도
    assert act(unit('zed', 3, []), unit('zed', 2, ['recurve_bow'])) == '4_28'  # 3성이 됐으면 판다
    assert act(unit('akali', 2, ['bf_sword']), unit('akali', 2, ['recurve_bow'])) == '4_28'  # 가장 싼 캐리가 아니면 판다


def bench_copy_rule_does_not_fight_the_strongest_board_rule_test():
    """벤치 장이 더 나은데(별이 높거나, 별이 같고 아이템이 많다) 보드 장도 아이템을 들었으면, 자리를 바꾸지 않고 보드 장을 판다(무작위 보드에서
    찾음, audit/fidelity.md 49절). 자리만 바꾸면 보드 장이 든 상징 때문에 「가장 센 보드」 규칙이 도로 올려서 한 턴 내내 맞바꿨다. 사교도 덱,
    4-1 전: 1성 엘리스가 결투가 상징을 들어 칼리스타와 결투가 2를 켰고, 벤치에 아이템 든 2성 엘리스가 있다."""
    from Simulator.item_stats import trait_items
    from Simulator.observation.token.action import ActionToken
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    p = deck_player(['elise', 'kalista', 'aatrox', 'pyke'], bench_units=['elise'])
    p.board[0][0].items, p.bench[0].stars, p.bench[0].items, p.level = [trait_items['duelist']], 2, ['giant_slayer'], 4
    policy = HumanPolicy(p.default_agent, next(b for b in BOARDS if b['name'] == 'Dusk Cultists'), [], random.Random(0),
                         {'no_dup': True, 'copy_items': True})
    acts = []
    for _ in range(60):
        acts.append(policy(p, [' '] * 5, 10, ActionToken(p).fetch_action_mask().reshape(55, 38)))
        if acts[-1][0] not in '45':
            break
        (p.sell_action if acts[-1][0] == '4' else p.move_champ_action)(*(int(v) for v in acts[-1].split('_')[1:]))
    on = [(u.name, u.stars) for row in p.board for u in row if u]
    assert len(acts) < 10 and ('elise', 2) in on and ('elise', 1) not in on, (acts[:8], on)
    assert trait_items['duelist'] in p.item_bench  # 판 장의 상징은 칸으로 돌아온다


def human_policy_moves_carry_item_to_arrived_carrier_test():
    """사람 봇은 아이템 단계 전에 캐리 아이템을 맡은 덱 밖 유닛을 판다. 상점은 덱에도 보드에도 없는 유닛(바이)이라
    사기·짝 사기가 끼지 않는다."""
    from meta.human_bot import attach_human
    p = deck_player(['garen', 'jhin'], gold=50)
    p.board[0][0].items = ['guardian_angel']
    attach_human(p, [], random.Random(0), board=SHARPSHOOTERS)
    assert p.default_policy(12, ['vi'] * 5, FULL) == '4_0'


def macro_buys_exp_toward_nine_without_stability_test():
    """5단계 레벨 8이면 안정이 아니어도 50 넘는 몫으로 경험치를 사서 9로 간다(유저 결정 2026-10-09)."""
    from meta.human_bot import HumanPolicy
    p = item_player([Unit(name='garen', stars=2, items=[])], [])
    p.level, p.gold, p.health = 8, 60, 50
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    policy.mode = 'win'
    assert policy.macro(p, 21) == '1'


def macro_knobs_for_gold_after_stage_five_test():
    """떼어 재기 손잡이. xp_to_9=0이면 5단계 레벨 8에서 경험치 대신 50 넘는 몫으로 리롤한다(기본 봇처럼). floor_9를 주면
    레벨 9에서 그만큼만 남기고 리롤한다. 둘 다 안 주면 지금 규칙 그대로다(경험치로 9, 9에서는 50을 지킨다)."""
    from meta.human_bot import HumanPolicy

    def act(level, gold, **knobs):
        p = item_player([Unit(name='garen', stars=2, items=[])], [])
        p.level, p.gold, p.health = level, gold, 50
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), knobs)
        policy.mode = 'win'
        return policy.macro(p, 21)

    assert [act(8, 60), act(8, 60, xp_to_9=0)] == ['1', '2']
    assert [act(9, 30), act(9, 30, floor_9=20)] == ['0', '2']


def macro_plan_gives_the_numbers_behind_macro_test():
    """레벨·리롤 판단을 「숫자 정하기」와 「행동 고르기」로 나눴다(계획 AI 따라 하기 기록이 숫자를 쓴다, hra/plan_bot).
    5단계(칸 21) 레벨 8, 60골드: 목표 8, 남길 골드 50, 경험치 우선 켜짐. macro는 그 숫자로 고른 행동이다."""
    from meta.human_bot import HumanPolicy
    from meta.human_macro import action
    p = item_player([Unit(name='garen', stars=2, items=[])], [])
    p.level, p.gold, p.health = 8, 60, 50
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    policy.mode = 'win'
    plan = policy.macro_plan(p, 21)
    assert plan == (8, 50, True) and policy.macro(p, 21) == action(60, 8, *plan) == '1'


def lose_5_knob_levels_lose_streak_seats_at_2_5_test():
    """손잡이 lose_5: 연패형도 2-5(칸 6)부터 목표 레벨이 5다(「돈 모으기」 수업 점검에서 그때 글과 어긋난 줄, 2026-11-16).
    보드를 세우기 전에는 여전히 리롤하지 않고, 보드를 세운 뒤와 연승형은 그대로다. 꺼 두면(기본) 지금 교과서 그대로다."""
    from meta.human_macro import plan
    on = dict(K, lose_5=True)
    assert plan(6, 4, 90, 'lose', False, None, False, False, K) == (4, None)
    assert plan(6, 4, 90, 'lose', False, None, False, False, on) == (5, None)
    assert plan(5, 4, 90, 'lose', False, None, False, False, on) == (4, None)   # 2-3에는 아직 4
    assert plan(9, 5, 90, 'lose', False, None, False, False, on) == (5, None)   # 3-1에도 5에 머문다
    assert plan(6, 4, 90, 'lose', False, 6, False, False, on) == (5, None)      # 느린 리롤 덱도 같다
    assert plan(12, 6, 60, 'lose', True, None, False, False, on) == (6, 50)     # 보드를 세운 뒤는 그대로
    assert plan(6, 4, 90, 'win', False, None, False, False, on) == (5, 50)      # 연승형은 그대로


def spend_knob_puts_the_spend_lesson_into_the_textbook_numbers_test():
    """손잡이 spend: 「돈 쓰는 때」 수업 규칙(meta/human_macro.spend_plan)이 교과서의 숫자가 된다. 계획 AI의 따라 하기 기록도
    이 숫자를 쓴다. 4-5(칸 18) 레벨 7에서 레벨 8까지 경험치 56이 모자랄 때: 교과서는 돈과 상관없이 올리고, 'era'는 올린
    뒤에도 30골드가 남을 때만 올린다. 꺼 두면(기본) 지금 교과서 그대로다."""
    from meta.human_bot import HumanPolicy

    def numbers(slot, level, gold, hp=70, **knobs):
        p = item_player([Unit(name='garen', stars=2, items=[])], [])
        p.level, p.gold, p.health, p.exp, p.max_level = level, gold, hp, 0, 9
        p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), knobs)
        policy.mode = 'win'
        return policy.macro_plan(p, slot)

    assert numbers(18, 7, 60) == (8, 50, False)
    assert numbers(18, 7, 60, spend='era') == (7, None, False)   # 60 - 56 = 4골드만 남는다: 기다리고 리롤도 하지 않는다
    assert numbers(18, 7, 90, spend='era') == (8, 50, False)     # 34골드가 남는다: 올린다
    assert numbers(15, 7, 60) == (7, 20, False)
    assert numbers(15, 7, 60, spend='era') == (7, 30, False)     # 4-1에는 30골드까지만 굴린다
    assert numbers(19, 8, 60) == (8, 50, False)
    assert numbers(19, 8, 60, spend='era') == (8, 30, False)     # 레벨 8에서는 캐리가 2성이 될 때까지 굴린다
    assert numbers(19, 8, 60, hp=45, spend='era') == (8, 20, False)
    assert numbers(19, 8, 60, hp=35, spend='era') == numbers(19, 8, 60, hp=35)   # 체력 40 아래는 교과서 그대로


def late_knob_changes_low_health_numbers_from_stage_5_test():
    """손잡이 late: 5단계 돈과 생존 규칙 후보(meta/human_macro.late_plan)가 교과서의 숫자가 된다. 꺼 두면(기본) 지금 교과서 그대로다."""
    from meta.human_bot import HumanPolicy

    def numbers(slot, hp, **knobs):
        p = item_player([Unit(name='garen', stars=2, items=[])], [])
        p.level, p.gold, p.health, p.exp, p.max_level = 8, 60, hp, 0, 9
        p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), dict(spend='era', **knobs))
        policy.mode = 'win'
        return policy.macro_plan(p, slot)

    assert numbers(22, 25) == (8, 10, True)
    assert numbers(22, 25, late='keep30') == (8, 30, True)
    assert numbers(22, 25, late='stop') == (8, 10, True)   # 보드가 세지 않으면 그대로
    assert numbers(22, 35, late='low30') == numbers(22, 40)   # 체력 30~39를 40으로 친다
    assert numbers(20, 25, late='keep30') == numbers(20, 25)   # 4단계는 그대로


def nine_knob_changes_level_8_numbers_from_stage_5_test():
    """손잡이 nine: 레벨 9 관문 규칙 후보(meta/human_macro.nine_plan)가 교과서의 숫자가 된다. 꺼 두면(기본) 지금 교과서 그대로다."""
    from meta.human_bot import HumanPolicy

    def numbers(slot, hp=50, units=('garen',), streak=0, **knobs):
        p = item_player([Unit(name=n, stars=2, items=[]) for n in units], [])
        p.level, p.gold, p.health, p.exp, p.max_level, p.win_streak = 8, 60, hp, 0, 9, streak
        p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), dict(spend='era', **knobs))
        policy.mode = 'win'
        return policy.macro_plan(p, slot)

    assert numbers(22) == (8, 20, False) and numbers(22, nine='carry1') == (8, 20, False)
    assert numbers(22, units=('jhin',), nine='carry1') == (8, 50, True)   # 진(캐리 둘 중 하나, 4코스트) 2성이면 안정으로 친다
    assert numbers(27, nine='stage6') == (9, 50, False) and numbers(26, nine='stage6') == numbers(26)
    assert numbers(22, hp=70, streak=2, nine='fast') == (9, 50, False) and numbers(22, hp=70, streak=1, nine='fast') == numbers(22, hp=70)
    assert numbers(27, hp=35, nine='b_all') == numbers(27, hp=35)   # 체력 40 아래는 그대로


def nine_b_all5_pulls_the_gate_to_5_2_test():
    """손잡이 nine='b_all5': b_all과 같되 「안정과 상관없이 30을 남기고 경험치」가 6-1이 아니라 5-2부터 걸린다(audit/fidelity.md 25절)."""
    from meta.human_bot import HumanPolicy

    def numbers(slot, hp=50, **knobs):
        p = item_player([Unit(name='garen', stars=2, items=[])], [])
        p.level, p.gold, p.health, p.exp, p.max_level, p.win_streak = 8, 60, hp, 0, 9, 0
        p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), dict(spend='era', **knobs))
        policy.mode = 'win'
        return policy.macro_plan(p, slot)

    assert numbers(22, nine='b_all5') == (9, 50, False) and numbers(22, nine='b_all') == numbers(22)   # 5-2: b_all5만 9로 간다
    assert numbers(21, nine='b_all5') == numbers(21, nine='b_all')   # 5-1은 b_all과 같다
    assert numbers(27, nine='b_all5') == numbers(27, nine='b_all') == (9, 50, False)   # 6-1부터는 둘이 같다
    assert numbers(22, hp=35, nine='b_all5') == numbers(22, hp=35)   # 체력 40 아래는 그대로


def nine_b_reach_levels_to_9_at_low_hp_when_gold_covers_it_test():
    """손잡이 nine='b_reach': b_all5와 같되, 5-2부터 레벨 8인 보통 덱 자리가 체력 20~39여도 가진 골드로 레벨 9에 닿으면 바로 올린다
    (audit/fidelity.md 26절). 닿지 않으면 교과서 그대로 굴린다."""
    from meta.human_bot import HumanPolicy

    def numbers(slot, hp, gold, exp, **knobs):
        p = item_player([Unit(name='garen', stars=2, items=[])], [])
        p.level, p.gold, p.health, p.exp, p.max_level, p.win_streak = 8, gold, hp, exp, 9, 0
        p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), dict(spend='era', **knobs))
        policy.mode = 'win'
        return policy.macro_plan(p, slot)

    low = numbers(24, 35, 40, 44)   # 5-5, 체력 35, 40골드, 경험치 36 모자람: 교과서는 굴린다
    assert low[0] == 8 and numbers(24, 35, 40, 44, nine='b_all5') == low   # b_all5는 체력 40 아래를 그대로 둔다
    assert numbers(24, 35, 40, 44, nine='b_reach') == (9, *low[1:])   # 36골드로 닿으니 9로 올린다(남길 골드는 그대로)
    assert numbers(24, 35, 32, 44, nine='b_reach') == numbers(24, 35, 32, 44)   # 골드가 모자라면 그대로
    assert numbers(24, 15, 40, 44, nine='b_reach') == numbers(24, 15, 40, 44)   # 체력 20 아래(다 굴리는 자리)는 그대로
    assert numbers(21, 35, 40, 44, nine='b_reach') == numbers(21, 35, 40, 44)   # 5-1은 그대로
    assert numbers(24, 50, 60, 0, nine='b_reach') == numbers(24, 50, 60, 0, nine='b_all5') == (9, 50, False)   # 체력 40 이상은 b_all5와 같다


def nine_fast_keeps_going_to_level_9_once_started_test():
    """손잡이 nine='fast': 5-1~5-3에 시작 조건(체력 70 이상, 2연승 이상, 50골드 이상)을 한 번 만족하면, 그 자리는 연승이 끊기거나
    5-5가 지나도 레벨 9가 될 때까지 30을 남기고 경험치를 산다. 조건을 만족한 적이 없으면 교과서 그대로다."""
    from meta.human_bot import HumanPolicy
    p = item_player([Unit(name='garen', stars=2, items=[])], [])
    p.level, p.exp, p.max_level = 8, 0, 9
    p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]

    def policy(**knobs):
        pol = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), dict(spend='era', **knobs))
        pol.mode = 'win'
        return pol

    def at(pol, slot, gold, hp, streak):
        p.gold, p.health, p.win_streak = gold, hp, streak
        return pol.macro_plan(p, slot)

    textbook = lambda slot, gold, hp, streak=0: at(policy(), slot, gold, hp, streak)
    started = policy(nine='fast')
    assert at(started, 22, 49, 80, 3) == textbook(22, 49, 80, 3)     # 49골드면 시작하지 않는다
    assert at(started, 23, 50, 80, 3) == (9, 50, False)              # 5-3에 50골드로 시작
    assert at(started, 24, 45, 60, 0) == (9, 50, False)              # 5-5, 연승이 끊겨도 이어 간다
    assert at(started, 27, 33, 60, 0) == (8, 50, False)              # 30 아래로는 사지 않고 리롤도 안 한다
    assert at(started, 27, 40, 35, 0) == textbook(27, 40, 35)        # 체력 40 아래면 교과서
    fresh = policy(nine='fast')
    assert at(fresh, 24, 60, 80, 3) == textbook(24, 60, 80, 3)       # 5-5부터는 새로 시작하지 않는다


def textbook_names_turn_on_the_matching_knobs_test():
    """환경 변수 TEXTBOOK에 적은 이름이 고친 교과서의 손잡이가 된다. 안 주면 고치기 전 교과서다. 모르는 이름은 조용히
    넘기지 않는다(오타가 옛 교과서로 돌아가면 안 된다)."""
    from meta.human_bot import KNOBS, textbook_knobs
    assert textbook_knobs('') == {'spend': None, 'lose_5': False}
    assert textbook_knobs('era') == {'spend': 'era', 'lose_5': False}
    assert textbook_knobs('era+lv5') == {'spend': 'era', 'lose_5': True}
    assert textbook_knobs('lv5') == {'spend': None, 'lose_5': True}
    try:
        textbook_knobs('ear')
    except ValueError:
        pass
    else:
        raise AssertionError('모르는 이름을 받았다')
    assert {'spend', 'lose_5'} <= set(KNOBS)


def plain(names):
    """1성, 아이템 없음, 선택받은 자 아닌 유닛 목록."""
    return [Unit(name=n, stars=1, items=[], chosen=False) for n in names]


SHOOTERS4 = ['nidalee', 'vayne', 'teemo', 'jinx']  # SHARPSHOOTERS 덱의 계열(명사수 4)을 채운다


def buys_five_cost_from_level_eight_after_deck_units_test():
    """계열을 채운 보드면 레벨 8부터 상점의 5코스트를 산다. 덱 유닛이 먼저고, 레벨 7이나 골드 5 미만이면 안 산다(설계 9절)."""
    from meta.human_bot import HumanPolicy
    p = item_player(plain(SHOOTERS4), [])
    p.chosen, p.gold, p.level = False, 30, 8
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    # 채움 칸은 바이(덱 밖, 보드에도 없음)라 짝 사기 규칙에 안 걸린다
    assert policy.buy(p, ['yone', 'jhin', 'vi', 'vi', 'vi'], OPEN) == '3_1'  # 덱 유닛(진)이 먼저
    assert policy.buy(p, ['vi', 'yone', 'vi', 'vi', 'vi'], OPEN) == '3_1'
    p.level = 7
    assert policy.buy(p, ['vi', 'yone', 'vi', 'vi', 'vi'], OPEN) is None
    p.level, p.gold = 8, 4
    assert policy.buy(p, ['vi', 'yone', 'vi', 'vi', 'vi'], OPEN) is None


def five_cost_prefers_active_trait_and_stops_at_two_star_test():
    """5코스트가 여럿이면 보드에 켜진 특성에 보태는 쪽을 먼저 사고, 같은 이름은 1성으로 쳐서 3장(2성)까지만 산다.
    선택받은 자 칸은 덱 규칙에 맡긴다(설계 9절)."""
    from meta.human_bot import HumanPolicy
    dusk = plain(['riven'] + SHOOTERS4)  # 황혼 2명(리븐·베인) → 황혼이 켜진다. 명사수 4명으로 계열을 채웠다
    p = item_player(dusk, [])
    p.chosen, p.gold, p.level = False, 30, 8
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    assert policy.buy(p, ['sett', 'lillia', 'vi', 'vi', 'vi'], OPEN) == '3_1'  # 릴리아(황혼)
    assert policy.buy(p, ['sett', 'kayn', 'vi', 'vi', 'vi'], OPEN) == '3_0'  # 둘 다 안 보태면 앞 칸
    p = item_player(dusk, [], [Unit(name='yone', stars=2, items=[], chosen=False)])  # 요네 2성 = 3장
    p.chosen, p.gold, p.level = False, 30, 8
    assert policy.buy(p, ['yone', 'vi', 'vi', 'vi', 'vi'], OPEN) is None
    assert policy.buy(p, ['yone_adept_c', 'vi', 'vi', 'vi', 'vi'], OPEN) is None


FIVE_BOARD = ['nidalee', 'vayne', 'jarvaniv', 'teemo', 'kennen', 'jinx', 'jhin', 'riven']  # 명사수 5(큰 특성), 수호자 3, 황혼 2


def full_board(names, bench_names=('yone',), chosen=()):
    """보드가 꽉 찬 레벨 8 플레이어. 앞 7명은 0줄 x칸(칸 번호 4x)이고 8번째부터는 1줄에 놓는다. 벤치 칸은 28부터.
    chosen에 든 유닛은 자기 첫 특성의 선택받은 자다."""
    from meta.decks_1024 import CHAMPION_TRAITS
    units = [Unit(name=n, stars=1, items=[], chosen=(n in chosen and CHAMPION_TRAITS[n][0])) for n in names]
    p = item_player(units[:7], [], [Unit(name=n, stars=1, items=[], chosen=False) for n in bench_names])
    for x, u in enumerate(units[7:]):
        p.board[x][1] = u
    p.chosen, p.gold, p.level = False, 30, 8
    p.num_units_in_play, p.max_units = len(names), len(names)
    return p


def swaps_cheap_side_unit_for_bench_five_cost_test():
    """빈자리가 없으면 벤치의 5코스트를 보드의 덱 유닛과 바꾼다. 캐리(진·리븐)와 선택받은 자는 두고, 큰 특성(명사수 5)에
    안 드는 곁가지 유닛 중 가장 싼 자르반(2코스트)을 내린다. 내린 유닛은 그 덱에서 덱 밖으로 친다(설계 9절)."""
    from meta.human_bot import HumanPolicy
    p = full_board(FIVE_BOARD)
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    assert policy.swap(p) == f'5_{4 * 2}_28'
    assert policy.dropped == {'jarvaniv'} and 'jarvaniv' not in policy.units
    p = full_board(FIVE_BOARD, chosen=('jarvaniv',))  # 자르반이 선택받은 자면 다음 곁가지(케넨, 3코스트)
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))  # 자르반을 이미 덱 밖으로 친 정책은 쓰지 않는다
    assert policy.swap(p) == f'5_{4 * 4}_28'
    p.level = 7
    assert policy.swap(p) is None


def keeps_big_trait_at_four_and_carriers_test():
    """큰 특성(4명 이상)이 4명 아래로 떨어지는 바꾸기는 하지 않는다. 캐리만 남으면 바꾸지 않는다(설계 9절)."""
    from meta.human_bot import HumanPolicy
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    assert policy.swap(full_board(['nidalee', 'vayne', 'teemo', 'jinx'])) is None  # 명사수 딱 4명
    assert policy.swap(full_board(['nidalee', 'vayne', 'teemo', 'jinx', 'jhin'])) == f'5_{4 * 0}_28'  # 5명이면 1코스트 니달리
    assert policy.swap(full_board(['jhin', 'riven'])) is None


def keeps_family_trait_at_family_threshold_test():
    """계열 특성은 계열 기준 인원까지 지킨다(유저 결정 2026-10-09: 3b단계 첫 측정에서 1등 보드 52%가 계열을 잃었다).
    총사령관은 6명부터 계열이라(meta/play_stats.py의 FAMILIES) 6명이면 하나도 못 내리고, 7명이면 하나는 내린다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    warlords = next(b for b in BOARDS if b['name'] == 'Chosen Warlords')  # 캐리는 카타리나
    six = ['garen', 'nidalee', 'jarvaniv', 'vi', 'katarina', 'xinzhao']
    assert HumanPolicy(None, warlords, [], random.Random(0)).swap(full_board(six)) is None
    assert HumanPolicy(None, warlords, [], random.Random(0)).swap(full_board(six + ['azir'])) == f'5_{4 * 0}_28'


def does_not_swap_deck_units_before_deck_family_is_complete_test():
    """목표 덱의 계열이 기준 인원에 못 미치면 덱 유닛을 5코스트로 바꾸지 않는다(유저 결정 2026-10-09: 계열을 못 갖춘 채
    5코스트가 자리를 차지해 마지막 계열 유닛이 못 들어왔다). 계열을 채우면 곁가지 유닛부터 바꾼다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    warlords = next(b for b in BOARDS if b['name'] == 'Chosen Warlords')
    five = ['garen', 'nidalee', 'jarvaniv', 'vi', 'katarina', 'pyke']  # 총사령관 5명 + 파이크(곁가지)
    assert HumanPolicy(None, warlords, [], random.Random(0)).swap(full_board(five)) is None
    six = ['garen', 'nidalee', 'jarvaniv', 'vi', 'katarina', 'xinzhao', 'pyke']  # 총사령관 6명이면 파이크부터
    assert HumanPolicy(None, warlords, [], random.Random(0)).swap(full_board(six)) == f'5_{4 * 6}_28'


def swap_counts_emblems_and_chosen_and_skips_summons_test():
    """특성 수에 상징 아이템과 선택받은 자 특성을 넣고, 소환물은 후보에서 뺀다(Review Focus). 황혼 덱의 계열(황혼 4)은
    베인·쓰레쉬(유닛 2) + 진의 황혼 망토(1) + 보드에 있는 선택받은 자 쓰레쉬의 특성(1)으로만 채워진다. 둘 중 하나라도 안
    세면 계열을 못 채운 것으로 보고 아무것도 안 바꾼다. 채웠으면 황혼 유닛과 망토를 든 진은 두고 곁가지 아트록스를 내린다."""
    from Simulator.item_stats import trait_items
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')  # 캐리는 리븐
    p = full_board(['vayne', 'thresh', 'aatrox', 'jhin'])
    p.board[3][0].items = [trait_items['dusk']]
    p.chosen = p.board[1][0].chosen = 'dusk'  # 쓰레쉬가 선택받은 자(황혼)
    assert HumanPolicy(None, dusks, [], random.Random(0)).swap(p) == f'5_{4 * 2}_28'
    p = full_board(['nidalee', 'vayne', 'teemo', 'jinx', 'jhin'])
    p.board[5][0] = Unit(name='sandguard', stars=1, items=[], chosen=False)  # 소환물
    p.num_units_in_play = p.max_units = 6
    assert HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0)).swap(p) == f'5_{4 * 0}_28'  # 모래 병사는 후보도 특성 수도 아니다


def sells_dropped_unit_right_away_and_forgets_on_switch_test():
    """5코스트와 바꿔 내린 유닛은 벤치가 안 찼어도 바로 팔고, 덱을 갈아타면 목록을 비운다(설계 9절, Review Focus)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    p = item_player([], [], [Unit(name='garen', stars=1, items=[], chosen=False),
                             Unit(name='jarvaniv', stars=2, items=[], chosen=False)])
    p.chosen, p.gold, p.level = False, 30, 8
    policy = HumanPolicy(None, None, [], random.Random(0))
    policy.set_board(SHARPSHOOTERS)
    policy.dropped.add('jarvaniv')
    policy.units.discard('jarvaniv')
    assert policy.sell(p) == '4_29'
    policy.set_board(next(b for b in BOARDS if b['name'] == 'Chosen Dusks'))
    assert policy.dropped == set()


def five_cost_replaces_off_deck_unit_and_is_kept_on_full_bench_test():
    """계열을 채운 보드면 레벨 8부터 벤치의 5코스트는 보드의 덱 밖 유닛 자리에 올라가고, 벤치가 꽉 차도 팔지 않는다.
    레벨 7은 둘 다 아니다(설계 9절, Review Focus). 덱 봇은 그대로 5코스트를 덱 밖으로 본다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import DeckPolicy
    p = full_board(['garen'] + SHOOTERS4)
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    assert policy.swap(p) == f'5_{4 * 0}_28'
    assert DeckPolicy(None, SHARPSHOOTERS).swap(p) is None
    bench = [Unit(name=n, stars=1, items=[], chosen=False) for n in ['yone'] + ['garen'] * 8]
    p = item_player(plain(SHOOTERS4), [], bench)
    p.chosen, p.gold, p.level = False, 30, 8
    p.bench_full = lambda: True
    assert policy.sell(p) == '4_29'
    p.level = 7
    assert policy.sell(p) == '4_28'


WARLORDS5 = ['garen', 'nidalee', 'jarvaniv', 'vi', 'katarina']  # Chosen Warlords의 계열(총사령관 6)에 하나 모자람


def buys_missing_family_unit_first_test():
    """목표 덱의 계열이 기준 인원에 모자라면 아직 없는 계열 유닛을 다른 덱 유닛보다 먼저 산다. 채웠으면 상점 순서대로다
    (유저 결정 2026-10-09: 계열 없는 1등 보드 절반이 결투가·총사령관 5명에서 멈췄다)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    warlords = next(b for b in BOARDS if b['name'] == 'Chosen Warlords')
    p = item_player(plain(WARLORDS5), [])
    p.chosen, p.gold, p.level = False, 30, 7
    policy = HumanPolicy(None, warlords, [], random.Random(0))
    shop = ['pyke', 'vi', 'xinzhao', 'lulu', 'lulu']
    assert policy.buy(p, shop, OPEN) == '3_2'  # 파이크(덱 유닛, 계열 아님)·바이(이미 있음)보다 신짜오
    p.board[5][0] = plain(['xinzhao'])[0]  # 총사령관 6명
    assert policy.buy(p, shop, OPEN) == '3_0'


def no_off_deck_five_cost_before_family_is_complete_test():
    """계열을 채우기 전에는 덱 밖 5코스트를 사지 않고 원하는 유닛으로도 치지 않는다: 벤치가 차면 먼저 팔고, 보드에 있으면
    덱 유닛과 바꾼다. 채우면 레벨 8 규칙 그대로다(유저 결정 2026-10-09)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    warlords = next(b for b in BOARDS if b['name'] == 'Chosen Warlords')
    policy = HumanPolicy(None, warlords, [], random.Random(0))
    p = item_player(plain(WARLORDS5), [], plain(['yone'] + ['lulu'] * 8))
    p.chosen, p.gold, p.level = False, 30, 8
    p.bench_full = lambda: True
    shop = ['yone', 'lulu', 'lulu', 'lulu', 'lulu']
    assert policy.buy(p, shop, OPEN) is None
    assert policy.sell(p) == '4_28'  # 요네부터 판다
    p.board[5][0] = plain(['xinzhao'])[0]  # 총사령관 6명
    assert policy.buy(p, shop, OPEN) == '3_0'
    assert policy.sell(p) == '4_29'
    p = full_board(WARLORDS5 + ['yone'], bench_names=('pyke',))
    assert policy.swap(p) == f'5_{4 * 5}_28'  # 보드의 요네를 덱 유닛 파이크와 바꾼다


def puts_family_unit_on_board_before_other_units_test():
    """계열이 모자라면 벤치의 계열 유닛(목표 덱 유닛)을 보드의 계열 아닌 유닛과 바꾼다. 덱 밖 유닛 먼저, 그다음 싼 것이고,
    같은 이름 사본도 후보다. 캐리와 선택받은 자는 두고, 계열을 채웠으면 하지 않는다(유저 결정 2026-10-09)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    deck = {b['name']: b for b in BOARDS}

    def swap(name, names, bench, level=8, chosen=()):
        p = full_board(names, bench_names=(bench,), chosen=chosen)
        p.level = level
        return HumanPolicy(None, deck[name], [], random.Random(0)).swap(p)

    duel = ['fiora', 'yasuo', 'jax', 'kalista', 'janna', 'shen']  # 결투가 4명(계열 6명), 캐리는 야스오
    assert swap('Chosen Duelists', duel + ['yone'], 'leesin', level=7) == f'5_{4 * 4}_28'  # 잔나(2코스트)
    assert swap('Chosen Duelists', duel + ['sett'], 'leesin', level=7) == f'5_{4 * 6}_28'  # 덱 밖 세트 먼저
    nidalee2 = ['garen', 'nidalee', 'nidalee', 'jarvaniv', 'vi', 'katarina', 'pyke']  # 총사령관 5명
    assert swap('Chosen Warlords', nidalee2, 'xinzhao', level=7) == f'5_{4 * 1}_28'  # 니달리 사본(1코스트)
    cult = ['elise', 'pyke', 'kalista', 'aatrox', 'jhin']  # 사교도 5명(계열 6명), 캐리는 리븐
    assert swap('Dusk Cultists', cult + ['riven'], 'zilean') is None  # 남은 후보가 캐리뿐
    assert swap('Dusk Cultists', cult + ['cassiopeia'], 'zilean', chosen=('cassiopeia',)) is None  # 선택받은 자
    assert swap('Chosen Warlords', WARLORDS5 + ['xinzhao', 'pyke'], 'azir', level=7) is None  # 총사령관 6명이면 안 한다


def bench_chosen_does_not_count_for_family_test():
    """선택받은 자 특성 +1은 보드에 있을 때만 센다(june fe92c2b, 시뮬레이터와 같게). 벤치의 선택받은 자 리븐(황혼)은 황혼
    계열을 못 채우므로 5코스트를 넣지 않고, 계열 유닛인 리븐을 먼저 올린다(곁가지 아트록스 자리)."""
    from Simulator.item_stats import trait_items
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = full_board(['vayne', 'thresh', 'aatrox', 'jhin'], bench_names=('yone', 'riven'))
    p.board[3][0].items = [trait_items['dusk']]
    p.chosen = p.bench[1].chosen = 'dusk'
    assert HumanPolicy(None, dusks, [], random.Random(0)).swap(p) == f'5_{4 * 2}_29'


def fields_bench_chosen_over_same_name_copy_test():
    """벤치의 선택받은 자는 보드의 같은 이름 사본(선택받은 자가 아니고 별이 같거나 낮은 것)과 바꿔 올린다. 선택받은 자는
    보드에 있어야 특성 +1이 붙는데(june fe92c2b), 예전에는 같은 이름이 보드에 있으면 올리지 않아 최종 검토 시험의 12%
    라운드에서 선택받은 자가 벤치에 있었다(유저 결정 2026-10-10). 보드 사본이 3성이면 둔다."""
    from meta.human_bot import HumanPolicy
    p = full_board(SHOOTERS4 + ['jhin'], bench_names=('jhin',))
    p.level = 7
    p.chosen = p.bench[0].chosen = 'sharpshooter'
    p.bench[0].stars = 2  # 선택받은 자는 2성으로 산다
    policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0))
    assert policy.swap(p) == f'5_{4 * 4}_28'
    p.board[4][0].stars = 3
    assert policy.swap(p) is None


def swapping_one_of_two_copies_keeps_the_unit_in_deck_test():
    """5코스트와 바꿔 내린 유닛의 사본이 보드에 남으면 그 이름을 덱 밖으로 치지 않는다. 치면 남은 사본이 지키는 인원 검사
    없이 일반 교체로 내려가 계열이 깨졌다(3b단계 진단 2026-10-09: 총사령관·명사수·사교도 1등 보드가 바꾸기 뒤 계열을 잃음)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    warlords = next(b for b in BOARDS if b['name'] == 'Chosen Warlords')
    p = full_board(['garen', 'garen', 'nidalee', 'jarvaniv', 'vi', 'katarina', 'xinzhao', 'azir'])  # 총사령관 7명
    policy = HumanPolicy(None, warlords, [], random.Random(0))
    assert policy.swap(p) == f'5_{4 * 0}_28'
    assert policy.dropped == set() and 'garen' in policy.units


def sells_other_units_before_wanted_five_cost_test():
    """벤치가 원하는 유닛으로 꽉 차서 기본 봇 규칙이 5코스트를 고르면 5코스트가 아닌 유닛을 대신 판다(1성 먼저, 없으면 가장
    싼 것). 벤치가 5코스트뿐이면 기본 봇 규칙 그대로다(유저 결정 2026-10-10: 1등 봇이 판마다 산 5코스트 6장 중 1.8장을
    기본 봇 규칙이 팔았다)."""
    from meta.human_bot import HumanPolicy
    agent = Unit(sell_bench_full=lambda p: '4_28')  # 기본 봇은 벤치 앞의 짝 없는 1성(요네)을 고른다
    policy = HumanPolicy(agent, SHARPSHOOTERS, [], random.Random(0))

    def sell(names, two_star=()):
        bench = plain(names)
        for u in bench:
            u.stars = 2 if u.name in two_star else 1
        p = item_player(plain(SHOOTERS4), [], bench)  # 명사수 4명으로 계열을 채웠다
        p.chosen, p.gold, p.level = False, 30, 8
        p.bench_full = lambda: True
        return policy.sell(p)

    deck = ['jhin', 'vayne', 'teemo', 'jinx', 'nidalee', 'kennen', 'riven']  # 모두 덱 유닛
    assert sell(['yone'] + deck + ['azir'], two_star=('jhin',)) == '4_30'  # 첫 1성 베인
    assert sell(['yone', 'jhin', 'kennen', 'nidalee', 'riven', 'jinx', 'azir', 'sett', 'lillia'],
                two_star=('jhin', 'kennen', 'nidalee', 'riven', 'jinx')) == '4_31'  # 다 2성이면 가장 싼 니달리
    assert sell(['yone', 'azir', 'sett', 'lillia', 'kayn', 'ezreal', 'zilean', 'leesin', 'sett']) == '4_28'


def placement_table_counts_ranks_by_family_test():
    """계열별 1~8등 비율(설계 7절 4단계). 실제 쪽은 메타 트렌드 조합의 비율을 고른 비율로 가중 평균한다. 롤체지지 비율은
    소수 셋째 자리로 반올림돼 합이 1에서 0.005 안쪽으로 어긋난다."""
    from meta.play_stats import placement_table, real_placements
    players = [{'place': 1, 'board': {'traits': {'dusk': 4}}}, {'place': 8, 'board': {'traits': {'dusk': 6}}},
               {'place': 3, 'board': {'traits': {}}}]
    table = placement_table(players)
    assert table['dusk'] == [0.5, 0, 0, 0, 0, 0, 0, 0.5] and table['other'][2] == 1.0
    real = real_placements()
    assert abs(sum(real['ninja']) - 1) < 0.005 and real['ninja'][0] > real['ninja'][7]


def board_summary_counts_five_costs_per_board_test():
    """1등 보드 표의 「보드당 5코스트 장수」(설계 7절 3b단계)."""
    from meta.play_stats import board_summary
    boards = [{'units': [['yone', 5, 2, 0], ['sett', 5, 1, 0], ['garen', 1, 2, 0]], 'traits': {}, 'chosen': None},
              {'units': [['garen', 1, 2, 0]], 'traits': {}, 'chosen': None}]
    assert board_summary(boards)['five_per_board'] == 1.0


D = dict(K, chosen_bonus=10, item_point=3, tier_weight=3, contest=1, temperature=3,
         switch={2: 0.1, 3: 0.3, 4: 0.6}, early_spread=6)


def score_follows_owned_units_and_chosen_test():
    """황혼 선택받은 자와 황혼 유닛을 들면 Chosen Dusks 점수가 Chosen Hunters보다 높다."""
    from collections import Counter
    from meta.human_deck import score
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    hunters = next(b for b in BOARDS if b['name'] == 'Chosen Hunters')
    mine = Counter({'riven': 3, 'cassiopeia': 1, 'thresh': 3})
    assert score(dusks, mine, 'dusk', [], [], Counter(), D) > score(hunters, mine, 'dusk', [], [], Counter(), D)


def buildable_counts_completed_and_components_test():
    """들고 있는 완성 아이템과 조각으로 추천 아이템을 몇 개 만들 수 있는지 센다."""
    from meta.human_deck import buildable
    assert buildable(SHARPSHOOTERS, ['infinity_edge'], list(GA)) == 2
    assert buildable(SHARPSHOOTERS, [], [GA[0]]) == 0


def contest_lowers_score_test():
    """다른 플레이어가 핵심 유닛(캐리와 4·5코스트)을 들고 있으면 그 장수만큼 점수가 내려간다."""
    from collections import Counter
    from meta.human_deck import score
    from meta.lobby import BOARDS
    sharp = next(b for b in BOARDS if b['name'] == 'Chosen Sharpshooters')
    base = score(sharp, Counter(), None, [], [], Counter(), D)
    assert score(sharp, Counter(), None, [], [], Counter({'jhin': 9}), D) == base - 9


def choose_is_seeded_and_sticky_test():
    """처음엔 시드를 고정한 제비뽑기, 그다음엔 문턱을 넘어야 갈아탄다(2단계 10%, 4단계부터 60%)."""
    from meta.human_deck import choose
    scores = [1.0, 5.0, 3.0]
    assert choose(scores, None, 2, random.Random(7), D) == choose(scores, None, 2, random.Random(7), D)
    assert choose(scores, None, 2, random.Random(7), dict(D, temperature=0.01)) == 1
    assert choose([10.0, 15.0], 0, 4, random.Random(0), D) == 0
    assert choose([10.0, 17.0], 0, 4, random.Random(0), D) == 1
    assert choose([10.0, 12.0], 0, 2, random.Random(0), D) == 1


def choose_handles_non_positive_scores_and_late_stages_test():
    """점수가 모두 0 이하여도, 6단계여도 하나를 고른다(Review Focus)."""
    from meta.human_deck import choose
    assert choose([-5.0, -1.0, 0.0], None, 2, random.Random(0), D) in (0, 1, 2)
    assert choose([-5.0, 3.0], 0, 6, random.Random(0), D) == 1


def scout_ignores_eliminated_players_test():
    """탈락한 플레이어의 유닛은 정찰에서 세지 않는다(Review Focus)."""
    from meta.human_deck import scout
    alive = item_player([Unit(name='jhin', stars=2, items=[])], [])
    alive.health = 30
    dead = item_player([Unit(name='riven', stars=2, items=[])], [])
    dead.health = 0
    assert scout([alive, dead]) == {'jhin': 3}


def sells_chosen_of_other_trait_after_switch_test():
    """덱을 갈아타서 들고 있는 선택받은 자 특성이 목표 덱과 다르면 그 선택받은 자를 판다(벤치 칸은 28부터)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    hunters = next(b for b in BOARDS if b['name'] == 'Chosen Hunters')
    bench = [Unit(name='vayne', stars=1, items=[], chosen=False), Unit(name='garen', stars=1, items=[], chosen=False),
             Unit(name='riven', stars=2, items=[], chosen='dusk')]
    p = item_player([], [], bench)
    p.chosen = 'dusk'
    policy = HumanPolicy(None, None, [], random.Random(0))
    policy.set_board(hunters)
    assert policy.sell_chosen(p) == '4_30'


def buys_chosen_of_deck_unit_with_other_trait_test():
    """목표 덱에 들어가는 유닛이면 특성이 덱 특성과 달라도 선택받은 자를 산다(실제 1등의 52%가 그랬다, 유저 결정
    2026-10-09). 덱 봇은 그대로 덱 특성의 선택받은 자만 산다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS, DeckPolicy
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = item_player([], [])
    p.gold, p.chosen = 30, False
    shop = ['vi', 'riven_keeper_c', 'vi', 'vi', 'vi']
    assert HumanPolicy(None, dusks, [], random.Random(0)).buy(p, shop, OPEN) == '3_1'
    assert DeckPolicy(None, dusks).buy(p, shop, OPEN) is None


def keeps_chosen_unit_of_new_deck_test():
    """덱을 바꿔도 들고 있는 선택받은 자 유닛이 새 덱에 있으면 특성이 달라도 팔지 않는다(유저 결정 2026-10-09)."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = item_player([], [], [Unit(name='riven', stars=2, items=[], chosen='keeper')])
    p.chosen = 'keeper'
    policy = HumanPolicy(None, None, [], random.Random(0))
    policy.set_board(dusks)
    assert policy.sell_chosen(p) is None


def buys_pairs_and_widely_used_units_before_choosing_test():
    """목표 덱을 정하기 전에는 짝과 여러 후보 덱에 두루 들어가는 유닛을 산다."""
    from meta.human_bot import HumanPolicy
    from meta.human_deck import SPREAD
    p = item_player([Unit(name='jhin', stars=1, items=[], chosen=False)], [])
    p.gold, p.chosen = 10, False
    policy = HumanPolicy(None, None, [], random.Random(0))
    rare = min(SPREAD, key=SPREAD.get)
    assert policy.buy(p, [rare, 'jhin', rare, rare, rare], OPEN) == '3_1'
    assert SPREAD['shen'] >= 6 and policy.buy(p, [rare, 'shen', rare, rare, rare], OPEN) == '3_1'


def late_deck_is_more_than_half_four_cost_test():
    """후반 덱은 느린 리롤 덱이 아니면서 4코스트 이상 유닛이 절반을 넘는 덱이다(황혼 둘·신성·신비술사 둘, 설계 10절). 딱 절반인
    Chosen Keepers는 아니다."""
    from meta.human_bot import KNOBS, late_deck
    from meta.lobby import BOARDS
    by = {b['name']: b for b in BOARDS}
    assert late_deck(by['Chosen Dusks'], KNOBS) and late_deck(by['Chosen Divines'], KNOBS)
    assert not late_deck(by['Chosen Warlords'], KNOBS) and not late_deck(by['Chosen Keepers'], KNOBS)
    assert not late_deck(None, KNOBS)
    assert sum(late_deck(b, KNOBS) for b in BOARDS) == 5


def late_deck_keeps_stronger_filler_before_4_1_test():
    """후반 덱은 4-1 전에는 덱 유닛을 고집하지 않고 가진 것 중 값(비용 × 3^(별-1))이 큰 유닛으로 보드를 채운다(설계 10절):
    벤치의 1성 리븐(값 4)은 보드의 2성 파이크(값 6)를 밀어내지 못하고, 1성 파이크(값 2)는 밀어낸다. 4-1부터는 덱 봇 규칙대로
    덱 유닛을 올린다."""
    from Simulator.utils import x_y_to_1d_coord
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['pyke'], bench_units=['riven'])
    p.board[0][0].stars = 2
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    policy.last_round = 10
    assert policy.swap(p) is None
    policy.last_round = 15
    assert policy.swap(p) == f'5_{x_y_to_1d_coord(0, 0)}_28'
    p.board[0][0].stars = 1
    policy.last_round = 10
    assert policy.swap(p) == f'5_{x_y_to_1d_coord(0, 0)}_28'


def late_deck_buys_copies_of_bench_units_before_4_1_test():
    """4-1 전 후반 덱은 벤치 유닛의 사본도 산다(보드 유닛의 사본은 모든 덱이 4-1 전까지 산다). 4-1부터는 안 산다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['vayne'], bench_units=['garen'])
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    policy.last_round = 10
    assert policy.buy(p, ['jax', 'garen', 'jax', 'jax', 'jax'], OPEN) == '3_1'
    policy.last_round = 15
    assert policy.buy(p, ['jax', 'garen', 'jax', 'jax', 'jax'], OPEN) is None


def late_deck_does_not_switch_deck_before_4_1_test():
    """후반 덱은 4-1 전에는 갈아타지 않는다(그동안 보드가 덱을 안 따르니 점수가 덱을 말해 주지 않는다). 4-1부터는 문턱 규칙대로
    갈아탄다. 총사령관 유닛 여섯을 든 황혼 봇은 3-2엔 그대로, 4-1엔 총사령관으로."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['garen', 'nidalee', 'jarvaniv', 'pyke', 'vi', 'katarina'])
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    policy.choose_decks = True
    policy.last_round = 10
    policy.pick_deck(p, 10)
    assert policy.board['name'] == 'Chosen Dusks' and policy.switches == 0
    policy.last_round = 15
    policy.pick_deck(p, 15)
    assert policy.board['name'] == 'Chosen Warlords' and policy.switches == 1


def late_deck_sells_single_before_pair_before_4_1_test():
    """4-1 전 후반 덱은 벤치가 차면 덱 밖 유닛 중 사본이 없는 것부터, 그다음 값이 작은 것부터 판다(짝을 깨지 않는다). 4-1부터는
    덱 봇 규칙대로 벤치 앞의 덱 밖 유닛을 판다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['vayne'], bench_units=['garen', 'garen', 'jax', 'nidalee', 'nidalee', 'pyke', 'pyke', 'vi', 'vi'])
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    policy.last_round = 10
    assert p.bench_full() and policy.sell(p) == f'4_{28 + 2}'
    policy.last_round = 15
    assert policy.sell(p) == '4_28'


def late_deck_delays_carry_item_transfer_before_4_1_test():
    """4-1 전 후반 덱은 캐리 아이템 옮기기(아이템을 맡아 둔 덱 밖 유닛 팔기)를 미룬다. 2성 가렌이 진의 추천 아이템을 들고 있고
    1성 진이 보드에 있을 때, 3-2에는 가렌을 팔지 않고 4-1에는 판다."""
    from Simulator.utils import x_y_to_1d_coord
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['jhin', 'garen'])
    p.board[1][0].stars, p.board[1][0].items = 2, [dusks['items']['jhin'][0]]
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    sell = f'4_{x_y_to_1d_coord(1, 0)}'
    assert policy(p, ['jax'] * 5, 10, OPEN) != sell
    assert policy(p, ['jax'] * 5, 15, OPEN) == sell


def flex_board_prefers_synergy_over_raw_value_test():
    """4-1 전 후반 덱의 보드 점수는 유닛 값의 합 + 켜진 특성에 든 인원 × syn_point(2)다(설계 10절 시너지, 2026-10-29). 엘리스·파이크·
    2성 가렌 보드에 벤치 칼리스타가 오면, 값만 보면 엘리스(1)를 내리지만 사교도 3을 켜려면 가렌(3)을 내려야 한다(점수 6 → 12)."""
    from Simulator.utils import x_y_to_1d_coord
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['elise', 'pyke', 'garen'], bench_units=['kalista'])
    p.board[2][0].stars = 2
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    policy.last_round = 10
    assert policy.swap(p) == f'5_{x_y_to_1d_coord(2, 0)}_28'
    p = deck_player(['elise', 'pyke', 'garen'], bench_units=['nidalee'])  # 특성을 못 켜는 1코스트는 아무도 못 밀어낸다
    p.board[2][0].stars = 2
    policy.last_round = 10
    assert policy.swap(p) is None


def flex_buys_unit_that_turns_on_a_trait_test():
    """4-1 전 후반 덱은 상점의 3코스트 이하 유닛 중 보드의 특성을 켜거나 늘리는 것(시너지 이득이 있는 것)을 산다. 엘리스·파이크 보드에
    칼리스타(사교도 3)는 사고, 가렌(아무 특성도 안 켬)은 안 산다. 4-1부터는 안 산다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['elise', 'pyke'])
    p.max_units = 3
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    policy.last_round = 10
    assert policy.buy(p, ['garen', 'kalista', 'garen', 'garen', 'garen'], OPEN) == '3_1'
    assert policy.buy(p, ['garen'] * 5, OPEN) is None
    policy.last_round = 15
    assert policy.buy(p, ['garen', 'kalista', 'garen', 'garen', 'garen'], OPEN) is None


def flex_puts_bench_unit_on_board_before_selling_test():
    """4-1 전 후반 덱은 벤치가 꽉 차도 보드를 좋게 하는 교체를 팔기보다 먼저 한다(방금 산 시너지 조각을 팔아 버리지 않게). 벤치에
    칼리스타와 사본 없는 1코스트 여덟이 있으면, 파는 대신 칼리스타를 가렌 자리에 올린다."""
    from Simulator.utils import x_y_to_1d_coord
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    dusks = next(b for b in BOARDS if b['name'] == 'Chosen Dusks')
    p = deck_player(['elise', 'pyke', 'garen'], bench_units=['kalista', 'nidalee', 'maokai', 'twistedfate', 'diana', 'lissandra',
                                                            'fiora', 'yasuo', 'wukong'])
    p.board[2][0].stars = 2
    policy = HumanPolicy(p.default_agent, dusks, [], random.Random(0))
    assert p.bench_full() and policy(p, ['jax'] * 5, 10, OPEN) == f'5_{x_y_to_1d_coord(2, 0)}_28'


def no_dup_swaps_a_duplicate_for_a_fresh_bench_unit_only_when_the_score_rises_test():
    """손잡이 no_dup(audit/fidelity.md 17절): 보드에 같은 이름이 두 장이면 겹친 장을 벤치의 새 이름 유닛과 바꾼다. 보드 점수
    (값 + 시너지)가 오를 때만 바꾸고, 선택받은 자는 내리지 않는다. 손잡이를 끄면(기본) 아무것도 하지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    names = SHOOTERS4 + ['jhin', 'jhin', 'garen', 'vi']
    on = lambda: HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), knobs={'no_dup': True})
    assert KNOBS['no_dup'] is False
    assert on().undup(full_board(names)) == f'5_{4 * 4}_28'  # 요네(5) > 진 1성(4): 앞의 진을 내린다
    assert on().undup(full_board(names, bench_names=('fiora',))) is None  # 피오라(1)는 진(4)보다 못하고 켜는 특성도 없다
    assert on().undup(full_board(names, bench_names=('jhin',))) is None  # 벤치도 같은 이름이면 바꿀 것이 없다
    p = full_board(names)
    p.chosen = p.board[4][0].chosen = 'sharpshooter'
    assert on().undup(p) == f'5_{4 * 5}_28'  # 선택받은 자는 두고 다른 장을 내린다
    assert on().undup(full_board(SHOOTERS4 + ['jhin', 'garen', 'vi', 'kennen'])) is None  # 겹친 이름이 없으면 그대로


def no_dup_fills_an_empty_slot_with_a_fresh_unit_test():
    """보드에 빈자리가 생기면 기본 봇 규칙은 벤치 첫 유닛을 올려서, 그것이 보드에 있는 이름이면 겹친다. 손잡이 no_dup을 켜면
    보드에 없는 이름의 벤치 유닛을 먼저 올린다. 벤치에 새 이름이 없으면 지금처럼 채운다."""
    from meta.human_bot import HumanPolicy
    shop = ['garen'] * 5
    p = deck_player(['jhin', 'vayne', 'teemo'], ['jhin', 'yone'], gold=0)
    p.max_units += 1
    off = HumanPolicy(p.default_agent, SHARPSHOOTERS, [], random.Random(0))
    assert off(p, shop, 12, OPEN).startswith('5_28_')  # 벤치 첫 칸의 진을 올려 겹친다
    on = HumanPolicy(p.default_agent, SHARPSHOOTERS, [], random.Random(0), knobs={'no_dup': True})
    assert on(p, shop, 12, OPEN).startswith('5_29_')  # 요네를 올린다
    p = deck_player(['jhin', 'vayne', 'teemo'], ['jhin'], gold=0)
    p.max_units += 1
    on = HumanPolicy(p.default_agent, SHARPSHOOTERS, [], random.Random(0), knobs={'no_dup': True})
    assert on(p, shop, 12, OPEN).startswith('5_28_')  # 새 이름이 없으면 빈자리를 그대로 채운다


def low_eight_knob_saves_for_level_8_at_low_health_test():
    """손잡이 low_eight(audit/fidelity.md 19절): 보통 덱이 4-2부터 레벨 7이고 체력이 40 아래일 때 레벨 8을 먼저 본다. 지금 골드로 8에
    닿으면 올리고, 못 닿으면 경험치를 사지 않는다. 그때 체력이 20 이상이면 굴리지도 않고 모으고, 20 아래면 교과서대로 다 굴린다.
    체력 40 이상, 4-1까지, 레벨 8부터, 느린 리롤 덱은 교과서 그대로다. 손잡이를 끄면(기본) 교과서 그대로다."""
    from meta.human_bot import KNOBS, HumanPolicy
    from meta.human_macro import low_eight_plan

    def numbers(slot, level, gold, hp, exp=0, **knobs):
        p = item_player([Unit(name='garen', stars=2, items=[])], [])
        p.level, p.gold, p.health, p.exp, p.max_level = level, gold, hp, exp, 9
        p.level_costs = [0, 2, 2, 6, 10, 20, 36, 56, 80, 100]
        policy = HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), knobs)
        policy.mode = 'win'
        return policy.macro_plan(p, slot)

    on = {'low_eight': True}
    assert KNOBS['low_eight'] is False
    assert numbers(16, 7, 33, 35) == (7, 10, False)            # 교과서: 4-2, 체력 35면 레벨 7에서 10골드까지 굴린다
    assert numbers(16, 7, 33, 35, **on) == (7, None, False)    # 켜면 굴리지 않고 모은다(56이 모자란데 33골드)
    assert numbers(18, 7, 26, 27) == (8, 10, False)            # 교과서: 4-5, 닿지 못해도 경험치를 산다
    assert numbers(18, 7, 26, 27, **on) == (7, None, False)    # 켜면 사지 않고 모은다
    assert numbers(18, 7, 26, 27, exp=32, **on) == (8, 10, False)   # 24가 모자라고 26골드: 닿으니 올리고, 그 뒤는 10골드까지 굴린다
    assert numbers(16, 7, 60, 35, **on) == (8, 10, False)      # 4-2라도 닿으면 올린다
    assert numbers(18, 7, 26, 15, **on) == (7, 0, False)       # 체력 20 아래에 못 닿으면 다 굴린다
    assert numbers(18, 7, 60, 15, **on) == (8, 0, False)       # 체력 20 아래라도 닿으면 올리고 다 굴린다
    for case in ((18, 7, 26, 45), (15, 7, 26, 35), (19, 8, 26, 35), (10, 5, 10, 35)):   # 체력 40 이상, 4-1, 레벨 8, 3단계
        assert numbers(*case, **on) == numbers(*case)
    assert low_eight_plan((8, 10, False), 18, 7, 26, 56, 27, True, KNOBS) == (8, 10, False)   # 느린 리롤 덱은 그대로


def free_items_sells_benched_off_deck_item_holder_test():
    """손잡이 free_items(audit/fidelity.md 18절): 벤치의 덱 밖 유닛이 아이템을 들고 있으면 판다(아이템이 아이템 칸으로 돌아온다).
    덱 유닛, 선택받은 자, 아이템이 없는 유닛은 두고, 아이템 칸에 자리가 모자라면 팔지 않는다. 손잡이를 끄면(기본) 아무것도 하지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    on = lambda: HumanPolicy(None, SHARPSHOOTERS, [], random.Random(0), knobs={'free_items': True})
    held = lambda *names: full_board(FIVE_BOARD, bench_names=names)
    assert KNOBS['free_items'] is False
    p = held('garen', 'fiora')
    p.bench[1].items = ['bramble_vest', 'chain_vest']
    assert on().free_holder(p) == '4_29'  # 아이템을 든 피오라(덱 밖)를 판다. 아이템이 없는 가렌은 둔다
    p.item_bench = ['bf_sword'] * 9 + [None]
    assert on().free_holder(p) is None  # 아이템 둘이 돌아올 자리가 없다
    p.bench[1].items = ['thieves_gloves', 'zephyr', 'bf_sword']
    assert on().free_holder(p) == '4_29'  # 도적의 장갑이 빌려준 둘은 돌아오지 않아서 한 자리면 된다
    p = held('azir')
    p.bench[0].items = ['bramble_vest']
    assert on().free_holder(p) is None  # 덱 유닛은 두다
    p = held('fiora')
    p.bench[0].items, p.bench[0].chosen = ['bramble_vest'], 'duelist'
    assert on().free_holder(p) is None  # 선택받은 자는 두다(sell_chosen이 본다)
    p = deck_player(['jhin', 'vayne', 'teemo'], ['fiora'], gold=0)  # 진짜 플레이어로 정책 전체를 부른다
    p.bench[0].items = ['bramble_vest']
    shop = ['garen'] * 5
    assert HumanPolicy(p.default_agent, SHARPSHOOTERS, [], random.Random(0))(p, shop, 22, OPEN) != '4_28'
    assert HumanPolicy(p.default_agent, SHARPSHOOTERS, [], random.Random(0), knobs={'free_items': True})(p, shop, 22, OPEN) == '4_28'


def early_chosen_buys_an_off_deck_chosen_only_when_the_board_gets_stronger_test():
    """손잡이 early_chosen(audit/fidelity.md 20절): 선택받은 자가 없고 4-1 전이면 상점의 선택받은 자를 덱 밖이어도 산다. 다만 지금 보드가
    세질 때만이다(빈자리가 있거나, 보드 유닛 하나와 바꾸면 보드 점수가 오를 때). 덱을 정하기 전에는 1코스트도 산다. 손잡이를 끄면
    (기본) 덱 유닛의 것만 사고, 덱을 정하기 전에는 2코스트부터만 산다."""
    from meta.human_bot import KNOBS, HumanPolicy
    from meta.human_deck import SPREAD
    assert KNOBS['early_chosen'] is False

    def policy(on=True, slot=9, board=SHARPSHOOTERS):
        pol = HumanPolicy(None, board, [], random.Random(0), knobs={'early_chosen': on})
        pol.last_round = slot
        return pol
    shop = ['fiora', 'vi_brawler_c', 'fiora', 'fiora', 'fiora']
    p = full_board(SHOOTERS4, bench_names=())  # 1성 넷으로 꽉 찬 보드(값 1, 1, 2, 3)
    p.gold = 6
    assert policy(on=False).buy(p, shop, OPEN) is None  # 끄면 덱 밖 선택받은 자는 사지 않는다
    assert policy().buy(p, shop, OPEN) == '3_1'  # 바이 2성(값 6)이 1성 1코스트(값 1)보다 세다
    p.gold = 5
    assert policy().buy(p, shop, OPEN) is None  # 6골드가 없다
    p.gold, p.chosen = 6, 'dusk'
    assert policy().buy(p, shop, OPEN) is None  # 이미 선택받은 자를 들고 있다
    p.chosen = False
    assert policy(slot=15).buy(p, shop, OPEN) is None  # 4-1부터는 덱 유닛의 것만 산다
    duel = ['fiora', 'fiora_duelist_c', 'fiora', 'fiora', 'fiora']
    assert policy().buy(p, duel, OPEN) == '3_1'  # 피오라 선택받은 자(결투가)는 혼자 결투가 2를 켠다. 명사수 넷이 셋이 돼도 점수가 오른다(50절)
    weak = ['fiora', 'elise_cultist_c', 'fiora', 'fiora', 'fiora']
    assert policy().buy(p, weak, OPEN) is None  # 엘리스 선택받은 자(사교도)는 사교도 둘이라 안 켜진다(셋부터). 명사수 넷만 깨져 점수가 안 오른다
    p.max_units += 1
    assert policy().buy(p, weak, OPEN) == '3_1'  # 빈자리가 있으면 올리기만 해도 세진다
    q = item_player(plain(['fiora']), [])  # 덱을 정하기 전(1단계)
    q.chosen, q.gold, q.level, q.num_units_in_play, q.max_units = False, 3, 2, 1, 2
    rare = min(SPREAD, key=SPREAD.get)
    first = ['garen_vanguard_c', rare, rare, rare, rare]
    assert policy(slot=1, board=None).buy(q, first, OPEN) == '3_0'
    assert policy(on=False, slot=1, board=None).buy(q, first, OPEN) is None
    r = deck_player(['jhin', 'vayne', 'teemo'], [], gold=6)  # 진짜 플레이어로 정책 전체를 부른다
    shop = ['vi_brawler_c', 'fiora', 'fiora', 'fiora', 'fiora']
    assert HumanPolicy(r.default_agent, SHARPSHOOTERS, [], random.Random(0), knobs={'early_chosen': True})(r, shop, 9, OPEN) == '3_0'
    assert HumanPolicy(r.default_agent, SHARPSHOOTERS, [], random.Random(0))(r, shop, 9, OPEN) != '3_0'


def early_chosen_fields_keeps_and_releases_the_guest_test():
    """손잡이 early_chosen(audit/fidelity.md 20절): 4-1 전에는 벤치의 덱 밖 선택받은 자를 보드 점수가 가장 오르는 유닛과 바꿔 올리고
    (빈자리가 있으면 거기에), 원하는 유닛으로 쳐서 덱 유닛이 밀어내지 않는다. 보드에 있는 동안은 팔지 않고, 벤치에 있는데 올려도
    세지지 않으면 판다. 4-1부터는 올리지 않고, 벤치로 내려오면 판다. 손잡이를 끄면(기본) 덱 밖 선택받은 자를 지금처럼 바로 판다."""
    from meta.human_bot import HumanPolicy

    def policy(on=True, slot=9, agent=None):
        pol = HumanPolicy(agent, None, [], random.Random(0), knobs={'early_chosen': on})
        pol.set_board(SHARPSHOOTERS)
        pol.last_round = slot
        return pol

    def held(name, trait):
        p = full_board(SHOOTERS4, bench_names=(name,))
        p.bench[0].stars, p.bench[0].chosen, p.chosen = 2, trait, trait
        return p
    p = held('vi', 'brawler')
    assert policy().host(p) == '5_0_28'  # 값이 가장 작은 니달리(칸 0)와 바꾼다
    assert 'vi' in policy().wanted(p) and 'vi' not in policy(slot=15).wanted(p) and 'vi' not in policy(on=False).wanted(p)
    assert policy(slot=15).host(p) is None  # 4-1부터는 올리지 않는다
    assert policy(slot=15).sell_chosen(p) == '4_28'  # 벤치의 덱 밖 선택받은 자는 판다
    assert policy().host(held('fiora', 'duelist')) == '5_0_28'  # 피오라 선택받은 자(결투가)는 혼자 결투가 2를 켜서 올리면 세진다(50절)
    weak = held('elise', 'cultist')
    assert policy().host(weak) is None and policy().sell_chosen(weak) == '4_28'  # 올려도 세지지 않으면 판다(사교도는 셋부터라 둘로는 안 켜진다)
    on_board = full_board(SHOOTERS4 + ['vi'], bench_names=(), chosen=('vi',))
    on_board.chosen = 'warlord'
    assert policy().sell_chosen(on_board) is None and policy(slot=15).sell_chosen(on_board) is None  # 보드에 있으면 둔다
    assert policy(on=False).sell_chosen(on_board) == f'4_{4 * 4}'  # 끄면 지금처럼 바로 판다
    r = deck_player(['jhin', 'vayne', 'teemo'], ['vi'], gold=0)  # 빈자리가 있으면 거기에 올린다
    r.max_units += 1
    r.bench[0].chosen = r.chosen = 'brawler'
    assert policy(agent=r.default_agent).host(r).startswith('5_28_')

def trade_chosen_sells_a_cheap_chosen_once_on_a_level_eight_roll_turn_test():
    """손잡이 trade_chosen(audit/fidelity.md 21절): 보통 덱이 레벨 8부터 굴리는 턴에 든 선택받은 자가 2코스트 이하이면(3성은 빼고)
    굴리기 전에 한 번 판다. 3코스트 이상, 느린 리롤 덱, 굴리지 않는 턴, 레벨 7에는 팔지 않는다. 손잡이를 끄면(기본) 팔지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    from meta.lobby import BOARDS
    assert KNOBS['trade_chosen'] is False

    def policy(on=True, board=SHARPSHOOTERS):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': on})
        pol.set_board(board)
        pol.mode, pol.last_round = 'win', 21
        return pol

    def held(name, health=30, bench=False):
        p = full_board(SHOOTERS4 if not bench else [n for n in SHOOTERS4 if n != name], bench_names=(name,) if bench else (), chosen=(name,))
        if bench:
            p.bench[0].chosen = 'sharpshooter'
        p.chosen, p.health = 'sharpshooter', health
        return p
    p, pol = held('vayne'), policy()
    assert pol.macro(p, 21) == '2'  # 체력 30, 30골드, 레벨 8: 굴리는 턴이다
    assert pol.trade(p, 21) == '4_4'  # 1코스트 베인(칸 4)을 판다
    assert pol.trade(p, 21) is None  # 한 판에 한 번만
    def whole(on):  # 진짜 플레이어로 정책 전체를 부른다(행동을 적용하지 않고 열 번 묻는다. 자리 맞추기는 8번에서 그친다)
        r = deck_player(SHOOTERS4, [], gold=30)
        r.level, r.health, r.board[1][0].chosen, r.chosen = 8, 30, 'sharpshooter', 'sharpshooter'
        pol = HumanPolicy(r.default_agent, SHARPSHOOTERS, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': on})
        return [pol(r, ['fiora'] * 5, 21, OPEN) for _ in range(10)]
    assert '4_4' not in whole(False) and '2' in whole(False)
    assert whole(True).index('4_4') < whole(True).index('2')  # 굴리기 전에 판다
    assert policy().trade(held('vayne', bench=True), 21) == '4_28'  # 벤치에 있어도 판다
    assert policy().trade(held('jinx'), 21) is None  # 3코스트는 둔다
    low = held('vayne')
    low.level = 7
    assert policy().trade(low, 21) is None  # 레벨 7
    rich = held('vayne', health=80)
    assert policy().macro(rich, 21) != '2' and policy().trade(rich, 21) is None  # 굴리지 않는 턴
    three = held('vayne')
    three.board[1][0].stars = 3
    assert policy().trade(three, 21) is None  # 3성은 둔다
    assert policy(board=next(b for b in BOARDS if b['slow'])).trade(held('vayne'), 21) is None  # 느린 리롤 덱


def trade_chosen_hires_and_keeps_a_guest_from_level_eight_test():
    """손잡이 trade_chosen(audit/fidelity.md 21절): 레벨 8부터 선택받은 자가 없으면 상점의 덱 밖 선택받은 자도 3코스트 이상이고 지금 보드가
    세지면 산다. 그렇게 든 것은 원하는 유닛으로 쳐서 보드에 올리고 덱 유닛이 밀어내지 않는다. 레벨 7이거나 2코스트 이하면 사지 않는다.
    손잡이를 끄면(기본) 4-1부터는 덱 유닛의 것만 사고 벤치의 덱 밖 것은 판다."""
    from meta.human_bot import HumanPolicy

    def policy(on=True):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': on})
        pol.set_board(SHARPSHOOTERS)
        pol.last_round = 21
        return pol
    assert 'irelia' not in SHARPSHOOTERS['units'] and 'vi' not in SHARPSHOOTERS['units']
    shop = ['fiora', 'irelia_enlightened_c', 'fiora', 'fiora', 'fiora']
    p = full_board(SHOOTERS4, bench_names=())  # 레벨 8, 30골드, 1성 넷으로 꽉 찬 보드
    assert policy().buy(p, shop, OPEN) == '3_1'  # 이렐리아 2성(값 9)이 1성 1코스트(값 1)보다 세다
    assert policy(on=False).buy(p, shop, OPEN) is None  # 끄면 4-1부터는 덱 유닛의 것만 산다
    assert policy().buy(p, ['fiora', 'vi_brawler_c', 'fiora', 'fiora', 'fiora'], OPEN) is None  # 2코스트 덱 밖 것은 사지 않는다
    p.gold = 8
    assert policy().buy(p, shop, OPEN) is None  # 9골드가 없다
    p.gold, p.level = 30, 7
    assert policy().buy(p, shop, OPEN) is None  # 레벨 7
    p.level, p.chosen = 8, 'dusk'
    assert policy().buy(p, shop, OPEN) is None  # 이미 들고 있다

    def held(level=8):
        q = full_board(SHOOTERS4, bench_names=('irelia',))
        q.bench[0].stars, q.bench[0].chosen, q.chosen, q.level = 2, 'enlightened', 'enlightened', level
        return q
    assert policy().host(held()) == '5_0_28' and 'irelia' in policy().wanted(held())  # 값이 가장 작은 니달리(칸 0)와 바꿔 올리고 지킨다
    assert policy(on=False).host(held()) is None and 'irelia' not in policy(on=False).wanted(held())
    assert policy(on=False).sell_chosen(held()) == '4_28'
    assert policy().host(held(7)) is None and 'irelia' not in policy().wanted(held(7)) and policy().sell_chosen(held(7)) == '4_28'


def buy_many_reads_the_shop_itself_when_the_simulator_mask_closes_it_after_one_purchase_test():
    """손잡이 buy_many(audit/fidelity.md 27절): 시뮬레이터의 구매 가능 표시는 상점에서 하나를 사면 다섯 칸이 모두 꺼진다(한 상점에서 하나만
    살 수 있다). 켜면 표시를 실제 상태(칸에 유닛이 있고, 골드가 값 이상이고, 벤치가 안 찼다)로 다시 셈해서 같은 상점에서 더 산다."""
    from Simulator.champion import champion
    from meta.human_bot import attach_human
    closed = [[0] * 37 for _ in range(60)]  # 하나를 산 뒤 시뮬레이터가 주는 표시: 상점 다섯 칸이 모두 꺼져 있다
    shop = ['garen', None, 'vayne', 'garen', 'garen']  # 둘째 칸은 이미 샀다. 베인은 덱 유닛이다
    def seat(on, gold=100):
        p = deck_player(['jhin'], gold=gold)
        p.shop_champions = [n and champion(n) for n in shop]
        attach_human(p, [], random.Random(0), board=SHARPSHOOTERS).knobs['buy_many'] = on
        return p
    assert not seat(False).default_policy(12, shop, closed).startswith('3_')  # 끄면 표시대로 못 산다
    assert seat(True).default_policy(12, shop, closed) == '3_2'
    assert not seat(True, gold=0).default_policy(12, shop, closed).startswith('3_')  # 골드가 모자라면 안 산다
    full = seat(True)
    full.bench = [champion('garen') for _ in full.bench]
    assert not full.default_policy(12, shop, closed).startswith('3_')  # 벤치가 차면 안 산다(시뮬레이터 규칙 그대로)


def five_chosen_sells_a_cheap_chosen_once_at_level_nine_when_healthy_test():
    """손잡이 five_chosen(audit/fidelity.md 30절): 보통 덱이 레벨 9이고 체력이 40 이상이면 든 선택받은 자가 3코스트 이하일 때(3성은 빼고)
    한 번 판다(5코스트 선택받은 자를 기다리려고). 굴리는 턴이 아니어도 판다. 4코스트, 체력 40 미만, 레벨 8, 느린 리롤 덱은 팔지 않는다.
    손잡이를 끄면(기본) 팔지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    from meta.lobby import BOARDS
    assert KNOBS['five_chosen'] is False

    def policy(on=True, board=SHARPSHOOTERS):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': True, 'five_chosen': on})
        pol.set_board(board)
        pol.mode, pol.last_round = 'win', 27
        return pol

    def held(name, health=80, level=9, names=SHOOTERS4):
        p = full_board(names, bench_names=(), chosen=(name,))
        p.chosen, p.health, p.level = 'sharpshooter', health, level
        return p
    p, pol = held('jinx'), policy()
    assert pol.macro(p, 27) != '2'  # 체력 80, 30골드: 굴리는 턴이 아니다
    assert pol.trade(p, 27) == '4_12'  # 3코스트 징크스(칸 12)를 판다
    assert pol.trade(p, 27) is None  # 한 판에 한 번만
    assert policy(on=False).trade(held('jinx'), 27) is None  # 끄면 둔다
    assert policy().trade(held('jinx', health=39), 27) is None  # 체력 40 미만
    assert policy().trade(held('jinx', level=8), 27) is None  # 레벨 8
    assert policy().trade(held('jhin', names=['nidalee', 'vayne', 'teemo', 'jhin']), 27) is None  # 4코스트는 둔다
    three = held('jinx')
    three.board[3][0].stars = 3
    assert policy().trade(three, 27) is None  # 3성은 둔다
    assert policy(board=next(b for b in BOARDS if b['slow'])).trade(held('jinx'), 27) is None  # 느린 리롤 덱


def five_chosen_waits_for_a_five_cost_chosen_test():
    """손잡이 five_chosen(audit/fidelity.md 30절): 레벨 9에서 선택받은 자를 판 뒤 체력이 40 이상인 동안은 5코스트 선택받은 자만 산다. 더 싼
    선택받은 자는 덱 유닛의 것이어도 지나친다. 체력이 40 아래로 내려가면 평소대로 다시 든다. 판 적이 없거나 손잡이를 끄면 평소대로다."""
    from meta.human_bot import HumanPolicy

    def policy(on=True, sold=True):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': True, 'five_chosen': on})
        pol.set_board(SHARPSHOOTERS)
        pol.last_round, pol.traded9 = 27, sold
        return pol

    def seat(health=80):
        p = full_board(SHOOTERS4, bench_names=())
        p.level, p.health = 9, health
        return p
    cheap = ['fiora', 'jinx_sharpshooter_c', 'fiora', 'fiora', 'fiora']  # 덱 유닛의 3코스트 선택받은 자
    assert policy().buy(seat(), cheap, OPEN) is None  # 기다린다
    assert policy(sold=False).buy(seat(), cheap, OPEN) == '3_1'  # 판 적이 없으면 평소대로 산다
    assert policy(on=False).buy(seat(), cheap, OPEN) == '3_1'  # 끄면 평소대로 산다
    assert policy().buy(seat(health=39), cheap, OPEN) == '3_1'  # 체력이 40 아래면 기다리지 않는다
    assert policy().buy(seat(), ['fiora', 'yone_exile_c', 'fiora', 'fiora', 'fiora'], OPEN) == '3_1'  # 5코스트 선택받은 자는 산다
    gone = list(OPEN)
    gone[47] = [0, *OPEN[47][1:]]
    assert policy().buy(seat(), [None, 'jinx_sharpshooter_c', 'fiora', 'fiora', 'fiora'], gone) is None  # 이미 사서 빈 칸이 있어도 된다


def swap_cost_max_three_keeps_four_costs_test():
    """손잡이 swap_cost_max를 3으로 내리면 5코스트를 올리려고 4코스트를 내리지 않는다(audit/fidelity.md 32절). 내릴 싼 유닛이 없으면
    5코스트는 벤치에 둔다. 기본값(4)은 곁가지 4코스트(쉔)를 내리고 덱 밖으로 친다."""
    from meta.human_bot import HumanPolicy
    from meta.lobby import BOARDS
    divines = next(b for b in BOARDS if b['name'] == 'Chosen Divines')  # 캐리는 워윅·요네, 신성은 4명부터 계열
    names = ['jax', 'irelia', 'lux', 'warwick', 'shen', 'morgana']  # 신성 딱 4명 + 곁가지 4코스트 둘
    policy = HumanPolicy(None, divines, [], random.Random(0))
    assert policy.swap(full_board(names, bench_names=('zilean',))) == f'5_{4 * 4}_28' and policy.dropped == {'shen'}
    keep = HumanPolicy(None, divines, [], random.Random(0), knobs={'swap_cost_max': 3})
    assert keep.swap(full_board(names, bench_names=('zilean',))) is None and 'shen' in keep.units and not keep.dropped
    assert keep.swap(full_board(names + ['janna'], bench_names=('zilean',))) == f'5_{4 * 6}_28'  # 싼 곁가지(잔나)가 있으면 그것을 내린다


def chosen_fit_sells_off_deck_chosen_on_each_level_eight_roll_turn_test():
    """손잡이 chosen_fit(audit/fidelity.md 34절): 보통 덱이 레벨 8에서 골드가 30 이상인 굴리는 턴(크게 굴리는 턴)에 든 선택받은 자가 덱 밖
    것이면 판다. 한 라운드에 한 번이고 그 라운드에 산 것은 두며, 판 횟수에 끝은 없다. 덱 유닛의 것은 21절 규칙과 달리 2코스트 이하여도 둔다.
    다만 아이템 받는 유닛의 것이 아니면 체력이 40 이상일 때 한 판에 한 번 판다. 굴리지 않는 턴, 골드 30 미만, 레벨 7·9, 3성, 느린 리롤 덱은
    팔지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    from meta.lobby import BOARDS
    assert KNOBS['chosen_fit'] is False and KNOBS['fit_gold'] == 30

    def policy(on=True, board=SHARPSHOOTERS, rnd=21):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': on})
        pol.set_board(board)
        pol.mode, pol.last_round = 'win', rnd
        return pol

    def seat(names, name, health=30, gold=30, level=8):
        p = full_board(names, bench_names=(), chosen=(name,))
        u = next(u for row in p.board for u in row if u and u.chosen)
        p.chosen, p.health, p.gold, p.level = u.chosen, health, gold, level
        return p

    def held_at_start(pol, p):  # 라운드를 시작할 때 이미 들고 있었다(그 라운드에 산 것이 아니다)
        pol.round_chosen = next((u.name, u.chosen) for row in p.board for u in row if u and u.chosen)
        return pol

    def sells(p, **kw):
        return held_at_start(policy(**kw), p).trade(p, kw.get('rnd', 21))
    off = SHOOTERS4 + ['irelia']  # 이렐리아(3코스트)는 덱 밖이다. 칸 16
    pol = held_at_start(policy(), seat(off, 'irelia'))
    assert pol.macro(seat(off, 'irelia'), 21) == '2'  # 체력 30, 30골드, 레벨 8: 굴리는 턴이다
    assert pol.trade(seat(off, 'irelia'), 21) == '4_16' and pol.fit_sold_unit == ('irelia', 3)
    assert pol.trade(seat(off, 'irelia'), 21) is None  # 한 라운드에 한 번
    pol.last_round = 22
    assert held_at_start(pol, seat(off, 'irelia')).trade(seat(off, 'irelia'), 22) == '4_16'  # 다음 굴리는 턴에 또 판다
    pol.last_round, pol.round_chosen = 23, None  # 이 라운드에 샀다
    assert pol.trade(seat(off, 'irelia'), 23) is None
    assert sells(seat(off, 'irelia'), on=False) is None  # 끄면 21절 규칙: 3코스트는 둔다
    assert sells(seat(off, 'irelia', health=80)) is None  # 굴리지 않는 턴
    small = seat(off, 'irelia', gold=29)
    assert policy().macro(small, 21) == '2' and sells(small) is None  # 굴리는 턴이어도 골드가 30 미만이면 두고 조금 굴린다
    assert sells(seat(off, 'irelia', level=7)) is None and sells(seat(off, 'irelia', level=9)) is None
    three = seat(off, 'irelia')
    three.board[4][0].stars = 3
    assert sells(three) is None  # 3성은 둔다
    assert sells(seat(off, 'irelia'), board=next(b for b in BOARDS if b['slow'])) is None  # 느린 리롤 덱
    assert sells(seat(SHOOTERS4, 'vayne')) is None  # 덱 유닛 베인(1코스트)은 둔다
    assert sells(seat(SHOOTERS4, 'vayne'), on=False) == '4_4'  # 21절 규칙은 판다
    rich = seat(SHOOTERS4, 'vayne', health=50, gold=40)
    pol = held_at_start(policy(rnd=18), rich)
    assert pol.macro(rich, 18) == '2' and pol.trade(rich, 18) == '4_4' and pol.fit_hunt == 18  # 아이템 받는 유닛이 아니고 넉넉하다
    again = seat(SHOOTERS4, 'vayne', health=50, gold=60)
    pol.last_round = 19
    assert pol.macro(again, 19) == '2' and held_at_start(pol, again).trade(again, 19) is None  # 한 판에 한 번
    assert sells(seat(SHOOTERS4, 'vayne', health=39, gold=40), rnd=18) is None  # 체력 40 미만
    poor = seat(SHOOTERS4, 'vayne', health=50, gold=29)
    assert policy(rnd=18).macro(poor, 18) == '2' and sells(poor, rnd=18) is None  # 골드 30 미만
    holder = ['nidalee', 'vayne', 'teemo', 'jhin']  # 진은 아이템 받는 유닛이다. 칸 12
    assert sells(seat(holder, 'jhin', health=50, gold=40), rnd=18) is None


def chosen_fit_buys_deck_chosen_first_and_filters_cheaper_after_selling_test():
    """손잡이 chosen_fit(audit/fidelity.md 34절): 보통 덱이 레벨 8이고 선택받은 자가 없으면 덱 유닛의 것을 먼저 사고, 그 가운데 아이템 받는 유닛의
    것을 가장 먼저 산다. 덱에 맞는 것이 없으면 21절 규칙대로 덱 밖 것을 잠깐 들되, 덱 밖 것을 판 라운드에 굴리는 동안에는 판 것보다 싼 것과
    같은 이름은 사지 않는다. 아이템 받는 유닛을 노리려고 판 라운드에는 굴리는 동안 그 유닛들의 것만 산다. 레벨 9와 손잡이를 끈 경우는 그대로다."""
    from meta.human_bot import HumanPolicy

    def policy(on=True, rnd=21):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': on})
        pol.set_board(SHARPSHOOTERS)
        pol.mode, pol.last_round = 'win', rnd
        return pol

    def seat(health=30, gold=30, level=8):
        p = full_board(SHOOTERS4, bench_names=())
        p.health, p.gold, p.level = health, gold, level
        return p
    off = ['fiora', 'irelia_enlightened_c', 'fiora', 'fiora', 'fiora']  # 덱 밖 이렐리아뿐
    both = ['fiora', 'irelia_enlightened_c', 'fiora', 'jarvaniv_keeper_c', 'fiora']  # 덱 유닛 자르반(아이템은 안 받는다)
    holder = ['fiora', 'jarvaniv_keeper_c', 'fiora', 'riven_dusk_c', 'fiora']  # 리븐은 아이템 받는 유닛이다
    assert policy().macro(seat(), 21) == '2' and policy().macro(seat(health=80), 21) != '2'
    assert policy().buy(seat(), both, OPEN) == '3_3'  # 덱 유닛의 것이 먼저
    assert policy(on=False).buy(seat(), both, OPEN) == '3_1'  # 끄면 상점 순서대로 보드가 세지는 첫 것
    assert policy().buy(seat(), holder, OPEN) == '3_3'  # 아이템 받는 유닛의 것이 가장 먼저
    assert policy().buy(seat(), off, OPEN) == '3_1'  # 덱에 맞는 것이 없으면 덱 밖 것을 잠깐 든다
    four = policy()
    four.fit_sold, four.fit_sold_unit = 21, ('warwick', 4)  # 이 라운드에 4코스트 덱 밖 워윅을 팔았다
    assert four.buy(seat(), off, OPEN) is None  # 판 것보다 싼 이렐리아(3코스트)는 사지 않는다
    assert four.buy(seat(), ['fiora', 'ashe_elderwood_c', 'fiora', 'fiora', 'fiora'], OPEN) == '3_1'  # 같은 코스트 애쉬는 든다
    assert four.buy(seat(health=80), off, OPEN) == '3_1'  # 굴리지 않을 때는 거르지 않는다
    same = policy()
    same.fit_sold, same.fit_sold_unit = 21, ('irelia', 3)
    assert same.buy(seat(), off, OPEN) is None  # 판 것과 같은 이름은 사지 않는다
    assert same.buy(seat(), ['fiora', 'kalista_duelist_c', 'fiora', 'fiora', 'fiora'], OPEN) == '3_1'
    same.last_round = 22
    assert same.buy(seat(), off, OPEN) == '3_1'  # 다음 라운드에는 거르지 않는다
    hunt = policy()
    hunt.fit_hunt = 21
    assert hunt.buy(seat(), both, OPEN) is None and hunt.buy(seat(), holder, OPEN) == '3_3'  # 노리는 라운드: 아이템 받는 유닛의 것만
    assert policy().buy(seat(level=9), off, OPEN) == '3_1'  # 레벨 9는 그대로
    assert policy(on=False).buy(seat(), off, OPEN) == '3_1'


def chosen_fit_remembers_what_was_held_when_the_round_started_test():
    """손잡이 chosen_fit(audit/fidelity.md 34절): 라운드의 첫 호출 때 든 선택받은 자를 적어 둔다(그 라운드에 산 것은 팔지 않으려고)."""
    from meta.human_bot import HumanPolicy
    r = deck_player(SHOOTERS4, [], gold=30)
    r.level, r.health, r.board[1][0].chosen, r.chosen = 8, 30, 'sharpshooter', 'sharpshooter'
    pol = HumanPolicy(r.default_agent, SHARPSHOOTERS, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': True})
    pol(r, ['fiora'] * 5, 21, OPEN)
    assert pol.round_chosen == ('vayne', 'sharpshooter')
    r.board[1][0].chosen = r.chosen = False
    pol(r, ['fiora'] * 5, 21, OPEN)
    assert pol.round_chosen == ('vayne', 'sharpshooter')  # 같은 라운드에서는 그대로
    pol(r, ['fiora'] * 5, 22, OPEN)
    assert pol.round_chosen is None


def chosen_fit_cheap_sells_cheap_deck_chosen_on_each_big_roll_turn_test():
    """손잡이 fit_cheap(audit/fidelity.md 35절, chosen_fit 위에서 쓴다): 레벨 8에서 골드가 30 이상인 굴리는 턴(크게 굴리는 턴)에 든 선택받은
    자가 아이템 받는 유닛이 아닌 1~2코스트 덱 유닛의 것이면 체력과 상관없이 판다. 한 라운드에 한 번이고 판 횟수에 끝은 없다. 아이템 받는
    유닛이 아닌 3코스트 이상 덱 유닛의 것은 둔다(34절은 체력 40 이상이면 한 판에 한 번 팔았다). 굴리지 않는 턴과 골드 30 미만은 팔지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    assert KNOBS.get('fit_cheap') is False

    def policy(cheap=True, rnd=21):
        pol = HumanPolicy(None, None, [], random.Random(0),
                          knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': True, 'fit_cheap': cheap})
        pol.set_board(SHARPSHOOTERS)
        pol.mode, pol.last_round = 'win', rnd
        return pol

    def seat(name, health=30, gold=30):
        p = full_board(SHOOTERS4, bench_names=(), chosen=(name,))
        u = next(u for row in p.board for u in row if u and u.chosen)
        p.chosen, p.health, p.gold, p.level = u.chosen, health, gold, 8
        return p

    def sells(p, pol):  # 라운드를 시작할 때 이미 들고 있었다
        pol.round_chosen = next((u.name, u.chosen) for row in p.board for u in row if u and u.chosen)
        return pol.trade(p, pol.last_round)
    pol = policy()
    assert pol.macro(seat('vayne'), 21) == '2' and sells(seat('vayne'), pol) == '4_4' and pol.fit_hunt == 21  # 체력 30이어도 판다
    pol.last_round = 22
    assert sells(seat('nidalee'), pol) == '4_0'  # 다음 굴리는 턴에 또 판다
    assert sells(seat('vayne'), policy(cheap=False)) is None  # 34절 규칙: 체력 40 미만이면 둔다
    assert sells(seat('teemo'), policy()) == '4_8'  # 2코스트도 판다
    assert sells(seat('jinx', health=50, gold=40), policy(rnd=18)) is None  # 3코스트 덱 유닛(케넨·징크스)의 것은 둔다
    assert sells(seat('jinx', health=50, gold=40), policy(cheap=False, rnd=18)) == '4_12'  # 34절 규칙은 노리려고 판다
    assert sells(seat('vayne', health=80), policy()) is None  # 굴리지 않는 턴
    assert sells(seat('vayne', gold=29), policy()) is None  # 골드 30 미만


def chosen_fit_cheap_looks_for_holder_or_three_plus_deck_chosen_after_selling_test():
    """손잡이 fit_cheap(audit/fidelity.md 35절): 싼 덱 유닛의 것을 판 라운드에 굴리는 동안에는 아이템 받는 유닛의 것과 3코스트 이상 덱 유닛의
    것만 사고 다른 선택받은 자 칸은 살 수 없는 것으로 본다. 덱 밖 것을 판 라운드에 굴리는 동안에는 34절 규칙에 더해 아이템 받는 유닛이 아닌
    1~2코스트 덱 유닛의 것도 사지 않는다. 굴리지 않을 때와 다음 라운드는 34절 그대로다."""
    from meta.human_bot import HumanPolicy

    def policy(cheap=True, rnd=21):
        pol = HumanPolicy(None, None, [], random.Random(0),
                          knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': True, 'fit_cheap': cheap})
        pol.set_board(SHARPSHOOTERS)
        pol.mode, pol.last_round = 'win', rnd
        return pol

    def seat(health=30, gold=30):
        p = full_board(SHOOTERS4, bench_names=())
        p.health, p.gold, p.level = health, gold, 8
        return p

    def sold(pol, unit, hunt):
        pol.fit_sold, pol.fit_sold_unit = pol.last_round, unit
        if hunt:
            pol.fit_hunt = pol.last_round
        return pol
    off = ['fiora', 'irelia_enlightened_c', 'fiora', 'fiora', 'fiora']  # 덱 밖 이렐리아(3코스트)
    low = ['fiora', 'jarvaniv_keeper_c', 'fiora', 'fiora', 'fiora']  # 덱 유닛 자르반(2코스트, 아이템은 안 받는다)
    mid = ['fiora', 'kennen_keeper_c', 'fiora', 'fiora', 'fiora']  # 덱 유닛 케넨(3코스트, 아이템은 안 받는다)
    top = ['fiora', 'riven_dusk_c', 'fiora', 'fiora', 'fiora']  # 아이템 받는 유닛 리븐
    hunt = sold(policy(), ('vayne', 1), True)  # 이 라운드에 베인(1코스트 덱 유닛)을 팔았다
    assert hunt.macro(seat(), 21) == '2'
    assert hunt.buy(seat(), off, OPEN) is None and hunt.buy(seat(), low, OPEN) is None
    assert hunt.buy(seat(), mid, OPEN) == '3_1' and hunt.buy(seat(), top, OPEN) == '3_1'
    assert sold(policy(cheap=False), ('vayne', 1), True).buy(seat(), mid, OPEN) is None  # 34절: 아이템 받는 유닛의 것만
    assert hunt.buy(seat(health=80), off, OPEN) == '3_1'  # 굴리지 않을 때는 거르지 않는다
    four = sold(policy(), ('warwick', 4), False)  # 이 라운드에 4코스트 덱 밖 워윅을 팔았다
    assert four.buy(seat(), low, OPEN) is None  # 싼 덱 유닛의 것은 사지 않는다
    assert sold(policy(cheap=False), ('warwick', 4), False).buy(seat(), low, OPEN) == '3_1'  # 34절은 덱 유닛의 것이면 산다
    assert four.buy(seat(), mid, OPEN) == '3_1' and four.buy(seat(), top, OPEN) == '3_1'
    four.last_round = 22
    assert four.buy(seat(), low, OPEN) == '3_1'  # 다음 라운드에는 거르지 않는다
    one = sold(policy(), ('fiora', 1), False)  # 1코스트 덱 밖 피오라를 팔았다. 판 것보다 싸지 않아도 싼 덱 유닛의 것은 거른다
    assert one.buy(seat(), low, OPEN) is None and sold(policy(cheap=False), ('fiora', 1), False).buy(seat(), low, OPEN) == '3_1'


def chosen_fit_trait_buys_off_deck_chosen_only_with_a_deck_trait_test():
    """손잡이 fit_trait(audit/fidelity.md 36절, chosen_fit 위에서 쓴다): 보통 덱이 레벨 8일 때 덱 밖 선택받은 자는 그 특성이 덱이 켜는 특성
    (덱 유닛 목록만으로 첫 기준 인원에 닿는 특성)일 때만 산다. 덱 유닛의 것은 특성과 상관없이 그대로 사고, 레벨 9는 그대로다."""
    from meta.human_bot import KNOBS, HumanPolicy
    assert KNOBS.get('fit_trait') is False

    def policy(on=True):
        pol = HumanPolicy(None, None, [], random.Random(0),
                          knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': True, 'fit_cheap': True, 'fit_trait': on})
        pol.set_board(SHARPSHOOTERS)
        pol.mode, pol.last_round = 'win', 21
        return pol

    def seat(level=8):
        p = full_board(SHOOTERS4, bench_names=())
        p.health, p.gold, p.level = 30, 30, level
        return p

    def shop(unit):
        return ['fiora', unit, 'fiora', 'fiora', 'fiora']
    # SHARPSHOOTERS 덱이 켜는 특성: 명사수, 황혼, 수호자, 대장군, 닌자, 황제
    assert policy().buy(seat(), shop('irelia_enlightened_c'), OPEN) is None  # 덱 밖 이렐리아의 깨달은 자는 덱 특성이 아니다
    assert policy(on=False).buy(seat(), shop('irelia_enlightened_c'), OPEN) == '3_1'  # 끄면 21절 규칙대로 잠깐 든다
    assert policy().buy(seat(), shop('katarina_warlord_c'), OPEN) == '3_1'  # 덱 밖 카타리나라도 대장군이면 산다
    assert policy().buy(seat(), shop('katarina_fortune_c'), OPEN) is None  # 같은 카타리나라도 행운은 덱 특성이 아니다
    assert policy(on=False).buy(seat(), shop('katarina_fortune_c'), OPEN) == '3_1'
    assert policy().buy(seat(), shop('jinx_fortune_c'), OPEN) == '3_1'  # 덱 유닛 징크스의 것은 특성이 달라도 산다
    assert policy().buy(seat(level=9), shop('irelia_enlightened_c'), OPEN) == '3_1'  # 레벨 9는 그대로
    r = deck_player(SHOOTERS4, [], gold=30)
    r.level, r.health, r.max_units = 8, 30, 5  # 빈자리 하나, 빈 벤치: 기본 봇 규칙(빈자리 채우기)이 상점 앞 칸부터 산다
    for on, want in ((True, '3_1'), (False, '3_0')):  # 켜면 빈자리 채우기도 덱 밖 이렐리아를 건너뛴다
        pol = HumanPolicy(r.default_agent, SHARPSHOOTERS, [], random.Random(0),
                          knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': True, 'fit_cheap': True, 'fit_trait': on})
        assert pol(r, ['irelia_enlightened_c', 'fiora', 'fiora', 'fiora', 'fiora'], 21, OPEN) == want


def chosen_fit_low_gold_sells_a_cheap_chosen_on_roll_turns_below_thirty_gold_test():
    """손잡이 fit_low_gold(audit/fidelity.md 37절, chosen_fit·fit_cheap 위에서 쓴다): 레벨 8에서 굴리는 턴이면 골드가 30 미만이어도 든 1~2코스트
    선택받은 자(아이템 받는 유닛이 아닌 덱 유닛의 것, 덱 밖 것)를 판다. 3코스트 이상은 그대로 골드 30 이상일 때만 다룬다(덱 밖 것만 판다).
    굴리지 않는 턴, 한 라운드에 두 번은 팔지 않는다."""
    from meta.human_bot import KNOBS, HumanPolicy
    assert KNOBS.get('fit_low_gold') is False

    def policy(low=True, rnd=21):
        pol = HumanPolicy(None, None, [], random.Random(0), knobs={'early_chosen': True, 'trade_chosen': True, 'chosen_fit': True,
                                                                   'fit_cheap': True, 'fit_low_gold': low})
        pol.set_board(SHARPSHOOTERS)
        pol.mode, pol.last_round = 'win', rnd
        return pol

    def seat(names, name, health=30, gold=20):
        p = full_board(names, bench_names=(), chosen=(name,))
        u = next(u for row in p.board for u in row if u and u.chosen)
        p.chosen, p.health, p.gold, p.level = u.chosen, health, gold, 8
        return p

    def sells(p, pol):  # 라운드를 시작할 때 이미 들고 있었다
        pol.round_chosen = next((u.name, u.chosen) for row in p.board for u in row if u and u.chosen)
        return pol.trade(p, pol.last_round)
    pol = policy()
    assert pol.macro(seat(SHOOTERS4, 'vayne'), 21) == '2'  # 체력 30, 20골드, 레벨 8: 굴리는 턴이다
    assert sells(seat(SHOOTERS4, 'vayne'), pol) == '4_4'  # 1코스트 덱 유닛의 것을 판다
    assert sells(seat(SHOOTERS4, 'vayne'), pol) is None  # 한 라운드에 한 번
    assert sells(seat(SHOOTERS4, 'vayne'), policy(low=False)) is None  # 끄면 35절 규칙: 골드 30 미만이면 둔다
    assert sells(seat(SHOOTERS4, 'teemo'), policy()) == '4_8'  # 2코스트 덱 유닛의 것도 판다
    assert sells(seat(SHOOTERS4 + ['garen'], 'garen'), policy()) == '4_16'  # 덱 밖 1코스트(가렌)도 판다
    assert sells(seat(SHOOTERS4 + ['garen'], 'garen'), policy(low=False)) is None
    assert sells(seat(SHOOTERS4 + ['irelia'], 'irelia'), policy()) is None  # 덱 밖 3코스트는 골드 30 미만이면 둔다
    assert sells(seat(SHOOTERS4 + ['irelia'], 'irelia', gold=30), policy()) == '4_16'  # 30 이상이면 34절대로 판다
    assert sells(seat(SHOOTERS4, 'jinx'), policy()) is None  # 3코스트 덱 유닛의 것은 둔다
    assert sells(seat(SHOOTERS4, 'vayne', health=80), policy()) is None  # 굴리지 않는 턴


def picks_kayns_form_test():
    """손잡이 kayn_form(audit/fidelity.md 48절): 형태 아이템이 칸에 있으면 케인의 형태를 고른다. 보드에 딜러 캐리가 따로 있으면 그림자
    암살자, 케인이 하나뿐인 딜러거나 방어 아이템을 들었으면 라아스트다."""
    from meta.human_bot import KNOBS
    from meta.human_items import item_action
    assert KNOBS['kayn_form'] is False
    unit = lambda name, *items: Unit(name=name, stars=2, items=list(items))

    def act(units, bench=(), deck=SHARPSHOOTERS, on=True):
        p = item_player(units, ['kayn_shadowassassin', 'kayn_rhast'], bench)
        return item_action(p, deck, 'win', 26, FULL, {'kayn_form': on})
    assert act([unit('kayn'), unit('jhin')]) == '6_0_0'  # 딜러 캐리(진)가 따로 있다
    assert act([unit('riven'), unit('kayn')]) == '6_4_1'  # 리븐은 방어 아이템을 드는 캐리라, 케인이 하나뿐인 딜러다
    assert act([unit('kayn', 'warmogs_armor'), unit('jhin')]) == '6_0_1'  # 케인이 방어 아이템을 들었다
    assert act([unit('kayn', 'thieves_gloves', 'warmogs_armor', 'zephyr'), unit('jhin')]) == '6_0_0'  # 빌린 방어 아이템은 세지 않는다
    assert act([unit('jhin')], [unit('garen'), unit('kayn')]) == '6_29_0'  # 벤치의 케인에게도 준다
    assert act([unit('kayn')], deck=None) == '6_0_1'  # 목표 덱이 없다
    assert act([unit('jhin')]) is None  # 케인이 없다
    assert act([unit('kayn'), unit('jhin')], on=False) is None  # 끄면 고르지 않는다


def makes_thieves_gloves_test():
    """손잡이 gloves(audit/fidelity.md 48절): 남는 장갑 조각 둘로 도적의 장갑을 만들어, 캐리가 아니고 아이템이 없는 보드 유닛 가운데 별이
    가장 높은 유닛(같으면 비싼 쪽)에게 준다. 완성된 도적의 장갑도 같다."""
    from meta.human_bot import KNOBS
    from meta.human_items import item_action
    assert KNOBS['gloves'] is False
    glove = 'sparring_gloves'

    def act(items, slot=15, on=True, **held):
        units = [Unit(name=n, stars=s, items=held.get(n, [])) for n, s in (('jhin', 3), ('garen', 2), ('teemo', 2), ('kennen', 2), ('sett', 1))]
        units[3].items = ['warmogs_armor']
        return item_action(item_player(units, items), SHARPSHOOTERS, 'lose', slot, FULL, {'gloves': on})
    assert act([glove, glove]) == '6_8_0'  # 캐리(진 3성)와 아이템을 든 케넨은 빼고, 2성 가운데 비싼 티모
    assert act([glove, glove], slot=14) is None  # 3단계에는 조각이 5개부터다
    assert act([glove, glove], on=False) is None
    assert act(['bf_sword', glove, glove]) == '6_0_0'  # 캐리의 무한의 대검이 먼저다
    assert act([glove], teemo=[glove]) == '6_8_0'  # 첫 장갑을 올린 유닛에게 마저 올린다
    assert act([glove], teemo=[glove], on=False) is None
    assert act(['tear_of_the_goddess', glove], teemo=[glove]) == '6_8_1'  # 눈물로 정의의 손길을 만들지 않는다
    assert act([glove], jhin=[glove]) is None  # 캐리가 든 장갑에는 붙이지 않는다(세 칸을 다 차지한다)
    assert act(['bf_sword', glove], teemo=[glove], jhin=['infinity_edge']) == '6_8_1'  # 캐리가 이미 가진 무한의 대검을 티모에게 또 만들지 않는다
    no_jhin = item_player([Unit(name='teemo', stars=2, items=[glove])], ['bf_sword', glove])
    assert item_action(no_jhin, SHARPSHOOTERS, 'lose', 15, FULL, {'gloves': True}) == '6_0_1'  # 진이 아직 없을 때도 같다(덱 유닛에 만들면 못 옮긴다)
    assert act(['thieves_gloves'], slot=5) == '6_8_0'
    assert act(['thieves_gloves'], slot=5, on=False) is None


def lent_items_of_thieves_gloves_are_not_the_units_own_test():
    """도적의 장갑이 라운드마다 빌려주는 아이템 둘은 그 유닛의 것이 아니다(팔면 장갑만 돌아온다, audit/fidelity.md 48절). 빌린 무한의 대검을
    옮기려고 유닛을 팔거나, 이미 있다고 보고 캐리의 것을 안 만들거나, 덱을 고를 때 세지 않는다."""
    from meta.human_deck import held_items
    from meta.human_items import item_action, transfer_action
    thief = Unit(name='garen', stars=1, items=['thieves_gloves', 'infinity_edge', 'guardian_angel'], chosen=None)
    p = item_player([Unit(name='jhin', stars=2, items=[]), thief], ['bf_sword', 'sparring_gloves'])
    assert transfer_action(p, SHARPSHOOTERS) is None
    assert item_action(p, SHARPSHOOTERS, 'lose', 12, FULL) == '6_0_0'
    assert held_items(p) == (['thieves_gloves'], ['bf_sword', 'sparring_gloves'])


def puts_leftover_items_on_the_board_test():
    """손잡이 spare(audit/fidelity.md 48절): 칸에 남는 아이템을 보드 유닛에게 올린다. 특성 아이템은 바로, 그 밖의 완성 아이템과 짝이 없는 조각은
    고른 때(stage4, stage5, hp40)부터다. 아직 못 만든 추천 아이템에 그 조각이 드는 유닛, 없으면 아이템이 가장 많은 유닛(같으면 비싼 쪽)이
    받는다. 자연의 힘은 아이템이 가장 적은 유닛에게, 주걱은 그대로 둔다."""
    from meta.human_bot import KNOBS
    from meta.human_items import item_action
    assert KNOBS['spare'] is None
    tear = 'tear_of_the_goddess'

    def act(item, spare='stage5', slot=21, health=100, closed=(), **held):
        units = [Unit(name=n, stars=2, items=held.get(n, list(items))) for n, items in (
            ('jhin', ['infinity_edge']), ('teemo', ['zephyr', 'frozen_heart']), ('garen', []), ('riven', ['sunfire_cape', 'ionic_spark']))]
        p, mask = item_player(units, [None, item]), [list(row) for row in FULL]
        p.health = health
        for coord in closed:
            mask[38][coord] = 0
        return item_action(p, SHARPSHOOTERS, 'lose', slot, mask, {'spare': spare})
    assert act('recurve_bow') == '6_0_1'  # 진의 최후의 속삭임(활 + 장갑)에 드는 조각이다
    assert act('recurve_bow', jhin=['last_whisper']) == '6_12_1'  # 이미 만들었다: 아이템이 가장 많은 유닛 가운데 비싼 리븐
    assert act(tear) == '6_12_1'
    assert act(tear, riven=['sunfire_cape', 'spatula']) == '6_4_1'  # 조각(주걱)을 든 유닛에는 더 올리지 않는다
    assert act(tear, riven=['sunfire_cape', 'chain_vest']) == '6_12_1'  # 짝이 맞으면 마저 만든다(지금 규칙)
    assert [act(tear, *when) for when in (('stage5', 20), ('stage4', 14), ('hp40', 30, 40), (None, 30, 1))] == [None] * 4
    assert [act(tear, *when) for when in (('stage4', 15), ('hp40', 12, 39))] == ['6_12_1'] * 2
    pair = item_player([Unit(name='jhin', stars=2, items=['infinity_edge'])], ['negatron_cloak', 'negatron_cloak'])
    pair.health = 30
    assert item_action(pair, SHARPSHOOTERS, 'lose', 12, FULL, {'spare': 'hp40'}) is None  # 3단계까지는 짝이 있는 조각을 아낀다(4번 규칙)
    pair.item_bench[:2] = ['sparring_gloves'] * 2
    assert item_action(pair, SHARPSHOOTERS, 'lose', 21, FULL, {'spare': 'stage4'}) == '6_0_0'  # gloves를 끄면 장갑 둘은 짝이 아니다
    assert item_action(pair, SHARPSHOOTERS, 'lose', 21, FULL, {'spare': 'stage4', 'gloves': True}) is None  # 켜면 도적의 장갑이 될 짝이다
    assert act('mages_cap', slot=5) == '6_12_1'  # 특성 아이템은 때와 상관없다
    assert act('mages_cap', slot=5, closed=[12]) == '6_4_1'  # 받을 수 없는 유닛(이미 그 특성)은 건너뛴다
    assert act('sunfire_cape', closed=[12]) == '6_4_1'  # 고유 아이템이라 리븐은 하나 더 못 받는다
    assert act('sunfire_cape', slot=20, closed=[12]) is None
    assert act('force_of_nature') == '6_8_1'
    assert act('spatula') is None


def leftover_items_do_not_get_in_the_way_of_the_deck_test():
    """spare(audit/fidelity.md 48절)로 올린 남는 아이템이 덱의 아이템을 방해하지 않는다. 캐리의 추천 아이템이 하나 더 남으면 덱 유닛에게만
    준다(덱 밖 유닛에게 주면 transfer_action이 그 유닛을 판다). 올려 둔 조각이 새 조각을 먼저 가져가지 않는다: 제 추천 아이템이 되는 유닛,
    덱의 아이템 만들기, 나머지 순서다. 끄면 예전처럼 보드 순서다."""
    from meta.human_items import item_action, transfer_action
    glove, tear = 'sparring_gloves', 'tear_of_the_goddess'

    def act(units, items, spare='stage5', closed=()):
        p = item_player([Unit(name=n, stars=2, items=list(held), chosen=None) for n, held in units], items)
        mask = [list(row) for row in FULL]
        for coord in closed:
            mask[37][coord] = 0
        p.health = 100
        assert transfer_action(p, SHARPSHOOTERS) is None
        return item_action(p, SHARPSHOOTERS, 'lose', 21, mask, {'spare': spare})
    full = ('jhin', ['infinity_edge'])  # 고유 아이템이라 하나 더 못 받는다
    assert act([('garen', ['zephyr']), full, ('teemo', [])], ['infinity_edge'], closed=[4]) == '6_8_0'  # 덱 유닛 티모
    assert act([('garen', ['zephyr']), full], ['infinity_edge'], closed=[4]) is None  # 덱 밖 가렌뿐이면 칸에 둔다
    garen = ('garen', [tear])  # 남는 눈물을 올려 두었다
    assert act([garen, ('jhin', ['bf_sword'])], [glove]) == '6_4_0'  # 진의 무한의 대검이 먼저다
    assert act([garen, ('jhin', ['bf_sword'])], [glove], spare=None) == '6_0_0'
    assert act([garen, ('jhin', [])], [glove, 'bf_sword']) == '6_4_1'  # 칸의 두 조각으로 진의 무한의 대검을 만든다
    assert act([garen, ('jhin', [])], [glove, 'bf_sword'], spare=None) == '6_0_0'
    assert act([garen, full], [glove]) == '6_0_0'  # 덱에 쓸 데가 없으면 가렌이 마저 만든다
    # 진이 이미 가진 무한의 대검(고유)도 덱 밖 가렌이 완성한다. 옮기기 규칙이 그 때문에 가렌을 팔지 않는다
    assert act([('garen', ['zephyr', 'bf_sword']), full], [glove]) == '6_0_0'
    assert act([('garen', ['infinity_edge']), full], []) is None
    # 방어 아이템도 같다: 덱 밖 앞줄에 시작한 태양불꽃 망토를, 리븐이 이미 들었어도 마저 만든다(조각이 갈라지지 않는다)
    riven = ('riven', ['sunfire_cape'])
    assert act([('garen', []), riven, ('jhin', ['infinity_edge', 'last_whisper'])], ['chain_vest', 'giants_belt']) == '6_0_0'
    assert act([('garen', ['chain_vest']), riven, ('jhin', ['infinity_edge', 'last_whisper'])], ['giants_belt']) == '6_0_0'
    # 진이 아직 없으면 무한의 대검이 될 두 조각은 남는 것이 아니다. 덱 유닛에게 올리면 거기서 완성되어 진이 못 받는다
    assert act([('teemo', ['zephyr'])], ['bf_sword', glove]) is None


if __name__ == '__main__':
    for name, test in list(globals().items()):
        if name.endswith('_test'):
            test()
            print('PASS', name)
