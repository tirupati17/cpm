#!/usr/bin/env python3
"""Show or change the creative of an App campaign's ad (dry run unless --commit).

  cpm googleads app-ad show "iOS Tier-1"
  cpm googleads app-ad set "iOS Tier-1" --assets kit/ads-assets.json --add
  cpm googleads app-ad set "iOS Tier-1" --headline "Your feelings, as a sky" --headline "..." \\
      --description "..." --image customers/1/assets/2 --video customers/1/assets/3 --commit

An App campaign has one ad per ad group and it can't be paused or removed; its
creative is replaced in place (AdService, update_mask app_ad.*). Only the lists you
pass are changed. --add keeps what is there and appends; without it a passed list
replaces the current one. Checked before Google is called: 2 to 5 headlines of up
to 30 characters, 1 to 5 descriptions of up to 90, up to 20 images and 20 videos.
--ad-group picks one ad group when the campaign has several.
"""
import json
from pathlib import Path

import _ads

LIMITS = {'headlines': (2, 5, 30), 'descriptions': (1, 5, 90), 'images': (0, 20, None), 'youtube_videos': (0, 20, None)}
FIELDS = ('ad_group.name, ad_group.id, ad_group_ad.ad.id, ad_group_ad.ad.resource_name, '
          'ad_group_ad.ad.app_ad.headlines, ad_group_ad.ad.app_ad.descriptions, '
          'ad_group_ad.ad.app_ad.images, ad_group_ad.ad.app_ad.youtube_videos')


def app_ads(client, campaign_id, ad_group=None):
    where = f'campaign.id = {campaign_id} AND ad_group_ad.status != \'REMOVED\''
    if ad_group:
        where += f' AND ad_group.name = {_ads.quote(ad_group)}'
    return client.search(f'SELECT {FIELDS} FROM ad_group_ad WHERE {where}')


def current(row):
    app = _ads.pick(row, 'ad_group_ad.ad.app_ad') or {}
    return {'headlines': [h.get('text', '') for h in app.get('headlines') or []],
            'descriptions': [d.get('text', '') for d in app.get('descriptions') or []],
            'images': [i.get('asset', '') for i in app.get('images') or []],
            'youtube_videos': [v.get('asset', '') for v in app.get('youtubeVideos') or []]}


def check(lists):
    problems = []
    for field, values in lists.items():
        low, high, chars = LIMITS[field]
        if not low <= len(values) <= high:
            problems.append(f'{field}: {len(values)}, needs {low} to {high}')
        if len(set(values)) != len(values):
            problems.append(f'{field}: duplicates')
        for v in values:
            if chars and len(v) > chars:
                problems.append(f'{field}: "{v}" is {len(v)} characters, max {chars}')
    if problems:
        raise SystemExit('Not sent:\n  ' + '\n  '.join(problems))


def body(lists):
    app = {}
    for field, values in lists.items():
        key = _ads.camel(field)
        app[key] = [{'text': v} for v in values] if field in ('headlines', 'descriptions') else [{'asset': v} for v in values]
    return app


def show(client, args):
    campaign = _ads.find_campaign(client, args.campaign)
    rows = app_ads(client, _ads.pick(campaign, 'campaign.id'), args.ad_group)
    if not rows:
        raise SystemExit('No ads in that campaign (or ad group).')
    for row in rows:
        print(f'{_ads.pick(row, "ad_group.name")}  ad {_ads.pick(row, "ad_group_ad.ad.id")}')
        for field, values in current(row).items():
            print(f'  {field} ({len(values)})')
            for v in values:
                print(f'    {v}')
    return 0


def set_(client, args):
    wanted = {}
    if args.assets:
        made = json.loads(Path(args.assets).read_text())
        args.image = (made.get('images') or []) + args.image
        args.video = (made.get('videos') or []) + args.video
    for field, given in (('headlines', args.headline), ('descriptions', args.description),
                         ('images', args.image), ('youtube_videos', args.video)):
        if given:
            wanted[field] = given
    if not wanted:
        raise SystemExit('Nothing to change: pass --headline, --description, --image, --video or --assets.')
    campaign = _ads.find_campaign(client, args.campaign)
    rows = app_ads(client, _ads.pick(campaign, 'campaign.id'), args.ad_group)
    if len(rows) != 1:
        groups = ', '.join(_ads.pick(r, 'ad_group.name') for r in rows) or 'none'
        raise SystemExit(f'{len(rows)} ads found ({groups}). Pick one with --ad-group.')
    row = rows[0]
    now = current(row)
    lists = {}
    for field, values in wanted.items():
        merged = now[field] + [v for v in values if v not in now[field]] if args.add else values
        lists[field] = merged
    check(lists)
    summary = [f'{_ads.pick(campaign, "campaign.name")} / {_ads.pick(row, "ad_group.name")}'
               f' ad {_ads.pick(row, "ad_group_ad.ad.id")}:']
    for field, values in lists.items():
        summary.append(f'  {field}: {len(now[field])} -> {len(values)}')
    operation = {'update': {'resourceName': _ads.pick(row, 'ad_group_ad.ad.resource_name'), 'appAd': body(lists)},
                 'updateMask': ','.join(f'app_ad.{f}' for f in lists)}
    _ads.apply(client, 'ads', operation, args, '\n'.join(summary))
    return 0


def run(argv, client=None):
    p = _ads.parser(__doc__)
    p.add_argument('action', choices=['show', 'set'])
    p.add_argument('campaign', help='campaign id or exact name')
    p.add_argument('--ad-group', help='ad group name, when the campaign has several')
    p.add_argument('--headline', action='append', default=[])
    p.add_argument('--description', action='append', default=[])
    p.add_argument('--image', action='append', default=[], help='image asset resource name')
    p.add_argument('--video', action='append', default=[], help='YouTube video asset resource name')
    p.add_argument('--assets', help='JSON written by `cpm googleads assets --out`')
    p.add_argument('--add', action='store_true', help='append to the current lists instead of replacing them')
    _ads.write_args(p)
    args = p.parse_args(argv)
    client = client or _ads.Client(args.customer)
    return show(client, args) if args.action == 'show' else set_(client, args)


if __name__ == '__main__':
    _ads.main(run)
