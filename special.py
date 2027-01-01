"""Two extra kinds of Shorts, next to the daily ones: a greeting on every festival, and "3 tips" in the owner's voice over his own recordings. What they say is in special.json."""
import datetime as dt, glob, json, math, os, random, re, subprocess
DATA = json.load(open('special.json', encoding='utf-8')); KINDS = ('festival', 'tips'); W, H, FPS = 540, 960, 30
def whole(d, name, hi, ro, fx, c1, c2, say=''):
    full = lambda x, rest: x[1:] if x[:1] == '=' else x + rest
    return {'d': d, 'name': name, 'hi': full(hi, ' की शुभकामनाएं'), 'ro': full(ro, ' Ki Shubhkamnayein'), 'fx': fx, 'c': [c1, c2], 'say': say[1:] if say[:1] == '=' else f'दोस्तों, आप सबको {hi} की बहुत बहुत शुभकामनाएं! {say}'.strip()}
DATA['festivals'] = [whole(*f) for f in DATA['festivals']]
def festival(day):
    """The festival of that date, or None."""
    f = next((f for f in DATA['festivals'] if f['d'] in (f'{day:%Y-%m-%d}', f'{day:%m-%d}')), None)
    return f and {**f, 'name': f['name'].replace('{y}', str(day.year)), 'key': f'{day:%Y%m%d}'}
def seconds(u): return max([int(f.get('videoMediaMetadata', {}).get('durationMillis', 0)) / 1000 for f in u['files']] or [0])
def pick(evv, us, s, slot, at):
    clip = os.environ.get('CLIP', '').strip().lower() if evv.FORCE else ''
    if slot == 'festival': return next(({**f, 'name': f['name'].replace('{y}', str(evv.now().year)), 'key': 'test'} for f in DATA['festivals'] if clip in f['name'].lower()), None) if clip else festival(at or evv.now())
    for t in DATA['tips']:
        if t['key'] in s.get('tips', []) or clip and clip != t['key']: continue
        bg = [u for u in us if u['kind'] == t['on'] and t.get('need', '') in u['name'].lower() and seconds(u) > 34]
        if bg: return {**t, 'bg': min(bg, key=lambda u: (u['id'] in s.get('tips_bg', [])[-4:], 'highlight' in u['name'].lower(), u['at']))}      # not the same recording again and again
    return None
# ---------- the sound ----------
def track(evv, edit, lines, work, least, gap=.35):
    """Says the lines one after the other. Returns (voice or None, words, start and end of every line, length of the video). An unclear line keeps its time without sound."""
    ok = {}
    try: import voice; ok = voice.say(evv, edit, [(w, 0, t) for w, t in lines], work)
    except (Exception, SystemExit) as x: evv.log('voice left out:', type(x).__name__)
    put, spans, t = [], [], .5
    for i, (_, text) in enumerate(lines):
        d = voice.seconds(ok[i]) if i in ok else max(2.2, len(text) / 15)
        if i in ok: put.append((ok[i], round(t, 2), 1, text, round(d, 2)))
        spans.append((t, t + d)); t += d + gap
    dur = max(least, t + .9); evv.log(f'voice: {len(lines)} lines, {len(ok)} clear'); out, words = voice.mix(put, dur, work) if put else (None, [])
    return out, words, spans, round(dur * FPS) / FPS
