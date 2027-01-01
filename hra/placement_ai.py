"""
배치 AI(hra/placement_ai_plan.md 2단계). 싸움이 시작되기 바로 전에 우리 유닛의 자리만 여러 가지로 바꿔 미리 싸워 보고 가장 많이
이기는 배치를 고른다. 배우는 AI가 아니라 돌려 보고 고르는 AI다.

배치는 {유닛: (x, y)}이고 제 보드의 칸이다(x는 0~6, y는 0이 맨 뒷줄이고 3이 맨 앞줄). 싸움은 밖에서 받는다. play(배치, 씨앗)이 이기면
1, 비기면 .5, 지면 0을 준다.
"""
import random

# 사람이 그 챔피언을 세우는 줄: 영상 싸움 345판의 두 편 배치 690개에서 스무 번에 한 번 넘게 선 줄(audit/fidelity.md 55절)
ROWS = dict(aatrox='0123', ahri='0', akali='0123', annie='0123', aphelios='01', ashe='0', azir='012', cassiopeia='0123',
            diana='03', elise='123', evelynn='0123', ezreal='0', fiora='0123', garen='023', hecarim='0123', irelia='0123',
            janna='01', jarvaniv='0123', jax='123', jhin='01', jinx='0', kalista='01', katarina='012', kayn='012', kennen='0123',
            kindred='01', leesin='0123', lillia='01', lissandra='012', lulu='01', lux='01', maokai='0123', morgana='013',
            nami='01', nidalee='01', nunu='0123', pyke='0123', riven='0123', sandguard='0123', sejuani='0123', sett='23',
            shen='0123', sylas='0123', tahmkench='123', talon='0123', teemo='012', thresh='0123', twistedfate='01', vayne='0',
            veigar='01', vi='0123', warwick='0123', wukong='0123', xinzhao='0123', yasuo='0123', yone='0123', yuumi='0123',
            zed='012', zilean='01')
CHANGES = 3  # 후보 하나에서 많아야 몇 번 바꾸나
FRESH = 10 ** 6  # 재는 쪽의 첫 씨앗. 고르는 쪽은 0부터 쓴다


def human_rows(names, at):
    """유닛마다 서도 되는 줄: 사람이 그 챔피언을 세우는 줄과 지금 선 줄"""
    return {u: {int(y) for y in ROWS[name]} | {at[u][1]} for u, name in names.items()}


def change(at, rows, rng):
    """한 번 바꾼 배치: 유닛 하나를 다른 칸으로 옮기거나(그 칸에 누가 있으면 둘이 맞바꾼다) 한 줄을 통째로 민다. 판 밖이거나 안 서는
    줄이 생기면 바꾸지 않는다."""
    new = dict(at)
    if rng.random() < .2:
        line, step = rng.choice(sorted(at.values()))[1], rng.choice((-3, -2, -1, 1, 2, 3))
        new.update({u: (x + step, y) for u, (x, y) in at.items() if y == line})
    else:
        u = rng.choice(list(at))
        to = rng.randrange(7), rng.choice(sorted(rows[u]))
        new.update({v: at[u] for v, cell in at.items() if cell == to})
        new[u] = to
    return new if all(0 <= x < 7 and y in rows[u] for u, (x, y) in new.items()) else at


def candidates(at, rows, n, rng):
    """지금 배치, 좌우로 뒤집은 배치, 그리고 둘 가운데 하나를 몇 번 바꾼 배치. 모두 다르고 많아야 n개다"""
    found = [at]
    flipped = {u: (6 - x, y) for u, (x, y) in at.items()}
    for k in range(50 * n):
        new = flipped if k == 0 else rng.choice((at, flipped))
        for _ in range(rng.randint(1, CHANGES) if k else 0):
            new = change(new, rows, rng)
        if new not in found:
            found.append(new)
        if len(found) == n:
            break
    return found


def choose(at, rows, play, runs, seed=0):
    """많아야 runs번 미리 싸워 보고 배치를 고른다. 후보를 조금씩 돌려 보고 잘한 셋 가운데 하나만 남기기를 세 번 한다. 같은 차례의
    후보들은 같은 씨앗으로 싸운다. 비기면 앞의 후보, 그러니까 지금 배치가 먼저다."""
    left = [[c, 0., 0] for c in candidates(at, rows, round(runs ** .7), random.Random(seed))]
    used = first = 0
    for rounds in (3, 2, 1):
        n = (runs - used) // rounds // len(left)
        for c in left:
            c[1] += sum(play(c[0], s) for s in range(first, first + n))
        used, first = used + n * len(left), first + n
        left = sorted(left, key=lambda c: -c[1])[:max(2, len(left) // 3)]
    return left[0][0]


def gain(at, best, play, n):
    """at 대신 best로 놓으면 오르는 이긴 몫. 고를 때 안 쓴 씨앗 n개로 잰다"""
    return sum(play(best, s) - play(at, s) for s in range(FRESH, FRESH + n)) / n
