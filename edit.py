"""Editing: finds the good moments, cuts them, adds captions, hook text and music."""
import base64, datetime as dt, glob, json, os, random, re, shutil, subprocess, time, zlib
import numpy as np
FONT = os.path.abspath('assets/Baloo2.ttf'); STEP = 0.1
def ff(*a): subprocess.run(['ffmpeg', '-y', '-v', 'error', '-nostdin', *map(str, a)], check=True)
def probe(paths):
    out = []
    for p in paths:
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', p], capture_output=True, text=True)
        try: d = json.loads(r.stdout); v = next(x for x in d['streams'] if x['codec_type'] == 'video' and not x.get('disposition', {}).get('attached_pic')); dur = float(d['format']['duration'])
        except (ValueError, StopIteration, KeyError): continue
        w, h = int(v['width']), int(v['height']); rot = next((abs(int(x['rotation'])) for x in v.get('side_data_list', []) if 'rotation' in x), 0)
        if rot in (90, 270): w, h = h, w
        if dur >= 1.5: out.append({'path': p, 'dur': dur, 'w': w, 'h': h, 'audio': any(x['codec_type'] == 'audio' for x in d['streams']), 'shot': str(d['format'].get('tags', {}).get('creation_time', ''))})
    return out
PHOTO = 3.5                                             # seconds that a photo stays
def photo(path, out):
    """A photo as a clip: upright, the whole picture in front of a blurred copy. None if it cannot be opened."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    try: im = Image.open(path); when = str((im.getexif().get_ifd(0x8769) or {}).get(36867, '')); im = ImageOps.exif_transpose(im).convert('RGB')
    except Exception: return None
    W, H = 2880, 1620; back = ImageEnhance.Brightness(ImageOps.fit(im, (W // 8, H // 8)).filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BICUBIC)).enhance(.6); im = ImageOps.contain(im, (W, H), Image.LANCZOS); back.paste(im, ((W - im.width) // 2, (H - im.height) // 2)); back.save(out, quality=92)
    return {'path': out, 'dur': PHOTO, 'w': 1920, 'h': 1080, 'audio': False, 'shot': '', 'photo': True, 'exif': when}
def taken(c, f):
    """When a piece was filmed, in Indian time, as 14 digits: from its name (IMG_20251217_121430), else from the file itself, else from the date that Drive kept. Empty if nobody knows."""
    m = re.search(r'(20\d{6})[_-]?(\d{6})(?!\d)', f['name'])
    if m: return m[1] + m[2]
    if re.match(r'20\d\d:', c.get('exif', '')): return re.sub(r'\D', '', c['exif'])[:14]
    utc = c['shot'] if c['shot'] > '2001' else f.get('modifiedTime', '') if f.get('modifiedTime', '') < f.get('createdTime', '') else ''
    try: return (dt.datetime.fromisoformat(utc[:19]) + dt.timedelta(hours=5.5)).strftime('%Y%m%d%H%M%S')
    except ValueError: return ''
def in_order(clips, files):
    """Pieces of one vlog in the order of the day; the owner's own numbers (1, 2, 3 ...) go first if every name starts with one. A piece without any time comes last."""
    if len(clips) < 2 or all(re.match(r'\d{1,3}(?!\d)', f['name']) for f in files): return clips
    return [c for _, _, c in sorted(((taken(c, f) or '9', k, c) for k, (c, f) in enumerate(zip(clips, files))), key=lambda x: x[:2])]