def render(edit, video, ass, sound, dur, out, seed, music=.5, game=None):
    """Picture + text + music, which gets quieter while the voice speaks."""
    songs = sorted(glob.glob('assets/music/*.mp3')); a = [*video]; f = [f'[0:v]scale=1080:1920:flags=bicubic,ass={ass}:fontsdir={os.path.dirname(edit.FONT)}[v]']; n = 1; beds = []
    if songs: a += ['-stream_loop', -1, '-i', random.Random(seed).choice(songs)]; f.append(f'[{n}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={music}[m]'); beds.append('[m]'); n += 1
    if game: f.append(f'[0:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={game}[g]'); beds.append('[g]')
    f.append(''.join(beds) + f'amix=inputs={len(beds)}:normalize=0:duration=longest[bed]' if beds else 'anullsrc=r=48000:cl=stereo[bed]')
    if sound: a += ['-i', sound]; f.append(f'[{n}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit[k][s];[bed][k]sidechaincompress=threshold=0.02:ratio=9:attack=15:release=350[b];[b][s]amix=inputs=2:duration=first:normalize=0[x]')
    else: f.append('[bed]anull[x]')
    f.append(f'[x]atrim=0:{dur:.3f},afade=t=out:st={dur - 1:.2f}:d=1,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]')
    return ['ffmpeg', '-y', '-v', 'error'] + [str(x) for x in a] + ['-filter_complex', ';'.join(f), '-map', '[v]', '-map', '[a]', '-t', f'{dur:.3f}', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-maxrate', '14M', '-bufsize', '28M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out]
# ---------- the text ----------
def sheet(edit, path, styles, events, words, up):
    edit.captions(words, True, '', path); head, rest = open(path, encoding='utf-8').read().split('\n\n[Events]\n'); head = head.replace(',90,90,430', f',90,90,{up}')
    fmt, *lines = rest.rstrip('\n').split('\n')
    open(path, 'w', encoding='utf-8').write('\n'.join([head, *styles, '\n[Events]', fmt, *[f'Dialogue: 2,{edit.stamp(a)},{edit.stamp(b)},{s},{t}' for a, b, s, t in events], *lines]) + '\n')
ST = lambda n, size, col, edge, thick, al, mv, box=1: f'Style: {n},Baloo 2,{size},{col},{edge},&H80000000,1,{box},{thick},{0 if box == 3 else 3},{al},70,70,{mv}'
def rows(text, most):
    """Words on lines of about that many characters."""
    out = []
    for w in text.split():
        if out and len(out[-1]) + len(w) < most: out[-1] += ' ' + w
        else: out.append(w)
    return out
