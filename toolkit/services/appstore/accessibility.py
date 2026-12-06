#!/usr/bin/env python3
"""Accessibility Nutrition Labels: what the App Store page says the app supports.

    cpm appstore accessibility                                   # list what is declared, per device
    cpm appstore accessibility --spec a11y.json                  # dry run: current vs wanted
    cpm appstore accessibility --spec a11y.json --commit         # write drafts, read back
    cpm appstore accessibility --spec a11y.json --commit --publish   # and publish them

The spec names the devices to declare and, for each, the features that work
for the app's common tasks; anything not listed is declared unsupported:

    {"bundleId": "com.example.App",
     "devices": {"IPHONE": ["voiceover", "larger_text", "dark_interface", "reduced_motion"],
                 "MAC":    ["larger_text", "dark_interface"]}}

Features: voiceover, voice_control, larger_text, dark_interface,
differentiate_without_color, sufficient_contrast, reduced_motion, captions,
audio_descriptions. Devices: IPHONE, IPAD, APPLE_TV, APPLE_WATCH, MAC, VISION.

Apple: claim a feature only when people can complete every common task with
it. A device family that is not in the spec is never touched.
"""
import argparse
import json
import sys

FEATURES = {
    'voiceover': 'supportsVoiceover',
    'voice_control': 'supportsVoiceControl',
    'larger_text': 'supportsLargerText',
    'dark_interface': 'supportsDarkInterface',
    'differentiate_without_color': 'supportsDifferentiateWithoutColorAlone',
    'sufficient_contrast': 'supportsSufficientContrast',
    'reduced_motion': 'supportsReducedMotion',
    'captions': 'supportsCaptions',
    'audio_descriptions': 'supportsAudioDescriptions',
}
DEVICES = ('IPHONE', 'IPAD', 'APPLE_TV', 'APPLE_WATCH', 'MAC', 'VISION')


def load_spec(path):
    with open(path, encoding='utf-8') as f:
        spec = json.load(f)
    devices = spec.get('devices') or {}
    if not devices:
        raise ValueError('spec has no devices')
    wanted = {}
    for device, features in devices.items():
        if device not in DEVICES:
            raise ValueError(f'unknown device {device}; one of {", ".join(DEVICES)}')
        unknown = [f for f in features if f not in FEATURES]
        if unknown:
            raise ValueError(f'{device}: unknown features {unknown}; one of {", ".join(FEATURES)}')
        wanted[device] = {attr: key in features for key, attr in FEATURES.items()}
    return spec, wanted


def by_device(declarations):
    """{device: {state: declaration}}; REPLACED ones are history and ignored."""
    out = {}
    for d in declarations:
        a = d['attributes']
        if a.get('state') in ('DRAFT', 'PUBLISHED'):
            out.setdefault(a['deviceFamily'], {})[a['state']] = d
    return out


def summary(attrs):
    on = [k for k, attr in FEATURES.items() if attrs.get(attr)]
    return ', '.join(on) if on else '(none)'


def differs(attrs, wanted):
    return any(bool(attrs.get(k)) != v for k, v in wanted.items())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--spec', help='JSON spec of devices and supported features')
    p.add_argument('--bundle-id')
    p.add_argument('--commit', action='store_true', help='write the drafts')
    p.add_argument('--publish', action='store_true', help='with --commit: publish the drafts')
    args = p.parse_args(argv)
    if args.publish and not args.commit:
        p.error('--publish needs --commit')

    spec, wanted = ({}, {})
    if args.spec:
        try:
            spec, wanted = load_spec(args.spec)
        except (OSError, ValueError) as error:
            p.error(str(error))

    import _asc
    asc = _asc.ASC()
    app_id, name = asc.app(_asc.resolve_bundle_id(args.bundle_id or spec.get('bundleId')))
    path = f'/v1/apps/{app_id}/accessibilityDeclarations?limit=200'
    current = by_device(asc.get_all(path))

    print(f'{name}  app {app_id}')
    for device in DEVICES:
        if device in current or device in wanted:
            for state in ('PUBLISHED', 'DRAFT'):
                if state in current.get(device, {}):
                    print(f'  {device:<12} {state:<10} {summary(current[device][state]["attributes"])}')
            if device in wanted:
                print(f'  {device:<12} {"WANTED":<10} {summary(wanted[device])}')
    if not wanted:
        return 0

    plan = []
    for device, attrs in wanted.items():
        draft = current.get(device, {}).get('DRAFT')
        published = current.get(device, {}).get('PUBLISHED')
        if draft:
            if differs(draft['attributes'], attrs):
                plan.append(('update draft', device, draft['id']))
            elif args.publish:
                plan.append(('publish', device, draft['id']))
        elif not published or differs(published['attributes'], attrs):
            plan.append(('create draft', device, None))
    if not plan:
        print('\nNothing to change: the published labels already match the spec.')
        return 0
    print()
    for action, device, _ in plan:
        print(f'  {action:<13} {device}' + ('  then publish' if args.publish and action != 'publish' else ''))
    if not args.commit:
        print('\nDRY RUN. Nothing sent. Re-run with --commit (and --publish to make it live).')
        return 0

    for action, device, decl_id in plan:
        attrs = wanted[device]
        if action == 'create draft':
            body = {'data': {'type': 'accessibilityDeclarations',
                             'attributes': {'deviceFamily': device, **attrs},
                             'relationships': {'app': {'data': {'type': 'apps', 'id': app_id}}}}}
            decl_id = asc.call('POST', '/v1/accessibilityDeclarations', body)['data']['id']
        elif action == 'update draft':
            asc.call('PATCH', f'/v1/accessibilityDeclarations/{decl_id}',
                     {'data': {'type': 'accessibilityDeclarations', 'id': decl_id, 'attributes': attrs}})
        back = asc.get(f'/v1/accessibilityDeclarations/{decl_id}')['data']['attributes']
        if differs(back, attrs):
            print(f'  {device}: read-back does not match the spec; stopping', file=sys.stderr)
            return 1
        print(f'  {device}: draft verified ({summary(back)})')
        if args.publish:
            asc.call('PATCH', f'/v1/accessibilityDeclarations/{decl_id}',
                     {'data': {'type': 'accessibilityDeclarations', 'id': decl_id, 'attributes': {'publish': True}}})
            state = asc.get(f'/v1/accessibilityDeclarations/{decl_id}')['data']['attributes'].get('state')
            if state != 'PUBLISHED':
                print(f'  {device}: publish not confirmed (state {state})', file=sys.stderr)
                return 1
            print(f'  {device}: published')
    return 0


if __name__ == '__main__':
    sys.exit(main())
