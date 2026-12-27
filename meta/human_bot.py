"""
사람처럼 노는 봇(meta/human_bot_design.md). 기본 봇 위에 얹는 정책 하나로, 1라운드부터 끝까지 맡는다.

행동할 때마다 할 일이 있는 첫 단계만 움직인다: 보드 채우기 → 벤치 정리 → 다른 특성 선택받은 자 팔기 → 사기 → 교체
→ 캐리 아이템 옮기기 → 아이템 → 자리 맞추기 → 레벨·리롤. 라운드의 첫 행동 때 초반 전략을 정하거나 바꾸고, 2-1부터
목표 덱을 고르거나 갈아탄다. 아이템은 meta/human_items.py, 레벨·리롤은 meta/human_macro.py, 덱 고르기는
meta/human_deck.py, 레벨 8부터의 덱 밖 5코스트와 계열 먼저 규칙은 meta/human_five.py에 있고, 자리 맞추기는 구석 배치
(analysis.battle.corner_positions)다. 후반 덱(4코스트 이상이 절반 넘는 덱)은 4-1 전에 덱 유닛을 고집하지 않고 가진 것 중
가장 센 보드를 쓴다(flex, 설계 10절). 보드의 세기는 유닛 값의 합에 켜진 특성의 인원을 더한 점수로 잰다.
"""
import os
from collections import Counter, defaultdict
from types import SimpleNamespace

from analysis.battle import corner_positions
from Simulator.origin_class_stats import tiers
from Simulator.pool_stats import buy_cost
from Simulator.stats import COST, round_stage
from Simulator.utils import x_y_to_1d_coord
from meta.human_deck import SPREAD, choose, copies, held_items, own_items, score, scout, units_of
from meta.decks_1024 import CHAMPION_TRAITS, EMBLEM_TRAIT, trait_counts
from meta.human_five import (FIVE_COSTS, active_of, board_units, family_buy, family_in, family_short, pick_five,
                             swap_out, trait_table)
from meta.human_items import item_action, transfer_action
from meta.human_macro import (action, carry3, early_mode, fast_start, late_hp, late_plan, low_eight_plan, nine_plan, plan, spend_plan, stable, stay_level,
                              strong, top_carry2)
from meta.lobby import BOARDS, DeckPolicy, carriers


def textbook_knobs(names):
    """환경 변수 TEXTBOOK의 값 -> 고친 교과서의 손잡이(2026-11-16). '+'로 이은 이름이고, 빈 값은 고치기 전 교과서다.
    'era': 「돈 쓰는 때」 수업 규칙(meta/human_macro.spend_plan의 'era'), 'lv5': 연패형도 2-5부터 목표 레벨 5."""
    names = [n for n in names.split('+') if n]
    if set(names) - {'era', 'lv5'}:
        raise ValueError(f"TEXTBOOK={'+'.join(names)}")
    return {'spend': 'era' if 'era' in names else None, 'lose_5': 'lv5' in names}


