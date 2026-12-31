"""Looks in the vlogs for the stretches where only the owner speaks (compared with his own sample "Meri Awaaz") and makes test lines from the best ones.
Everything goes to Drive > EVV > Awaaz test. Nothing that is said is printed: this repo and its logs are public."""
import json, os, re, subprocess
import librosa, numpy as np, soundfile as sf, torch
import evv, edit, voice
D = 'DRIVE_REFRESH_TOKEN'; load = torch.load; torch.load = lambda *a, **k: load(*a, **{**k, 'map_location': 'cpu'})
root = os.environ['DRIVE_FOLDER_ID'].strip().split('folders/')[-1].split('?')[0]; top = evv.children(root); os.makedirs('pick', exist_ok=True)
box = next(f['id'] for f in top if f['name'] == 'Awaaz test'); old = evv.children(box)
def put(path, name):
    b = b'evvpick'; body = open(path, 'rb').read(); have = next((f['id'] for f in old if f['name'] == name), None); meta = {'name': name} if have else {'name': name, 'parents': [box]}
    r = evv.api('PATCH' if have else 'POST', '/upload/drive/v3/files' + (f'/{have}' if have else ''), D, params={'uploadType': 'multipart'}, headers={'Content-Type': 'multipart/related; boundary=evvpick'},
                data=b'--' + b + b'\r\nContent-Type: application/json\r\n\r\n' + json.dumps(meta).encode() + b'\r\n--' + b + b'\r\nContent-Type: audio/mpeg\r\n\r\n' + body + b'\r\n--' + b + b'--'); evv.log('Drive', r.status_code)
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
m = ChatterboxMultilingualTTS.from_pretrained(device=torch.device('cpu'))
def who(w): e = np.asarray(m.ve.embeds_from_wavs([w], sample_rate=16000)).mean(0); return e / np.linalg.norm(e)
own = voice.sample(evv, 'pick'); me = who(librosa.load(own, sr=16000)[0]); found = []
films = [f for f in old if f['mimeType'].startswith('video/')] or [f for d in top if d['name'].lower() == 'vlogs' for f in evv.children(d['id']) if f['mimeType'].startswith('video/')]
for n, f in enumerate(films):
    r = evv.api('GET', f"/drive/v3/files/{f['id']}", D, params={'alt': 'media', 'supportsAllDrives': 'true'}); open('pick/v.bin', 'wb').write(r.content); p = f'pick/{n}.wav'
    if subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', 'pick/v.bin', '-vn', '-ac', '1', '-ar', '24000', p]).returncode: continue
    w = librosa.load(p, sr=16000)[0]; words = edit.listen(p, 'hi'); runs = []
    for a, b, _ in words:                                   # talk without a long pause, in pieces of 6 to 12 seconds
        if runs and a - runs[-1][1] < .8 and b - runs[-1][0] < 12: runs[-1][1] = b; runs[-1][2] += 1
        else: runs.append([a, b, 1])
    evv.log(f'film {n + 1}: {len(w) / 16000:.0f} s, {len(words)} words, {len(runs)} stretches')
    for a, b, k in runs:
        if b - a < 5 or k / (b - a) < 1.6: continue
        x = w[int(a * 16000):int(b * 16000)]; parts = [who(x[i:i + 32000]) for i in range(0, max(1, len(x) - 31999), 16000)]; like = [float(q @ me) for q in parts]
        e = librosa.feature.rms(y=x, frame_length=800, hop_length=400)[0]; clean = 20 * np.log10(np.percentile(e, 90) / (np.percentile(e, 8) + 1e-5)); f0 = librosa.yin(x, fmin=75, fmax=420, sr=16000); f0 = f0[(f0 > 80) & (f0 < 400)]
        found.append({'film': n, 'a': a, 'b': b, 'like': float(np.median(like)), 'worst': min(like), 'clean': float(clean), 'life': float(np.std(12 * np.log2(f0 / np.median(f0)))) if len(f0) > 20 else 0})
for x in sorted(found, key=lambda x: -x['like'])[:25]: evv.log({k: round(v, 2) for k, v in x.items()})
best = sorted([x for x in found if x['like'] > .65 and x['worst'] > .55 and x['clean'] > 14], key=lambda x: -(x['like'] * 2 + min(x['clean'], 30) / 30 + min(x['life'], 5) / 5)); best = [x for i, x in enumerate(best) if x['film'] not in [y['film'] for y in best[:i]]][:3]; evv.log('good stretches:', len(best))
for i, x in enumerate(best, 1):
    ref = f'pick/ref{i}.wav'; subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', str(max(0, x['a'] - .1)), '-to', str(x['b'] + .15), '-i', f"pick/{x['film']}.wav", '-af', 'highpass=f=80,afftdn=nr=10:nf=-35,loudnorm=I=-18', '-ar', '24000', ref], check=True)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', ref, f'pick/ref{i}.mp3'], check=True); put(f'pick/ref{i}.mp3', f'Vlog {i} - asli awaaz.mp3'); out = []; m.prepare_conditionals(ref, exaggeration=.6); torch.manual_seed(7)
    for what, text in (('intro', 'अरे भाई, मैं तो आराम से जा रहा था यार।'), ('build', 'और तभी, सामने से एनिमी आ गया!'), ('kill', 'और मैंने, वहीं टपका दिया!'), ('build', 'अरे यार, ये कहां से आ गया?'), ('kill', 'गया! ये भी गया!'), ('end', 'अरे भाई, छह किल हो गए! कैसा लगा, कमेंट में बताना!')):
        feel, pace = voice.MOOD[what]; q = m.generate(text, language_id='hi', exaggeration=feel, cfg_weight=pace, temperature=.85).squeeze().cpu().numpy(); t = np.where(abs(q) > .015)[0]; q = q[max(0, t[0] - 800):t[-1] + 2400] if len(t) else q; out += [q / max(abs(q).max(), .01) * .8, np.zeros(int(.25 * m.sr))]
    sf.write('pick/t.wav', np.concatenate(out), m.sr); subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', 'pick/t.wav', '-af', 'highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,loudnorm=I=-15:TP=-1.5', '-ar', '44100', 'pick/t.mp3'], check=True); put('pick/t.mp3', f'Vlog {i} - gaming awaaz.mp3')