def loud(c):
    """Loudness in dB for every 0.1 s."""
    n = int(c['dur'] / STEP) + 1
    if not c['audio']: return np.full(n, -60.0)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', c['path'], '-map', '0:a:0', '-ac', '1', '-ar', '8000', '-f', 's16le', '-'], capture_output=True).stdout
    a = np.frombuffer(raw[:len(raw) // 2 * 2], np.int16).astype(np.float32) / 32768; k = int(8000 * STEP); m = len(a) // k
    if not m: return np.full(n, -60.0)
    db = 20 * np.log10(np.sqrt((a[:m * k].reshape(m, k) ** 2).mean(1)) + 1e-3)
    return np.concatenate([db, np.full(max(0, n - m), -60.0)])[:n]
def smooth(x, sec): k = max(1, int(sec / STEP)); return np.convolve(np.pad(x, (k // 2, k - 1 - k // 2), 'edge'), np.ones(k) / k, 'valid')
def excite(db):
    """How far a moment stands out from the minutes around it."""
    return np.maximum(smooth(db, 1.5) - smooth(db, 90), 0) + 0.5 * np.maximum(smooth(db, 1.5) - np.median(db), 0)
def quiet(db, t, lo, hi):
    """The quietest instant near t, so that cuts do not fall inside a word."""
    a, b = max(0, int(lo / STEP)), min(len(db), int(hi / STEP) + 1)
    return t if b <= a else (a + int(np.argmin(smooth(db, 0.3)[a:b]))) * STEP
def windows(score, dur, length, count):
    """Best non-overlapping windows; the peak lands at about two thirds."""
    s, out = score.copy(), []
    while len(out) < count and s.max() > 0.01:
        p = int(np.argmax(s)) * STEP; a = min(max(0, p - length * .65), max(0, dur - length)); b = min(dur, a + length)
        if all(b <= x or a >= y for x, y in out): out.append((a, b))
        s[max(0, int((p - length * .5) / STEP)):int((p + length * .5) / STEP) + 1] = 0
    return out
KILLS, AT = [], []                                      # for each Short of the last plan: how many kills, and when they are seen in the finished Short
SEEN, SKY = [], []                                               # every badge of the last recording: when, how alike, how many others carry the same name (-1: no name)
def own_kills(badge, plate, fps):
    """Where the helmet badge is seen. The first kill has it a little lower and without a name; later ones carry the killer's name, so kills of a team mate (seen after the player's own death) are left out."""
    look = np.frombuffer(zlib.decompress(base64.b64decode(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'badge.txt')).read())), np.uint8).reshape(32, 32, 3)[:29].astype(np.float32); yy, xx = np.mgrid[:29, :32]; inside = np.abs(xx - 16) <= 14.5 - .33 * yy
    def flat(x): x = x[:, inside].reshape(len(x), -1).astype(np.float32); x = x - x.mean(1, keepdims=True); return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1)
    one = flat(look[None])[0]; every = np.array([flat(badge[:, d:d + 29]) @ one for d in range(badge.shape[1] - 28)]); s, low = every.max(0), every.argmax(0); s[np.abs(badge - badge.mean((1, 2, 3), keepdims=True)).mean((1, 2, 3)) < 6] = 0; hits, last = [], -9
    for i in np.where(s > .62)[0]:
        if i - last > 2: hits.append([])
        hits[-1].append(int(i)); last = i
    hits = [x for x in hits if s[x].max() > .7 or len(x) > 1]; names = []; SKY.clear()
    for x in hits:
        q = np.median(plate[x], 0); dim = np.convolve((q.max(2) < 120).mean(0) > .3, np.ones(15), 'same') > 9; e = q[..., 2] - q[..., 0]; sky = float(np.median(e[:, dim])) if dim.any() else 0; SKY.append(round(sky)); e = np.maximum(e - 25, 0) * dim; cols = np.where((e > 25).sum(0) > 2)[0]
        if sky > 48 or np.median(low[x]) > 2 or dim.sum() < 60 or len(cols) < 40: names.append(None); continue      # not readable, for example in front of a blue sky: the kill stays
        e = np.pad(e[:, cols[0]:], ((3, 3), (17, cols[0] + 17)))[:, :121]; e = sum(np.roll(e, (u, d), (0, 1)) for u in (-1, 0, 1) for d in (-1, 0, 1)); names.append(e[:, :118])      # the first letters are enough
    def alike(a, b): b = b - b.mean(1, keepdims=True); return max(float((x * b).sum() / (np.linalg.norm(x) * np.linalg.norm(b) + 1)) for d in range(-16, 17) for u in (-1, 0, 1) for x in [np.roll(a, (u, d), (0, 1)) - a.mean(1)[np.clip(np.arange(len(a)) - u, 0, len(a) - 1), None]])
    votes = [-1 if a is None else sum(b is not None and alike(a, b) > .72 for b in names) for a in names]
    SEEN[:] = [(x[0] / fps, round(float(s[x].max()), 2), int(v), [round(float(alike(a, b)), 2) if a is not None and b is not None else None for b in names]) for x, v, a in zip(hits, votes, names)]
    if votes and max(votes) > 1:                        # the name seen most is the player's
        me = {votes.index(max(votes))}
        while True:
            more = {i for i, a in enumerate(names) if a is not None and i not in me and any(alike(a, names[k]) > .72 for k in me)}
            if not more: break
            me |= more
        hits = [x for i, x in enumerate(hits) if names[i] is None or i in me]
    return [x[0] / fps for x in hits]
def kills(c, fps=4):
    """When the player gets a kill in Free Fire: the orange helmet badge in the upper middle (its picture is in badge.txt). Recordings without it: the number in the red box at the top right, or the gold KNOCKDOWN banner.
    Also notes the purple title cards of the game's own highlight videos in c['cards']."""
    w, h, bw, bh, ph, pt, nh = 48, 44, 180, 16, 32, 42, 28
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', c['path'], '-filter_complex', f'[0:v:0]fps={fps},split=5[a][b][c][e][g];[a]crop=iw*.024:ih*.035:iw*.910:ih*.005,scale={w}:{h},pad={bw}:{h}[x];[b]crop=iw*.30:ih*.06:iw*.35:ih*.775,scale={bw}:{bh}[y];[c]crop=iw*.056:ih*.151:iw*.472:ih*.125,scale={ph}:{pt}[p];[e]scale={ph}:{pt}[q];[p][q]hstack,pad={bw}:{pt}[z];[g]crop=iw*.11:ih*.023:iw*.41:ih*.235,scale=176:{nh},pad={bw}:{nh}[u];[x][y][z][u]vstack=4,format=rgb24',
                          '-f', 'rawvideo', '-'], capture_output=True).stdout
    size = bw * (h + bh + pt + nh) * 3; n = len(raw) // size
    if n < fps * 6: return []
    f = np.frombuffer(raw[:n * size], np.uint8).reshape(n, h + bh + pt + nh, bw, 3).astype(np.int16); y = h + bh; box, bar, badge, whole, plate = f[:, :h, :w], f[:, h:y], f[:, y:y + pt, :ph], f[:, y:y + pt, ph:2 * ph], f[:, y + pt:, :176]; found = []
    white = box.min(3) > 165; back = ~white; many = np.maximum(back.sum((1, 2)), 1); red = ((box[..., 0] - box[..., 1]) * back).sum((1, 2)) / many
    share = white.mean((1, 2)); good = (red > 45) & (share > .03) & (share < .45); diff = np.zeros(n)
    for i in range(fps, n - fps):
        a, b = good[i - fps:i], good[i:i + fps]
        if a.sum() >= fps - 1 and b.sum() >= fps - 1:
            p, q = white[i - fps:i][a].mean(0) > .5, white[i:i + fps][b].mean(0) > .5; diff[i] = (p ^ q).sum() / max(1, (p | q).sum())
    calm = np.median(diff[diff > 0]) if (diff > 0).any() else 0; floor = max(.16, min(.38, calm * 4))      # 5 and 6 look alike, so the limit follows the noise of this video
    while diff.max() > floor:
        i = int(diff.argmax()); found.append(i / fps); diff[max(0, i - fps):i + fps + 1] = 0
    gold = ((bar[..., 0] > 190) & (bar[..., 1] > 130) & (bar[..., 2] < 110)).mean((1, 2)); on = gold > .28; i = 0
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]: j += 1
            if 2 <= j - i <= fps * 4: found.append(i / fps)      # a yellow wall stays longer than a banner
            i = j
        i += 1
    own = own_kills(badge, plate, fps); part = lambda m: m.mean((1, 2))
    r, g, b = whole[..., 0], whole[..., 1], whole[..., 2]; card = np.append(part((b - g > 45) & (r - g > 15) & (g < 90)) > .45, False); c['cards'] = []; i = 0
    while i < n:
        if card[i]:
            j = i
            while card[j]: j += 1
            c['cards'].append(((i - 1) / fps, (j + 1) / fps)); i = j
        i += 1
    if own: found = own
    out = []
    for t in sorted(found):
        if not out or t - out[-1] > (.6 if own else 1.2): out.append(t)
    return out
