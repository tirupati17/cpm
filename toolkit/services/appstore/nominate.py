#!/usr/bin/env python3
"""Featuring nominations: tell Apple's editors about a launch or a big update.

    cpm appstore nominate                                  # list this app's nominations
    cpm appstore nominate --spec nomination.json           # dry run: what would be saved
    cpm appstore nominate --spec nomination.json --commit  # save it as a DRAFT, read back
    cpm appstore nominate --spec nomination.json --commit --submit   # and send it to Apple

The spec:

    {"bundleId": "com.example.App",
     "name": "Spring update",                       # internal, matches the draft to update
     "type": "APP_ENHANCEMENTS",                    # or APP_LAUNCH, NEW_CONTENT
     "publishStartDate": "2027-01-06",              # when the update is live
     "description": "What is new and why it matters.",
     "notes": "Anything else for the editors.",
     "deviceFamilies": ["IPHONE", "IPAD", "MAC"],
     "locales": ["EN-US", "DE-DE"],
     "supplementalMaterialsUris": ["https://example.com/press"],
     "hasInAppEvents": false}

A draft stays in App Store Connect, editable, until it is submitted; only a
submitted nomination reaches Apple. A submitted one is never changed here.
Apple asks for enhancements at least two weeks before they go live (three
months for a launch), and reads one nomination per release.
"""
import argparse
import datetime
import json
import sys

TYPES = ('APP_ENHANCEMENTS', 'APP_LAUNCH', 'NEW_CONTENT')
DEVICES = ('IPHONE', 'IPAD', 'APPLE_WATCH', 'MAC', 'APPLE_TV', 'VISION')
FIELDS = ('name', 'type', 'description', 'notes', 'publishStartDate', 'publishEndDate',
          'deviceFamilies', 'locales', 'supplementalMaterialsUris', 'hasInAppEvents',
          'launchInSelectMarketsFirst', 'preOrderEnabled')
STATES = ('DRAFT', 'SUBMITTED', 'ARCHIVED')
LEAD_DAYS = {'APP_ENHANCEMENTS': 14, 'NEW_CONTENT': 14, 'APP_LAUNCH': 90}


def iso(day):
    """'2027-01-06' or a full timestamp -> Apple's form, 11:00 UTC like the web form."""
    if 'T' in day:
        return day
    datetime.date.fromisoformat(day)
    return f'{day}T11:00:01Z'


def load_spec(path, today=None):
    with open(path, encoding='utf-8') as f:
        spec = json.load(f)
    for key in ('name', 'type', 'description', 'publishStartDate', 'deviceFamilies'):
        if not spec.get(key):
            raise ValueError(f'spec needs {key}')
    if spec['type'] not in TYPES:
        raise ValueError(f'type {spec["type"]}: one of {", ".join(TYPES)}')
    unknown = [d for d in spec['deviceFamilies'] if d not in DEVICES]
    if unknown:
        raise ValueError(f'unknown device families {unknown}; one of {", ".join(DEVICES)}')
    extra = [k for k in spec if k not in FIELDS and k != 'bundleId']
    if extra:
        raise ValueError(f'unknown spec keys {extra}')
    attrs = {k: spec[k] for k in FIELDS if k in spec}
    attrs['publishStartDate'] = iso(spec['publishStartDate'])
    if spec.get('publishEndDate'):
        attrs['publishEndDate'] = iso(spec['publishEndDate'])
    warnings = []
    start = datetime.date.fromisoformat(attrs['publishStartDate'][:10])
    lead = (start - (today or datetime.date.today())).days
    if lead < LEAD_DAYS[spec['type']]:
        warnings.append(f'publishStartDate is {lead} days away; Apple asks for at least '
                        f'{LEAD_DAYS[spec["type"]]} for {spec["type"]}')
    return spec, attrs, warnings


def differs(current, wanted):
    """Field names whose saved value is not what the spec asks for."""
    out = []
    for key, value in wanted.items():
        have = current.get(key)
        if key.endswith('Date') and have and value:
            same = have[:19] == value[:19]
        elif isinstance(value, list):
            same = sorted(have or []) == sorted(value)
        else:
            same = have == value
        if not same:
            out.append(key)
    return out


