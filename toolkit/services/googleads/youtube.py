#!/usr/bin/env python3
"""List or delete the channel's YouTube videos (the ones App campaigns use by id).

    cpm googleads youtube list                      every upload: id, visibility, length, date, title
    cpm googleads youtube list --privacy unlisted   only unlisted ones
    cpm googleads youtube delete ID [ID ...]        dry run: shows what would be deleted
    cpm googleads youtube delete ID ... --commit    deletes them (cannot be undone)
    cpm googleads youtube upload FILE --title T [--description D] [--privacy unlisted] [--commit]
                                                    uploads one video (dry run without --commit);
                                                    prints its id and watch URL

An upload costs 1,600 units of the project's 10,000-a-day YouTube quota, so about six a day;
a 403 quotaExceeded means wait until midnight Pacific. The same title already on the channel
is refused rather than uploaded twice (pass --allow-duplicate to override).

Needs YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN with the manage scope
(`cpm googleads auth --youtube`). A video used by a live ad stops serving in that ad
when it is deleted, so check `cpm googleads app-ad show` (or the Ads UI) first.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

import _ads
from cpmkit import creds, google
from cpmkit.http import ssl_context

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


def upload(tok, path, title, description, privacy):
    """Resumable upload in one PUT. Returns the new video id."""
    size = os.path.getsize(path)
    meta = {'snippet': {'title': title, 'description': description, 'categoryId': '22'},
            'status': {'privacyStatus': privacy, 'selfDeclaredMadeForKids': False}}
    start = urllib.request.Request(
        'https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
        data=json.dumps(meta).encode(), method='POST',
        headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8',
                 'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)})
    try:
        with urllib.request.urlopen(start, timeout=60, context=ssl_context()) as r:
            session = r.headers['Location']
    except urllib.error.HTTPError as err:
        raise SystemExit(f'YouTube refused the upload: {err.code} {err.read().decode(errors="replace")[:400]}') from None
    with open(path, 'rb') as f:
        put = urllib.request.Request(session, data=f.read(), method='PUT',
                                     headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'video/mp4'})
    try:
        with urllib.request.urlopen(put, timeout=600, context=ssl_context()) as r:
            return json.loads(r.read())['id']
    except urllib.error.HTTPError as err:
        raise SystemExit(f'Upload failed: {err.code} {err.read().decode(errors="replace")[:400]}') from None


def row(v):
    return (f"{v['id']}  {v['status']['privacyStatus']:<8} {seconds(v['contentDetails']['duration']):>5}s  "
            f"{v['snippet']['publishedAt'][:10]}  {v['snippet']['title']}")


def run(argv):
    p = _ads.argparse.ArgumentParser(description=__doc__.strip().splitlines()[0], epilog=__doc__,
                                     formatter_class=_ads.argparse.RawDescriptionHelpFormatter)
    p.add_argument('action', choices=['list', 'delete', 'upload'])
    p.add_argument('ids', nargs='*', help='video ids (delete) or the file (upload)')
    p.add_argument('--title', help='upload: video title (at most 100 characters)')
    p.add_argument('--description', default='', help='upload: video description')
    p.add_argument('--allow-duplicate', action='store_true', help='upload even if the title is already on the channel')
    p.add_argument('--privacy', choices=['public', 'unlisted', 'private', 'all'], default='all')
    p.add_argument('--commit', action='store_true', help='really delete or upload')
    args = p.parse_args(argv)
    tok = token()
    if args.action == 'list':
        videos = [v for v in uploads(tok) if args.privacy == 'all' or v['status']['privacyStatus'] == args.privacy]
        for v in videos:
            print(row(v))
        print(f'{len(videos)} video(s)', file=sys.stderr)
        return 0
    if args.action == 'upload':
        if len(args.ids) != 1 or not os.path.isfile(args.ids[0]):
            raise SystemExit('Name one video file to upload.')
        if not args.title or len(args.title) > 100 or '<' in args.title or '>' in args.title:
            raise SystemExit('--title is required: at most 100 characters, no < or >.')
        privacy = 'unlisted' if args.privacy == 'all' else args.privacy
        same = [v for v in uploads(tok) if v['snippet']['title'] == args.title]
        if same and not args.allow_duplicate:
            print(row(same[0]))
            raise SystemExit(f'Already on the channel: https://youtu.be/{same[0]["id"]} (nothing uploaded).')
        mb = os.path.getsize(args.ids[0]) / 1e6
        print(f'{"uploading" if args.commit else "would upload"}  {args.ids[0]} ({mb:.1f} MB) as {privacy}: {args.title}')
        if not args.commit:
            print('Dry run. Add --commit to upload (1,600 quota units).', file=sys.stderr)
            return 0
        vid = upload(tok, args.ids[0], args.title, args.description, privacy)
        print(f'{vid}  https://youtu.be/{vid}  https://www.youtube.com/watch?v={vid}')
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