def kill_cuts(clips, limit=56, most=9):
    """One Short per nine kills, each kill with the seconds that lead to it."""
    out = []
    for i, c in enumerate(clips):
        ks = kills(c); parts = -(-len(ks) // most)
        for g in ([list(x) for x in np.array_split(ks, parts)] if ks else []):
            per = min(16 if len(g) == 1 else 11, limit / len(g)); lead = min(per * .74, per - 1.3); segs = []
            for t in g:
                a, b = max([0, t - lead] + [y for x, y in c.get('cards', []) if y <= t]), min([c['dur'], t + per - lead] + [x for x, y in c.get('cards', []) if x > t])      # no title cards
                if segs and a <= segs[-1][2] + .3: segs[-1] = (i, segs[-1][1], round(float(b), 2))
                else: segs.append((i, round(float(a), 2), round(float(b), 2)))
            i0, a0, b0 = segs[-1]; segs[-1] = (i0, a0, round(float(min([c['dur'], b0 + 4] + [x for x, y in c.get('cards', []) if x > g[-1]])), 2))      # room for the last words
            at, x, left = [], 0, list(g)
            for _, a, b in segs:
                while left and left[0] <= b: at.append(round(float(x + left.pop(0) - a), 2))
                x += b - a
            out.append((len(g), segs, at))
    return out
def pick_shorts(clips, kind, want, length):
    """A list of Shorts, each a list of (clip number, from, to)."""
    KILLS.clear(); AT.clear()
    if kind == 'gaming':
        best = kill_cuts(clips)[:want]
        if best and sum(b - a for _, a, b in best[0][1]) >= 8: KILLS.extend(k for k, _, _ in best); AT.extend(t for _, _, t in best); return [s for _, s, _ in best]
    if kind == 'event' or (len(clips) > 1 and kind != 'gaming' and sum(c['dur'] for c in clips) < 40): return [montage(clips, length)]
    cand = []
    for i, c in enumerate(clips):
        db = loud(c); sc = excite(db); L = min(length, c['dur'])
        if c['dur'] < 8: continue
        ws = windows(sc, c['dur'], L, want) if c['dur'] > length * 1.3 else [(0, c['dur'])]
        if not ws: ws = [((c['dur'] - L) / 2, (c['dur'] + L) / 2)]
        for a, b in ws:
            peak = float(sc[int(a / STEP):int(b / STEP)].max(initial=0))
            a = quiet(db, a, a, a + 1.5) if a > 1 else a; b = quiet(db, b, b - 1.5, b) if b < c['dur'] - 1 else b
            cand.append((peak, i, round(a, 2), round(b, 2)))
    if not cand: return [montage(clips, length)]
    return [[(i, a, b)] for _, i, a, b in sorted(cand, reverse=True)[:want]]
def looks(c):
    """How good every quarter second looks: sharp, steady and not dark."""
    W, H = 160, 90; raw = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', c['path'], '-map', '0:v:0', '-vf', f'fps=4,scale={W}:{H},format=gray', '-f', 'rawvideo', '-'], capture_output=True).stdout
    n = len(raw) // (W * H); f = np.frombuffer(raw[:n * W * H], np.uint8).reshape(n, H, W).astype(np.float32)
    if n < 2: return np.ones(int(c['dur'] * 4) + 1)
    sharp = np.abs(np.diff(f, axis=1)).mean((1, 2)) + np.abs(np.diff(f, axis=2)).mean((1, 2)); move = np.abs(np.diff(f, axis=0)).mean((1, 2)); move = np.concatenate([move[:1], move]); light = f.mean((1, 2))
    return np.minimum(sharp / (np.median(sharp) + 1), 2) - 1.2 * np.minimum(move / 18, 2) - np.maximum(0, 45 - light) / 25
def montage(clips, length):
    """Quick cuts of the best looking moments; the very best one opens the video."""
    total = sum(c['dur'] for c in clips)
    if total <= length: return [(i, 0, round(c['dur'], 2)) for i, c in enumerate(clips)]
    piece = 3.5; k = max(3, round(length / piece)); per = [max(1, round(k * c['dur'] / total)) for c in clips]
    while sum(per) > k and len(clips) <= k: per[per.index(max(per))] -= 1
    out = []; w = int(piece * 4)
    for i, c in enumerate(clips):
        q = looks(c); parts = min(max(1, int(c['dur'] / piece)), max(1, round(per[i] * 1.6)))      # more parts than needed, so that the poor ones can go
        for j in range(parts):
            a0 = int(c['dur'] * j / parts * 4); a1 = max(a0, int(c['dur'] * (j + 1) / parts * 4) - w); mean = lambda a: float(q[a:a + w].mean() + .5 * q[a:a + w].min()) if len(q[a:a + w]) else -9
            a = max(range(a0, a1 + 1), key=mean); t = max(0, min(a / 4, c['dur'] - piece)); out.append((mean(a), i, round(t, 2), round(min(c['dur'], t + piece), 2)))
    out = sorted(out, reverse=True)[:k]; out = out[:9] + [x for x in out[9:] if x[0] > 0]; best = out[0]; out = [best] + sorted((x for x in out[1:]), key=lambda x: x[1:])
    return [x[1:] for x in out]
def pick_long(clips, target):
    """Keeps the order of the day. Short clips stay whole; long ones keep their liveliest stretches."""
    total = sum(c['dur'] for c in clips)
    if total <= target * 1.05: return [(i, 0, round(c['dur'], 2)) for i, c in enumerate(clips)]
    lim, lo, hi = 0, 0, max(c['dur'] for c in clips)
    for _ in range(40):                                 # one cap for every clip, so that no place disappears
        lim = (lo + hi) / 2; lo, hi = (lim, hi) if sum(min(c['dur'], lim) for c in clips) < target else (lo, lim)
    out = []
    for i, c in enumerate(clips):
        if c['dur'] <= lim + 1: out.append((i, 0, round(c['dur'], 2))); continue
        db = loud(c); sc = smooth(np.maximum(db, -45), 2); L = 18.0 if lim >= 18 else max(4, lim); n = max(1, round(lim / L)); part = c['dur'] / n
        last = 0
        for j in range(n):                              # best stretch from each part of the clip
            a0, a1 = j * part, max(j * part, (j + 1) * part - L); cum = np.concatenate([[0], np.cumsum(sc)]); q = range(int(a0 / STEP), int(a1 / STEP) + 1, 5); w = int(L / STEP)
            a = max(q, key=lambda x: cum[min(len(sc), x + w)] - cum[x]) * STEP; b = min(c['dur'], a + L)
            a = max(last, quiet(db, a, max(last, a - 1.5), a + .5)) if a > .5 else 0; b = quiet(db, b, b - .5, min(c['dur'], b + 1.5)) if b < c['dur'] - .5 else c['dur']
            if out and out[-1][0] == i and a - out[-1][2] < 1: out[-1] = (i, out[-1][1], round(b, 2))
            elif b - a > 1: out.append((i, round(a, 2), round(b, 2)))
            last = b
    return out
def spans(flags, rate, least):
    """[(from, to)] in seconds of every run of True that is long enough."""
    out, a = [], None
    for k, f in enumerate([*flags, False]):
        if f and a is None: a = k
        if not f and a is not None:
            if (k - a) / rate >= least: out.append((a / rate, k / rate))
            a = None
    return out
def useless(c, words):
    """Parts of a clip without any use: pocket or covered lens, picture out of focus, and a picture that stands still while nobody speaks."""
    R = 4; raw = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', c['path'], '-map', '0:v:0', '-vf', f'fps={R},scale=160:90,format=gray', '-f', 'rawvideo', '-'], capture_output=True).stdout
    g = np.frombuffer(raw[:len(raw) // 14400 * 14400], np.uint8).reshape(-1, 90, 160).astype(np.float32); n = len(g)
    if n < 2 * R: return []
    talk = np.zeros(n, bool)
    for a, b, _ in words: talk[max(0, int((a - .6) * R)):int((b + .6) * R) + 1] = True
    light, spread = g.mean((1, 2)), g.std((1, 2)); sharp = (np.abs(np.diff(g, axis=1)).mean((1, 2)) + np.abs(np.diff(g, axis=2)).mean((1, 2))) / 2; move = np.concatenate([[9], np.abs(np.diff(g, axis=0)).mean((1, 2))])
    bad = spans(((light < 16) & (spread < 12) | (spread < 5) | (sharp < .3 * np.median(sharp))) & ~talk, R, .75)
    still = [(a + 4, b) for a, b in spans((move < .7) & ~talk, R, 7)]      # four seconds of it are enough
    return bad + still
def keep(c, cuts):
    """What is left of a clip: [(from, to)]. Crumbs under 1.2 s go too. If more than four fifths would go, the clip stays as it is."""
    out, t = [], 0.0
    for a, b in sorted(cuts):
        if a - t >= 1.2: out.append((round(t, 2), round(a, 2)))
        t = max(t, b)
    if c['dur'] - t >= 1.2: out.append((round(t, 2), round(c['dur'], 2)))
    return out if sum(b - a for a, b in out) >= .2 * c['dur'] else [(0, round(c['dur'], 2))]
def hear(c, lang):
    """The words of one clip: from Groq in seconds, else with the slower tool on this machine."""
    key = os.environ.get('GROQ_API_KEY', '').strip()
    if not c['audio']: return []
    if key and not os.environ.get('GROQ_BASE'):
        try:
            import requests
            snd = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', c['path'], '-map', '0:a:0', '-ac', '1', '-ar', '16000', '-b:a', '48k', '-f', 'mp3', '-'], capture_output=True, check=True).stdout
            for turn in range(3):
                r = requests.post('https://api.groq.com/openai/v1/audio/transcriptions', headers={'Authorization': 'Bearer ' + key}, timeout=180, files={'file': ('a.mp3', snd)}, data={'model': 'whisper-large-v3-turbo', 'language': lang, 'response_format': 'verbose_json', 'temperature': '0', 'timestamp_granularities[]': ['word', 'segment']})
                if r.status_code != 429: break
                time.sleep(30)
            if r.ok:
                d = r.json(); good = [(s['start'] - .05, s['end'] + .05) for s in d.get('segments') or [] if s.get('avg_logprob', 0) > -0.9 and s.get('no_speech_prob', 0) < 0.6 and s.get('compression_ratio', 1) < 2.4]
                time.sleep(3); return [(w['start'], w['end'], w['word'].strip()) for w in d.get('words') or [] if w['word'].strip() and any(a <= (w['start'] + w['end']) / 2 <= b for a, b in good)]
        except Exception as x: print('fast listening left out:', type(x).__name__, flush=True)
    return listen(c['path'], lang)
def frames30(a, b): return max(1, round((b - a) * 30)) / 30
def hush(words, dur, most=18):
    """The middle of long stretches in which nobody speaks: twelve seconds from its start and three before its end stay, and in a very long one twelve of every forty."""
    edge = [0.0]; gaps = []
    for a, b, _ in words:
        if a - edge[-1] > most: gaps.append((edge[-1] + 12, a - 3))
        edge.append(max(edge[-1], b))
    if dur - edge[-1] > most: gaps.append((edge[-1] + 12, dur - 3))
    return [(x, min(b, x + 28)) for a, b in gaps if b - a > 1.5 for x in np.arange(a, b - 1.5, 40)]
def silent(words, dur, step=3):
    """Times at which somebody who watches has to judge the picture alone."""
    return [t for t in np.arange(step / 2, dur, step) if not any(a - 1 < t < b + 1 for a, b, _ in words)]
def tidy_up(clips, lang, ask, look, log):
    """A whole vlog without its useless parts, in the order of the day. Returns (pieces, words with their time in the finished vlog)."""
    said = [hear(c, lang) for c in clips]; log('speech heard'); slip = ask(said, [c['dur'] for c in clips]); dull = look(clips, said); segs, words, t = [], [], 0.0; size = lambda x: sum(b - a for a, b in x)
    log(f'found: {sum(map(size, slip)):.0f} s of slips, {sum(map(size, dull)):.0f} s without use, {sum(size(hush(w, c["dur"])) for w, c in zip(said, clips) if not c.get("photo")):.0f} s of long silence')
    for i, c in enumerate(clips):
        if not said[i] and not c.get('photo') and size(dull[i]) > .8 * c['dur']: continue      # nothing in it at all
        for a, b in ([(0, c['dur'])] if c.get('photo') else keep(c, useless(c, said[i]) + slip[i] + dull[i] + hush(said[i], c['dur']))):
            segs.append((i, a, b)); d = frames30(a, b); words += [(t + x - a, t + min(y, b) - a, w) for x, y, w in said[i] if a <= x < b - .1]; t += d
    log(f'useless parts cut: {sum(c["dur"] for c in clips) - t:.0f} s of {sum(c["dur"] for c in clips):.0f} s'); return segs, words
MOVES = ['fade', 'smoothleft', 'circleopen', 'smoothup', 'slideleft', 'wipeleft', 'smoothright', 'radial']
def steady(c, a, t, out):
    """Takes the shake of the hand out of a piece. Returns a clip with the steadied piece, or nothing if that did not work. The picture moves and zooms by 7 percent at most, so a real pan stays a pan."""
    go = lambda *x: subprocess.run(['ffmpeg', '-y', '-v', 'error', '-nostdin', '-threads', '2', '-ss', f'{a}', '-t', f'{t + 1:.3f}', '-i', c['path'], *x], capture_output=True).returncode
    if go('-an', '-vf', f'vidstabdetect=shakiness=8:accuracy=9:stepsize=8:result={out}.trf', '-f', 'null', '-') or go('-vf', f"vidstabtransform=input={out}.trf:smoothing=30:maxshift={int(min(c['w'], c['h']) * .07)}:maxangle=0.06:optzoom=1:interpol=bicubic,unsharp=5:5:0.5:3:3:0,format=yuv420p", '-c:v', 'libx264', '-preset', 'superfast', '-crf', '16', '-c:a', 'pcm_s16le', out): print('a piece not steadied', flush=True); return None
    return {**c, 'path': out}
def cut(clips, segs, vertical, work, moves=False, calm=False):
    """One file from all pieces. With moves, every new clip comes in with a transition over the last picture of the clip before, so nothing that was filmed is lost and no time shifts."""
    from concurrent.futures import ThreadPoolExecutor
    d = f'{work}/seg'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); W, H = (1080, 1920) if vertical else (1920, 1080); names = []; pool = ThreadPoolExecutor(max(2, min(4, os.cpu_count() or 2))); jobs = {}
    for n, (i, a, b) in enumerate(segs):
        for m in range(n, min(n + 6, len(segs)) if calm else n):      # a few pieces ahead, so that the disk does not fill up
            if m not in jobs and not clips[segs[m][0]].get('photo'): k, p, q = segs[m]; jobs[m] = pool.submit(steady, clips[k], p, frames30(p, q), f'{d}/calm{m}.mkv')
        c = clips[i]; t = frames30(a, b); calmed = jobs[n].result() if n in jobs else None
        if calmed: c, a = calmed, 0
        tall = c['h'] > c['w'] * 1.2; fill = f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}'; pre = []
        if c.get('photo'): pre = ['-loop', 1, '-framerate', 30]; g = round(t * 30); v = f"[0:v:0]zoompan=z='{'1+0.07*on/' + str(g) if n % 2 else '1.07-0.07*on/' + str(g)}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps=30"      # a slow move into or out of the photo
        elif tall == vertical: v = f'[0:v:0]{fill}'
        else:                                           # blurred copy behind, picture in front
            front = f"crop='min(iw,ih*1.25)':ih,scale={W}:-2" if vertical else f'scale=-2:{H}'
            v = f'[0:v:0]split[x][y];[x]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,crop={W // 4}:{H // 4},gblur=sigma=12,eq=brightness=-0.12,scale={W}:{H}[bg];[y]{front}[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2'
        au = '[0:a:0]aresample=48000:async=1,apad' if c['audio'] else 'anullsrc=r=48000:cl=stereo'
        out = f'{d}/{n:03d}.mkv'; still = []; end = f'{v},fps=30,setsar=1,tpad=stop_mode=clone:stop_duration=2,format=yuv420p'; sound = f'{au},aformat=channel_layouts=stereo'
        same = n and segs[n - 1][0] == i                # a jump inside one clip only fades softly
        if moves and n and t > 1.5:
            last = f'{d}/last.png'; ff('-sseof', -0.2, '-i', names[-1], '-update', 1, last); still = ['-loop', 1, '-framerate', 30, '-t', .6, '-i', last]
            end += f'[b];[1:v]scale={W}:{H},fps=30,setsar=1,format=yuv420p,settb=1/30[s];[b]settb=1/30[e];[s][e]xfade=transition={'fade' if same else MOVES[n % len(MOVES)]}:duration={0.3 if same else 0.5}:offset=0'
            if not same: sound = f'{sound},atrim=0:{t:.4f},afade=t=in:d=0.12[m];anoisesrc=r=48000:a=0.5:c=pink:d=0.6:seed={n},highpass=f=400,lowpass=f=3500,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.35,volume=0.22,aformat=channel_layouts=stereo[w];[m][w]amix=inputs=2:duration=first:normalize=0'      # a soft whoosh
        names.append(out)
        ff(*pre, '-ss', a, '-i', c['path'], *still, '-filter_complex', f'{end}[v];{sound}[a]', '-map', '[v]', '-map', '[a]', '-t', f'{t:.4f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 18, '-video_track_timescale', 15360, '-c:a', 'pcm_s16le', out)
        for x in glob.glob(f'{d}/calm{n}.mkv*'): os.remove(x)
    pool.shutdown(); open(f'{d}/list.txt', 'w').write(''.join(f"file '{x}'\n" for x in names)); raw = f'{work}/raw.mkv'
    ff('-f', 'concat', '-safe', 0, '-i', f'{d}/list.txt', '-c', 'copy', raw); shutil.rmtree(d); return raw
def length(p): return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True, check=True).stdout)
_model = None
def listen(raw, lang):
    """[(from, to, word)]. Without speech, or without the speech tool, the list is empty and the video has no captions."""
    global _model
    try:
        from faster_whisper import WhisperModel
        _model = _model or WhisperModel(os.environ.get('WHISPER', 'large-v3-turbo'), device='cpu', compute_type='int8')
        pcm = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', raw, '-map', '0:a:0', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True, check=True).stdout
        segs, _ = _model.transcribe(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768, language=lang or None, word_timestamps=True, vad_filter=True, condition_on_previous_text=False, beam_size=2)
        return [(w.start, w.end, w.word.strip()) for s in segs if s.avg_logprob > -0.9 and s.no_speech_prob < 0.6 and s.compression_ratio < 2.4 for w in s.words if w.word.strip()]
    except Exception as x: print('captions skipped:', type(x).__name__, flush=True); return []
