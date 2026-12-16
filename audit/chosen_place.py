"""39절: 끝 레벨 8 보드를 보드 위 선택받은 자(없음, 1~4코스트)로 묶어 묶음별 보드 몫과 평균 등수를 실제 판과 봇 판에서 같은 셈으로 낸다.
표준 라이브러리만 쓰고 모은 값만 낸다. 실제 판 파일은 저장소 밖에 두고 격리해서 돌린다(python -I -X utf8).

  python -I -X utf8 audit/chosen_place.py real <실제 판 csv> <유닛 코스트 json> > real.json
  python -X utf8 audit/chosen_place.py bot <봇 final_rows.json> > bot.json
  python -X utf8 audit/chosen_place.py compare real.json bot.json

유닛 코스트 json은 june Simulator.stats.COST를 그대로 덤프한 것이다(이름은 소문자).
"""
import csv, json, math, random, re, sys
from collections import defaultdict

GROUPS = ('none', 'c1', 'c2', 'c3', 'c4')
UNIT = re.compile(r"'(\w+)': \{'items': \[([^\]]*)\], 'stars': (\d)\}")


def real_boards(path, cost):
    """(판 이름표, 묶음, 끝난 단계, 등수)를 낸다. 걸러 내기는 36절 chosen_bylevel.py와 같다."""
    csv.field_size_limit(10 ** 7)
    stage = lambda r: 1 if r < 4 else 2 + (r - 4) // 7
    with open(path, encoding='utf-8', newline='') as f:
        drop = {row['match_id'] for row in csv.DictReader(f) if int(float(row['placement'])) == 1 and int(float(row['last_round'])) < 19}
    games = {}
    with open(path, encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            if row['match_id'] in drop or row['patch_version'] != '10.24' or int(float(row['level'])) != 8:
                continue
            board = {n for n, _, _ in UNIT.findall(row['units'])}
            ch = row['chosen_unit']
            g = f"c{cost.get(ch.lower(), 0)}" if ch in board else 'none'
            gid = games.setdefault(row['match_id'], len(games))   # 판 이름표는 번호로만 바꿔 쓴다
            yield gid, g, stage(int(float(row['last_round']))), int(float(row['placement']))


def bot_boards(path):
    stage = lambda slot: 1 if slot < 3 else 2 + (slot - 3) // 6
    for gid, game in enumerate(json.load(open(path, encoding='utf-8'))['rows']):
        for s in game['seats']:
            if s['level'] != 8:
                continue
            ch = next((u for u in s['units'] if u[4]), None)
            yield gid, (f'c{ch[1]}' if ch else 'none'), stage(s['last_slot']), s['place']


def summarize(boards, boot):
    """묶음별 몫·평균 등수와 G(1코스트 − 4코스트), H(없음 − 있음). boot이면 판을 다시 뽑아 표준오차를 낸다."""
    keys = ('all', 'stage<=5', 'stage>=6')
    per_game = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))   # key -> game -> group -> [n, sum, sumsq]
    other = 0
    for gid, g, st, place in boards:
        if g not in GROUPS:
            other += 1
            continue
        for key in ('all', 'stage<=5' if st <= 5 else 'stage>=6'):
            for gg in (g, 'chosen') if g != 'none' else (g,):
                c = per_game[key][(gid, gg)]
                c[0] += 1; c[1] += place; c[2] += place * place

    def totals(cells):
        t = defaultdict(lambda: [0, 0, 0])
        for (_, gg), c in cells:
            for i in range(3):
                t[gg][i] += c[i]
        return t

    def stats(t):
        mean = lambda gg: t[gg][1] / t[gg][0] if t[gg][0] else float('nan')
        return {'G': mean('c1') - mean('c4'), 'H': mean('none') - mean('chosen')}

    out = {'other_boards': other}
    for key in keys:
        cells = list(per_game[key].items())
        t = totals(cells)
        n = sum(t[gg][0] for gg in GROUPS)
        row = {gg: {'n': t[gg][0], 'share': t[gg][0] / n, 'mean_place': t[gg][1] / t[gg][0]} for gg in GROUPS if t[gg][0]}
        row['boards'] = n
        row.update(stats(t))
        if boot:
            by_game = defaultdict(list)
            for (gid, gg), c in cells:
                by_game[gid].append(((gid, gg), c))
            ids, rng, draws = list(by_game), random.Random(0), []
            for _ in range(1000):
                draws.append(stats(totals([x for gid in rng.choices(ids, k=len(ids)) for x in by_game[gid]])))
            for v in ('G', 'H'):
                xs = [d[v] for d in draws]
                m = sum(xs) / len(xs)
                row[v + '_se'] = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))
        else:   # 보드를 낱개로 본 표준오차
            se = lambda gg: math.sqrt((t[gg][2] / t[gg][0] - (t[gg][1] / t[gg][0]) ** 2) / t[gg][0])
            row['G_se'] = math.hypot(se('c1'), se('c4'))
            row['H_se'] = math.hypot(se('none'), se('chosen'))
        out[key] = row
    return out


def compare(real, bot):
    r, b = real['all'], bot['all']
    se = math.hypot(r['G_se'], b['G_se'])
    d = b['G'] - r['G']
    verdict = '같은 크기' if abs(d) <= 2 * se else ('봇 판에서 작다' if d < 0 else '봇 판에서 크다')
    return {'real_G': r['G'], 'bot_G': b['G'], 'diff': d, 'se': se, 'diff_over_se': d / se, 'verdict': verdict}


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'real':
        res = summarize(real_boards(sys.argv[2], json.load(open(sys.argv[3]))), boot=False)
    elif mode == 'bot':
        res = summarize(bot_boards(sys.argv[2]), boot=True)
    else:
        res = compare(json.load(open(sys.argv[2], encoding='utf-8')), json.load(open(sys.argv[3], encoding='utf-8')))
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
