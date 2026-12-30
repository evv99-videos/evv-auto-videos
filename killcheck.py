"""Counts the kills in every gaming recording and compares them with the number in its name. Uploads nothing; prints no names."""
import re, evv, edit
for n, u in enumerate(x for x in evv.units() if x['kind'] == 'gaming'):
    clips = edit.probe(evv.download(u)); found = [edit.kills(c) for c in clips]
    print(n + 1, 'name says', re.findall(r'(\d+)\s*kill', u['name'].lower()) or '-', '| found', sum(map(len, found)), '| length', [round(c['dur']) for c in clips], '| at', found, '| cards', [[(round(a), round(b)) for a, b in c.get('cards', [])] for c in clips], flush=True)
