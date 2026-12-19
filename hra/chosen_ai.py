"""
선택받은 자 고르기만 배우는 학습 AI(audit/fidelity.md 38절).

보통 덱이 레벨 8일 때 라운드마다 하나를 고른다. 0 「기다린다」: 덱 밖 선택받은 자는 사지 않고 덱 유닛의 것만 산다. 1 「지금 산다」: 규칙
그대로다(덱 유닛의 것을 먼저, 없으면 3코스트 이상 덱 밖 것이 지금 보드를 세게 하면 산다, 21·34·35절). 덱, 레벨, 리롤, 팔기(37절 포함)는
수업 팔의 규칙 그대로다. 레벨 8부터 판 끝까지 라운드마다 묻고, 보통 덱이 레벨 8이 아닌 라운드(레벨 9, 느린 리롤 덱)는 「지금 산다」만
고를 수 있다(규칙 그대로).

신경망과 보상은 계획 AI(hra/plan_ai_design.md 4·5절)와 같은 꼴이다. 상태는 계획 AI의 153칸에 선택받은 자 다섯 칸을 더한 158칸이고,
출력은 보상 갈래 6 × 고르기 2다. 갈래마다 값을 따로 배우고 고를 때 가중합한다(등수 1, 체력 1, 이자 0.3, 시너지 0.3, 유닛 수 0.3).

배우는 법: 고르기를 무작위로 둔 판을 모으고(collect, 여덟 자리 모두), 모은 경험으로 갈래별 Q 학습을 한다(train). 평가는 넷 대 넷
(hra.spend_lesson --net).

실행:
  python -m hra.chosen_ai collect --arm ARM --games 2000 --jobs 4 --seed0 810000 --out checkpoints/chosen_random
  python -m hra.chosen_ai train --data checkpoints/chosen_random --seed 1 --out checkpoints/chosen_ai_s1.pt
"""
import argparse
import glob
import json
import os
import random
import sys

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hra import spend_lesson
from hra.plan_bot import Recorder, environment, pinned_pool, safe_play
from hra.plan_learn import GAMMA, KEYS, _pick
from hra.plan_net import combined, weights
from hra.plan_state import HEADS, STATE_SIZE, state
from meta.lobby import N_PLAYERS
from Simulator.stats import COST

WAIT, BUY = 0, 1
SIZE = STATE_SIZE + 5
W = weights('both', 0.3)
BATCH, LR, SYNC, UPDATES = 256, 2.5e-4, 1000, 24_000  # 계획 AI 자기 대전과 같다(hra/selfplay.py, 3천 판 × 판당 8걸음)
CHUNK = 100  # collect가 한 파일에 담는 판 수
_nets = {}


