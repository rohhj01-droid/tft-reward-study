"""
선택받은 자를 팔지·살지·더 굴릴지를 모든 턴에서 고르는 학습 AI(hra/chosen_trade_design.md).

레벨과 덱 종류에 상관없이 세 가지를 묻는다. 고르기는 모두 0 / 1이다.
  팔까(0)       선택받은 자를 들고 있으면 라운드의 첫 행동 때 한 번. 1이면 그 자리에서 판다. 3성은 묻지 않는다.
  살까(1)       선택받은 자가 없고 상점에 살 수 있는 선택받은 자가 떴으면 그 상점에 한 번. 1이면 그 자리에서 산다.
  더 굴릴까(2)  선택받은 자가 없고 규칙이 할 일을 다 했으면(돈 쓰는 규칙이 굴리기를 멈췄으면) 그 상점에 한 번. 1이면 한 번 굴린다.
물음은 모두 규칙 사슬 안에서 나와서, 수업 자리의 호출을 감싸 적는 도구(audit/fidelity_process)가 AI가 고른 행동도 그대로 본다.
선택받은 자를 사고팔던 규칙(성적표 20·21·30·34·35·37절, 기본 봇의 처음 본 것 사기·덱 밖 것 팔기·빈자리 채우기·벤치 정리·캐리 아이템
옮기기)은 이 자리에서 꺼지거나 선택받은 자를 건너뛴다. 덱, 레벨, 리롤, 배치, 아이템은 수업 팔의 규칙 그대로다.

신경망과 배우기는 38절(hra/chosen_ai.py)의 것을 쓴다. 상태는 계획 AI의 153칸에 열네 칸을 더한 167칸이다(TradeSeat.features). 보상은
라운드마다 세고(hra/plan_bot.Recorder.reward), 한 라운드 안의 고르기 사이에는 보상도 할인도 없다. 평가는 넷 대 넷(hra.spend_lesson --net).

실행:
  python -m hra.chosen_trade_ai collect --arm ARM --games 9000 --jobs 4 --seed0 820000 --out checkpoints/chosen_trade/random
  python -m hra.chosen_trade_ai train --data checkpoints/chosen_trade/random --seed 1 --out checkpoints/chosen_trade/s1.pt
  python -m hra.chosen_trade_ai agree --nets s1.pt s2.pt s3.pt --data checkpoints/chosen_trade/random --out agree.json
  python -m hra.chosen_trade_ai collect --arm ARM --net checkpoints/chosen_trade/s1.pt --explore 0.2 --games 3000 --jobs 4 \\
      --seed0 830000 --out checkpoints/chosen_trade/more
"""
import argparse
import glob
import json
import os
import random
import sys
from types import SimpleNamespace

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import Simulator.pool as pool
from hra import chosen_ai, spend_lesson
from hra.chosen_ai import CHUNK, UPDATES, W, choose, fit, load, save
from hra.plan_bot import Recorder, safe_play
from hra.plan_learn import GAMMA, KEYS
from hra.plan_net import combined
from hra.plan_state import HEADS, STATE_SIZE, active_tiers, board_units, state
from meta.decks_1024 import CHAMPION_TRAITS, DECKS, classify, trait_counts
from meta.human_bot import worth
from meta.human_five import board_units as board_cells, trait_table
from meta.human_macro import action
from meta.lobby import N_PLAYERS
from meta.pit import chosen_of
from Simulator.pool_stats import cost_star_values
from Simulator.stats import COST
from Simulator.utils import x_y_to_1d_coord

SELL, BUY, ROLL = 0, 1, 2
NAMES = ('sell', 'buy', 'roll')
RANDOM = (0.15, 0.70, 0.25)  # 모을 때 무작위로 1(판다, 산다, 더 굴린다)을 고르는 비율(설계 6절, 어림값)
SIZE = STATE_SIZE + 14
KEYS_G = (*KEYS, 'g')  # 경험의 칸. g는 다음 고르기까지의 할인이다(같은 라운드 안은 1, 라운드를 넘으면 0.98의 라운드 수 제곱)
BOTH = np.ones(2, bool)
_kinds = {}


def off(text):
    """'sell+roll' 같은 글 -> 늘 0을 고르게 꺼 둘 물음들. 모르는 이름은 오류다(오타 때문에 다 켠 채 도는 일을 막는다)."""
    return frozenset(NAMES.index(w) for w in text.split('+') if w)


OFF = off(os.environ.get('TRADE_OFF', ''))  # 45절 확인 실행: 이 물음들은 묻기는 하되 늘 0(둔다 / 넘긴다 / 그만 굴린다)을 고른다


