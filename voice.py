"""The owner's own voice on gaming Shorts. The sample comes from Drive (an audio file with "awaaz" in its name) at every run and is never stored in this public repo.
Runs in two parts: evv.py plans, checks and places the lines; `voice.py speak` makes the sound with Chatterbox in its own environment."""
import difflib, json, os, random, re, subprocess, sys
RATE = 24000; ENV = os.path.expanduser('~/tts'); PY = ENV + '/bin/python'
COUNT = ['', 'एक', 'दो', 'तीन', 'चार', 'पांच', 'छह', 'सात', 'आठ', 'नौ']
MOOD = {'intro': (.5, .45), 'build': (.65, .4), 'kill': (.8, .35), 'end': (.65, .4), 'short': (.75, .35)}      # (feeling, pace): calm at first, loudest at the kill
def speak(job):
    import torch, soundfile as sf
    load = torch.load; torch.load = lambda *a, **k: load(*a, **{**k, 'map_location': 'cpu'})
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    j = json.load(open(job, encoding='utf-8')); m = ChatterboxMultilingualTTS.from_pretrained(device=torch.device('cpu')); m.prepare_conditionals(j['ref'], exaggeration=.6)
    for path, text, seed, (feel, pace) in j['lines']:
        torch.manual_seed(seed); a = m.generate(text, language_id='hi', exaggeration=feel, cfg_weight=pace, temperature=.85).squeeze().cpu().numpy(); sf.write(path, a, m.sr)
def sample(evv, work):
    root = os.environ['DRIVE_FOLDER_ID'].strip().split('folders/')[-1].split('?')[0]
    f = next((f for f in evv.children(root) if re.search('awaaz|voice', f['name'].lower()) and f['mimeType'].split('/')[0] in ('audio', 'video')), None)
    if not f: return None
    r = evv.api('GET', f"/drive/v3/files/{f['id']}", 'DRIVE_REFRESH_TOKEN', params={'alt': 'media', 'supportsAllDrives': 'true'})
    if not r.ok: return None
    open(f'{work}/own.bin', 'wb').write(r.content)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', f'{work}/own.bin', '-vn', '-ac', '1', '-ar', str(RATE), '-af', 'highpass=f=80,silenceremove=1:0:-40dB,loudnorm=I=-18', '-t', '25', f'{work}/own.wav'], check=True); return f'{work}/own.wav'
def script(at, dur, seed, used=(), sure=True):
    """[(what, kill number, text)] in the order they are said. Lines of the last videos are not taken again while others are left."""
    bank = json.load(open('voice-lines.json', encoding='utf-8')); rnd = random.Random(seed); n = len(at)
    def take(what, k=1):
        bag = [x for x in bank[what] if k or not re.search('भी|एक और', x)] or bank[what]      # "one more" makes no sense at the first kill
        left = [x for x in bag if x not in used and x not in said] or [x for x in bag if x not in said] or bag; x = rnd.choice(left); said.append(x); return x
    said, out = [], []
    for k, t in enumerate(at):
        gap = t - (at[k - 1] if k else 0)
        if k == 0 and gap > 3.2: out.append(('intro', k, take('intro')))
        if (k == 0 and gap > 5.8) or (k and gap > (6 if k % 2 == 0 else 8)): out.append(('build', k, take('build', k)))
        if k < n - 1:
            if at[k + 1] - t > 2.2: out.append(('kill', k, take('kill', k)))
        elif not sure: out.append(('end', k, take('bye')))      # the count is not certain, so it is not said
        elif 1 < n < len(COUNT): out += [('end', k, take('end')), ('short', k, 'पूरे {n} किल भाई!')]      # the short one is for when the long one has no room
        else: out.append(('kill', k, take('kill', k)))
    return [(w, k, x.replace('{n}', COUNT[n] if n < len(COUNT) else '')) for w, k, x in out], said
def place(items, at, dur):
    """Start time and speed of every line: (path, start, tempo, text, length). A line that has no room is left out."""
    out, cur, ended = [], .2, False
    for (what, k, text), path, d in items:
        t = at[k]
        if what == 'short' and ended: continue
        if what == 'intro': a, end = cur, t - .2
        elif what == 'build': a, end = max(cur + .15, t - .5 - d), t + .1
        else: a, end = max(cur + .1, t + .25), (at[k + 1] - .4 if k + 1 < len(at) else dur - .15)
        tempo = min(1.22, max(1, d / max(.1, end - a)))
        if d / tempo > end - a + .05: continue
        out.append((path, round(a, 2), round(tempo, 3), text, round(d / tempo, 2))); cur = a + d / tempo; ended = what == 'end'
    return out
def good(path, text, listen):
    """Said clearly? The words heard must be close to the words written."""
    d = seconds(path)
    if not .5 < d < len(text) / 13 * 2.2 + 1: return False
    heard = ''.join(w[2] for w in listen(path, 'hi')); f = lambda s: re.sub(r'[^\u0900-\u0963]', '', s)
    return difflib.SequenceMatcher(None, f(heard), f(text)).ratio() > .55