KNOBS = {'win_threshold': 2, 'lose_hp': 50, 'keep': 50, 'floor_41': 20, 'floor_45': 10, 'hp_low': 40, 'hp_all_in': 20,
         'chosen_bonus': 10, 'item_point': 3, 'tier_weight': 3, 'contest': 1, 'temperature': 3,
         'switch': {2: 0.1, 3: 0.3, 4: 0.6}, 'early_spread': 6,
         # 떼어 재기용: 5단계 레벨 8에서 50 넘는 몫을 경험치(9로)에 쓰는가(0이면 리롤), 레벨 9에서 남길 골드(None이면 50)
         'xp_to_9': 1, 'floor_9': None,
         # 설계 9절: 5코스트 시작 레벨, 같은 5코스트 사본 상한(1성으로 쳐서), 바꿀 덱 유닛 비용 상한, 큰 특성 기준 인원
         'five_level': 8, 'five_cap': 3, 'swap_cost_max': 4, 'big_trait': 4,
         # 설계 10절: 후반 덱(4코스트 이상 유닛 몫이 이 값을 넘는 덱)은 이 칸(15 = 4-1) 전에는 가진 것 중 가장 센 보드를 쓴다
         'late_share': 0.5, 'flex_until': 15,
         # 설계 10절 시너지: 보드 점수에서 켜진 특성에 든 인원 하나의 점수, 시너지로 사는 유닛의 비용 상한
         'syn_point': 2, 'syn_cost': 3,
         # 고친 교과서: spend(「돈 쓰는 때」 수업 규칙의 이름, None이면 끔), lose_5(연패형도 2-5에 레벨 5). 규칙 자리와 따라 하기
         # 기록이 함께 바뀌도록 환경 변수 TEXTBOOK으로 켠다(일꾼 프로세스가 물려받는다)
         # 5단계 돈과 생존 규칙 후보(meta/human_macro.late_plan의 팔 이름, None이면 끔), 「보드가 세다」의 2성 유닛 수
         'late': None, 'strong_twos': 6,
         # 레벨 9 관문 규칙 후보(meta/human_macro.nine_plan의 팔 이름, None이면 끔)
         'nine': None,
         # 3단계 체력 규칙 후보(meta/human_macro.plan): 켜면 4단계부터 걸던 체력 규칙(40 아래 10까지, 20 아래 다 씀)을 3단계부터 건다
         'hp3': False,
         # 같은 이름을 겹쳐 올리지 않는 규칙 후보(HumanPolicy.undup, audit/fidelity.md 17절)
         'no_dup': False,
         # 벤치의 덱 밖 유닛에 묶인 아이템을 풀어 쓰는 규칙 후보(HumanPolicy.free_holder, audit/fidelity.md 18절)
         'free_items': False,
         # 체력이 낮을 때 레벨 7에서 굴리지 않고 레벨 8을 먼저 찍는 규칙 후보(meta/human_macro.low_eight_plan, audit/fidelity.md 19절)
         'low_eight': False,
         # 선택받은 자를 초반부터 드는 규칙 후보(HumanPolicy.hire·host, audit/fidelity.md 20절): 4-1 전에 선택받은 자가 없으면
         # 덱 밖이어도 지금 보드가 세질 때 사서 올리고, 보드에 있는 동안은 팔지 않는다
         'early_chosen': False,
         # 선택받은 자를 바꿔 드는 규칙 후보(HumanPolicy.trade·hire, audit/fidelity.md 21절): 보통 덱이 레벨 8부터 굴리는 턴에 2코스트 이하
         # 선택받은 자를 한 번 팔고, 레벨 8부터 선택받은 자가 없으면 3코스트 이상은 덱 밖이어도 지금 보드가 세질 때 사서 든다
         'trade_chosen': False,
         # 레벨 9에서 5코스트 선택받은 자를 기다리는 규칙 후보(HumanPolicy.trade·hunting, audit/fidelity.md 30절): 보통 덱이 레벨 9이고 체력이
         # 넉넉하면(hp_low 이상) 3코스트 이하 선택받은 자를 한 번 팔고, 체력이 넉넉한 동안은 5코스트 선택받은 자만 산다. trade_chosen 위에서 쓴다
         'five_chosen': False,
         # 한 상점에서 여러 개 사기(shop_mask, audit/fidelity.md 27절): 시뮬레이터의 구매 가능 표시는 상점에서 하나를 사면 다섯 칸이 모두
         # 꺼져서 한 상점에서 하나만 살 수 있다. 켜면 표시를 실제 상태로 다시 셈한다
         'buy_many': False,
         # 선택받은 자를 덱에 맞게 다시 드는 규칙 후보(HumanPolicy.refit·fit_buy, audit/fidelity.md 34절): 보통 덱이 레벨 8일 때, 골드가 fit_gold
         # 이상인 굴리는 턴(크게 굴리는 턴)에 든 선택받은 자가 덱 밖 것이면 판다(라운드마다 한 번, 그 라운드에 산 것은 빼고). 다시 살 때는 덱 유닛의 것을, 그 가운데 아이템 받는
         # 유닛의 것을 먼저 사고, 판 라운드에 굴리는 동안에는 판 것보다 싼 덱 밖 것과 같은 이름은 사지 않는다(같거나 비싼 것은 잠깐 든다, 21절
         # 규칙). 덱 유닛의 것이라도 아이템 받는 유닛의 것이 아니면 체력이 hp_low 이상일 때
         # 한 판에 한 번 팔고, 그 라운드에 굴리는 동안은 아이템 받는 유닛의 것만 산다. 레벨 8에서는 21절
         # 규칙(2코스트 이하를 한 번 판다) 대신 쓴다. 레벨 9와 느린 리롤 덱은 그대로다. early_chosen·trade_chosen 위에서 쓴다
         'chosen_fit': False, 'fit_gold': 30,
         # 싼 덱 유닛의 선택받은 자도 갈아 드는 규칙 후보(audit/fidelity.md 35절, chosen_fit 위에서 쓴다): 레벨 8에서 크게 굴리는 턴에 든 선택받은
         # 자가 아이템 받는 유닛이 아닌 1~2코스트 덱 유닛의 것이면 체력과 상관없이 판다(라운드마다 한 번). 3코스트 이상 덱 유닛의 것은 둔다. 판
         # 라운드에 굴리는 동안에는 아이템 받는 유닛의 것을 먼저, 다음으로 3코스트 이상 덱 유닛의 것을 사고 싼 덱 유닛의 것은 사지 않는다
         'fit_cheap': False,
         # 덱 밖 선택받은 자는 덱이 켜는 특성의 것만 사는 규칙 후보(audit/fidelity.md 36절, chosen_fit 위에서 쓴다): 보통 덱이 레벨 8일 때 덱 밖
         # 선택받은 자는 그 특성이 덱 유닛 목록만으로(상징·선택받은 자 없이) 첫 기준 인원에 닿는 특성일 때만 산다. 덱 유닛의 것은 그대로다
         'fit_trait': False,
         # 싼 선택받은 자는 골드가 모자라도 파는 규칙 후보(audit/fidelity.md 37절, chosen_fit·fit_cheap 위에서 쓴다): 레벨 8에서 굴리는 턴이면
         # 골드가 fit_gold 미만이어도 든 1~2코스트 선택받은 자(아이템 받는 유닛이 아닌 덱 유닛의 것, 덱 밖 것)를 판다. 3코스트 이상은 그대로다
         'fit_low_gold': False,
         # 아이템 쓰는 법 후보 셋(meta/human_items.item_action, audit/fidelity.md 48절): 케인의 형태를 고르기, 남는 장갑 조각 둘로 도적의 장갑
         # 만들기, 남는 아이템을 보드에 올리기(값은 짝 없는 조각을 올리기 시작하는 때: stage4, stage5, hp40)
         'kayn_form': False, 'gloves': False, 'spare': None,
         # 아이템 쓰는 법 후보 둘 더(audit/fidelity.md 49절): 주걱으로 특성 아이템 만들기(meta/human_items._emblem), 벤치에 남은 장의 아이템을
         # 보드로(copy_items)
         'emblem': False, 'copy_items': False,
         **textbook_knobs(os.environ.get('TEXTBOOK', ''))}


def late_deck(board, k):
    """후반 덱: 느린 리롤 덱이 아니고 4코스트 이상 유닛이 절반을 넘는 덱(황혼 둘, 신성, 신비술사 둘). 설계 10절."""
    return bool(board) and not board['slow'] and sum(COST[u] >= 4 for u in board['units']) > k['late_share'] * len(board['units'])


def worth(unit):
    """유닛 값: 비용 × 3^(별 - 1). 사본 수(human_deck.copies)와 같은 잣대다."""
    return COST[unit.name] * 3 ** (unit.stars - 1)


