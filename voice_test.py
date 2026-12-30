"""Voice samples for the owner to listen to. They go to Drive > EVV > Awaaz test, never into this public repo."""
import json, os, subprocess
import numpy as np, soundfile as sf, torch
import evv
D = 'DRIVE_REFRESH_TOKEN'; load = torch.load
torch.load = lambda *a, **k: load(*a, **{**k, 'map_location': 'cpu'})
LINES = [('अरे भाई, मैं तो आराम से जा रहा था।', .25), ('तभी सामने से एनिमी आ गया!', .15), ('मैंने बोला, रुक बेटा, और वहीं टपका दिया!', .4), ('अभी सांस भी नहीं ली थी, कि दूसरा भी आ गया!', .15), ('उसको भी सीधा लॉबी भेज दिया, हा हा!', .35), ('छह किल हो गए भाई! कैसा लगा, कमेंट में बताना।', .2)]
root = os.environ['DRIVE_FOLDER_ID'].strip().split('folders/')[-1].split('?')[0]; files = evv.children(root)
def own_voice():
    f = next((f for f in files if ('awaaz' in f['name'].lower() or 'voice' in f['name'].lower()) and f['mimeType'].split('/')[0] in ('audio', 'video')), None)
    if not f: return None
    r = evv.api('GET', f"/drive/v3/files/{f['id']}", D, params={'alt': 'media', 'supportsAllDrives': 'true'}); open('own.bin', 'wb').write(r.content)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', 'own.bin', '-vn', '-ac', '1', '-ar', '24000', '-af', 'highpass=f=80,silenceremove=1:0:-40dB,loudnorm=I=-18', '-t', '25', 'own.wav'], check=True); return 'own.wav'
def say(m, ref, ex, cfg, name):
    out = []
    for text, gap in LINES:
        a = m.generate(text, language_id='hi', **({'audio_prompt_path': ref} if ref else {}), exaggeration=ex, cfg_weight=cfg, temperature=.8).squeeze().cpu().numpy()
        i = np.where(abs(a) > .015)[0]; a = a[max(0, i[0] - 800):i[-1] + 2400] if len(i) else a; out += [a / max(abs(a).max(), .01) * .8, np.zeros(int(gap * m.sr))]
    sf.write('t.wav', np.concatenate(out), m.sr); subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', 't.wav', '-af', 'highpass=f=80,acompressor=threshold=-18dB:ratio=3:attack=5:release=80,loudnorm=I=-15:TP=-1.5', '-ar', '44100', name], check=True); put(name)
    evv.log(name, round(sum(map(len, out)) / m.sr, 1), 's')
def put(name):
    global box
    if not box: box = evv.api('POST', '/drive/v3/files', D, params={'fields': 'id'}, json={'name': 'Awaaz test', 'mimeType': evv.FOLDER, 'parents': [root]}).json()['id']
    b = 'evvvoice'; meta = json.dumps({'name': name, 'parents': [box]}).encode()
    body = b'--' + b.encode() + b'\r\nContent-Type: application/json\r\n\r\n' + meta + b'\r\n--' + b.encode() + b'\r\nContent-Type: audio/mpeg\r\n\r\n' + open(name, 'rb').read() + b'\r\n--' + b.encode() + b'--'
    r = evv.api('POST', '/upload/drive/v3/files', D, params={'uploadType': 'multipart'}, data=body, headers={'Content-Type': f'multipart/related; boundary={b}'}); evv.log('Drive', r.status_code)
box = next((f['id'] for f in files if f['name'] == 'Awaaz test' and f['mimeType'] == evv.FOLDER), None)
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
m = ChatterboxMultilingualTTS.from_pretrained(device=torch.device('cpu')); own = own_voice(); torch.manual_seed(7)
if own: say(m, own, .6, .4, 'Aapki awaaz A.mp3'); say(m, own, .85, .3, 'Aapki awaaz B - zyada josh.mp3')
else:
    say(m, None, .7, .35, 'Awaaz 5.mp3')
    if os.path.exists('ref.wav'): say(m, 'ref.wav', .8, .3, 'Awaaz 6.mp3')