def seconds(path): return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path], capture_output=True, text=True, check=True).stdout)
def ready():
    if os.path.exists(PY): return
    subprocess.run([sys.executable, '-m', 'venv', ENV], check=True); pip = [PY, '-m', 'pip', 'install', '-q']
    subprocess.run(pip + ['torch==2.6.0', 'torchaudio==2.6.0', '--index-url', 'https://download.pytorch.org/whl/cpu'], check=True); subprocess.run(pip + ['chatterbox-tts==0.1.7', 'setuptools<81', 'soundfile'], check=True)
AI_VOICES = {'female_ai': 'hi-IN-SwaraNeural', 'male_ai': 'hi-IN-MadhurNeural'}
def say_ai(edit, lines, work, voice):
    """Microsoft Edge TTS. Free, needs no sample, needs the internet."""
    try: import edge_tts
    except ImportError: subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--break-system-packages', 'edge-tts'], check=True); import edge_tts
    import asyncio; d = f'{work}/voice'; os.makedirs(d, exist_ok=True); ok = {}
    async def go(text, path, rate, pitch): await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(path)
    for turn in range(2):
        todo = [i for i in range(len(lines)) if i not in ok]
        if not todo: break
        for i in todo:
            feel, pace = MOOD[lines[i][0]]
            rate = f'{int((.5 - pace) * 100):+d}%'; pitch = f'{int((feel - .5) * 30):+d}Hz'      # faster and higher at a kill
            p = f'{d}/{i}-{turn}.mp3'; q = f'{d}/{i}.wav'
            try: asyncio.run(go(lines[i][2], p, rate, pitch))
            except Exception as x: print('edge-tts:', type(x).__name__, flush=True); continue
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', p, '-af', 'silenceremove=1:0:-42dB,areverse,silenceremove=1:0:-42dB,areverse,highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,loudnorm=I=-15:TP=-1.5,aresample=48000', '-ac', '1', q], check=True)
            if good(q, lines[i][2], edit.listen): ok[i] = q
    return ok
def say(evv, edit, lines, work):
    """Makes the sound of [(what, kill number, text)]. Returns {line number: file}, only with the lines that are clear."""
    kind = evv.CFG.get('voice')
    if kind in AI_VOICES: return say_ai(edit, lines, work, AI_VOICES[kind])
    ref = sample(evv, work)
    if not ref: evv.log('voice: no sample in Drive'); return {}
    ready(); d = f'{work}/voice'; os.makedirs(d, exist_ok=True); ok = {}
    for turn in range(3):                               # an unclear line gets two more tries
        todo = [i for i in range(len(lines)) if i not in ok]
        if not todo: break
        json.dump({'ref': ref, 'lines': [(f'{d}/{i}-{turn}.wav', lines[i][2], 7 + turn * 100 + i, MOOD[lines[i][0]]) for i in todo]}, open(f'{d}/job.json', 'w', encoding='utf-8'))
        r = subprocess.run([PY, os.path.abspath(__file__), 'speak', f'{d}/job.json'], capture_output=True, text=True, timeout=2400)
        if r.returncode: evv.log('voice tool:', r.stderr.strip().splitlines()[-1][:200] if r.stderr.strip() else r.returncode); break
        for i in todo:
            p = f'{d}/{i}-{turn}.wav'; q = f'{d}/{i}.wav'
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', p, '-af', 'silenceremove=1:0:-42dB,areverse,silenceremove=1:0:-42dB,areverse,highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,loudnorm=I=-15:TP=-1.5,aresample=48000', '-ac', '1', q], check=True)
            if good(q, lines[i][2], edit.listen): ok[i] = q
    return ok
def mix(put, dur, work):
    """One track from [(file, start, tempo, text, length)], and its words with their times."""
    args, f = [], []
    for n, (p, a, tempo, _, _) in enumerate(put): args += ['-i', p]; f.append(f'[{n}:a]atempo={tempo},adelay={int(a * 1000)}:all=1[v{n}]')
    out = f'{work}/voice.wav'; subprocess.run(['ffmpeg', '-y', '-v', 'error', *args, '-filter_complex', ';'.join(f) + ';' + ''.join(f'[v{n}]' for n in range(len(put))) + f'amix=inputs={len(put)}:normalize=0:dropout_transition=0,apad,atrim=0:{dur:.3f}[a]', '-map', '[a]', '-ar', '48000', out], check=True)
    words = []
    for _, a, _, text, d_ in put:
        ws = text.split(); total = sum(len(w) + 1 for w in ws); x = a
        for w in ws: y = x + d_ * (len(w) + 1) / total; words.append((x, y, w)); x = y
    return out, words
def make(evv, edit, at, dur, seed, work, used=(), sure=True):
    """Returns (voice track, words for the captions, lines used), or None."""
    if not at: return None
    lines, said = script(at, dur, seed, used, sure); ok = say(evv, edit, lines, work)
    put = place([(lines[i], ok[i], seconds(ok[i])) for i in sorted(ok)], at, dur); evv.log(f'voice: {len(lines)} lines, {len(ok)} clear, {len(put)} placed')
    return (*mix(put, dur, work), said) if put else None
if __name__ == '__main__' and sys.argv[1:2] == ['speak']: speak(sys.argv[2])
