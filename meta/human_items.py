"""
사람 봇의 아이템 판단(meta/human_bot_design.md 5절). item_action은 행동 하나("6_유닛칸_아이템칸") 또는 None을 돌려준다.

위에서부터 처음 맞는 것 하나를 한다.
복제기(한 유닛의 사본을 만드는 소모품)가 아이템 칸에 있고 벤치에 자리가 있으면: 1성인 덱 캐리(사본이 둘인 쪽, 비싼 쪽 먼저), 없으면
   1성인 덱 유닛 중 비싼 쪽에게 쓴다(2026-10-28: 진단 200판에서 1등 보드 60%가 복제기를 안 쓴 채 끝났다).
0. 만들다 만 아이템 마저 만들기: 보드 유닛의 마지막 아이템이 조각이고, 합쳐질 조각이 아이템 칸에 있으면 올린다.
   회전초밥 유닛이 조각을 들고 온 경우도 여기서 마무리한다. 덱 아이템, 방어 아이템이 되는 짝을 먼저 고른다.
1. 아이템 칸의 완성 아이템 주기(맡겨 둔 유닛을 팔아 돌아온 것 등): 덱 캐리 아이템이면 캐리, 방어 아이템이면 앞줄,
   그 밖은 별이 가장 높은 유닛.
2. 목표 덱 캐리 아이템 만들기: 두 조각이 다 있으면 캐리에게(없으면 맡아 둘 유닛에게) 첫 조각을 올린다.
   맡아 둘 유닛은 보드의 목표 덱 밖 유닛 중 별이 가장 높은 유닛이고, 없으면 만들지 않는다.
3. 방어 아이템(연승형, 2~3단계): 앞줄 유닛(1코스트 2성 포함)에게 첫 조각을 올린다.
4. 조각이 4개를 넘으면(4단계부터는 짝이 맞는 조각이 있으면): 방어 아이템(전략·단계와 상관없이), 그다음 아무 완성
   아이템 순서로 하나를 시작한다.
시뮬레이터는 조각 둘을 같은 유닛에 연달아 올리면 합친다. 그래서 첫 조각을 올린 다음 행동에서 0이 마저 올린다.
"""
from collections import Counter

from Simulator.default_agent_stats import FRONT_LINE_UNITS
from Simulator.item_stats import basic_items, item_builds, trait_items
from Simulator.stats import BASE_CHAMPION_LIST, COST, round_stage
from Simulator.utils import x_y_to_1d_coord
from meta.human_deck import copies, units_of
from meta.lobby import carriers

DEFENSIVE = ['sunfire_cape', 'gargoyle_stoneplate', 'bramble_vest', 'dragons_claw', 'warmogs_armor']
# 만들지도 주지도 않는 것: 주걱과 주걱으로 만든 것(특성 아이템, 자연의 힘), 도적의 장갑(설계 5절)
SKIP = {'spatula', 'thieves_gloves', 'force_of_nature'} | set(trait_items.values())
PAIR = {tuple(sorted(parts)): item for item, parts in item_builds.items()
        if item not in SKIP and not SKIP & set(parts)}


def _board(player):
    """(유닛 칸, 유닛) 목록. 소환물(모래 병사 등)은 뺀다."""
    return [(x_y_to_1d_coord(x, y), u) for x, row in enumerate(player.board) for y, u in enumerate(row)
            if u and u.name in BASE_CHAMPION_LIST]


def _room(u):
    """완성 아이템을 더 받을 수 있는지."""
    return len(u.items) < 3 and 'thieves_gloves' not in u.items


def _open(u):
    """새로 만들기 시작할 수 있는지: 자리가 있고 조각 하나를 들고 있지 않다."""
    return _room(u) and not (u.items and u.items[-1] in basic_items)


def _best(cands):
    """별이 가장 높은 유닛의 칸. 후보가 없으면 None."""
    return max(cands, key=lambda cu: cu[1].stars)[0] if cands else None


def _held_completed(player):
    everyone = [u for row in player.board for u in row if u] + [u for u in player.bench if u]
    held = [it for u in everyone for it in u.items] + [it for it in player.item_bench if it]
    return Counter(it for it in held if it in item_builds and it not in SKIP)


def _recipient(player, board, item, starting, leftover=False):
    """아이템을 줄 유닛 칸. 캐리 아이템이면 캐리 → 맡아 둘 유닛, 방어 아이템이면 앞줄, 그 밖은 별이 높은 유닛.
    leftover(남는 조각으로 만든 아이템, 설계 5절 3번)면 그 밖의 아이템도 캐리 → 맡아 둘 유닛 → 별이 높은 유닛 순서다."""
    fits = _open if starting else _room
    units = [(c, u) for c, u in _board(player) if fits(u)]
    names = carriers(board) if board else []
    if any(item in board['items'][n] for n in names):
        carrier = [(c, u) for c, u in units if u.name in names and item in board['items'][u.name]]
        if carrier:
            return _best(carrier)
        return _best([(c, u) for c, u in units if u.name not in board['units']])
    if item in DEFENSIVE:
        front = [(c, u) for c, u in units if u.name in FRONT_LINE_UNITS]
        if front:
            return _best(front)
    if leftover and names:
        for group in ([(c, u) for c, u in units if u.name in names],
                      [(c, u) for c, u in units if u.name not in board['units']]):
            if group:
                return _best(group)
    return _best(units)