def wanted_traits(board):
    """덱이 받는 선택받은 자 특성. 메타 덱 다섯(meta/decks_1024.py)으로 분류되는 덱은 BunnyMuffins 10.24b 목록, 나머지는 덱 이름의 특성
    (meta/pit.chosen_of)이다. 덱이 없으면 빈 집합."""
    if board is None:
        return set()
    keys = classify(board['units'], trait_counts(board['units'], {}))
    return {t for k in keys for t in DECKS[k]['chosen']} or {chosen_of(board)[1]}


class TradeSeat(Recorder):
    """수업 팔 자리(hra.spend_lesson.lesson) 위에 얹는 「팔까 / 살까 / 더 굴릴까」. 신경망(net_path)이 없거나 explore의 비율로는 무작위로
    고른다. 고르기마다 경험 (상태, 가림, 고르기, 보상 6갈래, 다음 상태, 끝, 다음 가림, 할인)을 쌓고, 고른 것을 choices에
    [라운드, 물음, 레벨, 골드, 체력, 대상 이름, 대상 특성, 고르기]로 적는다."""
    net_path, explore = None, 1.0
    keep_chosen = True  # 캐리 아이템을 옮기려고 덱 밖 유닛을 파는 규칙이 선택받은 자를 건너뛴다

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        assert self.knobs['early_chosen'], '팔 이름에 chosen이 있어야 한다(든 선택받은 자를 보드에 올리는 규칙)'
        assert self.knobs['trade_chosen'], '팔 이름에 trade가 있어야 한다(그 규칙의 자리에서 「더 굴릴까」를 묻는다)'
        self.start_recording()
        self.pend = None  # 미뤄 둔 고르기 [상태, 고르기, 보상 합, 넘어간 라운드 수]
        self.hp0 = self.seen_round = self.sell_round = self.buy_shop = self.roll_shop = self.now = None
        self.shop_no, self.choices = 0, []
        self.deck_round = getattr(self, 'deck_round', 0)
        self.choice_rng = random.Random(repr(self.rng.getstate()))  # 규칙이 쓰는 난수는 건드리지 않는다

    def set_board(self, board):
        if board is not getattr(self, 'board', None):
            self.deck_round = getattr(self, 'last_round', None) or 0
        super().set_board(board)

    def __call__(self, player, shop, game_round, mask):
        if game_round != self.seen_round:
            self.seen_round, self.shop_no = game_round, 0
            self.settle(player)
        self.now = shop, mask, game_round
        # 물음은 규칙 사슬 안에서 나온다: 첫 단계(host)에서 「팔까」「살까」, 돈 쓰는 규칙 바로 앞(trade)에서 「더 굴릴까」
        act = super().__call__(player, shop, game_round, mask)
        if act == '2':
            self.shop_no += 1
        return act

    def host(self, player):
        """규칙의 첫 단계 앞(덱 고르기 다음, 다른 행동 앞)에서 묻는다. 라운드의 첫 행동이면 「팔까」, 선택받은 자가 없고 이 상점에 살 수 있는
        선택받은 자가 떴으면 「살까」. 그다음은 규칙 그대로다(벤치의 덱 밖 선택받은 자를 보드에 올린다)."""
        shop, mask, game_round = self.now
        if self.sell_round != game_round:
            self.sell_round = game_round
            spots = [(x_y_to_1d_coord(x, y), u) for x, y, u in board_cells(player)] + [(28 + i, u) for i, u in enumerate(player.bench) if u]
            held = next(((spot, u) for spot, u in spots if u.chosen), None)
            if held and held[1].stars < 3 and self.ask(SELL, player, game_round, held[1]):
                return f'4_{held[0]}'
        if not player.chosen and self.buy_shop != (game_round, self.shop_no):
            for i, unit in enumerate(shop):
                if unit and unit.endswith('_c') and mask[47 + i][0] and 3 * COST[unit.split('_')[0]] <= player.gold:
                    self.buy_shop = game_round, self.shop_no
                    name, trait = unit.split('_')[:2]
                    if self.ask(BUY, player, game_round, SimpleNamespace(name=name, stars=2, items=[], chosen=trait)):
                        return f'3_{i}'
        return super().host(player)

    def guest_time(self, player):
        """든 선택받은 자는 덱 밖이어도 언제나 원하는 유닛으로 치고 보드에 올린다(들지 말지는 AI가 고른다)."""
        return True

    def sell_chosen(self, player):
        """덱 밖 선택받은 자를 파는 규칙을 끈다."""

    def trade(self, player, game_round):
        """굴리는 턴에 선택받은 자를 파는 규칙(21·30·34·35·37절)을 끈다. 그 자리는 다른 규칙이 할 일을 다 하고 돈 쓰는 규칙만 남은
        때다. 선택받은 자가 없고 돈 쓰는 규칙도 넘기려 하고 골드가 2 이상이면 그 상점에 한 번 「더 굴릴까」를 묻는다."""
        if (not player.chosen and player.gold >= 2 and self.roll_shop != (game_round, self.shop_no)
                and self.macro(player, game_round) == '0'):
            self.roll_shop = game_round, self.shop_no
            if self.ask(ROLL, player, game_round, None):
                return '2'
        return None

    def trait_mask(self, player, shop, mask):
        """규칙은 선택받은 자를 사지 않는다. 상점의 선택받은 자 칸을 모두 살 수 없는 것으로 본다(사기와 빈자리 채우기 둘 다)."""
        mask = list(mask)
        for i, unit in enumerate(shop):
            if unit and unit.endswith('_c'):
                mask[47 + i] = [0, *mask[47 + i][1:]]
        return mask

    def sell(self, player):
        """벤치 정리 규칙이 선택받은 자를 고르면 선택받은 자가 아닌 벤치 유닛 가운데 값이 가장 작은 것을 대신 판다."""
        act = super().sell(player)
        if act and player.bench[int(act[2:]) - 28].chosen:
            rest = [(worth(u), i) for i, u in enumerate(player.bench) if u and not u.chosen]
            return f'4_{28 + min(rest)[1]}' if rest else None
        return act

    def will_roll(self, player):
        """돈 쓰는 규칙이 이 라운드에 굴릴 예정인가: 지금 계획(목표 레벨, 남길 골드)대로 경험치를 먼저 산 뒤에도 남길 골드보다 2 이상 많은가."""
        fast9 = self.fast9
        plan = self.macro_plan(player, self.last_round)
        self.fast9 = fast9  # 미리 묻는 것이라 레벨 9 관문의 「빠른 9」 표시는 건드리지 않는다(HumanPolicy.rolling과 같다)
        gold, level, exp = player.gold, player.level, player.exp
        while action(gold, level, *plan) == '1':
            gold, exp = gold - 4, exp + 4
            while level < player.max_level and exp >= player.level_costs[level]:
                exp, level = exp - player.level_costs[level], level + 1
        return action(gold, level, *plan) == '2'

    def features(self, player, kind, target, game_round):
        """167칸: 계획 AI 상태 153칸(덱은 지금 목표 덱) + 물음 셋(팔까, 살까, 더 굴릴까) + 대상 선택받은 자 아홉(코스트 ÷ 5, 별 ÷ 3,
        아이템 수 ÷ 3, 덱 유닛인가, 아이템 받는 유닛인가, 그 특성의 덱 유닛 수 ÷ 9, 지금 보드의 그 특성 인원 ÷ 9, 팔거나 사면 바뀌는 특성
        단계 수 ÷ 3, 덱이 받는 특성인가) + 규칙이 이 라운드에 굴릴 예정인가 + 1을 고른 뒤의 골드 ÷ 60. 대상은 「팔까」면 든 유닛, 「살까」면
        상점의 것이고, 「더 굴릴까」는 대상이 없어 아홉 칸이 0이다. 덱을 정하기 전에는 덱 칸이 0이다."""
        cells, after = [0.0] * 9, player.gold - 2
        if target is not None:
            name, trait, units = target.name, target.chosen, board_units(player)
            if kind == SELL:
                change = active_tiers(units) - active_tiers([u for u in units if u is not target])
                after = player.gold + cost_star_values[COST[name] - 1][target.stars - 1]
            else:
                change = active_tiers(units + [target]) - active_tiers(units)
                after = player.gold - 3 * COST[name]
            cells = [COST[name] / 5, target.stars / 3, len(target.items) / 3, float(name in self.units),
                     float(bool(self.board) and name in self.board['items']),
                     sum(trait in CHAMPION_TRAITS[n] for n in self.units) / 9, trait_table(units).get(trait, 0) / 9, change / 3,
                     float(trait in wanted_traits(self.board))]
        extra = [float(kind == k) for k in (SELL, BUY, ROLL)] + cells + [float(self.will_roll(player)), after / 60]
        x = state(player, self.others, self.board, game_round - self.deck_round, game_round)
        return np.concatenate([x, np.array(extra, np.float32)])

    def settle(self, player):
        """새 라운드의 첫 행동 때: 지난 라운드의 보상을 미뤄 둔 고르기에 더한다. 고르기가 없던 라운드의 것도 할인해서 더한다."""
        if self.pend is not None:
            self.pend[2] += GAMMA ** self.pend[3] * self.reward(player, self.hp0, False)
            self.pend[3] += 1
        self.hp0 = player.health

    def pick(self, kind, s):
        """고르기 하나(0 / 1). 신경망이 없거나 explore의 비율로는 RANDOM의 비율로 무작위로 고른다. 꺼 둔 물음(OFF)은 늘 0이다."""
        if kind in OFF:
            return 0
        if self.net_path and self.choice_rng.random() >= self.explore:
            return choose(load(self.net_path), s, BOTH)
        return int(self.choice_rng.random() < RANDOM[kind])

    def ask(self, kind, player, game_round, target):
        """물음 하나를 고르고 적는다. 앞의 고르기는 이 물음의 상태를 다음 상태로 삼아 경험이 된다."""
        s = self.features(player, kind, target, game_round)
        self.record(s, False)
        a = self.pick(kind, s)
        self.pend = [s, a, np.zeros(len(HEADS), np.float32), 0]
        self.choices.append([game_round, kind, player.level, player.gold, player.health,
                             target and target.name, target and target.chosen, a])
        return a

    def record(self, next_state, done):
        if self.pend is None:
            return
        s, a, r, k = self.pend
        self.pend = None
        self.transitions.append((s, BOTH, a, r, next_state, done, BOTH, np.float32(GAMMA ** k)))

    def finish(self, player, place):
        """탈락하거나 판이 끝났을 때 한 번. 마지막 고르기에 마지막 라운드의 보상과 등수 보상, 끝 표시를 붙인다."""
        if self.finished:
            return
        self.finished = True
        if self.pend is not None:
            self.pend[2] += GAMMA ** self.pend[3] * self.reward(player, self.hp0, True, place)
            self.record(np.zeros(SIZE, np.float32), True)