def improvement(units, cand, k, deck, room):
    """후보 유닛 cand를 보드 units에 넣을 때 ((점수 이득, 내릴 유닛이 덱 밖인가), 시너지 이득, 내릴 유닛). 빈자리가 있으면 그냥
    넣고, 없으면 선택받은 자가 아닌 보드 유닛 중 점수가 가장 오르는 것과 바꾼다(같으면 덱 밖 유닛을 내린다). 후보가 없으면 None.
    특성 수는 기준 표(trait_table: 같은 이름 한 번, 상징, 선택받은 자 +1)를 한 번 세고 짝마다 유닛 특성과 그 유닛이 든 상징을 더하고
    뺀다(속도). 상징을 안 옮기면 상징 든 유닛을 내려도 특성이 남는 줄 알아서 다시 세는 규칙(undup)과 끝없이 맞바꾼다(audit/fidelity.md 49절)."""
    counts, names = trait_table(units), Counter(u.name for u in units)
    base_syn = active_of(counts)
    worth_sum = sum(worth(u) for u in units)
    outs = [None] if room else [w for w in units if not w.chosen]
    best = None
    for w in outs:
        c = dict(counts)
        if w is not None and names[w.name] == 1:
            for t in CHAMPION_TRAITS[w.name]:
                c[t] -= 1
        if names[cand.name] - (w is not None and w.name == cand.name) == 0:
            for t in CHAMPION_TRAITS[cand.name]:
                c[t] = c.get(t, 0) + 1
        if cand.chosen:  # 올리는 유닛이 선택받은 자이면 그 특성을 하나 더 센다(trait_table과 같은 셈, audit/fidelity.md 50절)
            c[cand.chosen] = c.get(cand.chosen, 0) + 1
        for u, d in ((w, -1), (cand, 1)):
            for it in (u.items if u is not None else ()):
                if it in EMBLEM_TRAIT:
                    c[EMBLEM_TRAIT[it]] = c.get(EMBLEM_TRAIT[it], 0) + d
        syn = active_of(c)
        gain = worth(cand) - (worth(w) if w is not None else 0) + k['syn_point'] * (syn - base_syn)
        key = (gain, w is not None and w.name not in deck)
        if best is None or key > best[0]:
            best = (key, syn - base_syn, w)
    return best


def shop_mask(player, mask):
    """손잡이 buy_many: 상점 다섯 칸의 구매 가능 표시(mask[47 + i][0])를 실제 상태로 다시 셈한 마스크. 시뮬레이터의 표시
    (observation/token/action.py의 create_buy_action_mask)는 Player.shop_empty가 「한 칸이라도 비었다」여서, 하나를 사면 다섯 칸이
    모두 꺼진다. 그 조건만 뺀 같은 규칙이다: 칸에 유닛이 있고, 골드가 사는 값 이상이고, 벤치가 안 찼다."""
    mask = list(mask)
    full = player.bench_full()
    for i, unit in enumerate(player.shop_champions):
        row = list(mask[47 + i])
        row[0] = int(bool(unit) and not full and player.gold >= buy_cost(unit))
        mask[47 + i] = row
    return mask


