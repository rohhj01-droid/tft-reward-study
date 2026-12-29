"""충실도 성적표(audit/fidelity.md) 51절: 상점과 선택받은 자의 규칙을 2020년 10.24 영상과 견준다(확인 6, 7, 9~13).

자료는 real_shops.txt에 있다. 영상에서 새로 나온 상점 하나가 한 줄이고 사람 이름은 없다.
    자리  라운드  레벨  구간  선택받은 자  챔피언 다섯  산 칸  그때 3성으로 들고 있던 챔피언
구간은 선택받은 자를 안 가진 몇 번째 구간인지다(가진 동안은 0). 선택받은 자는 「칸:표시된 특성의 차례/고를 수 있는 특성 수」, 없으면 -.
못 읽은 것은 ?. 자리 이름이 S면 자리 1~25, X면 뒤에 더한 다른 영상이고, F는 도구를 만들며 먼저 본 것이라 판정에 안 쓴다.

    PYTHONPATH=<시뮬레이터 폴더>;. python -m audit.real_shop         (영상 자료)
    PYTHONPATH=<시뮬레이터 폴더>;. python -m audit.real_shop sim     (같은 짜임을 시뮬레이터의 상점으로 채워 도구를 시험)
"""
import collections
import math
import os
import random
import sys
import types

import numpy as np

from Simulator import pool as pool_mod
from Simulator.pool_stats import COST_1, COST_2, COST_3, COST_4, COST_5, chosen_stats, level_percentage

N = 10000
POOLS = (COST_1, COST_2, COST_3, COST_4, COST_5)
COST = {name: c + 1 for c, d in enumerate(POOLS) for name in d}
Shop = collections.namedtuple("Shop", "seat rnd level free star names bought three")
RATE = pool_mod.CHOSEN_SHOP_CHANCE