_seats = {}


def seat(arm, net_path=None, lesson=None, explore=None):
    """수업 팔 arm의 자리에 「팔까 / 살까 / 더 굴릴까」를 얹은 정책 클래스(hra.plan_bot.make_policy에 넘긴다). explore는 무작위로 고르는
    비율이다(안 주면 신경망이 있을 때 0, 없을 때 1). lesson은 hra/chosen_ai.seat와 같다(python -m hra.spend_lesson의 사본이 자기 수업 자리를
    넘긴다)."""
    lesson = lesson or spend_lesson.lesson
    explore = (0.0 if net_path else 1.0) if explore is None else explore
    key = arm, net_path, lesson, explore
    if key not in _seats:
        _seats[key] = type(f'Trade_{arm}', (TradeSeat, lesson(arm)), {'net_path': net_path, 'explore': explore})
    return _seats[key]


def seat_for(net_path):
    """신경망 파일의 종류에 맞는 자리 만들기 함수. 이 모듈이 적은 것(kind가 trade)이면 seat, 38절의 것이면 hra.chosen_ai.seat."""
    if net_path not in _kinds:
        _kinds[net_path] = torch.load(net_path, map_location='cpu', weights_only=True)['meta'].get('kind')
    return seat if _kinds[net_path] == 'trade' else chosen_ai.seat


