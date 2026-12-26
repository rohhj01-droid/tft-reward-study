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

손잡이 셋(audit/fidelity.md 48절, 끄면 위 그대로다).
kayn_form: 형태 아이템이 칸에 있으면 케인의 형태를 고른다(복제기 다음).
gloves: 4에서 방어 아이템 다음에, 장갑 조각이 둘이면 도적의 장갑을 만든다. 칸에 있는 완성된 것도 준다.
spare: 맨 끝에, 칸에 남은 아이템(특성 아이템은 바로, 완성 아이템과 짝 없는 조각은 LATE의 때부터)을 보드 유닛에게 올린다. 0은 덱의 아이템이
   되는 것만 먼저 하고 나머지는 2 다음에 한다.
gloves나 spare를 켜면 0에서 먼저 치는 덱의 아이템은 캐리에게 아직 모자란 것뿐이다(first).
emblem(audit/fidelity.md 49절): 2 다음에, 주걱과 조각 하나로 지금 보드의 특성 단계를 올리는 특성 아이템을 만든다(_emblem). spare와 함께 쓴다.
"""
from collections import Counter

from Simulator.default_agent_stats import FRONT_LINE_UNITS
from Simulator.item_stats import basic_items, item_builds, trait_items, unique_items
from Simulator.origin_class_stats import tiers
from Simulator.stats import BASE_CHAMPION_LIST, COST, RANGE, round_stage
from Simulator.utils import x_y_to_1d_coord
from meta.decks_1024 import CHAMPION_TRAITS, EMBLEM_TRAIT
from meta.human_deck import copies, own_items, units_of
from meta.human_five import trait_table
from meta.lobby import carriers

DEFENSIVE = ['sunfire_cape', 'gargoyle_stoneplate', 'bramble_vest', 'dragons_claw', 'warmogs_armor']
# 만들지도 주지도 않는 것: 주걱과 주걱으로 만든 것(특성 아이템, 자연의 힘), 도적의 장갑(설계 5절)
SKIP = {'spatula', 'thieves_gloves', 'force_of_nature'} | set(trait_items.values())
PAIR = {tuple(sorted(parts)): item for item, parts in item_builds.items()
        if item not in SKIP and not SKIP & set(parts)}
GLOVE, GLOVES = 'sparring_gloves', 'thieves_gloves'
EMBLEM = {next(p for p in item_builds[e] if p != 'spatula'): t for t, e in trait_items.items()}  # 조각 -> 주걱과 합치면 주는 특성
LATE = {'stage4': lambda player, slot: round_stage(slot) >= 4, 'stage5': lambda player, slot: round_stage(slot) >= 5,
        'hp40': lambda player, slot: player.health < 40}  # 손잡이 spare의 값: 짝 없는 조각과 남는 완성 아이템을 올리기 시작하는 때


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


def _leap_ok(u, item):
    """암살자 상징을 받아도 되는 유닛인가: 사거리 4 유닛(원거리 딜러)은 맨 나중이다. 암살자는 싸움이 시작되면 적 뒷줄로 뛰어든다. 실제 끝 보드의
    암살자 상징 5,204개 가운데 사거리 4 유닛이 든 것은 6.0%였다(audit/fidelity.md 49절). 다른 아이템은 누구나 된다."""
    return item != trait_items['assassin'] or RANGE[u.name] < 4


def _best(cands):
    """별이 가장 높은 유닛의 칸. 후보가 없으면 None."""
    return max(cands, key=lambda cu: cu[1].stars)[0] if cands else None


def _held_completed(player):
    everyone = [u for row in player.board for u in row if u] + [u for u in player.bench if u]
    held = [it for u in everyone for it in own_items(u)] + [it for it in player.item_bench if it]
    return Counter(it for it in held if it in item_builds and it not in SKIP)


def _recipient(player, board, item, starting, leftover=False):
    """아이템을 줄 유닛 칸. 캐리 아이템이면 캐리(고유 아이템은 아직 없는 쪽 먼저) → 맡아 둘 유닛, 방어 아이템이면 앞줄, 그 밖은 별이 높은 유닛.
    leftover(남는 조각으로 만든 아이템, 설계 5절 3번)면 그 밖의 아이템도 캐리 → 맡아 둘 유닛 → 별이 높은 유닛 순서다."""
    fits = _open if starting else _room
    units = [(c, u) for c, u in _board(player) if fits(u)]
    names = carriers(board) if board else []
    if any(item in board['items'][n] for n in names):
        carrier = [(c, u) for c, u in units if u.name in names and item in board['items'][u.name]]
        if carrier:
            return _best([(c, u) for c, u in carrier if not (item in unique_items and item in u.items)] or carrier)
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
    준다. 캐리가 이미 든 고유 아이템은 못 받으니 그 때문에 보드 유닛을 팔지는 않는다. 벤치 유닛은 판다(보드가 약해지지 않고
    아이템이 돌아온다, audit/fidelity.md 48절). 시뮬레이터는 아이템 칸에 자리가 모자라면 팔지 못해서, 자리가 있을 때만 판다.
    keep_chosen이면 선택받은 자는 건너뛴다(hra/chosen_trade_ai.py: 선택받은 자를 파는 것은 AI가 고른다)."""
    if not board:
        return None
    names = carriers(board)
    carries = [u for _, u in _board(player) if u.name in names and _room(u)]
    free = sum(it is None for it in player.item_bench)
    holders = [(c, u) for c, u in _board(player) if u.name not in board['units']]
    holders += [(28 + i, u) for i, u in enumerate(player.bench) if u and u.name not in board['units']]
    for coord, u in holders:
        moves = any(it in board['items'][c.name] and (coord >= 28 or not (it in unique_items and it in c.items))
                    for it in own_items(u) for c in carries)
        if moves and len(u.items) <= free and not (keep_chosen and u.chosen):
            return f'4_{coord}'
    return None


