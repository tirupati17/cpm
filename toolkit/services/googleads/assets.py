#!/usr/bin/env python3
"""Upload image assets and add YouTube video assets (dry run unless --commit).

  cpm googleads assets kit/google/*.png --prefix "ios-kit-2612 "
  cpm googleads assets --youtube dQw4w9WgXcQ --youtube abcdefghijk --prefix "ios-kit-2612 "
  cpm googleads assets kit/google/*.png --youtube ID --commit --out kit/ads-assets.json

Images are checked before Google is called against the App campaign rules: JPG or PNG,
at most 5 MB, a ratio of 1:1, 1.91:1 or 4:5 at or above the minimum size
(200x200, 600x314, 320x400). Videos must already be on YouTube (unlisted is fine);
pass the 11-character id. --out writes {"images": [...], "videos": [...]} with the
new resource names, which `cpm googleads app-ad set --assets` reads.
Assets are account-level and do nothing until an ad uses them.
"""
import base64
import json
import re
import struct
from pathlib import Path

import _ads

MAX_BYTES = 5 * 1024 * 1024
RATIOS = {'1:1': (1.0, (200, 200)), '1.91:1': (1.91, (600, 314)), '4:5': (0.8, (320, 400))}


def image_size(data):
    """(width, height) of a PNG or JPEG from its header, without an imaging library."""
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', data[16:24])
    if data[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack('>HH', data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    raise ValueError('not a PNG or JPEG')


def check_image(path):
    """Returns (ratio name, data) or raises SystemExit with the rule that failed."""
    data = Path(path).read_bytes()
    if len(data) > MAX_BYTES:
        raise SystemExit(f'{path}: {len(data) / 1048576:.1f} MB, over the 5 MB limit.')
    try:
        w, h = image_size(data)
    except ValueError:
        raise SystemExit(f'{path}: App campaigns take JPG or PNG only.') from None
    for name, (ratio, (mw, mh)) in RATIOS.items():
        if abs(w / h - ratio) / ratio <= 0.01:
            if w < mw or h < mh:
                raise SystemExit(f'{path}: {w}x{h} is below the {name} minimum of {mw}x{mh}.')
            return name, data
    raise SystemExit(f'{path}: {w}x{h} is not 1:1, 1.91:1 or 4:5.')


def youtube_id(text):
    match = re.search(r'(?:v=|youtu\.be/|shorts/)?([A-Za-z0-9_-]{11})$', text.strip())
    if not match:
        raise SystemExit(f'{text!r} is not a YouTube video id (11 characters) or link.')
    return match.group(1)


def operations(images, videos, prefix):
    ops, labels = [], []
    for path in images:
        ratio, data = check_image(path)
        name = f'{prefix}{Path(path).stem}'
        ops.append({'create': {'name': name, 'type': 'IMAGE',
                               'imageAsset': {'data': base64.b64encode(data).decode()}}})
        labels.append(('image', name, f'{ratio}, {len(data) // 1024} KB'))
    for vid in videos:
        vid = youtube_id(vid)
        name = f'{prefix}youtube {vid}'
        ops.append({'create': {'name': name, 'type': 'YOUTUBE_VIDEO',
                               'youtubeVideoAsset': {'youtubeVideoId': vid}}})
        labels.append(('video', name, f'https://youtu.be/{vid}'))
    return ops, labels


def run(argv, client=None):
    p = _ads.parser(__doc__)
    p.add_argument('images', nargs='*', help='PNG or JPEG files')
    p.add_argument('--youtube', action='append', default=[], help='YouTube video id or link (repeatable)')
    p.add_argument('--prefix', default='', help='asset name prefix, e.g. "ios-kit-2612 "')
    p.add_argument('--out', help='write the created resource names to this JSON file (with --commit)')
    _ads.write_args(p)
    args = p.parse_args(argv)
    ops, labels = operations(args.images, args.youtube, args.prefix)
    if not ops:
        raise SystemExit('Nothing to upload: give image files and/or --youtube ids.')
    for kind, name, note in labels:
        print(f'  {kind:5}  {name}  ({note})')
    client = client or _ads.Client(args.customer)
    if not args.commit:
        if not args.no_validate:
            client.mutate('assets', ops, validate_only=True)
            print(f'Dry run: Google validated {len(ops)} assets (validateOnly). Nothing was uploaded.')
        else:
            print('Dry run: nothing was sent.')
        print('Re-run with --commit to upload them.')
        return 0
    reply = client.mutate('assets', ops, validate_only=False)
    names = [r.get('resourceName', '') for r in reply.get('results') or []]
    result = {'images': [n for n, (k, _, _) in zip(names, labels) if k == 'image'],
              'videos': [n for n, (k, _, _) in zip(names, labels) if k == 'video']}
    for name, (_, label, _) in zip(names, labels):
        print(f'{label}: {name}')
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1) + '\n')
        print(f'Wrote {args.out}')
    return 0


if __name__ == '__main__':
    _ads.main(run)