def collect_game(job):
    """(시드, 팔, 신경망, 무작위 비율) -> (시드, 여덟 자리의 경험, 오류)."""
    seed, arm, net, explore = job
    spend_lesson.MADE.clear()
    out, err = safe_play(seed, [seat(arm, net, explore=explore)] * N_PLAYERS)
    return seed, ([] if out is None else [t for s in out['seats'] for t in s['transitions']]), err


def collect(arm, games, jobs, seed0, out, net=None, explore=None, chunk=CHUNK):
    """여덟 자리 모두 이 자리인 판을 모은다(hra/chosen_ai.collect의 틀). 신경망을 주면 그 신경망으로 고르고 explore의 비율만 무작위로
    고른다. 어느 설정에서 모았는지(무작위 비율, 시뮬레이터의 선택받은 자 확률과 2-2 보장)를 meta.json에 적는다."""
    explore = (0.0 if net else 1.0) if explore is None else explore
    note = {'kind': 'trade', 'net': net and os.path.basename(net), 'explore': explore, 'random': list(RANDOM),
            'chosen_shop': [pool.CHOSEN_SHOP_CHANCE, getattr(pool, 'CHOSEN_GUARANTEE_ROUND', None)]}
    chosen_ai.collect(arm, games, jobs, seed0, out, chunk, game=collect_game, keys=KEYS_G, args=(net, explore), note=note)