class ChoiceNet(nn.Module):
    def __init__(self, hidden=256, heads=len(HEADS), size=SIZE):
        super().__init__()
        self.heads = heads
        self.args = {'hidden': hidden, 'heads': heads, 'size': size}
        self.body = nn.Sequential(nn.Linear(size, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                                  nn.Linear(hidden, heads * 2))

    def forward(self, x):
        """(배치, 상태 칸 수) -> (배치, 갈래 수, 2). 상태 칸 수는 38절이 158, hra/chosen_trade_ai.py가 167이다."""
        return self.body(x).view(-1, self.heads, 2)


def choose(net, s, m, w=W):
    """상태 하나와 가림 -> 가리지 않은 고르기 가운데 가중합 값이 큰 쪽."""
    with torch.no_grad():
        v = combined(net(torch.as_tensor(s, dtype=torch.float32).unsqueeze(0)), w)[0]
    return int(v.masked_fill(~torch.as_tensor(m, dtype=torch.bool), float('-inf')).argmax())


def save(net, path, **meta):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    torch.save({'args': net.args, 'state_dict': net.state_dict(), 'weights': W, 'meta': meta}, path + '.tmp')
    os.replace(path + '.tmp', path)


def load(path):
    """신경망 파일 -> 신경망(프로세스마다 한 번 읽는다)."""
    if path not in _nets:
        ck = torch.load(path, map_location='cpu', weights_only=True)
        net = ChoiceNet(**ck['args'])
        net.load_state_dict(ck['state_dict'])
        net.eval()
        _nets[path] = net
    return _nets[path]


class ChosenSeat(Recorder):
    """수업 팔 자리(hra.spend_lesson.lesson) 위에 얹는 선택받은 자 고르기. net_path가 없으면 무작위로 고른다(collect). 라운드마다
    경험(상태, 가림, 고르기, 보상 6갈래, 다음 상태, 끝, 다음 가림)을 쌓고(hra/plan_bot.Recorder), 고른 것을 choices에 적는다."""
    net_path = None

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.start_recording()
        self.wait, self.asked, self.choices = False, None, []
        self.deck_round = getattr(self, 'deck_round', 0)
        self.choice_rng = random.Random(repr(self.rng.getstate()))  # 규칙이 쓰는 난수는 건드리지 않는다

    def set_board(self, board):
        if board is not getattr(self, 'board', None):
            self.deck_round = getattr(self, 'last_round', None) or 0
        super().set_board(board)

    def features(self, player, shop, game_round):
        """158칸: 계획 AI 상태(덱은 지금 목표 덱, 덱 나이는 그 덱을 고른 뒤 지난 라운드 수) + 든 선택받은 자(있나, 코스트 ÷ 5, 덱
        유닛인가, 아이템 받는 유닛인가) + 지금 상점의 덱 밖 선택받은 자 가운데 가장 비싼 것의 코스트 ÷ 5."""
        u = next((u for u in [*(u for row in player.board for u in row), *player.bench] if u and u.chosen), None)
        holders = self.board['items'] if self.board else ()
        off = [COST[x.split('_')[0]] for x in shop if x and x.endswith('_c') and x.split('_')[0] not in self.units]
        extra = [float(u is not None), COST[u.name] / 5 if u else 0.0, float(bool(u) and u.name in self.units),
                 float(bool(u) and u.name in holders), max(off, default=0) / 5]
        x = state(player, self.others, self.board, game_round - self.deck_round, game_round)
        return np.concatenate([x, np.array(extra, np.float32)])

    def __call__(self, player, shop, game_round, mask):
        if self.asked != game_round and self.board and player.level >= 8:
            self.asked = game_round
            self.decide(player, shop, game_round)
        return super().__call__(player, shop, game_round, mask)

    def decide(self, player, shop, game_round):
        s, m = self.features(player, shop, game_round), np.array([self.fit_time(player), True])
        self.close(player, self.current_plan(player), s, m, False)
        a = choose(load(self.net_path), s, m) if self.net_path else self.choice_rng.choice([i for i in (WAIT, BUY) if m[i]])
        self.wait = a == WAIT
        self.pending = (s, m, (a,), player.health, game_round)
        self.choices.append([game_round, player.level, player.gold, player.health, player.win_streak, player.loss_streak,
                             bool(m[WAIT]), a])

    def current_plan(self, player):
        return self.pending[2] if self.pending else None

    def finish(self, player, place):
        if self.finished:
            return
        self.finished = True
        self.close(player, self.current_plan(player), np.zeros(SIZE, np.float32), np.ones(2, bool), True, place)

    def trait_mask(self, player, shop, mask):
        """「기다린다」면 보통 덱이 레벨 8일 때 상점의 덱 밖 선택받은 자 칸을 살 수 없는 것으로 본다(사기와 빈자리 채우기 둘 다)."""
        mask = super().trait_mask(player, shop, mask)
        if not (self.wait and self.fit_time(player)):
            return mask
        mask = list(mask)
        for i, unit in enumerate(shop):
            if unit and unit.endswith('_c') and unit.split('_')[0] not in self.units:
                mask[47 + i] = [0, *mask[47 + i][1:]]
        return mask


_seats = {}


def seat(arm, net_path=None, lesson=None):
    """수업 팔 arm의 자리에 선택받은 자 고르기를 얹은 정책 클래스(hra.plan_bot.make_policy에 넘긴다). lesson은 수업 자리를 만드는
    함수다(없으면 hra.spend_lesson.lesson). python -m hra.spend_lesson으로 돌리면 일꾼이 그 도구를 __main__의 사본으로 읽으므로, 그쪽이 자기
    lesson을 넘겨야 신경망 자리가 그 사본의 수업 자리 목록(MADE)에 든다."""
    lesson = lesson or spend_lesson.lesson
    if (arm, net_path, lesson) not in _seats:
        _seats[arm, net_path, lesson] = type(f'Chosen_{arm}', (ChosenSeat, lesson(arm)), {'net_path': net_path})
    return _seats[arm, net_path, lesson]


def collect_game(job):
    """(시드, 팔) -> (시드, 여덟 자리의 경험, 오류)."""
    seed, arm = job
    spend_lesson.MADE.clear()
    out, err = safe_play(seed, [seat(arm)] * N_PLAYERS)
    return seed, ([] if out is None else [t for s in out['seats'] for t in s['transitions']]), err


def collect(arm, games, jobs, seed0, out, chunk=CHUNK, game=collect_game, keys=KEYS, args=(), note=None):
    """games판을 chunk판씩 묶어 out/chunk_번호.npz에 적는다. 다시 부르면 있는 묶음은 건너뛴다(같은 모으기인지 meta.json으로 본다).
    hra/chosen_trade_ai.py가 같은 틀로 모을 때는 한 판을 돌리는 함수 game, 경험의 칸 이름 keys, 판 함수에 더 넘길 args, meta.json에 더 적을
    note를 준다."""
    os.makedirs(out, exist_ok=True)
    meta = {'arm': arm, 'seed0': seed0, 'games': games, 'chunk': chunk, **environment(), **(note or {})}
    path = os.path.join(out, 'meta.json')
    if os.path.exists(path):
        assert json.load(open(path, encoding='utf-8')) == meta, f'{out}에 다른 모으기가 있다'
    else:
        json.dump(meta, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    todo = [k for k in range(0, games, chunk) if not os.path.exists(os.path.join(out, f'chunk_{k // chunk:04d}.npz'))]
    if not todo:
        return
    with pinned_pool(jobs) as pool:
        for k in todo:
            rows = pool.map(game, [(seed0 + i, arm, *args) for i in range(k, min(k + chunk, games))])
            ts = [t for _, tr, _ in rows for t in tr]
            cols = {key: np.array([t[i] for t in ts]) for i, key in enumerate(keys)}
            cols['a'], cols['d'] = cols['a'].reshape(-1), cols['d'].astype(np.float32)
            file = os.path.join(out, f'chunk_{k // chunk:04d}.npz')
            np.savez(file + '.tmp.npz', **cols, seeds=np.array([s for s, _, _ in rows]),
                     errors=np.array(json.dumps([[s, e] for s, _, e in rows if e])))
            os.replace(file + '.tmp.npz', file)
            print(f'{k + len(rows)}판: 경험 {len(ts)}, 오류 {sum(e is not None for _, _, e in rows)}', flush=True)


def td_loss(net, target, b, w=W):
    """갈래별 Q 손실(hra/plan_learn.td_loss를 고르기 하나로). 보드 세기 갈래는 가중치가 0이면 뺀다. 경험에 할인 g가 적혀 있으면 그 값을
    쓰고(hra/chosen_trade_ai.py: 같은 라운드 안은 1, 라운드를 넘으면 0.98의 라운드 수 제곱), 없으면 0.98이다."""
    q = net(b['s'])
    heads = [i for i, h in enumerate(HEADS) if h != 'value' or w.get('value', 0.0)]
    gamma = b['g'].unsqueeze(1) if 'g' in b else GAMMA
    with torch.no_grad():
        a2 = combined(net(b['s2']), w).masked_fill(~b['m2'], float('-inf')).argmax(1)
        y = b['r'] + gamma * (1 - b['d']).unsqueeze(1) * _pick(target(b['s2']), a2)
    return F.smooth_l1_loss(_pick(q, b['a'])[:, heads], y[:, heads])


def fit(arrays, updates=UPDATES, seed=1):
    """경험 배열로 배운다(배치 256, 학습률 2.5e-4, 목표 신경망은 1천 걸음마다 맞춘다). (신경망, 걸음마다 손실)."""
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    rng = np.random.default_rng(seed)
    size = np.asarray(arrays['s']).shape[1]
    net, target = ChoiceNet(size=size), ChoiceNet(size=size)
    target.load_state_dict(net.state_dict())
    opt = torch.optim.Adam(net.parameters(), lr=LR)
    t = {k: torch.as_tensor(np.asarray(arrays[k])) for k in (*KEYS, 'g') if k in arrays}
    losses = []
    for step in range(1, updates + 1):
        idx = torch.as_tensor(rng.integers(0, len(t['s']), BATCH))
        loss = td_loss(net, target, {k: v[idx] for k, v in t.items()})
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 10.0)
        opt.step()
        losses.append(loss.item())
        if step % SYNC == 0:
            target.load_state_dict(net.state_dict())
    net.eval()
    return net, losses


def train(data, seed, out, updates=UPDATES):
    files = sorted(glob.glob(os.path.join(data, 'chunk_*.npz')))
    parts = []
    for f in files:
        with np.load(f) as z:
            parts.append({k: z[k] for k in KEYS})
    arrays = {k: np.concatenate([z[k] for z in parts]) for k in KEYS}
    net, losses = fit(arrays, updates, seed)
    live = arrays['m'][:, WAIT]
    with torch.no_grad():
        v = combined(net(torch.as_tensor(arrays['s'][live])), W)
    meta = {'data': os.path.basename(os.path.normpath(data)), 'files': len(files), 'transitions': len(arrays['s']),
            'live': int(live.sum()), 'seed': seed, 'updates': updates, 'loss_last1000': float(np.mean(losses[-1000:])),
            'wait_share_live': float((v[:, WAIT] > v[:, BUY]).float().mean()), **json.load(open(os.path.join(data, 'meta.json'), encoding='utf-8'))}
    save(net, out, **meta)
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('collect')
    c.add_argument('--arm', required=True)
    c.add_argument('--games', type=int, default=2000)
    c.add_argument('--jobs', type=int, default=4)
    c.add_argument('--seed0', type=int, default=810000)
    c.add_argument('--out', required=True)
    t = sub.add_parser('train')
    t.add_argument('--data', required=True)
    t.add_argument('--seed', type=int, default=1)
    t.add_argument('--updates', type=int, default=UPDATES)
    t.add_argument('--out', required=True)
    a = ap.parse_args()
    if a.cmd == 'collect':
        collect(a.arm, a.games, a.jobs, a.seed0, a.out)
    else:
        train(a.data, a.seed, a.out, a.updates)
