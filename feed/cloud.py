"""Talks to the app's Firebase project. Needs FIREBASE_KEY (the project's service account file, kept as a GitHub secret)."""
import json, os, urllib.request
from datetime import datetime, timezone

KEY, TEST = os.environ.get('FIREBASE_KEY', ''), os.environ.get('FIRESTORE_EMULATOR_HOST')
ready = bool(KEY or TEST)
_token = None


def project():
    return 'demo-crop' if TEST else json.loads(KEY)['project_id']


def token():
    global _token
    if TEST: return 'owner'
    if not _token or not _token.valid:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
        _token = service_account.Credentials.from_service_account_info(json.loads(KEY), scopes=['https://www.googleapis.com/auth/datastore', 'https://www.googleapis.com/auth/firebase.messaging'])
        _token.refresh(Request())
    return _token.token


def call(url, body=None):
    r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {'authorization': f'Bearer {token()}', 'content-type': 'application/json'})
    with urllib.request.urlopen(r, timeout=60) as a:
        return json.load(a)


def root():
    return f'{"http://" + TEST if TEST else "https://firestore.googleapis.com"}/v1/projects/{project()}/databases/(default)/documents'


def plain(v):
    kind, x = next(iter(v.items()))
    if kind == 'integerValue': return int(x)
    if kind == 'timestampValue': return datetime.fromisoformat(x[:19] + '+00:00').timestamp()
    if kind == 'mapValue': return {k: plain(y) for k, y in x.get('fields', {}).items()}
    return x


def stamp(sec):
    return {'timestampValue': datetime.fromtimestamp(sec, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}


def query(kind, op, sec, limit=5000):
    """Documents of one kind whose `at` is after or before a time: [(full name, fields)], oldest first."""
    q = {'from': [{'collectionId': kind}], 'where': {'fieldFilter': {'field': {'fieldPath': 'at'}, 'op': op, 'value': stamp(sec)}}, 'orderBy': [{'field': {'fieldPath': 'at'}}], 'limit': limit}
    return [(d['document']['name'], {k: plain(v) for k, v in d['document'].get('fields', {}).items()}) for d in call(root() + ':runQuery', {'structuredQuery': q}) if 'document' in d]


def commit(writes):
    for i in range(0, len(writes), 400):
        call(root() + ':commit', {'writes': writes[i:i + 400]})