def load(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_shops.txt")):
    out = []
    for line in open(path, encoding="utf-8"):
        s, r, lv, g, st, w, b, th = line.split()
        star = None if st == "-" else (int(st[0]), int(st[2]), int(st[4]))
        out.append(Shop(s, r, None if lv == "?" else int(lv), int(g), star, [None if q == "?" else q for q in w.split(",")],
                        set() if b == "-" else {int(k) for k in b}, [] if th == "-" else th.split("+")))
    return out


def table(rows, level):
    """누적 확률표의 한 줄을 코스트 다섯의 확률로."""
    cum = np.minimum(rows[level], 1.0)
    return np.maximum(np.diff(np.concatenate([[0.0], cum])), 0)


def chi(obs, exp):
    k = exp > 0
    return float("inf") if obs[~k].sum() else ((obs[k] - exp[k]) ** 2 / exp[k]).sum()


def fit(pairs, rng):
    """[(센 수, 확률)]을 한꺼번에: 카이제곱을 더한 값과, 표대로 뽑은 N번 가운데 그만큼 어긋난 몫."""
    real = sum(chi(o, o.sum() * p) for o, p in pairs)
    sims = np.zeros(N)
    for o, p in pairs:
        d, e = rng.multinomial(int(o.sum()), p, size=N), o.sum() * p
        k = e > 0
        sims += ((d[:, k] - e[k]) ** 2 / e[k]).sum(1)
    return real, float((sims >= real - 1e-9).mean())


def costs(names):
    return np.bincount([COST[q] - 1 for q in names], minlength=5).astype(float)


def spells(shops):
    """안 가진 구간마다 상점 차례."""
    d = collections.OrderedDict()
    for x in shops:
        if x.free:
            d.setdefault((x.seat, x.free), []).append(x)
    return list(d.values())


def droughts(flags):
    """안 뜬 상점이 일곱 번 넘게 이어진 수와, 잇달아 두 상점에 뜬 수."""
    long = run = pair = 0
    for i, f in enumerate(flags):
        run = 0 if f else run + 1
        long += run == 8
        pair += bool(f and i and flags[i - 1])
    return long, pair


def rate(shops, rng):
    """확인 6."""
    sp = spells(shops)
    flags = [[bool(x.star) for x in s] for s in sp]
    n, k = sum(map(len, flags)), sum(map(sum, flags))
    se = math.sqrt(RATE * (1 - RATE) / n)
    d = k / n - RATE
    print(f"6 선택받은 자가 뜨는 몫: 상점 {n}개 가운데 {k}개 = {100 * k / n:.1f}% (시뮬레이터 {100 * RATE:.0f}%, 오차 {100 * se:.1f}%p, 차 {d / se:+.1f} 오차) →",
          "다르다" if abs(d) > 2 * se else "비슷하다" if se < .032 else "못 가림")
    first = {}
    for x in shops:
        if x.free == 1:
            first.setdefault(x.seat, []).append(x)
    by = collections.defaultdict(lambda: [0, 0])
    forced = 0
    for s in first.values():
        seen = False
        for x in s:
            if x.rnd == "2-2" and not seen:
                forced += 1
                if not x.star:
                    print("  2-2까지 한 번도 안 뜬 자리", x.seat)
                break
            if x.rnd in ("1-3", "1-4", "2-1") and not seen:
                by[x.rnd][0] += 1
                by[x.rnd][1] += bool(x.star)
            seen |= bool(x.star)
    print("  첫 상점들(아직 못 본 자리):", " · ".join(f"{r} {b}/{a}" for r, (a, b) in by.items()), f"· 2-2에 보장으로 뜬 자리 {forced}")
    n2, k2 = n - forced, k - forced
    print(f"  사후: 보장으로 뜬 것을 빼면 {k2}/{n2} = {100 * k2 / n2:.1f}% (오차 {100 * math.sqrt(RATE * (1 - RATE) / n2):.1f}%p)")
    # 운 보정: 구간의 길이와 마지막에 산 상점은 그대로 두고 나머지를 상점마다 따로 뽑는다. 확률은 실제 몫과 35% 둘 다
    end = [bool(s[-1].star and 3 in s[-1].bought) for s in sp]
    real = np.sum([droughts(f) for f in flags], 0)
    for name, q in (("실제 몫", (k - sum(end)) / (n - sum(end))), ("35%", RATE)):
        sims = np.zeros((N, 2))
        for f, e in zip(flags, end):
            m = rng.random((N, len(f))) < q
            if e:
                m[:, -1] = True
            sims[:, 1] += (m[:, 1:] & m[:, :-1]).sum(1)
            run = np.zeros(N, int)
            for j in range(len(f)):
                run = np.where(m[:, j], 0, run + 1)
                sims[:, 0] += run == 8
        p = (sims <= real).mean(0)
        print(f"  운 보정({name}로 따로 뽑기): 여덟 번 넘게 안 뜸 {real[0]}번(뽑기 {sims[:, 0].mean():.1f}, p = {p[0]:.3f}) · 잇달아 뜸 {real[1]}번(뽑기 {sims[:, 1].mean():.1f}, p = {p[1]:.3f})")


def chosen_cost(shops, rng):
    """확인 7."""
    by = collections.defaultdict(list)
    for x in shops:
        if x.free and x.star:
            by[x.level].append(x.names[x.star[0] - 1])
    pairs = [(costs(v), table(chosen_stats, lv)) for lv, v in sorted(by.items())]
    real, p = fit(pairs, rng)
    print(f"7 선택받은 자의 코스트: {sum(map(len, by.values()))}장, 어긋난 정도 {real:.1f}, p = {p:.3f} →", "다르다" if p < .05 else "표와 구별 안 됨")
    for (lv, _), (o, q) in zip(sorted(by.items()), pairs):
        print(f"  레벨 {lv}: 센 것 {o.astype(int).tolist()} · 표 {(o.sum() * q).round(1).tolist()}")


def shop_cost(shops, rng):
    """확인 9."""
    by = collections.defaultdict(lambda: np.zeros(5))
    for x in shops:
        if x.level and not x.star and all(x.names):
            by[x.level] += costs(x.names)
    bad = []
    for lv, o in sorted(by.items()):
        q = table(level_percentage, lv)
        _, p = fit([(o, q)], rng)
        se = np.sqrt(q * (1 - q) / o.sum()).max()
        word = "다르다" if p < .05 / len(by) else "비슷하다" if se < .032 else "못 가림"
        bad.append(word)
        print(f"  레벨 {lv}: 카드 {int(o.sum())}장 {(100 * o / o.sum()).round(1).tolist()}% · 표 {(100 * q).round(0).astype(int).tolist()}% · p = {p:.3f}, 큰 오차 {100 * se:.1f}%p → {word}")
    print("9 상점의 코스트:", "다르다" if "다르다" in bad else "어긋난 레벨 없음")


def slots(shops, rng):
    """확인 10."""
    o = np.bincount([x.star[0] - 1 for x in shops if x.free and x.star], minlength=5).astype(float)
    print(f"10 선택받은 자가 뜨는 칸: {o.astype(int).tolist()}, p = {fit([(o, np.full(5, .2))], rng)[1]:.4f}")


def traits(shops, rng):
    """확인 11(고를 수 없는 특성에 표시된 카드는 자료를 적을 때 따로 본다)."""
    two = [x.star[1] for x in shops if x.free and x.star and x.star[2] == 2]
    a, n = two.count(1), len(two)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(a, n - a) + 1)) / 2 ** n)
    print(f"11 선택받은 특성: 고를 것이 둘인 카드 {n}장 가운데 위 {a}, 아래 {n - a} (p = {p:.2f})")


