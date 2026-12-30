"""Counts the kills in every gaming recording and compares them with the number in its name. Uploads nothing; prints no names."""
import re, evv, edit
for n, u in enumerate(x for x in evv.units() if x['kind'] == 'gaming'):
    if int(u['files'][0].get('size') or 0) < 1e6 or n + 1 not in (1, 11, 12, 15, 16, 17): continue
    clips = edit.probe(evv.download(u))
    for c in clips: k = edit.kills(c); print(n + 1, 'name says', re.findall(r'(\d+)\s*kill', u['name'].lower()) or '-', '| found', len(k), '| at', k, '| left out', [x[0] for x in edit.SEEN if x[0] not in k], '| alike', [max([y for y in x[3] if y and y < 1], default=0) for x in edit.SEEN], '| sky', edit.SKY, flush=True)