def _kayn_form(player, board):
    """보드에 딜러 캐리(추천 아이템에 방어 아이템이 없는 캐리)가 있으면 그림자 암살자, 케인이 하나뿐인 딜러거나 방어 아이템을 들었으면
    라아스트(2020년 12월 글)."""
    dealers = {n for n in carriers(board) if not set(board['items'][n]) & set(DEFENSIVE)} if board else set()
    armored = any(it in DEFENSIVE for u in units_of(player) if u.name == 'kayn' for it in own_items(u))
    return 'kayn_rhast' if armored or not any(u.name in dealers for _, u in _board(player)) else 'kayn_shadowassassin'


def _gloves_holder(player, board):
    """도적의 장갑을 받을 칸: 캐리가 아니고 아이템이 없는 보드 유닛 가운데 별이 가장 높은 것, 같으면 비싼 것."""
    names = carriers(board) if board else []
    bare = [(c, u) for c, u in _board(player) if not u.items and u.name not in names]
    return max(bare, key=lambda cu: (cu[1].stars, COST[cu[1].name]))[0] if bare else None


def _spare_holder(player, board, item, allowed):
    """남는 아이템을 받을 칸: 아직 못 만든 추천 아이템에 그 조각이 드는 유닛, 없으면 아이템이 가장 많은 유닛, 같으면 비싼 것(암살자 상징은
    사거리 4가 아닌 유닛이 먼저다). 자연의 힘은
    아이템이 가장 적은 유닛이다. 캐리의 추천 아이템은 덱 유닛에게만 준다(덱 밖 유닛이 들면 transfer_action이 그 유닛을 팔 수 있다)."""
    fits = _open if item in basic_items else _room
    carried = bool(board) and any(item in board['items'][n] for n in carriers(board))
    cands = [(c, u) for c, u in _board(player) if fits(u) and allowed(c) and not (carried and u.name not in board['units'])]
    if not cands:
        return None
    if item == 'force_of_nature':
        return min(cands, key=lambda cu: (len(cu[1].items), COST[cu[1].name]))[0]
    needs = lambda u: any(item in item_builds[i] for i in (board['items'].get(u.name, ()) if board else ()) if i not in u.items)
    return max(cands, key=lambda cu: (_leap_ok(cu[1], item), needs(cu[1]), len(cu[1].items), COST[cu[1].name], cu[1].stars))[0]


