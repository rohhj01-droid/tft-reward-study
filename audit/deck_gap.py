"""53절: 규칙 봇 판에서 대장군(과 결투가) 덱의 등수가 실제보다 좋은 까닭이 시뮬레이터의 싸움인지 봇의 보드인지 가른다.
실제 챌린저 10.24 끝 보드와 규칙 봇의 끝 보드를 같은 상대(실제 끝 보드를 제 몫대로 뽑은 것)에게 붙인다. 두 편 모두 봇이 쓰는 구석 배치이고,
도둑의 장갑은 싸움마다 둘을 뽑고, 케인 형태는 기록에 없어 반반이다. 보드는 저장소 밖에 두고 모은 값만 적는다.
  표:     python audit/deck_gap.py tables <tables.json>                              (시뮬레이터가 PYTHONPATH에 있어야 한다)
  실제:   python -I -X utf8 audit/deck_gap.py real <csv> <tables.json> <real.json>
  봇:     python -I -X utf8 audit/deck_gap.py bot <final.json> <build.jsonl.gz> <bot.json>
  맞나:   python audit/deck_gap.py check <폴더>          실제·봇 보드를 넣었을 때 시뮬레이터가 센 특성 수가 기록과 같은지
  싸움:   python audit/deck_gap.py fight <폴더> <몇째> <몇 조각>   <폴더>에 real.json, bot.json, human.json(영상에서 읽은 보드)이 있어야 한다
  읽기:   python audit/deck_gap.py read <폴더>"""
import collections, csv, gzip, json, random, re, sys
FAM = [('dusk', 4), ('ninja', 4), ('duelist', 6), ('cultist', 6), ('warlord', 6), ('sharpshooter', 4), ('divine', 4), ('hunter', 3),
       ('elderwood', 3), ('fortune', 3), ('mystic', 4), ('brawler', 4)]  # meta/play_stats.FAMILIES와 같다
PARTS = ['bf_sword', 'recurve_bow', 'needlessly_large_rod', 'tear_of_the_goddess', 'chain_vest', 'negatron_cloak', 'giants_belt', 'spatula',
         'sparring_gloves']  # 기록의 아이템 번호 1~9. 두 자리면 완성 아이템이다
FOCUS = ('warlord', 'duelist')
LABELS = ('벌어진 크기', '실제 등수의 몫', '환경 몫', '봇 몫', '환경 몫 - 봇 몫')


def family(traits):
    return next((k for k, n in FAM if traits.get(k, 0) >= n), 'other')


def tables(out):
    from Simulator.item_stats import item_builds
    ids = {str(i + 1): n for i, n in enumerate(PARTS)}
    ids.update({'%d%d' % tuple(sorted(PARTS.index(p) + 1 for p in pair)): n for n, pair in item_builds.items()})
    json.dump(ids, open(out, 'w'))


