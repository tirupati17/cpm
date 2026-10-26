"""Is the last production submission still waiting for Google's review?

The Play Developer API has no review status: a committed production release
reads `completed` the moment it is submitted, whether or not Google has
approved it. The only outside signal is the public store page's "Updated on"
date, which moves when an approved update goes live. So publish records the
date of every production submission, and before the next one compares it with
the page. If the page is older, the last build is still in review, and a new
upload replaces it and can restart the queue (which once cost weeks).
"""
import datetime
import json
import re
import urllib.request

from cpmkit.http import ssl_context

_UPDATED = re.compile(r'Updated on</div><div[^>]*>([A-Z][a-z]{2} \d{1,2}, \d{4})<')


def parse_updated_on(html):
    """The page's 'Updated on' date, or None when the page layout has changed."""
    match = _UPDATED.search(html or '')
    if not match:
        return None
    return datetime.datetime.strptime(match.group(1), '%b %d, %Y').date()


def public_updated_on(package, timeout=20):
    """Fetch the English store page and read its date. None on any failure."""
    url = f'https://play.google.com/store/apps/details?id={package}&hl=en&gl=US'
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl_context()) as response:
            return parse_updated_on(response.read().decode('utf-8', 'replace'))
    except Exception:
        return None


def pending(public_date, last):
    """The recorded submission still waiting, or None.

    `last` is the ledger entry {"versionCode", "versionName", "submitted"}. A page
    date on or after the submission day means an approval went live since.
    """
    if not last or public_date is None:
        return None
    submitted = datetime.date.fromisoformat(last['submitted'][:10])
    return last if public_date < submitted else None


def load_last(path):
    try:
        return json.loads(path.read_text()).get('production')
    except (OSError, ValueError):
        return None


def save_last(path, version_name, version_code, today=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    data['production'] = {'versionName': version_name, 'versionCode': version_code,
                          'submitted': (today or datetime.date.today()).isoformat()}
    path.write_text(json.dumps(data, indent=2) + '\n')
