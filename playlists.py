"""Puts every public video of the channel into the playlists that fit it (rules: playlists.json) and makes a playlist once enough videos need it.
It only adds. What was added once is noted in playlists-done.json, so a video that the owner takes out stays out."""
import json, re
import sheet
Y, DONE = 'YT_REFRESH_TOKEN', 'playlists-done.json'
def fits(rule, v):
    t = v['snippet']['title'].lower()
    if rule.get('not') and re.search(rule['not'], t): return False
    if rule.get('shorts'): return short(v)
    return bool(rule.get('words') and re.search(rule['words'], t)) or bool(rule.get('gaming') and v['snippet'].get('categoryId') == '20')
def short(v):
    r = sheet.row(v, [], {}); m, s = r[8].split(':')
    return r[3] == 'Short' and 0 < int(m) * 60 + int(s) <= 180
def pages(api, path, **p):
    out, page = [], None
    while True:
        r = sheet.ok(api('GET', '/youtube/v3/' + path, Y, params={'maxResults': 50, 'pageToken': page, **p})); out += r.get('items', []); page = r.get('nextPageToken')
        if not page: return out
def sync(api, log, most=40):
    rules = json.load(open('playlists.json', encoding='utf-8'))['rules']
    try: done = json.load(open(DONE, encoding='utf-8'))
    except FileNotFoundError: done = {}
    vs = [v for v in sheet.videos(api) if v['status']['privacyStatus'] == 'public']; vs.sort(key=lambda v: v['snippet']['publishedAt']); mine = None; n = 0
    try:
        for r in rules:
            want = [v['id'] for v in vs if fits(r, v)]; d = done.setdefault(r['name'], {'id': r.get('id', ''), 'videos': []}); new = [x for x in want if x not in d['videos']]
            if not new or n >= most: continue
            if not d['id']:
                if len(want) < r.get('min', 3): continue
                if mine is None: mine = {p['snippet']['title'].strip().lower(): p['id'] for p in pages(api, 'playlists', part='snippet', mine='true')}
                d['id'] = mine.get(r['name'].strip().lower(), '')
                if not d['id']:
                    d['id'] = sheet.ok(api('POST', '/youtube/v3/playlists', Y, params={'part': 'snippet,status'}, json={'snippet': {'title': r['name'], 'description': r.get('about', ''), 'defaultLanguage': 'hi'}, 'status': {'privacyStatus': 'public'}}))['id']; log('playlist made:', r['name'])
            q = api('GET', '/youtube/v3/playlistItems', Y, params={'part': 'id', 'playlistId': d['id'], 'maxResults': 1})
            if q.status_code == 404:
                if r['name'] in done and not d['videos'] and not r.get('id'): log('playlist not ready yet:', r['name'])      # a new one can take a moment
                else: d['gone'] = True; d['videos'] = sorted(set(d['videos']) | set(want)); log('playlist deleted by the owner, left alone:', r['name'])
                continue
            have = {x['contentDetails']['videoId'] for x in pages(api, 'playlistItems', part='contentDetails', playlistId=d['id'])}
            for x in new:
                if x not in have:
                    if n >= most: break
                    a = api('POST', '/youtube/v3/playlistItems', Y, params={'part': 'snippet'}, json={'snippet': {'playlistId': d['id'], 'resourceId': {'kind': 'youtube#video', 'videoId': x}}})
                    if a.status_code in (403, 429): log('playlists: aaj ki YouTube limit, agla run'); return n
                    n += 1
                    if not a.ok: log('playlist: video not added', a.status_code); continue
                d['videos'].append(x)
    finally: json.dump({k: d for k, d in done.items() if d['id'] or d['videos']}, open(DONE, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    return n
