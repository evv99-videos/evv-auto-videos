"""Once: takes the channel intro (the card with the orange frame) out of the vlog in Drive > EVV > Awaaz test and saves it as "EVV Intro.mp4" in Drive > EVV."""
import json, os, subprocess
import numpy as np
import evv
D = 'DRIVE_REFRESH_TOKEN'; root = os.environ['DRIVE_FOLDER_ID'].strip().split('folders/')[-1].split('?')[0]; top = evv.children(root); box = next(f['id'] for f in top if f['name'] == 'Awaaz test')
f = next(f for f in evv.children(box) if f['mimeType'].startswith('video/')); open('v.mp4', 'wb').write(evv.api('GET', f"/drive/v3/files/{f['id']}", D, params={'alt': 'media', 'supportsAllDrives': 'true'}).content)
fps = 25; raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', '12', '-t', '10', '-i', 'v.mp4', '-vf', f'fps={fps},crop=iw:ih*.02:0:ih*.005,scale=32:1,format=rgb24', '-f', 'rawvideo', '-'], capture_output=True, check=True).stdout
x = np.frombuffer(raw, np.uint8).reshape(-1, 32, 3).astype(int); edge = np.median(x, 1); on = np.where((edge[:, 0] > 190) & (edge[:, 1] > 60) & (edge[:, 1] < 130) & (edge[:, 2] < 90))[0]
a, b = 12 + on[0] / fps, 12 + (on[-1] + 1) / fps; print('intro', round(a, 2), 'to', round(b, 2), 'frames', len(on)); assert 3 < b - a < 8 and len(on) > .9 * (on[-1] - on[0])
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{a + .04:.2f}', '-to', f'{b - .04:.2f}', '-i', 'v.mp4', '-af', f'afade=t=in:d=0.05,afade=t=out:st={b - a - .4:.2f}:d=0.3', '-vf', 'scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '48000', '-ac', '2', 'intro.mp4'], check=True)
def put(path, name, folder, kind):
    old = next((g['id'] for g in evv.children(folder) if g['name'] == name), None); q = b'evvintro'; meta = {'name': name} if old else {'name': name, 'parents': [folder]}
    print(name, evv.api('PATCH' if old else 'POST', '/upload/drive/v3/files' + (f'/{old}' if old else ''), D, params={'uploadType': 'multipart'}, headers={'Content-Type': 'multipart/related; boundary=evvintro'}, data=b'--' + q + b'\r\nContent-Type: application/json\r\n\r\n' + json.dumps(meta).encode() + b'\r\n--' + q + b'\r\nContent-Type: ' + kind + b'\r\n\r\n' + open(path, 'rb').read() + b'\r\n--' + q + b'--').status_code)
put('intro.mp4', 'EVV Intro.mp4', root, b'video/mp4')