def transfer_action(player, board, keep_chosen=False):
    """캐리 아이템 옮기기(유저 결정 2026-10-09): 캐리가 보드에 있고 자리가 있는데, 덱 밖 유닛(보드나 벤치)이 그 캐리의
    추천 아이템(완성)을 들고 있으면 그 유닛을 판다("4_칸"). 팔면 아이템이 아이템 칸으로 돌아오고 1번 규칙이 캐리에게
    준다. 시뮬레이터는 아이템 칸에 자리가 모자라면 팔지 못해서, 자리가 있을 때만 판다. keep_chosen이면 선택받은 자는 건너뛴다
    (hra/chosen_trade_ai.py: 선택받은 자를 파는 것은 AI가 고른다)."""
    if not board:
        return None
    names = carriers(board)
    wanted = {it for _, u in _board(player) if u.name in names and _room(u) for it in board['items'][u.name]}
    if not wanted:
        return None
    free = sum(it is None for it in player.item_bench)
    holders = [(c, u) for c, u in _board(player) if u.name not in board['units']]
    holders += [(28 + i, u) for i, u in enumerate(player.bench) if u and u.name not in board['units']]
    for coord, u in holders:
        if any(it in wanted for it in u.items) and len(u.items) <= free and not (keep_chosen and u.chosen):
            return f'4_{coord}'
    return None


def item_action(player, board, mode, game_round, mask):
    ok = lambda idx, coord: coord is not None and bool(mask[37 + idx][coord])
    comps = [(i, it) for i, it in enumerate(player.item_bench) if it in basic_items and it not in SKIP]
    deck_items = {it for held in board['items'].values() for it in held} if board else set()

    dup = next((i for i, it in enumerate(player.item_bench) if it == 'champion_duplicator'), None)
    if dup is not None and board and any(slot is None for slot in player.bench):  # 복제기: 1성 덱 유닛의 사본 만들기
        held = copies(units_of(player))
        spots = _board(player) + [(28 + i, u) for i, u in enumerate(player.bench) if u]
        cands = [(c, u) for c, u in spots if u.name in board['units'] and held[u.name] < 3]
        if cands:
            names = carriers(board)
            coord = max(cands, key=lambda cu: (cu[1].name in names, held[cu[1].name] == 2, COST[cu[1].name]))[0]
            if ok(dup, coord):
                return f'6_{coord}_{dup}'

    for coord, u in _board(player):  # 0. 만들다 만 아이템 마저 만들기
        if u.items and u.items[-1] in basic_items and len(u.items) <= 3:
            partners = [(idx, PAIR[key]) for idx, c in comps
                        if (key := tuple(sorted((u.items[-1], c)))) in PAIR]
            partners.sort(key=lambda p: (p[1] not in deck_items, p[1] not in DEFENSIVE))
            for idx, _ in partners:
                if ok(idx, coord):
                    return f'6_{coord}_{idx}'

    for idx, it in enumerate(player.item_bench):  # 1. 아이템 칸의 완성 아이템 주기
        if it in item_builds and it not in SKIP:
            coord = _recipient(player, board, it, starting=False)
            if ok(idx, coord):
                return f'6_{coord}_{idx}'

    slots = {}
    for idx, c in comps:
        slots.setdefault(c, []).append(idx)

    def start(item, coord):
        """item의 두 조각이 아이템 칸에 있으면 coord의 유닛에게 첫 조각을 올리는 행동."""
        a, b = item_builds[item]
        if len(slots.get(a, [])) >= 1 + (a == b) and slots.get(b) and ok(slots[a][0], coord):
            return f'6_{coord}_{slots[a][0]}'
        return None

    def defensive():
        coord = _best([(c, u) for c, u in _board(player) if u.name in FRONT_LINE_UNITS and _open(u)])
        if coord is None:
            return None
        return next((act for item in DEFENSIVE if (act := start(item, coord))), None)

    if board:  # 2. 목표 덱 캐리 아이템 만들기
        have = _held_completed(player)
        wanted = [it for n in carriers(board) for it in board['items'][n] if it not in SKIP]
        need = Counter(wanted)
        for item in wanted:
            if have[item] < need[item] and (act := start(item, _recipient(player, board, item, starting=True))):
                return act

    if mode == 'win' and round_stage(game_round) in (2, 3) and (act := defensive()):  # 3. 방어 아이템
        return act

    # 4. 조각 4개 초과. 4단계(4-1)부터는 하나도 들고 있지 않는다(1단계 측정에서 명당 조각 3.8개가 남아서, 유저 결정)
    if len(comps) > (4 if round_stage(game_round) <= 3 else 0):
        if act := defensive():
            return act
        for item in PAIR.values():
            if act := start(item, _recipient(player, board, item, starting=True, leftover=True)):
                return act
    return None