class HumanPolicy(DeckPolicy):
    # 덱에 들어가는 유닛이면 특성이 달라도 선택받은 자를 산다(실제 1등의 52%가 그랬다, 유저 결정 2026-10-09)
    chosen_any_trait = True
    keep_chosen = False  # 참이면 캐리 아이템 옮기기 규칙이 선택받은 자를 팔지 않는다(hra/chosen_trade_ai.py)

    def __init__(self, agent, board, others, rng, knobs=None):
        self.agent = agent
        self.others = others  # 다른 플레이어(정찰)
        self.rng = rng        # 이 플레이어의 난수(시드 고정)
        self.knobs = dict(KNOBS, **(knobs or {}))
        self.moves, self.mode, self.rebuilt, self.switches, self.last_round = {}, None, False, 0, None
        self.rebuilt_at = None  # 연패형이 보드를 세운 라운드(그 라운드에만 리롤한다)
        self.traded = False  # 손잡이 trade_chosen: 이 판에서 싼 선택받은 자를 이미 팔았나
        self.traded9 = False  # 손잡이 five_chosen: 이 판에서 레벨 9에 선택받은 자를 이미 팔았나
        self.fit_sold = self.fit_hunt = None  # 손잡이 chosen_fit: 선택받은 자를 마지막으로 판 라운드, 아이템 받는 유닛의 것을 노리려고 판 라운드
        self.fit_sold_unit = None  # 손잡이 chosen_fit: 마지막으로 판 선택받은 자(이름, 코스트)
        self.fit_hunted = False  # 손잡이 chosen_fit: 아이템 받는 유닛의 것을 노리려고 이미 팔았나(한 판에 한 번)
        self.round_chosen = None  # 라운드를 시작할 때 든 선택받은 자(이름, 특성). 그 라운드에 산 것을 팔지 않으려고 적는다
        self.fast9 = False  # 레벨 9 관문 후보 fast·b_all: 이 자리가 「빠른 9」를 시작했나(meta/human_macro.fast_start)
        self._seen_dup = None  # 손잡이 no_dup이 이 라운드에 이미 본 (보드, 벤치). 속도
        self._seen_board = self._seen_shop = None  # 4-1 전 후반 덱 규칙이 이 라운드에 이미 본 (보드·벤치), (상점·골드·보드). 속도
        self.choose_decks = board is None
        self.set_board(board)

    def set_board(self, board):
        self.dropped = set()  # 이 덱에서 5코스트와 바꿔 내린 덱 유닛. 덱 밖으로 치고 바로 판다(설계 9절)
        if board is None:
            self.board, self.units, self.trait, self.slow = None, set(), None, False
        else:
            super().set_board(board)

    def wanted(self, player):
        """레벨 8부터 목표 덱의 계열을 채웠으면 5코스트도 벤치에 두고 보드에 올린다(설계 9절)."""
        units = super().wanted(player)
        if self.knobs['early_chosen'] and self.guest_time(player):
            units = units | {u.name for u in units_of(player) if u.chosen}  # 그때는 든 선택받은 자를 덱 밖이어도 원하는 유닛으로 친다
        if player.level < self.knobs['five_level'] or (self.board and family_short(player, self.board)):
            return units
        return units | set(FIVE_COSTS)

    def guest_time(self, player):
        """덱 밖 선택받은 자를 사서 올려 둘 수 있는 때인가: 4-1 전(20절), 또는 손잡이 trade_chosen을 켜고 레벨 8부터(21절)."""
        return (self.last_round or 0) < self.knobs['flex_until'] or (self.knobs['trade_chosen'] and player.level >= 8)

    def flex(self):
        """지금이 후반 덱의 초반(4-1 전)인가. 이때는 덱 유닛을 고집하지 않고 가진 것 중 가장 센 보드를 쓴다(설계 10절)."""
        return self.last_round is not None and self.last_round < self.knobs['flex_until'] and late_deck(self.board, self.knobs)

    def __call__(self, player, shop, game_round, mask):
        self.agent.current_round = game_round
        if self.knobs['buy_many']:
            mask = shop_mask(player, mask)
        if game_round != self.last_round:
            self.last_round = game_round
            held = next((u for u in [u for _, _, u in board_units(player)] + [u for u in player.bench if u] if u.chosen), None)
            self.round_chosen = held and (held.name, held.chosen)
            self.update_mode(player, game_round)
            if self.choose_decks and game_round >= 3:
                self.pick_deck(player, game_round)
        return ((self.knobs['early_chosen'] and self.host(player)) or (self.knobs['no_dup'] and self.undup(player))
                or self.fill(player, shop, mask) or (self.flex() and self.strongest(player))  # 후반 덱은 팔기 전에 올린다
                or self.sell(player) or self.sell_chosen(player) or (self.knobs['free_items'] and self.free_holder(player))
                or self.buy(player, shop, mask) or self.swap(player) or (self.knobs['copy_items'] and self.copy_items(player))
                or (None if self.flex() else transfer_action(player, self.board, self.keep_chosen))  # 후반 덱은 4-1 전에 옮기기를 미룬다
                or item_action(player, self.board, self.mode or 'win', game_round, mask, self.knobs)
                or self.reposition(player, game_round) or (self.knobs['trade_chosen'] and self.trade(player, game_round))
                or self.macro(player, game_round))

    def pick_deck(self, player, game_round):
        """라운드 첫 행동 때 후보 27개의 점수를 매겨 목표 덱을 고르거나 갈아탄다(설계 2절). 후반 덱은 4-1 전에 갈아타지 않는다
        (그동안 보드가 덱을 안 따르니 점수가 덱을 말해 주지 않는다, 설계 10절)."""
        if self.board and self.flex():
            return
        completed, components = held_items(player)
        mine, others = copies(units_of(player)), scout(self.others)
        scores = [score(b, mine, player.chosen or None, completed, components, others, self.knobs) for b in BOARDS]
        current = BOARDS.index(self.board) if self.board else None
        new = choose(scores, current, round_stage(game_round), self.rng, self.knobs)
        if new != current:
            if current is not None:
                self.switches += 1
            self.set_board(BOARDS[new])

    def fill(self, player, shop, mask):
        """빈자리 채우기(기본 봇 규칙). 그 규칙은 상점 앞 칸의 선택받은 자도 사므로 손잡이 fit_trait(36절)의 가림을 건다."""
        return super().fill(player, shop, self.trait_mask(player, shop, mask))

    def sell(self, player):
        """5코스트와 바꿔 내린 유닛은 바로 판다. 그 밖에는 덱 봇 규칙(벤치가 차면 원하지 않는 유닛부터, 다 원하면 기본 봇
        규칙)인데, 기본 봇 규칙이 원하는 5코스트를 고르면 5코스트가 아닌 유닛을 대신 판다(1성 먼저, 없으면 가장 싼 것.
        설계 9절). 4-1 전 후반 덱은 사본 없는 덱 밖 유닛부터, 그다음 값이 작은 것을 판다(짝을 깨지 않는다, 설계 10절)."""
        for i, u in enumerate(player.bench):
            if u and u.name in self.dropped:
                return f'4_{28 + i}'
        if self.board is None:  # 목표 덱이 없으면 기본 봇 규칙(짝 아닌 1성부터)
            return self.agent.sell_bench_full(player) if player.bench_full() else None
        if self.flex() and player.bench_full():
            held = copies(units_of(player))
            spare = [(held[u.name] > 3 ** (u.stars - 1), worth(u), i) for i, u in enumerate(player.bench)
                     if u and u.name not in self.units]
            if spare:
                return f'4_{28 + min(spare)[2]}'
        act = super().sell(player)
        unit = act and player.bench[int(act[2:]) - 28]
        if unit and unit.name in FIVE_COSTS and unit.name in self.wanted(player):
            rest = [i for i, u in enumerate(player.bench) if u and u.name not in FIVE_COSTS]
            if rest:
                ones = [i for i in rest if player.bench[i].stars == 1]
                return f'4_{28 + (ones[0] if ones else min(rest, key=lambda i: COST[player.bench[i].name]))}'
        return act

    def sell_chosen(self, player):
        """덱을 갈아타서 들고 있는 선택받은 자 유닛이 새 목표 덱에 없으면 판다. 특성이 덱 특성과 달라도 덱 유닛이면
        둔다(유저 결정 2026-10-09). 시뮬레이터는 선택받은 자를 들고 있으면 상점에 다른 선택받은 자를 내지 않는다
        (pool.sample)."""
        if not (self.choose_decks and self.board and player.chosen):
            return None
        for x, row in enumerate([] if self.knobs['early_chosen'] else player.board):  # 손잡이 early_chosen: 보드에 있는 것은 둔다
            for y, u in enumerate(row):
                if u and u.chosen and u.name not in self.units:
                    return f'4_{x_y_to_1d_coord(x, y)}'
        for i, u in enumerate(player.bench):
            if u and u.chosen and u.name not in self.units:
                return f'4_{28 + i}'
        return None

    def hire(self, player, shop, mask):
        """손잡이 early_chosen(audit/fidelity.md 20절): 선택받은 자가 없고 4-1 전이면 상점의 선택받은 자를 덱 밖이어도 산다. 지금
        보드가 세질 때만이다(빈자리가 있거나, 보드 유닛 하나와 바꾸면 보드 점수가 오를 때). 살 상점 칸 번호나 None."""
        if player.chosen or not self.guest_time(player):
            return None
        late = (self.last_round or 0) >= self.knobs['flex_until']  # 21절: 레벨 8부터는 덱 밖 것을 3코스트 이상만 산다
        units = [u for _, _, u in board_units(player)]
        room = player.num_units_in_play < player.max_units
        for i, unit in enumerate(shop):
            if mask[47 + i][0] and unit.endswith('_c'):
                name, trait = unit.split('_')[:2]
                if late and name not in self.units and COST[name] < 3:
                    continue
                r = 3 * COST[name] <= player.gold and improvement(
                    units, SimpleNamespace(name=name, stars=2, items=[], chosen=trait), self.knobs, self.units, room)
                if r and r[0][0] > 0:
                    return i
        return None

    def host(self, player):
        """손잡이 early_chosen(audit/fidelity.md 20절): 4-1 전에 벤치의 덱 밖 선택받은 자를 보드에 올린다. 빈자리가 있으면 거기에,
        없으면 바꿨을 때 보드 점수(값 + 시너지)가 가장 오르는 유닛과 바꾼다. 오르지 않으면 두고, 그러면 sell_chosen이 판다."""
        if not self.guest_time(player):
            return None
        for i, u in enumerate(player.bench):
            if u and u.chosen and u.name not in self.units:
                if player.num_units_in_play < player.max_units:
                    return self.agent.move_bench_to_empty_board(player, 28 + i, u.name)
                on = board_units(player)
                r = improvement([b for _, _, b in on], u, self.knobs, self.units, room=False)
                if r and r[0][0] > 0:
                    x, y = next((x, y) for x, y, b in on if b is r[2])
                    return f'5_{x_y_to_1d_coord(x, y)}_{28 + i}'
        return None

    def trade(self, player, game_round):
        """손잡이 trade_chosen(audit/fidelity.md 21절): 보통 덱이 레벨 8부터 굴리는 턴에 든 선택받은 자가 2코스트 이하이면(3성은 빼고)
        굴리기 전에 판다. 한 판에 한 번이다. 판 뒤에는 hire가 레벨 8부터 덱 밖 것도 사서 다시 든다.
        손잡이 five_chosen(30절): 레벨 9이고 체력이 hp_low 이상이면 3코스트 이하인 것을(3성은 빼고) 한 번 더 판다."""
        if self.slow or not self.board or player.level < 8 or not player.chosen:
            return None
        spots = [(x_y_to_1d_coord(x, y), u) for x, y, u in board_units(player)] + [(28 + i, u) for i, u in enumerate(player.bench) if u]
        if (self.knobs['five_chosen'] and not self.traded9 and player.level >= 9
                and player.health >= self.knobs['hp_low']):  # 30절: 굴리는 턴이 아니어도 판다
            for spot, u in spots:
                if u.chosen and COST[u.name] <= 3 and u.stars < 3:
                    self.traded9 = True
                    return f'4_{spot}'
        if self.knobs['chosen_fit'] and player.level == 8:  # 34절: 레벨 8에서는 아래 21절 규칙 대신
            return self.refit(player, game_round, spots)
        if self.traded or self.macro(player, game_round) != '2':
            return None
        for spot, u in spots:
            if u.chosen and COST[u.name] <= 2 and u.stars < 3:
                self.traded = True
                return f'4_{spot}'
        return None

    def hunting(self, player):
        """손잡이 five_chosen(audit/fidelity.md 30절): 레벨 9에서 선택받은 자를 판 뒤 5코스트 선택받은 자를 기다리는 중인가. 체력이
        hp_low 아래로 내려가면 그만 기다리고 평소대로 든다."""
        return (self.knobs['five_chosen'] and self.traded9 and not player.chosen and player.level >= 9
                and player.health >= self.knobs['hp_low'])

    def fit_time(self, player):
        """손잡이 chosen_fit(audit/fidelity.md 34절)이 걸리는 때인가: 보통 덱(느린 리롤 덱이 아님)이 레벨 8이다."""
        return self.knobs['chosen_fit'] and bool(self.board) and not self.slow and player.level == 8

    def trait_mask(self, player, shop, mask):
        """손잡이 fit_trait(audit/fidelity.md 36절): 보통 덱이 레벨 8이면 덱 밖 선택받은 자 칸 가운데 특성이 덱이 켜는 특성(덱 유닛 목록만으로,
        상징·선택받은 자 없이 첫 기준 인원에 닿는 특성)이 아닌 칸을 살 수 없는 것으로 본 마스크. 걸리지 않으면 받은 마스크 그대로다."""
        if not (self.knobs['fit_trait'] and self.fit_time(player)):
            return mask
        on = {t for t, n in trait_counts(self.board['units'], {}).items() if t in tiers and n >= tiers[t][0]}
        mask = list(mask)
        for i, unit in enumerate(shop):
            if unit and unit.endswith('_c') and unit.split('_')[0] not in self.units and unit.split('_')[1] not in on:
                mask[47 + i] = [0, *mask[47 + i][1:]]
        return mask

    def rolling(self, player):
        """지금 교과서가 리롤을 고르는가. 미리 묻는 것이라 레벨 9 관문의 「빠른 9」 표시(fast9)는 건드리지 않는다."""
        fast9 = self.fast9
        act = self.macro(player, self.last_round)
        self.fast9 = fast9
        return act == '2'

    def fit_buy(self, player, shop, mask):
        """손잡이 chosen_fit(34절): 선택받은 자가 없을 때 살 상점 칸(없으면 None)과 다음 규칙이 볼 가림. 덱 유닛의 것을, 그 가운데 아이템
        받는 유닛의 것을 먼저 고른다(같으면 앞 칸). 아이템 받는 유닛의 것을 노리려고 판 라운드에는 굴리는 동안 그 유닛들의 것만 고르고 다른
        선택받은 자 칸은 살 수 없는 것으로 본다. 덱 밖 것을 판 라운드에는 굴리는 동안 판 것보다 싼 것과 같은 이름의 칸을 살 수 없는 것으로
        본다. 남은 덱 밖 것은 hire(21절 규칙: 3코스트 이상이고 보드가 세질 때)가 잠깐 든다. fit_cheap(35절)이면 판 라운드에 굴리는 동안
        아이템 받지 않는 1~2코스트 덱 유닛의 것은 고르지 않고 살 수 없는 것으로 보며, 3코스트 이상 덱 유닛의 것은 노리는 라운드에도 고른다."""
        rolling = self.rolling(player)
        holders = set(self.board['items'])
        hunt = rolling and self.fit_hunt == self.last_round
        searching = rolling and self.fit_sold == self.last_round and self.fit_sold_unit
        cheap = self.knobs['fit_cheap'] and searching  # 35절: 판 라운드에 굴리는 동안은 아이템 받지 않는 1~2코스트 덱 유닛의 것을 거른다
        low = {n for n in self.units if n not in holders and COST[n] < 3} if cheap else set()
        want = self.units - low if cheap else holders if hunt else self.units
        picks = []
        for i, unit in enumerate(shop):
            if unit and unit.endswith('_c') and mask[47 + i][0]:
                name = unit.split('_')[0]
                if name in want and 3 * COST[name] <= player.gold:
                    picks.append((name not in holders, i))
        if picks:
            return min(picks)[1], mask
        if hunt or searching:
            mask = list(mask)
            for i, unit in enumerate(shop):
                if unit and unit.endswith('_c'):
                    name = unit.split('_')[0]
                    if hunt or name in low or name == self.fit_sold_unit[0] or COST[name] < self.fit_sold_unit[1]:
                        mask[47 + i] = [0, *mask[47 + i][1:]]
        return None, mask

    def refit(self, player, game_round, spots):
        """손잡이 chosen_fit(34절): 레벨 8에서 골드가 fit_gold 이상인 굴리는 턴(크게 굴리는 턴)에 든 선택받은 자를 팔 칸(없으면 None). 덱 밖 것은
        판다(라운드마다 한 번). 덱 유닛의 것은 아이템 받는 유닛의 것이 아니고 체력이 hp_low 이상일 때만 한 판에 한 번 판다. 3성과 그 라운드에 산
        것은 둔다. fit_cheap(35절)이면 덱 유닛의 것은 1~2코스트를 체력과 상관없이 라운드마다 팔고 3코스트 이상은 둔다. fit_low_gold(37절)이면
        1~2코스트는 골드가 fit_gold 미만이어도 판다."""
        if self.fit_sold == game_round or not self.rolling(player):
            return None
        held = next(((s, u) for s, u in spots if u.chosen), None)
        if held is None:
            return None
        spot, u = held
        poor = player.gold < self.knobs['fit_gold'] and not (self.knobs['fit_low_gold'] and COST[u.name] <= 2)  # 37절
        if u.stars >= 3 or self.round_chosen != (u.name, u.chosen) or poor:
            return None
        if u.name in self.units:
            keep = COST[u.name] >= 3 if self.knobs['fit_cheap'] else self.fit_hunted or player.health < self.knobs['hp_low']  # 35절
            if u.name in self.board['items'] or keep:
                return None
            self.fit_hunted, self.fit_hunt = True, game_round
        self.fit_sold, self.fit_sold_unit = game_round, (u.name, COST[u.name])
        return f'4_{spot}'

    def buy(self, player, shop, mask):
        """목표 덱이 없으면 짝·두루 들어가는 유닛·처음 본 선택받은 자를, 있으면 덱 유닛·덱 유닛의 선택받은 자(특성
        상관없이), 레벨 8부터는 덱 밖 5코스트(human_five.pick_five)를 사고 4-1 전까지는 보드 유닛의 짝도 산다(후반 덱은
        벤치 유닛의 짝도, 설계 10절).
        덱의 계열이 모자라면 아직 없는 계열 유닛을 맨 먼저 사고, 덱 밖 5코스트는 사지 않는다(설계 9절)."""
        mask = self.trait_mask(player, shop, mask)  # 손잡이 fit_trait(36절): 특성이 덱에 안 맞는 덱 밖 선택받은 자는 사지 않는다
        if self.hunting(player):  # 기다리는 동안 더 싼 선택받은 자 칸은 살 수 없는 것으로 본다
            mask = list(mask)
            for i, unit in enumerate(shop):
                if unit and unit.endswith('_c') and COST[unit.split('_')[0]] < 5:
                    mask[47 + i] = [0, *mask[47 + i][1:]]
        if self.fit_time(player) and not player.chosen:  # 손잡이 chosen_fit(34절): 덱에 맞는 것을 먼저, 판 라운드에는 판 것보다 싼 것과 같은 이름을 거른다
            i, mask = self.fit_buy(player, shop, mask)
            if i is not None:
                return '3_' + str(i)
        i = self.hire(player, shop, mask) if self.knobs['early_chosen'] else None
        if i is not None:
            return '3_' + str(i)
        if self.board is None:
            owned = {u.name for u in units_of(player)}
            for i, unit in enumerate(shop):
                if not mask[47 + i][0]:
                    continue
                if unit.endswith('_c'):
                    name = unit.split('_')[0]
                    if not player.chosen and COST[name] > 1 and 3 * COST[name] <= player.gold:
                        return '3_' + str(i)
                elif (unit in owned or SPREAD[unit] >= self.knobs['early_spread']) and COST[unit] <= player.gold:
                    return '3_' + str(i)
            return None
        short = family_short(player, self.board)
        i = family_buy(player, shop, mask, self.units, short) if short else None
        if i is not None:
            return '3_' + str(i)
        act = super().buy(player, shop, mask)
        if act:
            return act
        i = None if short else pick_five(player, shop, mask, self.knobs)  # 덱 밖 5코스트(설계 9절)
        if i is not None:
            return '3_' + str(i)
        if (self.last_round or 0) >= 15:
            return None
        held = units_of(player) if self.flex() else [u for row in player.board for u in row if u]
        owned = {u.name for u in held}
        for i, unit in enumerate(shop):
            if mask[47 + i][0] and not unit.endswith('_c') and unit in owned and COST[unit] <= player.gold:
                return '3_' + str(i)
        if not self.flex():
            return None
        units = [u for _, _, u in board_units(player)]  # 시너지 필러: 보드의 특성을 켜거나 늘리는 싼 유닛(설계 10절)
        room = player.num_units_in_play < player.max_units
        sig = (self.last_round, tuple(shop), player.gold, tuple((u.name, u.stars) for u in units), room)
        if sig == self._seen_shop:  # 이 라운드에 같은 상점·골드·보드로 이미 봤고 살 게 없었다
            return None
        for i, unit in enumerate(shop):
            if not mask[47 + i][0] or unit.endswith('_c') or COST[unit] > min(self.knobs['syn_cost'], player.gold):
                continue
            r = improvement(units, SimpleNamespace(name=unit, stars=1, items=[], chosen=None), self.knobs, self.units, room)
            if r and r[0][0] > 0 and r[1] > 0:
                return '3_' + str(i)
        self._seen_shop = sig
        return None

    def swap(self, player):
        """벤치의 선택받은 자를 보드의 같은 이름 사본(선택받은 자가 아니고 별이 같거나 낮은 것)과 바꿔 올리는 게 먼저다
        (설계 1절 5번, 2026-10-10 유저 결정). 다음으로 덱의 계열이 모자라면 벤치의 계열 유닛을 올린다(human_five.family_in).
        그다음 덱 봇 교체, 그다음 레벨 8부터 빈자리가 없으면 벤치의 5코스트를 싼 덱 유닛과 바꾼다(human_five.swap_out).
        내린 유닛은 dropped에 넣고 덱 유닛에서 뺀다(다시 사지 않고, 벤치가 안 찼어도 판다). 같은 이름 사본이 보드에 남으면
        빼지 않는다(남은 사본까지 일반 교체로 내려가 계열이 깨졌다). 4-1 전 후반 덱은 선택받은 자 올리기 다음에 strongest(가진 것 중
        가장 센 보드)만 한다(설계 10절)."""
        for i, u in enumerate(player.bench):
            if u and u.chosen:
                for x, y, b in board_units(player):
                    if b.name == u.name and not b.chosen and b.stars <= u.stars:
                        return f'5_{x_y_to_1d_coord(x, y)}_{28 + i}'
        if self.flex():
            return self.strongest(player)
        short = self.board and family_short(player, self.board)
        spot = family_in(player, self.board, self.units, short) if short else None
        if spot:
            i, x, y = spot
            return f'5_{x_y_to_1d_coord(x, y)}_{28 + i}'
        act = super().swap(player)
        if act or not self.board or player.level < self.knobs['five_level'] \
                or player.num_units_in_play < player.max_units:
            return act
        on_board = {u.name for row in player.board for u in row if u}
        for i, u in enumerate(player.bench):
            if u and u.name in FIVE_COSTS and u.name not in on_board:
                spot = swap_out(player, self.board, u.name, self.knobs)
                if spot:
                    x, y = spot
                    name = player.board[x][y].name
                    if sum(v.name == name for row in player.board for v in row if v) == 1:
                        self.dropped.add(name)
                        self.units.discard(name)
                    return f'5_{x_y_to_1d_coord(x, y)}_{28 + i}'
        return None

    def strongest(self, player):
        """4-1 전 후반 덱의 보드(설계 10절): 벤치 유닛을 보드 유닛(선택받은 자는 빼고)과 바꿔 보드 점수(값의 합 + 시너지)가 가장
        많이 오르는 교체를 한다. 이득이 0이면 덱 유닛이 덱 밖 유닛을 밀어낼 때만 바꾼다. 빈자리는 보드 채우기가 메운다."""
        if player.num_units_in_play < player.max_units:
            return None
        on = board_units(player)
        sig = (self.last_round, tuple((u.name, u.stars) for _, _, u in on), tuple(u and (u.name, u.stars) for u in player.bench))
        if sig == self._seen_board:  # 이 라운드에 같은 보드·벤치로 이미 봤고 바꿀 게 없었다
            return None
        units = [u for _, _, u in on]
        best = None
        for i, b in enumerate(player.bench):
            r = b and improvement(units, b, self.knobs, self.units, room=False)
            if not r:
                continue
            (gain, out_nondeck), _, w = r
            key = (gain, b.name in self.units, out_nondeck, -i)
            if (gain > 0 or (gain == 0 and b.name in self.units and out_nondeck)) and (best is None or key > best[0]):
                best = (key, w, i)
        if best is None:
            self._seen_board = sig
            return None
        x, y = next((x, y) for x, y, u in on if u is best[1])
        return f'5_{x_y_to_1d_coord(x, y)}_{28 + best[2]}'

    def free_holder(self, player):
        """손잡이 free_items(audit/fidelity.md 18절): 벤치의 덱 밖 유닛이 아이템을 들고 있으면 판다. 팔면 아이템이 아이템 칸으로 돌아오고
        아이템 규칙(meta/human_items.item_action)이 보드 유닛에게 다시 준다. 선택받은 자는 두고(sell_chosen이 본다), 시뮬레이터가
        아이템 칸에 자리가 모자라면 팔지 못하므로 자리가 있을 때만 판다. 목표 덱이 없을 때는 하지 않는다."""
        if not self.board:
            return None
        wanted, free = self.wanted(player), sum(it is None for it in player.item_bench)
        for i, u in enumerate(player.bench):
            if u and u.items and not u.chosen and u.name not in wanted and len(own_items(u)) <= free:
                return f'4_{28 + i}'
        return None

    def copy_items(self, player):
        """손잡이 copy_items(audit/fidelity.md 49절): 벤치 유닛이 아이템을 들었고 보드에 같은 이름 유닛이 서 있으면, 보드 장이 선택받은 자가 아니고
        벤치 장의 별이 더 높거나 별이 같고 아이템이 더 많을 때는 빈손인 보드 장과는 자리를 바꾸고 아이템 든 보드 장은 판다(빈자리는 보드 채우기가
        메운다. 자리만 바꾸면 보드 장이 든 상징을 보고 「가장 센 보드」 규칙이 되돌려 끝없이 맞바꾼다). 그 밖이면 벤치 장을 판다. 팔면 아이템이 아이템 칸으로
        돌아오고 아이템 규칙이 보드 유닛에게 준다(10.24에는 아이템을 옮기는 수단이 파는 것뿐이다). 아이템 칸에 자리가 있을 때만 팔고, 선택받은
        자는 팔지 않는다. 느린 리롤 덱이 3성으로 모으는 캐리(가장 싼 캐리, human_macro.carry3이 보는 유닛)의 2성 사본도 팔지 않는다(세 장을
        잃는다). 1성 사본은 모으는 중이어도 판다: 안 팔아도 3성 완성이 늘지 않고 아이템 든 장만 벤치에 남았다(49절 셋째 시험)."""
        free = sum(it is None for it in player.item_bench)
        for i, b in enumerate(player.bench):
            if not (b and own_items(b)):
                continue
            for x, y, u in board_units(player):
                if u.name != b.name:
                    continue
                better = not u.chosen and (u.stars < b.stars or u.stars == b.stars and len(own_items(u)) < len(own_items(b)))
                if better and not own_items(u):
                    return f'5_{x_y_to_1d_coord(x, y)}_{28 + i}'
                out, at = (u, x_y_to_1d_coord(x, y)) if better else (b, 28 + i)  # 떠날 장: 별이 낮거나 아이템이 적은 쪽
                best = max(v.stars for v in units_of(player) if v.name == b.name)
                collecting = self.slow and out.stars == 2 and best < 3 and b.name == min(carriers(self.board), key=lambda c: COST[c])
                if not out.chosen and not collecting and len(own_items(out)) <= free:
                    return f'4_{at}'
        return None

    def undup(self, player):
        """손잡이 no_dup(audit/fidelity.md 17절): 같은 이름을 겹쳐 올리지 않는다. 빈자리가 있으면 보드에 없는 이름의 벤치 유닛
        가운데 보드 점수(값 + 시너지)가 가장 오르는 것을 올린다(그런 유닛이 없으면 보드 채우기가 지금처럼 메운다). 빈자리가 없으면
        겹친 장(선택받은 자는 빼고)을 벤치의 새 이름 유닛과 바꾸되, 보드 점수가 오를 때만 바꾼다."""
        on = board_units(player)
        units = [u for _, _, u in on]
        names = Counter(u.name for u in units)
        fresh = [(i, b) for i, b in enumerate(player.bench) if b and b.name not in names]
        if not fresh:
            return None
        if player.num_units_in_play < player.max_units:
            i, b = max(fresh, key=lambda f: (improvement(units, f[1], self.knobs, self.units, room=True)[0][0], -f[0]))
            return self.agent.move_bench_to_empty_board(player, 28 + i, b.name)
        dups = [(x, y, w) for x, y, w in on if names[w.name] > 1 and not w.chosen]
        sig = (self.last_round, tuple((u.name, u.stars) for u in units), tuple(b and (b.name, b.stars) for b in player.bench))
        if not dups or sig == self._seen_dup:
            return None
        base, best = active_of(trait_table(units)), None
        for i, b in fresh:
            for x, y, w in dups:
                gain = worth(b) - worth(w) + self.knobs['syn_point'] * (active_of(trait_table([u for u in units if u is not w] + [b])) - base)
                if gain > 0 and (best is None or gain > best[0]):
                    best = (gain, x, y, i)
        if best is None:
            self._seen_dup = sig
            return None
        return f'5_{x_y_to_1d_coord(best[1], best[2])}_{28 + best[3]}'

    def update_mode(self, player, game_round):
        """2-3에 첫 대전 성적으로 초반 전략을 고르고, 연승형이 2~3단계에 두 번 연달아 지면 연패형으로 바꾼다.
        연패형은 3-2가 되거나 체력이 손잡이 값(50) 아래로 내려가면 보드를 세운다(rebuilt, 그 라운드는 rebuilt_at)."""
        if game_round < 5:
            return
        if self.mode is None:
            self.mode = early_mode(player, self.knobs)
        if self.mode == 'win' and game_round < 15 and player.loss_streak >= 2:
            self.mode, self.rebuilt = 'lose', False
        if self.mode == 'lose' and not self.rebuilt and (game_round >= 10 or player.health < self.knobs['lose_hp']):
            self.rebuilt, self.rebuilt_at = True, game_round

    def reposition(self, player, game_round):
        """자리 맞추기(설계 1절 7번): 원거리는 뒷줄 구석부터 아이템 많은 순, 근접은 앞줄 가운데부터
        (analysis.battle.corner_positions). 한 라운드에 8번까지. 이름·별·아이템 수가 같은 유닛은 한 종류로 보고, 그 종류에
        잡힌 자리 중 아무 데나 있으면 제자리로 친다. 제자리가 아닌 첫 유닛을 같은 종류 유닛이 없는 그 종류 자리로 옮긴다
        (그 칸에 유닛이 있으면 맞바꾼다). 옮길 때마다 제자리 유닛이 늘어서 되풀이하지 않는다. 예전에는 같은 유닛끼리의
        순서가 칸 순서로 정해져서, 맞바꾸면 순서가 뒤집혀 같은 맞바꾸기를 8번까지 되풀이했다(최종 검토)."""
        if self.moves.get(game_round, 0) >= 8:
            return None
        kind = lambda u: (u.name, u.stars, len(u.items))
        units = sorted(((x, y, u) for x, row in enumerate(player.board) for y, u in enumerate(row)
                        if u and u.name != 'sandguard'), key=lambda t: (t[2].name, -t[2].stars, -len(t[2].items)))
        spots = defaultdict(list)
        for (_, _, u), spot in zip(units, corner_positions([u for _, _, u in units])):
            spots[kind(u)].append(spot)
        for x, y, u in units:
            if (x, y) in spots[kind(u)]:
                continue
            for tx, ty in spots[kind(u)]:
                target = player.board[tx][ty]
                if not (target and (target.name == 'sandguard' or kind(target) == kind(u))):
                    self.moves[game_round] = self.moves.get(game_round, 0) + 1
                    return f'5_{x_y_to_1d_coord(x, y)}_{x_y_to_1d_coord(tx, ty)}'
        return None

    def macro_plan(self, player, game_round):
        """(목표 레벨, 남길 골드, 5단계 레벨 8의 경험치 우선). 계획 AI의 따라 하기 기록(hra/plan_bot)도 이 숫자를 쓴다."""
        board = self.board
        stay = stay_level(board)
        done3 = stay is not None and carry3(player, board)
        steady = bool(board) and stable(player, board)
        late = self.knobs['late']
        slow = bool(board) and bool(board['slow'])
        hp = player.health if slow else late_hp(late, game_round, player.health)
        target, floor = plan(game_round, player.level, hp, self.mode or 'win', self.rebuilt, stay,
                             done3, steady, self.knobs, rebuild_now=self.rebuilt_at == game_round)
        if player.level >= 9 and floor is not None and self.knobs['floor_9'] is not None:
            floor = min(floor, self.knobs['floor_9'])
        # 5단계 레벨 8이면 안정 여부와 상관없이 50 넘는 몫으로 9로 간다(유저 결정 2026-10-09). 9가 되면 넘는 몫은 리롤
        exp_first = bool(self.knobs['xp_to_9']) and round_stage(game_round) >= 5 and player.level == 8
        numbers = target, floor, exp_first
        need = lambda: player.level_costs[player.level] - player.exp if player.level < player.max_level else 0
        if self.knobs['spend'] and board:
            numbers = spend_plan(numbers, self.knobs['spend'], game_round, player.level, player.gold, need(),
                                 hp, steady, slow, self.knobs)
        if self.knobs['low_eight']:
            numbers = low_eight_plan(numbers, game_round, player.level, player.gold, need(), hp, slow, self.knobs)
        if late and board:
            numbers = late_plan(numbers, late, game_round, hp, strong(player, board, self.knobs), slow, self.knobs)
        nine = self.knobs['nine']
        if nine and board:
            self.fast9 = self.fast9 or fast_start(nine, game_round, player.level, player.gold, hp, player.win_streak, slow, self.knobs)
            numbers = nine_plan(numbers, nine, game_round, player.level, player.gold, hp, self.fast9, steady,
                                top_carry2(player, board), slow, self.knobs, need=need())
        return numbers

    def macro(self, player, game_round):
        return action(player.gold, player.level, *self.macro_plan(player, game_round))


def attach_human(player, others, rng, knobs=None, board=None):
    """플레이어의 기본 봇에 HumanPolicy를 얹는다. 1라운드부터 이 정책이 맡는다.
    board를 주면 그 덱을 끝까지 쓰고, 주지 않으면 스스로 고른다(3단계부터 측정은 주지 않는다)."""
    policy = HumanPolicy(player.default_agent, board, others, rng, knobs)
    player.default_agent.policy = lambda p, shop, game_round, mask: policy(p, shop, game_round, mask)
    return policy
