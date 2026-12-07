#!/usr/bin/env python3
"""List or delete the channel's YouTube videos (the ones App campaigns use by id).

    cpm googleads youtube list                      every upload: id, visibility, length, date, title
    cpm googleads youtube list --privacy unlisted   only unlisted ones
    cpm googleads youtube delete ID [ID ...]        dry run: shows what would be deleted
    cpm googleads youtube delete ID ... --commit    deletes them (cannot be undone)

Needs YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN with the manage scope
(`cpm googleads auth --youtube`). A video used by a live ad stops serving in that ad
when it is deleted, so check `cpm googleads app-ad show` (or the Ads UI) first.
"""
import re
import sys

import _ads
from cpmkit import creds, google

API = 'https://www.googleapis.com/youtube/v3'


def token():
    return google.token_from_refresh(creds.get('YT_CLIENT_ID'), creds.get('YT_CLIENT_SECRET'),
                                     creds.get('YT_REFRESH_TOKEN'))


def seconds(iso):
    """ISO 8601 duration (PT1M5S) to seconds."""
    m = re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', iso or '')
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def details(tok, ids):
    out = []
    for i in range(0, len(ids), 50):
        reply = google.call('GET', f'{API}/videos?part=snippet,status,contentDetails&id={",".join(ids[i:i + 50])}', tok)
        out += reply.get('items', [])
    return out


def uploads(tok):
    channel = google.call('GET', f'{API}/channels?part=contentDetails&mine=true', tok)['items'][0]
    playlist = channel['contentDetails']['relatedPlaylists']['uploads']
    ids, page = [], ''
    while True:
        reply = google.call('GET', f'{API}/playlistItems?part=contentDetails&maxResults=50&playlistId={playlist}{page}', tok)
        ids += [item['contentDetails']['videoId'] for item in reply.get('items', [])]
        if not reply.get('nextPageToken'):
            return details(tok, ids)
        page = f'&pageToken={reply["nextPageToken"]}'


def row(v):
    return (f"{v['id']}  {v['status']['privacyStatus']:<8} {seconds(v['contentDetails']['duration']):>5}s  "
            f"{v['snippet']['publishedAt'][:10]}  {v['snippet']['title']}")


def run(argv):
    p = _ads.argparse.ArgumentParser(description=__doc__.strip().splitlines()[0], epilog=__doc__,
                                     formatter_class=_ads.argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=['list', 'delete'])
    p.add_argument('ids', nargs='*', help='video ids (delete)')
    p.add_argument('--privacy', choices=['public', 'unlisted', 'private', 'all'], default='all')
    p.add_argument('--commit', action='store_true', help='really delete')
    args = p.parse_args(argv)
    tok = token()
    if args.action == 'list':
        videos = [v for v in uploads(tok) if args.privacy == 'all' or v['status']['privacyStatus'] == args.privacy]
        for v in videos:
            print(row(v))
        print(f'{len(videos)} video(s)', file=sys.stderr)
        return 0
    if not args.ids:
        raise SystemExit('Name the video ids to delete.')
    found = {v['id']: v for v in details(tok, args.ids)}
    missing = [i for i in args.ids if i not in found]
    if missing:
        raise SystemExit(f'Not found on this channel (nothing deleted): {", ".join(missing)}')
    for v in found.values():
        print(('deleting  ' if args.commit else 'would delete  ') + row(v))
    if not args.commit:
        print('Dry run. Add --commit to delete; this cannot be undone.', file=sys.stderr)
        return 0
    for i in args.ids:
        google.call('DELETE', f'{API}/videos?id={i}', tok)
    print(f'Deleted {len(args.ids)} video(s).')
    return 0


if __name__ == '__main__':
    _ads.main(run)
