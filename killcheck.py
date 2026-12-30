"""Counts the kills in every gaming recording and compares them with the number in its name. Uploads no video and prints no names; a sheet of badge pictures goes to Drive > EVV > Awaaz test."""
import base64, io, json, os, re, subprocess, zlib
import numpy as np
from PIL import Image, ImageDraw
import evv, edit
D = 'DRIVE_REFRESH_TOKEN'; S = 32; data = []
def crops(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', p, '-vf', f'fps=4,crop=iw*.056:ih*.115:iw*.472:ih*.125,scale={S}:{S},format=rgb24', '-f', 'rawvideo', '-'], capture_output=True).stdout
    n = len(raw) // (S * S * 3); return np.frombuffer(raw[:n * S * S * 3], np.uint8).reshape(n, S, S, 3)
def put(name, body, kind='image/png'):
    root = os.environ['DRIVE_FOLDER_ID'].strip().split('folders/')[-1].split('?')[0]; box = next(f['id'] for f in evv.children(root) if f['name'] == 'Awaaz test'); b = b'evvkills'
    evv.log('Drive', evv.api('POST', '/upload/drive/v3/files', D, params={'uploadType': 'multipart'}, headers={'Content-Type': 'multipart/related; boundary=evvkills'}, data=b'--' + b + b'\r\nContent-Type: application/json\r\n\r\n' + json.dumps({'name': name, 'parents': [box]}).encode() + b'\r\n--' + b + b'\r\nContent-Type: ' + kind.encode() + b'\r\n\r\n' + body + b'\r\n--' + b + b'--').status_code)
def flat(x): x = x.astype(np.float32).reshape(len(x), -1); x = x - x.mean(1, keepdims=True); return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-3)
keep = '/tmp/rec'; os.makedirs(keep, exist_ok=True)
for u in (x for x in evv.units() if x['kind'] == 'gaming'):
    if int(u['files'][0].get('size') or 0) < 1e6: continue
    c = edit.probe(evv.download(u))
    if not c: continue
    p = f'{keep}/{len(data)}.mp4'; os.system(f"ffmpeg -v error -nostdin -y -i '{c[0]['path']}' -an -vf fps=4,scale=1280:-2 -c:v libx264 -preset veryfast -crf 24 {p}")
    k = edit.kills(c[0]); data.append((p, re.findall(r'(\d+)\s*kill', u['name'].lower()), k, crops(c[0]['path']), c[0].get('cards', [])))
seeds = np.stack([f[min(len(f) - 1, int(t * 4) + 2)] for _, _, k, f, _ in data for t in k]); model = np.median(seeds, 0).astype(np.uint8)
for _ in range(3): s = flat(seeds) @ flat(model[None])[0]; model = np.median(seeds[s >= np.quantile(s, .3)], 0).astype(np.uint8)
print('TEMPLATE', base64.b64encode(zlib.compress(model.tobytes(), 9)).decode()); tiles = []
for n, (p, said, k, f, cards) in enumerate(data):
    s = flat(f) @ flat(model[None])[0]; line = []
    for lim in (.8, .7, .6, .5):
        ev, last = [], -9
        for i in np.where(s > lim)[0]:
            if i - last > 2: ev.append(int(i))
            last = i
        line.append(f'{lim}: {len(ev)}')
    print(n + 1, 'name', said or '-', 'old', len(k), '|', *line, '|', [(round(i / 4, 1), round(float(s[i:i + 4].max()), 2)) for i in ev], '| old', k, flush=True)
    for i in ev: tiles.append((n + 1, i / 4, float(s[i:i + 4].max()), i + int(s[i:i + 4].argmax())))
W, H, C = 200, 100, 9; sheet = Image.new('RGB', (W * C, (H + 14) * -(-len(tiles) // C))); d = ImageDraw.Draw(sheet)
for q, (n, t, s, i) in enumerate(tiles):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-ss', str(i / 4), '-i', data[n - 1][0], '-frames:v', '1', '-vf', f'crop=iw*.26:ih*.23:iw*.37:ih*.05,scale={W}:{H}', '-f', 'image2pipe', '-c:v', 'png', '-'], capture_output=True).stdout
    x, y = q % C * W, q // C * (H + 14)
    if r: sheet.paste(Image.open(io.BytesIO(r)), (x, y + 14))
    d.text((x + 3, y + 1), f'#{n}  {t:.1f}s  {s:.2f}', fill=(90, 255, 90))
o = io.BytesIO(); sheet.save(o, 'PNG'); put('kill nishaan.png', o.getvalue())