def stamp(t): t = max(0, t); return f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'
def captions(words, vertical, hook, path):
    clean = lambda t: t.replace('\\', '').replace('{', '(').replace('}', ')').replace('\n', ' ')
    W, H, size, up, k = (1080, 1920, 78, 430, 4) if vertical else (1920, 1080, 54, 60, 8)
    o = [f'[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV\n'
         f'Style: C,Baloo 2,{size},&H00FFFFFF,&H00101010,&H80000000,1,1,5,1,2,90,90,{up}\nStyle: H,Baloo 2,84,&H00101010,&H0000D7FF,&H0000D7FF,1,3,18,0,8,80,80,250\n\n[Events]\nFormat: Layer,Start,End,Style,Text']
    if hook and vertical: o.append(f'Dialogue: 1,{stamp(0)},{stamp(3.2)},H,{{\\fad(0,200)}}{clean(hook)}')
    groups = []
    for w in words:
        if groups and len(groups[-1]) < k and w[0] - groups[-1][-1][1] < .7: groups[-1].append(w)
        else: groups.append([w])
    for gi, g in enumerate(groups):
        limit = groups[gi + 1][0][0] if gi + 1 < len(groups) else 1e9
        for j, w in enumerate(g):
            end = g[j + 1][0] if j + 1 < len(g) else min(w[1] + .35, limit)
            if end > w[0]: o.append(f"Dialogue: 0,{stamp(w[0])},{stamp(end)},C," + ' '.join((r'{\c&H00D7FF&}' + clean(x[2]) + r'{\c&HFFFFFF&}') if q == j else clean(x[2]) for q, x in enumerate(g)))
    open(path, 'w', encoding='utf-8').write('\n'.join(o) + '\n')