def _emblem(player, board, comps, ok):
    """주걱으로 특성 아이템 만들기(손잡이 emblem, audit/fidelity.md 49절): 행동 하나 또는 None. 좋은 특성은 지금 보드에서 그 하나로 단계가 오르고,
    목표 덱의 유닛만 선 보드에서도 그 하나로 단계가 오르는 것이다(선택받은 자가 덱 유닛이면 그 특성을 하나 더 세고, 유닛이 들었거나 칸에 있는
    상징도 센다. 덱이 없으면 만들지 않는다).
    덱에 그 특성 유닛이 많은 것이 먼저다. 주걱을 든 보드 유닛이 있으면 거기에 조각을 올려 마저 만든다. 없으면 칸의 주걱을 받을 유닛에게 올린다:
    그 특성이 없고 새로 시작할 수 있는 보드 유닛 가운데 덱이 그 특성 아이템을 추천한 유닛, (암살자 상징이면) 사거리 4가 아닌 유닛, 덱 유닛, 추천
    아이템이 들어갈 자리를 막지 않는 유닛, 아이템이 많은 유닛, 비싼 유닛 순서다(실제 기록: 다른 완성 아이템이 가장 많은 유닛이 58%)."""
    if not board:
        return None
    on = _board(player)
    now = trait_table([u for _, u in on])
    deck = Counter(t for n in set(board['units']) for t in CHAMPION_TRAITS[n])
    deck.update(u.chosen for u in units_of(player) if u.chosen and u.name in board['units'])
    owned = [it for u in units_of(player) for it in u.items] + list(player.item_bench)
    deck.update(EMBLEM_TRAIT[it] for it in owned if it in EMBLEM_TRAIT)  # 이미 가진 상징도 그 덱 보드에 선다
    level = lambda t, n: sum(n >= s for s in tiers[t])
    good = lambda t: level(t, now.get(t, 0) + 1) > level(t, now.get(t, 0)) and level(t, deck[t] + 1) > level(t, deck[t])
    cands = sorted(((idx, t) for idx, c in comps if c in EMBLEM and good(t := EMBLEM[c])), key=lambda p: -deck[p[1]])
    lacks = lambda u, t: t not in CHAMPION_TRAITS[u.name] and trait_items[t] not in u.items
    for coord, u in on:
        if u.items and u.items[-1] == 'spatula':
            for idx, t in cands:
                if lacks(u, t) and ok(idx, coord):
                    return f'6_{coord}_{idx}'
    spatula = next((i for i, it in enumerate(player.item_bench) if it == 'spatula'), None)
    if spatula is None:
        return None
    names = carriers(board)

    def rank(cu, t):
        u = cu[1]
        unmade = sum((Counter(board['items'][u.name]) - Counter(u.items)).values()) if u.name in names else 0  # 같은 추천 둘은 둘로 센다
        return (trait_items[t] in board['items'].get(u.name, ()), _leap_ok(u, trait_items[t]), u.name in board['units'],
                len(u.items) + 1 + unmade <= 3, len(u.items), COST[u.name], u.stars)

    for idx, t in cands:
        holders = [(c, u) for c, u in on if _open(u) and lacks(u, t) and ok(spatula, c)]
        if holders:
            return f'6_{max(holders, key=lambda cu: rank(cu, t))[0]}_{spatula}'
    return None