# ---------- the festival picture ----------
def mandala(size, col):
    from PIL import Image, ImageDraw
    S = size * 2; im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im); c = S / 2
    for r, n, a, b in ((.46, 36, .050, .016), (.385, 24, .100, .026), (.275, 16, .110, .030), (.165, 12, .090, .022), (.075, 8, .070, .016)):
        petal = Image.new('RGBA', (S, S)); p = ImageDraw.Draw(petal); y = c - r * S; p.ellipse((c - b * S, y - a * S / 2, c + b * S, y + a * S / 2), outline=col + (255,), width=max(2, S // 240)); p.ellipse((c - b * S * .35, y - a * S * .18, c + b * S * .35, y + a * S * .18), fill=col + (150,))
        for i in range(n): im.alpha_composite(petal.rotate(360 / n * i))
        e = (r + a / 2 + .012) * S; d.ellipse((c - e, c - e, c + e, c + e), outline=col + (170,), width=max(1, S // 400))
    return im.resize((size, size), Image.LANCZOS)
def sprites(fx):
    """Small pictures that fall or fly."""
    from PIL import Image, ImageDraw
    P = {'petals': ['ffb300', 'ff7a00', 'ffd84a', 'ff4f6d'], 'snow': ['ffffff', 'e6f4ff'], 'hearts': ['ff4f7a', 'ff86a8', 'ffffff'], 'tricolour': ['ff9933', 'ffffff', '18a03a'], 'kites': ['ff3b3b', 'ffd400', '29c46a', 'ff7ae0', '39b7ff'], 'colours': ['ff2e88', 'ffd400', '27d36b', '2aa8ff', 'ff7a1a']}.get(fx, ['ffd84a', 'fff1b8']); out = []
    for c in P:
        col = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)); S = 160; im = Image.new('RGBA', (S, S)); d = ImageDraw.Draw(im)
        if fx == 'petals':                              # a marigold
            for r, n in ((52, 12), (34, 10), (17, 7)):
                for i in range(n): x, y = 80 + r * math.cos(i * 6.283 / n + r), 80 + r * math.sin(i * 6.283 / n + r); d.ellipse((x - 20, y - 20, x + 20, y + 20), fill=tuple(int(v * (.72 + .28 * (1 - r / 60))) for v in col) + (255,), outline=tuple(int(v * .6) for v in col) + (160,), width=2)
            k = 30
        elif fx == 'snow': d.ellipse((50, 50, 110, 110), fill=col + (230,)); k = 16
        elif fx == 'hearts': d.ellipse((25, 30, 85, 90), fill=col + (235,)); d.ellipse((75, 30, 135, 90), fill=col + (235,)); d.polygon([(31, 75), (129, 75), (80, 138)], fill=col + (235,)); k = 36
        elif fx == 'kites': d.polygon([(80, 8), (138, 66), (80, 124), (22, 66)], fill=col + (255,)); d.polygon([(80, 8), (138, 66), (80, 66)], fill=(255, 255, 255, 110)); d.line((80, 8, 80, 124), fill=(40, 20, 20, 255), width=3); d.line((22, 66, 138, 66), fill=(40, 20, 20, 255), width=3); d.polygon([(80, 120), (64, 150), (96, 150)], fill=col + (255,)); k = 84
        else: d.rectangle((55, 30, 105, 130), fill=col + (240,)); k = 18
        out.append(im.resize((k, k), Image.LANCZOS))
    return out
def paint(f, dur, pipe):
    """Draws the moving background frame by frame."""
    import numpy as np; from PIL import Image, ImageDraw
    rnd = random.Random(f['name']); rs = np.random.RandomState(7); fx = f['fx']; rgb = lambda c: np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], float)
    y, x = np.mgrid[0:H, 0:W]; t = y / H; base = rgb(f['c'][0]) * (1 - t[..., None]) + rgb(f['c'][1]) * t[..., None]; glow = np.exp(-(((x - W / 2) / 260) ** 2 + ((y - H * .42) / 260) ** 2))[..., None]
    base = np.clip(base + glow * (rgb(f['c'][1]) * .55 + 18), 0, 255); disk = mandala(620, (255, 205, 90)); fire = np.zeros((H, W, 3), np.float32); bits = []; puffs = []; sp = sprites(fx)
    turned = lambda im, a: im.rotate(a, resample=Image.BICUBIC)
    count = {'petals': 34, 'snow': 90, 'hearts': 26, 'tricolour': 80, 'kites': 9, 'colours': 40, 'diyas': 0, 'fireworks': 26}[fx]
    fall = [[rnd.uniform(0, W), rnd.uniform(-H, H), rnd.uniform(70, 170), rnd.choice(sp), rnd.uniform(0, 360), rnd.uniform(-90, 90), rnd.uniform(0, 6)] for _ in range(count)]
    shells = [(rnd.uniform(.1, .9) * W, rnd.uniform(.08, .36) * H) for _ in range(99)]; cols = [(255, 210, 90), (255, 90, 120), (110, 220, 255), (150, 255, 140), (220, 140, 255), (255, 255, 255)]
    for n in range(round(dur * FPS)):
        s = n / FPS; img = base.copy()
        if fx == 'colours':                             # clouds of colour powder
            if n % 14 == 0: puffs.append([rnd.uniform(0, W), rnd.choice([rnd.uniform(0, H * .3), rnd.uniform(H * .68, H)]), rgb(rnd.choice(['ff2e88', 'ffd400', '27d36b', '2aa8ff', 'ff7a1a', 'a04aff'])), s])
            for px, py, c, s0 in puffs:
                age = s - s0; r = 60 + 190 * (1 - math.exp(-age * 2)); al = (min(1, age * 5) * max(0, 1 - age / 4) * .8)
                if al > 0: m = (np.exp(-(((x - px) / r) ** 2 + ((y - py) / r) ** 2) * 1.8) * al)[..., None]; img = img * (1 - m) + c * m
            puffs = [p for p in puffs if s - p[3] < 4]
        im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert('RGBA')
        m = turned(disk, s * 9); m.putalpha(m.getchannel('A').point(lambda v: int(v * .42))); im.alpha_composite(m.crop((40, 0, 580, 620)), (0, 96))
        for p in fall:
            sway = math.sin(s * 1.3 + p[6])
            if fx == 'kites': px, py, a = (p[0] + s * p[2] * .35 + sway * 30) % (W + 160) - 80, (p[1] % H) * .9 + math.sin(s * 1.7 + p[6]) * 40, 18 * sway
            elif fx == 'hearts': px, py, a = p[0] + sway * 24, H + 60 - (p[1] + s * p[2] * .8) % (H + 120), 12 * sway
            else: px, py, a = p[0] + sway * 26, (p[1] + s * p[2]) % (H + 80) - 40, p[4] + s * p[5]
            k = turned(p[3], round(a / 6) * 6); px, py = int(px), int(py)
            im.paste(k, (px, py), k)
        if fx == 'diyas':
            d = ImageDraw.Draw(im)
            for i in range(5):
                cx, cy = 54 + i * 108, H - 66 - (i % 2) * 34; fl = 1 + .16 * math.sin(s * 11 + i * 2) + .08 * math.sin(s * 23 + i); gl = Image.new('RGBA', (180, 180)); g = ImageDraw.Draw(gl)
                for r in range(88, 8, -8): g.ellipse((90 - r, 90 - r, 90 + r, 90 + r), fill=(255, 170, 50, int(5 + (88 - r) * .32 * fl)))
                gx, gy = cx - 90, cy - 128; im.paste(gl, (gx, gy), gl); d = ImageDraw.Draw(im)
                h = 46 * fl; d.polygon([(cx, cy - 16 - h), (cx + 11, cy - 24), (cx, cy - 10), (cx - 11, cy - 24)], fill=(255, 176, 40, 255)); d.polygon([(cx, cy - 14 - h * .6), (cx + 5, cy - 22), (cx, cy - 13), (cx - 5, cy - 22)], fill=(255, 250, 210, 255))
                d.pieslice((cx - 42, cy - 42, cx + 42, cy + 26), 0, 180, fill=(176, 74, 30, 255)); d.ellipse((cx - 42, cy - 17, cx + 42, cy + 1), fill=(222, 112, 48, 255)); d.ellipse((cx - 33, cy - 13, cx + 33, cy - 3), fill=(92, 34, 12, 255))
        img = np.asarray(im.convert('RGB')).astype(np.float32)
        if fx in ('fireworks', 'diyas', 'tricolour'):
            if n % (13 if fx == 'fireworks' else 24) == 4:
                cx, cy = shells[n // 13 % 99]; c = (np.array(cols[rnd.randrange(6)]) if fx != 'tricolour' else rgb(rnd.choice(['ff9933', 'ffffff', '18c03a']))).astype(float); k = 110; a = rs.uniform(0, 6.283, k); v = rs.uniform(.25, 1, k) ** .5 * rs.uniform(150, 230)
                bits.append([np.full(k, cx), np.full(k, cy), np.cos(a) * v, np.sin(a) * v, c, 0.0])
            fire *= .87
            for b in bits:
                b[5] += 1 / FPS; drag = math.exp(-1.7 / FPS); b[2] *= drag; b[3] = b[3] * drag + 70 / FPS; b[0] = b[0] + b[2] / FPS; b[1] = b[1] + b[3] / FPS; life = max(0, 1 - b[5] / 1.5)
                px, py = b[0].astype(int), b[1].astype(int); ok = (px > 1) & (px < W - 2) & (py > 1) & (py < H - 2)
                for dx, dy, w in ((0, 0, 1), (1, 0, .5), (-1, 0, .5), (0, 1, .5), (0, -1, .5)): np.add.at(fire, (py[ok] + dy, px[ok] + dx), b[4] * w * life * .8)
            bits = [b for b in bits if b[5] < 1.5]; img = img + np.minimum(fire, 255)
        pipe.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
def make_festival(evv, edit, f, work, out):
    sound, words, _, dur = track(evv, edit, [('intro', f['say']), ('intro', DATA['wish']), ('intro', DATA['bye'])], work, 11); ass = f'{work}/f.ass'
    big = rows(f['name'].upper(), 9); size = min(270, int(2450 / max(map(len, big)))); pop = r'{\an5\pos(540,%d)\fscx20\fscy20\t(%d,%d,\fscx108\fscy108)\t(%d,%d,\fscx100\fscy100)}'; ev = []; gap = size * .9; top = 800 - gap * (len(big) - 1) / 2
    for i, r in enumerate(big): a = .25 + i * .22; ev.append((a, dur, 'T', pop % (top + i * gap, 0, 260, 260, 380) + r))
    a = .5 + len(big) * .22; hi = f['hi'] if len(f['hi']) < 20 else r'\N'.join(rows(f['hi'], 20)); ev.append((a, dur, 'U', r'{\an8\pos(540,%d)\fad(350,0)}' % (top + gap * (len(big) - 1) + size * .62) + hi))
    ev.append((.1, dur, 'N', r'{\an5\pos(540,190)\fad(300,0)}Empty Vloggers & Vlogs')); ev.append((.1, dur, 'M', r'{\an5\pos(540,275)\fad(300,0)}EVV99 ki taraf se'))
    sheet(edit, ass, [ST('T', size, '&H00FFFFFF', '&H00106AE0', 9, 5, 0), ST('U', 92, '&H0000DDFF', '&H00101010', 6, 8, 0), ST('N', 66, '&H00101010', '&H0000D7FF', 16, 5, 0, 3), ST('M', 50, '&H00FFFFFF', '&H00101010', 4, 5, 0)], ev, words, 400)
    p = subprocess.Popen(render(edit, ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', FPS, '-i', '-'], ass, sound, dur, out, f['key'], .8), stdin=subprocess.PIPE); paint(f, dur, p.stdin); p.stdin.close()
    if p.wait(): raise subprocess.CalledProcessError(p.returncode, 'ffmpeg')
    return {'title': f"{f['name']} | {f['ro']} | EVV99"[:95], 'words': words,
            'description': f"{f['name']}! Empty Vloggers & Vlogs (EVV99) ki taraf se aapko aur aapke poore parivaar ko {f['ro'].replace('Shubhkamnayein', 'hardik shubhkamnayein') if 'Shubh' in f['ro'] else f['ro']}. Apne doston aur parivaar ke saath ye wish zaroor share karo, aur comment me batao aap aaj ka din kaise mana rahe ho.",
            'tags': [f['name'], f['ro'], f['hi'], f['name'] + ' wishes', f['name'] + ' status', f['name'] + ' shorts', f['name'] + ' video', f['ro'] + ' status', f['name'] + ' whatsapp status', f['name'] + ' wishes in hindi'], 'hash': re.sub(r'[^A-Za-z0-9]', '', f['name']), 'kind': 'event', 'mark': 'fest-' + f['key']}
# ---------- the tips picture ----------
def make_tips(evv, edit, t, s, work, out):
    lines = [('kill', t['say'])] + [('build', x[1]) for x in t['tips']] + [('intro', DATA['tips_bye'])]; sound, words, spans, dur = track(evv, edit, lines, work, 15)
    u = t['bg']; long_ = max(u['files'], key=lambda f: int(f.get('videoMediaMetadata', {}).get('durationMillis', 0))); clips = edit.probe(evv.download({**u, 'files': [long_]}))
    if not clips: raise RuntimeError('clip')
    c = clips[0]; free = max(0, c['dur'] - dur - 4); a = 2 + random.Random(t['key']).uniform(.1, .9) * free; raw = edit.cut(clips, [(0, a, min(c['dur'], a + dur))], True, work); dur = min(dur, edit.length(raw)); ass = f'{work}/t.ass'; ev = [(0, spans[0][1] + .2, 'H', r'{\an8\pos(540,210)\fscx60\fscy60\t(0,220,\fscx100\fscy100)}' + r'\N'.join(rows(t['hook'].upper(), 16)))]
    for i, (line, _) in enumerate(t['tips']):
        b, e = spans[i + 1][0] - .1, spans[i + 2][0] - .15; ev += [(b, e, 'H', r'{\an8\pos(540,170)}' + f'TIP {i + 1}'), (b, e, 'L', r'{\an8\pos(540,300)\fad(180,0)}' + r'\N'.join(rows(line, 22)))]
    ev.append((spans[-1][0] - .1, dur, 'H', r'{\an8\pos(540,210)}SUBSCRIBE EVV99'))
    sheet(edit, ass, [ST('H', 100, '&H00101010', '&H0000D7FF', 18, 8, 0, 3), ST('L', 80, '&H00FFFFFF', '&H00101010', 7, 8, 0)], ev, words, 330)
    subprocess.run(render(edit, ['-i', raw], ass, sound, dur, out, t['key'], .12, .35), check=True); game = t['on'] == 'gaming'
    tell = ' '.join(f'{i}. {x[0]}.' for i, x in enumerate(t['tips'], 1))
    return {'title': f"{t['title']} | EVV99"[:95], 'words': words, 'description': f"{t['title']}. Is Short me 3 aasan tips hain: {tell} " + (f"Gameplay {evv.CFG['gaming_name']} ka hai. " if game else '') + 'Aapki best tip kaun si hai? Comment me batao, aur aisi tips ke liye Empty Vloggers & Vlogs (EVV99) ko subscribe karo.',
            'tags': [t['title'].split(':')[0], t['hook'].lower()] + (['free fire tips', 'free fire tips and tricks', 'free fire tricks', 'free fire tips hindi', 'free fire beginner tips', 'free fire pro tips', 'ff tips and tricks'] if game else ['tips and tricks', 'tips in hindi', 'vlog tips', 'travel tips hindi']), 'hash': 'freefiretips' if game else 'tips', 'kind': 'gaming' if game else 'vlog', 'mark': 'tip-' + t['key']}
# ---------- making and uploading ----------
def make(evv, slot, u, s, seen, at):
    """Returns the note for the schedule: {id, timed, live}."""
    import edit, extras
    mark = ('evvtest-' if evv.FORCE else 'evvid-') + ('fest-' if slot == 'festival' else 'tip-') + u['key']
    if mark in seen: evv.log('already on the channel, noted'); vid, timed, at = seen[mark], True, at
    else:
        out = f'{evv.OUT}/special.mp4'; m = make_festival(evv, edit, u, evv.WORK, out) if slot == 'festival' else make_tips(evv, edit, u, s, evv.WORK, out)
        m['tags'] = extras.fill(m['tags'], m['kind'], m['title'] + ' ' + m['description'], ['evv99', mark]); m['description'] += f"\n\nInstagram: https://www.instagram.com/empty_vloggers_and_vlog/\n\n#{m['hash']} #evv99 #shorts"
        at = at if at and not evv.FORCE and at - evv.now() > dt.timedelta(minutes=12) else None
        vid, timed = evv.upload(out, m, 'private' if evv.FORCE else 'public', '20' if m['kind'] == 'gaming' else '24', None, at); how = 'Private (check karo)' if evv.FORCE else f'Schedule: {at:%d %b, %I:%M %p}' if at else 'Public'
        try: extras.subtitles(evv.api, evv.log, vid, m['words'])
        except (Exception, SystemExit) as x: evv.log('subtitles not added:', type(x).__name__)
        with open('LOG.md', 'a', encoding='utf-8') as h: h.write(f"| {evv.now():%d %b %Y, %I:%M %p} | Short | {slot} | {how} | https://youtu.be/{vid} |\n")
        evv.log('uploaded:', vid, how); evv.book({vid: {'hook': '', 'raw': slot + ': ' + (u['name'] if slot == 'festival' else u['bg']['name'])}})
    if slot == 'tips': s.setdefault('tips', []).append(u['key']); s['tips_bg'] = (s.get('tips_bg', []) + [u['bg']['id']])[-8:]
    return {'id': vid, 'timed': timed, 'live': not at}
