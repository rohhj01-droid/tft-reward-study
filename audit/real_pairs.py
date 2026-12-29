"""충실도 성적표(audit/fidelity.md) 52절: 셋과 넷 남은 라운드의 짝을 2020년 10.24 영상과 견준다.

싸움 화면의 작은 지도에서 두 번씩(작은 그림, 네 배로 키운 그림) 읽은 짝을 적어 두고, 후보 규칙이 실제 짝에 주는 확률을 곱한다. 사람은
글자로만 적는다(M = 방송하는 사람, g = 유령). 판이 다르면 같은 글자도 다른 사람이다. S = 다른 작업의 영상 검증과 같은 자리 번호,
G = 더 본 영상 스물아홉 가운데 몇째.

    python -m audit.real_pairs                                     (후보를 적은 뒤에 연 열두 판. 이것으로 정했다)
    python -m audit.real_pairs seen                                (후보를 만드는 데 쓴 여섯 판)
    PYTHONPATH=<시뮬레이터 폴더>;. python -m audit.real_pairs sim  (영상과 같은 앞 기록에서 시뮬레이터가 실제 짝을 뽑는 몫)
"""
import collections
import random
import sys

FIGHTS = [f'{s}-{r}' for s in range(1, 9) for r in range(1, 7) if r != 4]
SEEN = {
    'S1': '5-5 TW VO MS|5-6 MT WO Vg|6-1 TO VW Mg|6-2 VO MW|6-3 MV Og',
    'S2': '5-5 AD MP GR|5-6 MA PR Gg|6-1 MR AG Pg|6-2 AP MG|6-3 MA GP|6-5 AG Mg|6-6 MG Ag',
    'S3': '5-6 MN SC Rg|6-1 NC MR Sg|6-2 MS NR|6-3 MN SR|6-5 MR SN|6-6 MS NR',
    'S20': '5-2 MD Cg EG|5-3 CM ED Gg|5-5 MG DC Eg|5-6 MD EC|6-1 Mg DC|6-2 MC Dg|6-3 MD Cg',
    'S23': '5-5 MB Xg KP|5-6 Mg PX BK|6-1 MP BX Kg|6-2 MB KP|6-3 MK BP|6-5 MP Bg',
    'G29': '5-5 MB WT Cg|5-6 MC BT Wg|6-1 MT WB|6-2 MB WT|6-3 TB MW|6-5 MW Bg|6-6 WB Mg',
}
NEW = {
    'S6': '5-5 PS CW MG|5-6 MS WP Gg|6-1 Sg MW GP|6-2 PS MG|6-3 GS Mg|6-5 MS Gg',
    # 4-5에 E가 준비 중에 나가서 그 라운드의 EB와 Dg는 일곱 남았을 때의 규칙(최근 셋을 뺀다)으로 미루었다. 나머지는 모두 화면에서 읽었다
    'S21': '4-2 GD MC FE Bg|4-3 Gg ME DC BF|4-5 GM CF EB Dg|4-6 MC DF BG|5-1 GC MD FB|5-2 GD MF CB|5-3 MG BD CF|5-5 FG BM CD|'
           '5-6 GC Mg FD|6-1 MD FC|6-2 MD Fg',
    'G3': '5-1 AG SM CR DW|5-2 AM RW SG Dg|5-3 AR MW GD Sg|5-5 MG SA DR|5-6 MR GS Ag|6-1 MS Rg|6-2 SR Mg',
    'G8': '5-5 Vg OM RT|5-6 MV Rg TO|6-1 MR OV Tg|6-2 MT RV|6-3 VM RT|6-5 Mg TR|6-6 Rg TM',
    'G10': '5-5 GV WT MB|5-6 GM WB TV|6-1 BG WV TM|6-2 VB MW TG|6-3 WG MV',
    'G12': '5-5 VM Wg BE TS|5-6 VS EW Bg MT|6-1 BW Eg SM TV|6-2 MW BS TE|6-3 MB EW|6-5 BW EM|6-6 Mg EB',
    'G13': '4-3 YP CV RB KM|4-5 BM VR CY KP|4-6 BC YK PR VM|5-1 BP VK RY Mg|5-2 BV MP RK|5-3 BM RP Kg|5-5 PB MR|5-6 PM RB|'
           '6-1 MB Pg|6-2 PM Bg|6-3 PB Mg',
    'G16': '5-3 NT WP MA Gg|5-5 Pg MT GW|5-6 GM TW|6-1 WM GT|6-2 WG MT|6-3 Wg GM',
    'G17': '6-1 MC PR Sg|6-2 PM SC Rg|6-3 CP MR',
    'G22': '4-5 RU BH XM GD|4-6 BM XU DH Gg|5-1 MG UD Xg|5-2 GD UM|5-3 GU DM|5-5 UD Mg',
    'G23': '5-1 MP HY OB Tg|5-2 PB MH TY Og|5-3 PY HB OM|5-5 YH PO MB|5-6 MP OB Yg|6-1 MY BP|6-2 YB Mg',
    'G27': '5-5 MR Vg BW OT|5-6 MV RB WO|6-1 MW BV OR|6-2 MO VR Bg|6-3 MR OV|6-5 Mg VR',
}