def item_action(player, board, mode, game_round, mask, knobs={}):
    ok = lambda idx, coord: coord is not None and bool(mask[37 + idx][coord])
    comps = [(i, it) for i, it in enumerate(player.item_bench) if it in basic_items and it not in SKIP]
    wanted = [it for n in carriers(board) for it in board['items'][n] if it not in SKIP] if board else []
    have, need = _held_completed(player), Counter(wanted)
    lacking = {it for it in wanted if have[it] < need[it]}  # 캐리에게 아직 모자란 추천 아이템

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

    if knobs.get('kayn_form') and 'kayn_rhast' in player.item_bench:
        idx = player.item_bench.index(_kayn_form(player, board))
        for coord, u in _board(player) + [(28 + i, u) for i, u in enumerate(player.bench) if u]:
            if u.name == 'kayn' and ok(idx, coord):
                return f'6_{coord}_{idx}'

    def first(u):
        """u에게 먼저 만들 덱의 아이템. gloves나 spare를 켜면 캐리에게 아직 모자란 것만이고, 덱 유닛은 제 추천 아이템만이다(덱의 다른 유닛에
        만들면 캐리에게 못 옮긴다)."""
        if not (board and (knobs.get('gloves') or knobs.get('spare'))):
            return {it for held in board['items'].values() for it in held} if board else set()
        return lacking & set(board['items'].get(u.name, ())) if u.name in board['units'] else lacking

    def finish(only=None):
        """만들다 만 아이템 마저 만들기. only(유닛)를 주면 그 안의 아이템이 될 때만."""
        for coord, u in _board(player):
            if u.items and u.items[-1] in basic_items and len(u.items) <= 3:
                pairs = {**PAIR, (GLOVE, GLOVE): GLOVES} if knobs.get('gloves') and not (board and u.name in carriers(board)) else PAIR
                partners = [(idx, pairs[key]) for idx, c in comps
                            if (key := tuple(sorted((u.items[-1], c)))) in pairs]
                partners.sort(key=lambda p: (p[1] not in first(u), p[1] not in DEFENSIVE, p[1] != GLOVES))
                for idx, made in partners:
                    if ok(idx, coord) and (only is None or made in only(u)):
                        return f'6_{coord}_{idx}'
        return None

    # 0. 만들다 만 아이템 마저 만들기. spare를 켜면 올려 둔 남는 조각이 덱에 쓸 새 조각을 먼저 가져가지 않게, 덱의 아이템이 되는 것만 먼저다
    if act := (finish(lambda u: board['items'].get(u.name, ()) if board else ()) or finish(first)) if knobs.get('spare') else finish():
        return act

    for idx, it in enumerate(player.item_bench):  # 1. 아이템 칸의 완성 아이템 주기
        if it in item_builds and it not in SKIP:
            coord = _recipient(player, board, it, starting=False)
            if ok(idx, coord):
                return f'6_{coord}_{idx}'
        elif it == GLOVES and knobs.get('gloves') and ok(idx, coord := _gloves_holder(player, board)):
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

    for item in wanted:  # 2. 목표 덱 캐리 아이템 만들기
        if item in lacking and (act := start(item, _recipient(player, board, item, starting=True))):
            return act
    if knobs.get('emblem') and (act := _emblem(player, board, comps, ok)):
        return act
    if knobs.get('spare') and (act := finish()):
        return act

    if mode == 'win' and round_stage(game_round) in (2, 3) and (act := defensive()):  # 3. 방어 아이템
        return act

    # 4. 조각 4개 초과. 4단계(4-1)부터는 하나도 들고 있지 않는다(1단계 측정에서 명당 조각 3.8개가 남아서, 유저 결정)
    if len(comps) > (4 if round_stage(game_round) <= 3 else 0):
        if act := defensive():
            return act
        if knobs.get('gloves') and (act := start(GLOVES, _gloves_holder(player, board))):
            return act
        for item in PAIR.values():
            if act := start(item, _recipient(player, board, item, starting=True, leftover=True)):
                return act

    if knobs.get('spare'):  # 남는 아이템 올리기
        late = LATE[knobs['spare']](player, game_round)
        # 짝이 있는 조각은 남는 것이 아니다: 3단계까지는 아끼는 것(4번), 그 뒤는 대개 캐리를 기다리는 것(2번)이다. gloves를 끄면 장갑끼리는
        # 짝이 아니다
        loose = late and (len(comps) == 1 or not knobs.get('gloves') and {c for _, c in comps} == {GLOVE})
        for idx, it in enumerate(player.item_bench):
            if it in trait_items.values() or late and it in item_builds and it != GLOVES or loose and it in basic_items and it != 'spatula':
                coord = _spare_holder(player, board, it, lambda c: ok(idx, c))
                if coord is not None:
                    return f'6_{coord}_{idx}'
    return None