CLEAR = 'highpass=f=95,afftdn=nr=14:nf=-38:tn=1,equalizer=f=260:t=q:w=1:g=-2.5,equalizer=f=3200:t=q:w=1.1:g=4.5,equalizer=f=8000:t=q:w=1:g=1.5,dynaudnorm=f=300:g=15:p=0.85:m=5,acompressor=threshold=-22dB:ratio=3:attack=8:release=180:makeup=1.6'      # a clear voice: less wind and hum, more of what makes words easy to hear, near and far equally loud
def finish(raw, words, out, vertical, kind, hook, work, seed, voice=None):
    dur = length(raw); ass = f'{work}/c.ass'; captions(words, vertical, hook, ass)
    talk = sum(b - a for a, b, _ in words) / dur; music = sorted(glob.glob('assets/music/*.mp3'))
    vf = f"[0:v]ass={ass}:fontsdir={os.path.dirname(FONT)}[v]"; end = f'afade=t=out:st={max(0, dur - 1):.2f}:d=1,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]'; extra = []
    if voice:                                           # the game gets quieter while the voice speaks
        extra = ['-i', voice]; au = f'[1:a]aformat=channel_layouts=stereo,asplit[k][s];[0:a]loudnorm=I=-20:TP=-2,aresample=48000[g];[g][k]sidechaincompress=threshold=0.02:ratio=9:attack=15:release=350[o];[o][s]amix=inputs=2:duration=first:normalize=0,{end}'
    elif kind == 'gaming' or not music: au = f'[0:a]{end}'
    else:
        extra = ['-stream_loop', -1, '-i', random.Random(seed).choice(music)]
        # an event clip without talking gets music instead of the songs playing in the hall
        mine, theirs = (.08, .7) if kind == 'event' and talk < .15 else (1, .08)
        au = f'[0:a]{CLEAR if mine == 1 else "anull"},volume={mine},aformat=sample_rates=48000:channel_layouts=stereo,asplit[o][k];[1:a]volume={theirs},aformat=sample_rates=48000:channel_layouts=stereo[n];[n][k]sidechaincompress=threshold=0.05:ratio={3 if mine == 1 else 1}:attack=20:release=500[m];[o][m]amix=inputs=2:duration=first:normalize=0,{end}'
    ff('-i', raw, *extra, '-filter_complex', vf + ';' + au, '-map', '[v]', '-map', '[a]', '-t', f'{dur:.3f}', '-c:v', 'libx264', '-preset', 'veryfast' if dur > 480 else 'medium', '-crf', 20, '-maxrate', '14M', '-bufsize', '28M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out)
def frames(raw, work, n):
    dur, out = length(raw), []
    for i in range(n):
        p = f'{work}/f{i}.jpg'; ff('-ss', f'{dur * (i + .5) / n:.2f}', '-i', raw, '-frames:v', 1, '-vf', 'scale=640:-2', '-q:v', 5, p); out.append(p)
    return out
def thumbnail(raw, text, out, work, choose=None):
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageStat
    dur, all_ = length(raw), []
    for i in range(24):
        p = f'{work}/t.png'; ff('-ss', f'{dur * (i + .5) / 24:.2f}', '-i', raw, '-frames:v', 1, '-vf', 'scale=1280:720', p); im = Image.open(p).convert('RGB')
        g = im.convert('L'); sharp = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0]; light = ImageStat.Stat(g).mean[0]; colour = ImageStat.Stat(im.convert('HSV')).mean[1]
        all_.append((sharp + colour * .2 - abs(light - 125) * .3, i, im))
    top = []
    for x in sorted(all_, key=lambda x: -x[0]):         # the nine best ones that are not neighbours
        if len(top) < 9 and all(abs(x[1] - y[1]) > 1 for y in top): top.append(x)
    pick = 0
    if choose and len(top) > 1:
        sheet = Image.new('RGB', (1200, 675)); d = ImageDraw.Draw(sheet); f = ImageFont.truetype(FONT, 54)
        for n, (_, _, im) in enumerate(top): x, y = n % 3 * 400, n // 3 * 225; sheet.paste(im.resize((396, 221)), (x, y)); d.rectangle((x, y, x + 52, y + 56), fill=(255, 215, 0)); d.text((x + 12, y - 12), str(n + 1), font=f, fill=(0, 0, 0))
        sheet.save(f'{work}/sheet.jpg', quality=82); pick = choose(f'{work}/sheet.jpg', len(top)) or 0
    im = ImageEnhance.Sharpness(ImageEnhance.Contrast(ImageEnhance.Color(top[pick][2]).enhance(1.35)).enhance(1.12)).enhance(1.4)
    shade = Image.new('L', (1, 720)); shade.putdata([int(max(0, y - 330) / 390 * 190) for y in range(720)]); im.paste((0, 0, 0), (0, 0), shade.resize((1280, 720)))      # darker below, so that the words stand out
    d = ImageDraw.Draw(im); words = text.upper().split()
    if words:
        rows = [' '.join(words)] if len(' '.join(words)) <= 11 or len(words) < 2 else min(([' '.join(words[:k]), ' '.join(words[k:])] for k in range(1, len(words))), key=lambda r: max(map(len, r)))
        size = 190
        while True:
            f = ImageFont.truetype(FONT, size); f.set_variation_by_axes([800])
            if max(d.textlength(r, font=f) for r in rows) < 1180 or size < 70: break
            size -= 6
        y = 700
        for n, r in enumerate(reversed(rows)):          # last row yellow, the one above white, thick black edge
            x0, y0, x1, y1 = d.textbbox((0, 0), r, font=f, stroke_width=10); y -= y1 - y0; d.text((44, y - y0), r, font=f, fill=(255, 221, 0) if n == 0 else (255, 255, 255), stroke_width=10, stroke_fill=(0, 0, 0)); y += 8
    f = ImageFont.truetype(FONT, 44); f.set_variation_by_axes([800]); w = d.textlength('EVV99', font=f); d.rounded_rectangle((1280 - w - 60, 24, 1256, 84), 16, fill=(220, 30, 40)); x0, y0, x1, y1 = d.textbbox((0, 0), 'EVV99', font=f); d.text((1280 - w - 42, 54 - (y0 + y1) / 2), 'EVV99', font=f, fill=(255, 255, 255))
    im.save(out, quality=90); return out
