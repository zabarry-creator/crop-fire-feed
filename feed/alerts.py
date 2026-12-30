"""Phone alerts for chosen districts, sent through Firebase to everyone who follows a district. No list of people is read or kept.

  python feed/alerts.py plan site/ previous-state.json messages.json    decides what to send and writes site/alerts.json (the memory of what was sent)
  python feed/alerts.py send messages.json
The two steps are apart so that the memory is saved first. If something breaks in between, an alert is missed, not repeated every hour."""
import json, sys, time
from collections import Counter
from pathlib import Path
import cloud

NEW_FIRES, BAD_AIR = 3, 200                  # farmland detections since the last alert; index above this is "very unhealthy"
DAY_H, EVENING_H = (7, 22), 17               # Pakistan time: no alerts at night, the air forecast goes out from 5 pm
TEXT = {
    'en': {'fire': ('{0}: new farm fires seen', 'Satellites picked up {1} new hot spots on farmland. They can be several hours old. Not for emergencies.'),
           'air': ('{0}: very unhealthy air expected tomorrow', 'Forecast air quality index {1}. A forecast can be wrong.')},
    'ur': {'fire': ('{0}: زرعی زمین پر نئی آگ', 'سیٹلائٹ نے زرعی زمین پر {1} نئے گرم مقامات دیکھے۔ یہ کئی گھنٹے پرانے ہو سکتے ہیں۔ ہنگامی استعمال کے لیے نہیں۔'),
           'air': ('{0}: کل ہوا بہت مضرِ صحت ہونے کا امکان', 'ہوا کے معیار کا متوقع اشاریہ {1}۔ پیش گوئی غلط بھی ہو سکتی ہے۔')}}


def plan(fires, forecast, places, state, now):
    """Returns (messages, new state). state: {region: {fire: minute of the newest detection told, sent: time, air: day told}}"""
    local = now / 3600 + 5
    hour, today = local % 24, int(local // 24)
    state, out = {r: dict(s) for r, s in state.items()}, []
    if not DAY_H[0] <= hour < DAY_H[1]: return out, state
    newest = {}
    for f in fires:
        if f[5] == 1: newest[f[2]] = max(newest.get(f[2], 0), f[3])
    fresh = Counter()
    for f in fires:
        s = state.get(str(f[2]), {})
        if f[5] == 1 and f[3] > max(s.get('fire', 0), now / 60 - 1440): fresh[f[2]] += 1
    for r, n in fresh.items():
        s = state.setdefault(str(r), {})
        if str(r) in places and n >= NEW_FIRES and now - s.get('sent', 0) > 20 * 3600:
            out.append(('fire', r, n)); s.update(fire=newest[r], sent=int(now))
    day = next((d for d in (forecast or {}).get('days', []) if d['day'] == today + 1), None)
    if day and hour >= EVENING_H:
        g = forecast
        for r, p in places.items():
            y, x = round((p['at'][0] - g['south']) / g['step']), round((p['at'][1] - g['west']) / g['step'])
            if not (0 <= y < g['rows'] and 0 <= x < g['cols']): continue
            aqi, s = day['aqi'][y * g['cols'] + x], state.setdefault(r, {})
            if aqi > BAD_AIR and s.get('air') != today + 1: out.append(('air', int(r), aqi)); s['air'] = today + 1
    return out, {r: s for r, s in state.items() if s}


def message(kind, r, value, lang, places):
    p = places[str(r)]
    title, body = (t.replace('{0}', p['ur'] if lang == 'ur' else p['n']).replace('{1}', '500+' if kind == 'air' and value >= 500 else str(value)) for t in TEXT[lang][kind])
    return {'topic': f'{kind}_{r}_{lang}', 'notification': {'title': title, 'body': body}, 'data': {'region': str(r), 'kind': kind},
            'android': {'ttl': '21600s', 'collapse_key': f'{kind}_{r}', 'notification': {'channel_id': 'districts'}}, 'apns': {'headers': {'apns-collapse-id': f'{kind}_{r}'}}}


if __name__ == '__main__':
    places = json.loads((Path(__file__).parent / 'places.json').read_text())
    if sys.argv[1] == 'plan':
        site, before, out = map(Path, sys.argv[2:5])
        forecast = json.loads((site / 'forecast.json').read_text()) if (site / 'forecast.json').exists() else None
        todo, state = plan(json.loads((site / 'fires.json').read_text())['fires'], forecast, places, json.loads(before.read_text()), time.time())
        (site / 'alerts.json').write_text(json.dumps(state, separators=(',', ':')))
        out.write_text(json.dumps([message(k, r, v, l, places) for k, r, v in todo for l in TEXT], ensure_ascii=False))
        print(len(todo), 'alerts planned')
    else:
        bad = 0
        for m in json.loads(Path(sys.argv[2]).read_text()):
            try: cloud.call(f'https://fcm.googleapis.com/v1/projects/{cloud.project()}/messages:send', {'message': m})
            except Exception as e: bad += 1; print('Not sent:', m['topic'], type(e).__name__, file=sys.stderr)
        sys.exit(1 if bad else 0)