def line(n):
    a = n['attributes']
    return f'  {a.get("state", "?"):<10} {a.get("type", ""):<17} {(a.get("publishStartDate") or "")[:10]}  {a.get("name")}'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--spec', help='JSON spec of the nomination')
    p.add_argument('--bundle-id')
    p.add_argument('--commit', action='store_true', help='save the draft')
    p.add_argument('--submit', action='store_true', help='with --commit: submit it to Apple')
    args = p.parse_args(argv)
    if args.submit and not args.commit:
        p.error('--submit needs --commit')

    spec, wanted, warnings = ({}, {}, [])
    if args.spec:
        try:
            spec, wanted, warnings = load_spec(args.spec)
        except (OSError, ValueError) as error:
            p.error(str(error))

    import _asc
    asc = _asc.ASC()
    app_id, app_name = asc.app(_asc.resolve_bundle_id(args.bundle_id or spec.get('bundleId')))
    # One account can hold several apps' nominations: only this app's are read.
    mine = []
    for state in STATES:
        mine += asc.get_all(f'/v1/nominations?filter[relatedApps]={app_id}&filter[state]={state}&limit=200')
    print(f'{app_name}  app {app_id}')
    for n in mine:
        print(line(n))
    if not mine:
        print('  (no nominations)')
    if not wanted:
        return 0

    for w in warnings:
        print(f'\nWARNING: {w}')
    same = [n for n in mine if n['attributes'].get('name') == wanted['name']]
    if any(n['attributes'].get('state') == 'SUBMITTED' for n in same):
        print(f'\n"{wanted["name"]}" is already submitted; a submitted nomination is never changed here.')
        return 1
    draft = next((n for n in same if n['attributes'].get('state') == 'DRAFT'), None)
    print()
    for key in FIELDS:
        if key in wanted:
            value = wanted[key]
            shown = value if not isinstance(value, str) or len(value) < 90 else value[:87] + '...'
            print(f'  {key:<28} {shown}')
    if draft:
        changed = differs(draft['attributes'], wanted)
        action = f'update draft {draft["id"]} ({", ".join(changed) or "no changes"})'
    else:
        action = 'create a draft'
    print(f'\n  {action}' + ('  then SUBMIT to Apple' if args.submit else ''))
    if not args.commit:
        print('\nDRY RUN. Nothing sent. --commit saves a draft; --submit as well sends it to Apple.')
        return 0

    if draft:
        nom_id = draft['id']
        if differs(draft['attributes'], wanted):
            asc.call('PATCH', f'/v1/nominations/{nom_id}',
                     {'data': {'type': 'nominations', 'id': nom_id, 'attributes': wanted}})
    else:
        body = {'data': {'type': 'nominations',
                         'attributes': {**wanted, 'submitted': False},
                         'relationships': {'relatedApps': {'data': [{'type': 'apps', 'id': app_id}]}}}}
        nom_id = asc.call('POST', '/v1/nominations', body)['data']['id']
    back = asc.get(f'/v1/nominations/{nom_id}')['data']['attributes']
    wrong = differs(back, wanted)
    if wrong:
        print(f'  read-back differs from the spec in {", ".join(wrong)}; not submitting', file=sys.stderr)
        return 1
    print(f'  draft {nom_id} saved and read back ({back.get("state")})')
    if args.submit:
        asc.call('PATCH', f'/v1/nominations/{nom_id}',
                 {'data': {'type': 'nominations', 'id': nom_id, 'attributes': {'submitted': True}}})
        state = asc.get(f'/v1/nominations/{nom_id}')['data']['attributes'].get('state')
        if state != 'SUBMITTED':
            print(f'  submit not confirmed (state {state})', file=sys.stderr)
            return 1
        print('  submitted to Apple')
    return 0


if __name__ == '__main__':
    sys.exit(main())