def read(data, keys):
    """collect 폴더들(data)의 묶음 파일에서 keys 칸을 읽어 합친다 -> (칸별 배열, 파일 수). 두 번 올리지 않게 크기를 먼저 세고 채운다."""
    # ponytail: 경험을 통째로 메모리에 올린다(9,000판에 3GB쯤). 모자라면 다음 상태를 따로 적지 말고 다음 줄의 상태를 쓰게 고친다
    files = sorted(f for d in data for f in glob.glob(os.path.join(d, 'chunk_*.npz')) if not f.endswith('.tmp.npz'))
    sizes = []
    for f in files:
        with np.load(f) as z:
            sizes.append(len(z['d']))
    out, at = {}, 0
    for f, n in zip(files, sizes):
        with np.load(f) as z:
            for k in keys:
                if k not in out:
                    out[k] = np.empty((sum(sizes), *z[k].shape[1:]), z[k].dtype)
                out[k][at:at + n] = z[k]
        at += n
    return out, len(files)


def train(data, seed, out, updates=UPDATES):
    """collect 폴더들(data)의 경험을 합쳐 배운다. 신경망 파일에 종류(trade), 물음마다 1을 고르는 몫, 모은 폴더들의 meta를 적는다."""
    arrays, files = read(data, KEYS_G)
    net, losses = fit(arrays, updates, seed)
    with torch.no_grad():
        v = torch.cat([combined(net(x), W) for x in torch.as_tensor(arrays['s']).split(65536)])
    kind, yes = arrays['s'][:, STATE_SIZE:STATE_SIZE + 3].argmax(1), (v[:, 1] > v[:, 0]).numpy()
    meta = {'kind': 'trade', 'files': files, 'transitions': len(yes), 'seed': seed, 'updates': updates,
            'loss_last1000': float(np.mean(losses[-1000:])),
            'asked': {n: int((kind == k).sum()) for k, n in enumerate(NAMES)},
            'yes_share': {n: float(yes[kind == k].mean()) if (kind == k).any() else None for k, n in enumerate(NAMES)},
            'data': [json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8')) for d in data]}
    save(net, out, **meta)
    print(json.dumps(meta, ensure_ascii=False))


def agree(nets, data, out):
    """신경망들이 모은 경험(data 폴더들)의 상태에서 같은 것을 고른 몫(모두, 물음마다)과 신경망마다 1을 고른 몫, 두 고르기의 값 차
    (절댓값 평균)를 out에 적는다."""
    s = torch.as_tensor(read(data, ['s'])[0]['s'])
    kind, picks, gaps = s[:, STATE_SIZE:STATE_SIZE + 3].argmax(1).numpy(), [], []
    for path in nets:
        net = load(path)
        with torch.no_grad():
            v = torch.cat([combined(net(x), W) for x in s.split(65536)])
        picks.append((v[:, 1] > v[:, 0]).numpy())
        gaps.append((v[:, 1] - v[:, 0]).abs().numpy())
    same = np.all(np.array(picks) == picks[0], axis=0)
    res = {'nets': [os.path.basename(p) for p in nets], 'states': len(same), 'all_same': float(same.mean()),
           'by_kind': {n: {'states': int((kind == k).sum()), 'all_same': float(same[kind == k].mean()),
                           'yes_share': [float(p[kind == k].mean()) for p in picks],
                           'gap': [float(g[kind == k].mean()) for g in gaps]} for k, n in enumerate(NAMES)}}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False))
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('collect')
    c.add_argument('--arm', required=True)
    c.add_argument('--games', type=int, required=True)
    c.add_argument('--jobs', type=int, default=4)
    c.add_argument('--seed0', type=int, default=820000)
    c.add_argument('--net', help='이 신경망으로 고르는 판을 모은다(없으면 무작위)')
    c.add_argument('--explore', type=float, help='무작위로 고르는 비율(안 주면 신경망이 있을 때 0, 없을 때 1)')
    c.add_argument('--out', required=True)
    t = sub.add_parser('train')
    t.add_argument('--data', nargs='+', required=True)
    t.add_argument('--seed', type=int, default=1)
    t.add_argument('--updates', type=int, default=UPDATES)
    t.add_argument('--out', required=True)
    g = sub.add_parser('agree')
    g.add_argument('--nets', nargs='+', required=True)
    g.add_argument('--data', nargs='+', required=True)
    g.add_argument('--out', required=True)
    a = ap.parse_args()
    if a.cmd == 'collect':
        collect(a.arm, a.games, a.jobs, a.seed0, a.out, a.net, a.explore)
    elif a.cmd == 'train':
        train(a.data, a.seed, a.out, a.updates)
    else:
        agree(a.nets, a.data, a.out)