def real(path, ids, out):
    """판 번호는 다시 하기 판(1등이 4-1 전에 끝남)을 거르는 데만 쓰고 남기지 않는다."""
    ids = json.load(open(ids))
    unit, trait = re.compile(r"'(\w+)': \{'items': \[([^\]]*)\], 'stars': (\d)\}"), re.compile(r"'(\w+)': (\d+)")
    rows = lambda: csv.DictReader(open(path, encoding='utf-8', newline=''))
    num = lambda x: int(float(x))
    drop = {r['match_id'] for r in rows() if num(r['placement']) == 1 and num(r['last_round']) < 19}
    boards = collections.defaultdict(list)
    for r in rows():
        if r['patch_version'] == '10.24' and r['match_id'] not in drop and num(r['level']) in (7, 8, 9):
            u = [[n.lower(), int(s), [ids[str(num(x))] for x in it.split(',') if x.strip()]] for n, it, s in unit.findall(r['units'])]
            t = {{'boss': 'the_boss'}.get(k.lower(), k.lower()): int(n) for k, n in trait.findall(r['traits'])}
            ch = [r['chosen_unit'].lower(), r['chosen_trait'].lower()] if r['chosen_trait'] else None
            boards[num(r['level']), family(t)].append(dict(u=u, ch=ch, t=t, p=num(r['placement']), e=min(7, (num(r['last_round']) - 5) // 7 + 2)))  # e = 끝난 단계
    rng = random.Random(53)
    place = {f'{lv}|{f}': [len(v), sum(b['p'] for b in v) / len(v)] for (lv, f), v in boards.items()}
    json.dump(dict(place=place, boards={f'{lv}|{f}': rng.sample(v, min(len(v), 1500)) for (lv, f), v in boards.items()}), open(out, 'w'))


def bot(final, build, out):
    boards, mid = collections.defaultdict(list), collections.defaultdict(list)
    unit = lambda us: [[n, s, it] for n, c, s, it, ch, x, y in us if n != 'sandguard']
    chosen = lambda us: next(([n, ch] for n, c, s, it, ch, x, y in us if ch), None)
    for g in json.load(open(final, encoding='utf-8'))['rows']:
        for s in g['seats']:
            t = {k: v[0] for k, v in s['traits'].items()}
            boards[f"{s['level']}|{family(t)}"].append(
                dict(u=unit(s['units']), ch=chosen(s['units']), t=t, p=s['place'], e=min(7, (s['last_slot'] - 3) // 6 + 2)))
    for line in gzip.open(build, 'rt', encoding='utf-8'):  # 4단계 대전의 7명 보드. 자리는 그때 선 칸 그대로다
        for f in json.loads(line)['fights']:
            for i in (0, 1):
                us = [u for u in f['board'][i]['units'] if u[0] != 'sandguard']
                if (f['round'] - 3) // 6 == 2 and len(us) == 7 and not (f['ghost'] and i):
                    mid[str(min(2, f['tiers'][i].get('warlord', 0)))].append(dict(u=unit(us), ch=chosen(us), xy=[[u[5], u[6]] for u in us]))
    rng = random.Random(53)
    json.dump(dict(boards=boards, mid={k: rng.sample(v, min(len(v), 1000)) for k, v in mid.items()}), open(out, 'w'))


def player(i, b):
    import Simulator.champion as cm
    from Simulator.player import Player
    from Simulator.pool import pool
    from analysis.battle import corner_positions
    p = Player(pool(), i)
    p.kayn_form = random.choice(('kayn_shadowassassin', 'kayn_rhast'))
    p.max_units = len(b['u'])
    p.level = max(3, min(p.max_units, 9))
    same = [k for k, u in enumerate(b['u']) if b['ch'] and u[0] == b['ch'][0]]  # 같은 유닛이 여러 장이면 별이 가장 많은 한 장만 선택받은 자다
    lead = max(same, key=lambda k: b['u'][k][1], default=None)
    team = [cm.champion(n, stars=s, itemlist=['thieves_gloves'] if 'thieves_gloves' in it else list(it),
                        chosen=b['ch'][1] if k == lead else False) for k, (n, s, it) in enumerate(b['u'])]
    order = sorted(range(len(team)), key=lambda k: team[k].name == 'azir')  # 모래 병사가 정해 둔 칸을 먼저 차지하지 않게 아지르가 마지막이다
    team = [team[k] for k in order]
    for u, (x, y) in zip(team, [b['xy'][k] for k in order] if 'xy' in b else corner_positions(team)):
        p.add_to_bench(u)
        p.move_bench_to_board(0, x, y)
    got = sorted(c.name for col in p.board for c in col if c and c.name != 'sandguard')
    assert got == sorted(u[0] for u in b['u']), (got, b['u'])
    return p


def fight(a, b, wins, seed):
    """a 편에서 본 (이김 1, 비김 0.5, 짐 0), 끝에 남은 체력 몫의 차(-1~1), 시뮬레이터가 센 a 편의 특성 수. 시드가 홀수면 자리를 바꾼다."""
    import numpy as np
    import Simulator.champion as cm, Simulator.config as config
    from Simulator import origin_class
    random.seed(seed), np.random.seed(seed)
    flip, sides = seed % 2, (player(0, a), player(1, b))
    config.WARLORD_WINS.update(blue=wins, red=wins)
    won, _ = cm.run(cm.champion, *sides[::-1 if flip else 1], 0)
    left = [sum(max(c.health, 0) / max(c.max_health, c.health + c.shield_amount()) for c in team
                if c.name not in ('galio', 'construct', 'sandguard', 'aphelios_turret')) / len(x['u'])
            for team, x in zip((cm.blue, cm.red)[::-1 if flip else 1], (a, b))]
    counts = {t: v['red' if flip else 'blue'] for t, v in origin_class.amounts.items()}
    return .5 if not won else float((won == 1) != flip), left[0] - left[1], counts


def draw(rng, boards, level, mix, n):
    """덱의 몫 mix대로 덱을 고르고 그 덱의 보드 하나를 고르게 뽑는다."""
    fams = [f for f in mix if boards.get(f'{level}|{f}')]
    return [rng.choice(boards[f'{level}|{f}']) | {'f': f} for f in rng.choices(fams, [mix[f] for f in fams], k=n)]


def jobs(folder):
    """[묶음, 레벨, 보드 a, 보드 b, 이긴 수]. 같은 폴더면 늘 같은 차례다."""
    R, B, H = (json.load(open(f'{folder}/{n}.json')) for n in ('real', 'bot', 'human'))
    rng, out = random.Random(530), []
    share = lambda boards, lv: {k.split('|')[1]: len(v) for k, v in boards.items() if k[0] == str(lv)}
    for lv in (7, 8, 9):
        natural = {k.split('|')[1]: n for k, (n, _) in R['place'].items() if k[0] == str(lv)}
        others = {f: n for f, n in share(B['boards'], max(lv, 8)).items() if f != 'warlord'}  # 봇의 다른 덱의 몫. 레벨 7은 레벨 8의 몫을 쓴다
        groups = [('real', draw(rng, R['boards'], lv, natural, 800)), ('real others', draw(rng, R['boards'], lv, others, 800))]
        for f in FOCUS:
            groups.append((f'real {f}', [b | {'f': f} for b in rng.sample(R['boards'][f'{lv}|{f}'], 400) * 2]))
            mine = B['boards'].get(f'{lv}|{f}', [])
            if len(mine) >= 50:
                groups.append((f'bot {f}', [b | {'f': f} for b in mine * -(-900 // len(mine))]))
        if lv > 7:
            groups.append(('bot others', draw(rng, B['boards'], lv, others, 1000)))
        for name, boards in groups:
            out += [[name, lv, a, b, 5] for a, b in zip(boards, draw(rng, R['boards'], lv, natural, len(boards)))]
    people, theirs = [b for b in H if len(b['u']) == 7], lambda a: rng.choice([b for b in people if b['id'] != a.get('id')])
    war = [b for b in people if b['w'] >= 6]
    for name, boards in (('bot4 warlord6', rng.choices(B['mid']['2'], k=800)), ('bot4 warlord3', rng.choices(B['mid']['1'], k=400)),
                         ('bot4 none', rng.choices(B['mid']['0'], k=1000)), ('human warlord6', war * -(-440 // len(war))),
                         ('human none', rng.choices([b for b in people if b['w'] < 3], k=800))):
        out += [[name, 4, a, theirs(a), 4] for a in boards]
    return out


def check(folder):
    R, B = (json.load(open(f'{folder}/{n}.json')) for n in ('real', 'bot'))
    rng = random.Random(1)
    for name, D in (('실제', R), ('봇', B)):
        L = rng.sample([b for k, v in D['boards'].items() if k[0] in '789' for b in v], 120)
        bad = collections.Counter()
        for i, b in enumerate(L):
            seen = fight(b, dict(u=[['garen', 1, []]], ch=None), 0, i * 2)[2]
            odd = {t: (b['t'].get(t, 0), seen.get(t, 0)) for t in set(b['t']) | set(seen) if b['t'].get(t, 0) != seen.get(t, 0) and (name == '실제' or t in b['t'])}
            bad['다른 보드'] += bool(odd)
            bad.update(f'{t} 기록 {x} 시뮬 {y}' for t, (x, y) in odd.items())
        print(name, len(L), '보드', dict(bad))


def sold(lv, *boards):
    """끝나기 전에 유닛을 판 사람의 보드가 끼었나. 기록은 같은 유닛 두 장을 한 장으로 적으니 둘까지는 모자라도 둔다."""
    return any(len(b['u']) < lv - 2 for b in boards)


def run(folder, part, parts):
    J = jobs(folder)
    with open(f'{folder}/out{part}.jsonl', 'a+') as f:
        f.seek(0)
        done = {json.loads(line)[0] for line in f}
        for i, (name, lv, a, b, wins) in enumerate(J):
            if i % parts == part and i not in done and not sold(lv, a, b):
                won, left, _ = fight(a, b, wins, i)
                f.write(json.dumps([i, won, round(left, 4)]) + '\n')
                f.flush()
    print(part, '끝', sum(i % parts == part for i in range(len(J))))


def read(folder):
    import glob
    import numpy as np
    J, R = jobs(folder), json.load(open(f'{folder}/real.json'))
    got = {i: (w, m) for p in glob.glob(f'{folder}/out*.jsonl') for i, w, m in map(json.loads, open(p))}
    keep = [i for i, (_, lv, a, b, _) in enumerate(J) if not sold(lv, a, b)]
    print('싸움', len(keep), '유닛을 판 보드가 끼어 뺀 싸움', len(J) - len(keep), '비긴 몫', round(np.mean([got[i][0] == .5 for i in keep]), 4))
    ident = {}
    key = lambda b: ident.setdefault(json.dumps([b['u'], b['ch'], b.get('p')]), len(ident))
    rows = [(*J[i][:4], got[i][0], key(J[i][2])) for i in keep]
    rng = np.random.default_rng(53)

    def boot(lines, stat, times=1000):
        """보드 a끼리 묶어 다시 뽑는다."""
        groups = collections.defaultdict(list)
        for k, line in enumerate(lines):
            groups[line[0], line[5]].append(k)
        names = collections.defaultdict(list)
        for (name, _), ks in groups.items():
            names[name].append(ks)
        out = [stat([lines[k] for v in names.values() for j in rng.integers(0, len(v), len(v)) for k in v[j]]) for _ in range(times)]
        return np.std(out, axis=0)

    def rate(lines, name, but=None):
        return np.mean([w for n, _, a, _, w, _ in lines if n == name and (not but or a['f'] != but)])

    fams = [f for f, _ in FAM] + ['other']
    split = []
    for lv in (7, 8, 9):
        lines = [r for r in rows if r[1] == lv]
        place = {k.split('|')[1]: v for k, v in R['place'].items() if k[0] == str(lv)}
        share = np.array([place.get(f, [0])[0] for f in fams], float)
        share /= share.sum()
        focus = [f for f in FOCUS if any(r[0] == f'bot {f}' for r in lines)]
        mix = collections.Counter(a['f'] for n, _, a, _, _, _ in lines if n == 'real others')

        def stat(lines):
            """[등수 하나가 승률로 얼마인가, 덱마다 등수에 비해 더 이기는 몫 ..., 봇 보드가 있는 덱마다 LABELS 다섯]"""
            real_rows = [r for r in lines if r[0].startswith('real')]
            X = np.zeros((len(real_rows) + 1, len(fams) + 1))
            for k, (_, _, a, b, _, _) in enumerate(real_rows):
                X[k, 0] = b['p'] - a['p']
                X[k, 1 + fams.index(a['f'])] += 1
                X[k, 1 + fams.index(b['f'])] -= 1
            X[-1, 1:] = share * 100  # 제 몫으로 평균하면 0
            fit = np.linalg.lstsq(X, np.array([r[4] - .5 for r in real_rows] + [0]), rcond=None)[0]
            out = list(fit)
            for f in focus:  # 다른 덱에서는 그 덱을 뺀다
                gap = rate(lines, f'bot {f}') - rate(lines, 'bot others', f)
                was = rate(lines, f'real {f}') - rate(lines, 'real others', f)
                rest = np.array([mix[g] * (g != f) for g in fams], float)
                env = fit[1 + fams.index(f)] - rest / rest.sum() @ fit[1:]
                out += [gap, was - env, env, gap - was, env - (gap - was)]
            return np.array(out)

        value, error = stat(lines), boot(lines, stat)
        print(f'\n레벨 {lv}: 등수가 하나 좋은 실제 보드가 더 이기는 몫 {value[0]:.3f} ± {error[0]:.3f}')
        for name in sorted({r[0] for r in lines}):
            v = [r[4] for r in lines if r[0] == name]
            print(f'  {name:14} 승률 {np.mean(v):.3f} ({len(v)}번, 보드 {len({r[5] for r in lines if r[0] == name})}개)')
        for f, v, e in sorted(zip(fams, value[1:], error[1:]), key=lambda x: -x[1]):
            if place.get(f, [0])[0] > 200:
                print(f'    {f:13} 실제 등수 {place[f][1]:.2f}, 같은 등수의 다른 보드보다 더 이기는 몫 {v:+.3f} ± {e:.3f}')
        for k, f in enumerate(focus):
            part = slice(1 + len(fams) + 5 * k, 6 + len(fams) + 5 * k)
            if f == 'warlord':
                split.append((value[part], error[part]))
            for label, v, e in zip(LABELS, value[part], error[part]):
                print(f'  {f} {label} {v:+.3f} ± {e:.3f}')
    print('\n사후: 같은 단계에 끝난 실제 보드(제 몫대로)와 견준 승률의 차')
    for lv in (8, 9):
        lines = [r for r in rows if r[1] == lv and (r[0] == 'real' or r[0].startswith('bot'))]
        groups = sorted({(r[0], r[2]['e']) for r in lines} | {('real', r[3]['e']) for r in lines})

        def level(lines):
            X = np.zeros((len(lines), len(groups)))
            for k, (name, _, a, b, _, _) in enumerate(lines):
                X[k, groups.index((name, a['e']))] += 1
                X[k, groups.index(('real', b['e']))] -= 1
            fit = dict(zip(groups, np.linalg.lstsq(X, np.array([r[4] - .5 for r in lines]), rcond=None)[0]))
            return np.array([fit[g] - fit.get(('real', g[1]), np.nan) for g in groups])

        for (name, e), v, sd in zip(groups, level(lines), boot(lines, level, 300)):
            if name != 'real':
                print(f'  레벨 {lv} {name:12} {e}단계 {v:+.3f} ± {sd:.3f} ({sum(r[0] == name and r[2]["e"] == e for r in lines)}번)')
    print('\n레벨 8과 9의 평균')
    for label, v, e in zip(LABELS, np.mean([v for v, _ in split], 0), np.sqrt(np.sum([e ** 2 for _, e in split], 0)) / len(split)):
        print(f'  warlord {label} {v:+.3f} ± {e:.3f}')
    lines = [r for r in rows if r[1] == 4]
    print('\n4단계 7명 보드가 영상 속 사람 보드에게 이긴 몫')
    names = ['bot4 warlord6', 'bot4 warlord3', 'bot4 none', 'human warlord6', 'human none']
    four = lambda x: (lambda v: [*v, v[0] - v[2], v[3] - v[4]])([rate(x, n) for n in names])
    for name, v, e in zip(names + ['봇끼리의 차(대장군 여섯 - 없음)', '사람끼리의 차'], four(lines), boot(lines, four)):
        print(f'  {name:14} {v:.3f} ± {e:.3f}')


if __name__ == '__main__':
    sys.path.insert(0, '.')
    what, *rest = sys.argv[1:]
    dict(tables=tables, real=real, bot=bot, check=check, read=read,
         fight=lambda folder, part, parts: run(folder, int(part), int(parts)))[what](*rest)