def again(shops, rng, n=N):
    """확인 13: 새로 고침으로 이어진 두 상점에 앞에서 안 산 챔피언이 든 카드 수."""
    def hits(a, b):
        left = {q for k, q in enumerate(a.names) if q and k + 1 not in a.bought}
        return sum(q in left for q in b.names if q)
    pairs = []
    for seat in dict.fromkeys(x.seat for x in shops):
        s = [x for x in shops if x.seat == seat]
        for i in range(len(s) - 1):
            if s[i].rnd == s[i + 1].rnd:
                far = [hits(s[i], s[j]) for j in range(len(s)) if abs(j - i) > 4 and s[j].level == s[i + 1].level]
                if far:
                    pairs.append((hits(s[i], s[i + 1]), far))
    real = sum(a for a, _ in pairs)
    sims = sum(np.array(far)[rng.integers(0, len(far), n)] for _, far in pairs)
    p = min(1.0, 2 * min((sims <= real).mean(), (sims >= real).mean()))
    print(f"13 바로 앞 상점에서 안 산 챔피언: 짝 {len(pairs)}개에 {real}장 (떨어진 상점이면 {sims.mean():.1f}장, p = {p:.3f}) →", "다르다" if p < .05 else "구별 안 됨")


def three(shops, rng):
    """확인 12. 떴어야 할 수는 그 챔피언이 9장 빠지고 같은 코스트의 나머지는 다 남았다고 보고 낸다(적게 나오는 쪽)."""
    n = seen = 0
    due = 0.0
    for x in shops:
        for q in x.three:
            d = POOLS[COST[q] - 1]
            n += 1
            seen += x.names.count(q)
            due += sum(map(bool, x.names)) * table(level_percentage, x.level)[COST[q] - 1] * (d[q] - 9) / (sum(d.values()) - 9)
    print(f"12 3성을 만든 챔피언: 들고 있는 동안 상점 {n}개(챔피언마다 셈)에 {seen}장, 떴어야 할 수 {due:.1f}장 →",
          "뜬다" if seen else "다르다" if due >= 3 else "못 가림")


def simulated(shops, seed=51):
    """같은 자리·라운드·레벨·구간을 시뮬레이터의 상점으로 채운다. 산 칸은 그대로 둔다."""
    random.seed(seed)
    who = type("P", (), {})()
    out, seat = [], None
    for x in shops:
        if x.seat != seat:
            seat, pl = x.seat, pool_mod.pool()
            who.chosen_seen = False
        who.level, who.chosen, who.round = x.level or 7, not x.free, 4 if x.rnd == "2-2" else 0
        who.board, who.bench = [], [types.SimpleNamespace(name=q, stars=3) for q in x.three]
        cards = pl.sample(who, 5)
        at = next((i for i, q in enumerate(cards) if q.endswith("_c")), None)
        out.append(x._replace(names=[q.split("_")[0] for q in cards], star=None if at is None else (at + 1, random.randint(1, 2), 2), level=who.level))
    return out


if __name__ == "__main__":
    for title, kind in (("첫 판정: 자리 1~25", "S"), ("둘째 판정: 다른 영상까지", "SX")):
        S = [x for x in load() if x.seat[0] in kind]
        if "sim" in sys.argv[1:]:
            S = simulated(S)
        R = np.random.default_rng(51)
        print(f"\n== {title} · 자리 {len({x.seat for x in S})} · 새 상점 {len(S)}")
        for check in (rate, chosen_cost, shop_cost, slots, traits, three, again):
            check(S, R)