def games(table):
    """이름, [(라운드, 살아 있는 수, [짝])]. 라운드는 빠짐없이 이어져야 한다(앞 기록을 다 알아야 후보를 셀 수 있다)."""
    for name, text in table.items():
        rounds = []
        for p in text.split('|'):
            r, *ps = p.split()
            who = [c for x in ps for c in x if c != 'g']
            assert len(who) == len(set(who)), (name, p)
            rounds.append((r, len(who), [frozenset(x) for x in ps]))
        for (a, *_), (b, *_) in zip(rounds, rounds[1:]):
            assert FIGHTS.index(b) == FIGHTS.index(a) + 1, (name, a, b)
        yield name, rounds


def recent(rounds, who, n=2):
    """who가 최근에 만난 n명. 유령은 유령이 나온 라운드만 센다."""
    return [next(iter(p - {who})) for _, _, ps in rounds for p in ps if who in p][-n:]


def matchings(people):
    if not people:
        return [[]]
    a, *rest = people
    return [[frozenset((a, b))] + m for b in rest for m in matchings([x for x in rest if x != b])]


def ghost_met(ps):
    return next(iter(next(p for p in ps if 'g' in p) - {'g'}))


def rules(before, people):
    """셋 남은 라운드에서 후보마다 {유령과 싸운 사람: 확률}. 앞 기록이 모자라면 사와 자를 뺀다."""
    out = {}
    since = [ghost_met(ps) for _, n, ps in before if n == 3][-2:]
    ok = [x for x in people if x not in since]
    out['마'] = {x: (x in ok) / len(ok) for x in people}
    last = recent(before, 'g')
    if len(last) == 2:
        ok = [x for x in people if x not in last]
        out['사'] = {x: (x in ok) / len(ok) for x in people}
        everyone, p = people + ['g'], dict.fromkeys(people, 0)
        if all(len(recent(before, e)) == 2 for e in everyone):
            for first in everyone:
                pool = [o for o in everyone if o != first]
                pick = [o for o in pool if o not in recent(before, first)] or pool
                for o in pick:
                    pair = {first, o}
                    ghost = next(iter(pair - {'g'})) if 'g' in pair else next(x for x in people if x not in pair)
                    p[ghost] += 1 / len(everyone) / len(pick)
            out['자'] = p
    out['바'] = dict.fromkeys(people, 1 / 3)
    return out


def three_left(table):
    """후보 넷을 모두 셀 수 있는 셋 남은 라운드: (이름, 라운드, 앞 기록, 사람들, 실제로 유령과 싸운 사람, 후보마다 준 확률)"""
    for name, rounds in games(table):
        for i, (r, n, ps) in enumerate(rounds):
            if n == 3:
                people, real = sorted(set().union(*ps) - {'g'}), ghost_met(ps)
                got = {k: v[real] for k, v in rules(rounds[:i], people).items()}
                if len(got) == 4:
                    yield name, r, rounds[:i], people, real, got


def four_left(table):
    """넷 남은 라운드마다 (이름, 라운드, 지금 규칙(최근 둘을 뺀다)이 허락하는 짝의 수, 실제 짝이 그 안에 있나)"""
    for name, rounds in games(table):
        for i, (r, n, ps) in enumerate(rounds):
            if n == 4 and i >= 2:
                near = {x: recent(rounds[:i], x) for x in set().union(*ps)}
                fits = [set(m) for m in matchings(sorted(near)) if all(b not in near[a] and a not in near[b] for a, b in map(tuple, m))]
                yield name, r, len(fits), set(ps) in fits


def drawn(before, people, real, times=3000):
    """영상과 같은 앞 기록(유령이 만난 사람들)에서 시뮬레이터가 실제 짝을 뽑는 몫."""
    from Simulator.game_round import Game_Round

    class Player:
        health = 50

    hits = 0
    for _ in range(times):
        g = Game_Round.__new__(Game_Round)
        g.PLAYERS, g.recent_opponents, g.current_round = {x: Player() for x in people}, collections.defaultdict(list), 0
        g.ghost_opponents = recent(before, 'g')
        g.decide_player_combat()
        hits += next(m[0] for m in g.matchups if m[1] == 'ghost') == real
    return hits / times


if __name__ == '__main__':
    table = SEEN if sys.argv[1:] == ['seen'] else NEW
    total = dict.fromkeys('마사자바', 1)
    random.seed(52)
    for name, r, before, people, real, got in three_left(table):
        extra = f'  시뮬레이터 {drawn(before, people, real):.3f}' if sys.argv[1:] == ['sim'] else ''
        print(f'{name:>4} {r} 유령과 싸운 {real}  ' + '  '.join(f'{k} {v:.2f}' for k, v in got.items()) + extra)
        total = {k: v * got[k] for k, v in total.items()}
    print('셋 남은 라운드', len(list(three_left(table))), '번의 확률을 곱한 값', {k: f'{v:.3g}' for k, v in total.items()})
    four = list(four_left(table))
    print('넷 남은 라운드', len(four), '번, 허락된 짝이 셋 가운데 하나뿐인 것', sum(x[2] == 1 for x in four), '번, 어긋난 것', [x[:2] for x in four if not x[3]])
