import base64
import json
import os
import struct
import tempfile
import zlib
from pathlib import Path

from _support import ServiceTest, load

ads = load('googleads', '_ads')
assets = load('googleads', 'assets')
app_ad = load('googleads', 'app-ad')

ENV = {'GOOGLE_ADS_CUSTOMER_ID': '123-456-7890', 'GOOGLE_ADS_CLIENT_ID': 'cid', 'GOOGLE_ADS_CLIENT_SECRET': 's',
       'GOOGLE_ADS_REFRESH_TOKEN': 'r'}
CAMPAIGN = {'campaign': {'id': '111', 'name': 'iOS Tier-1', 'status': 'ENABLED',
                         'resourceName': 'customers/1234567890/campaigns/111'},
            'campaignBudget': {'resourceName': 'b', 'amountMicros': '1', 'referenceCount': '1'},
            'customer': {'currencyCode': 'USD'}}
AD = {'adGroup': {'name': 'All', 'id': '5'},
      'adGroupAd': {'ad': {'id': '77', 'resourceName': 'customers/1234567890/ads/77',
                           'appAd': {'headlines': [{'text': 'Old one'}, {'text': 'Old two'}],
                                     'descriptions': [{'text': 'Old description'}],
                                     'images': [{'asset': 'customers/1234567890/assets/1'}]}}}}


def png(w, h):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    raw = b''.join(b'\x00' + b'\x00' * (w * 3) for _ in range(h))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


class AssetsTest(ServiceTest):
    ENV = ENV

    def routes(self, *search):
        return [(('POST', 'oauth2.googleapis.com/token'), {'access_token': 'a'}),
                (('POST', 'googleAds:searchStream'), [{'results': list(search)}]),
                (('POST', ':mutate'), {'results': [{'resourceName': 'customers/1234567890/assets/9'},
                                                   {'resourceName': 'customers/1234567890/assets/10'}]})]

    def test_no_developer_token_header_when_unset(self):
        os.environ.pop('GOOGLE_ADS_DEVELOPER_TOKEN', None)
        fake = self.fake(self.routes())
        ads.Client().search('SELECT campaign.id FROM campaign')
        self.assertNotIn('developer-token', fake.calls[-1]['headers'])
        self.assertIn('/v26/', fake.calls[-1]['url'])

    def test_image_rules(self):
        d = Path(tempfile.mkdtemp())
        (d / 'sq.png').write_bytes(png(1200, 1200))
        (d / 'wide.png').write_bytes(png(1200, 628))
        (d / 'odd.png').write_bytes(png(1000, 500))
        (d / 'tiny.png').write_bytes(png(100, 100))
        self.assertEqual(assets.check_image(d / 'sq.png')[0], '1:1')
        self.assertEqual(assets.check_image(d / 'wide.png')[0], '1.91:1')
        with self.assertRaises(SystemExit):
            assets.check_image(d / 'odd.png')
        with self.assertRaises(SystemExit):
            assets.check_image(d / 'tiny.png')
        self.assertEqual(assets.youtube_id('https://youtu.be/abcdefghijk'), 'abcdefghijk')
        self.assertEqual(assets.youtube_id('https://www.youtube.com/shorts/abcdefghijk'), 'abcdefghijk')

    def test_upload_dry_run_then_commit(self):
        d = Path(tempfile.mkdtemp())
        (d / 'g1.png').write_bytes(png(1200, 1200))
        fake = self.fake(self.routes())
        out = self.run_cmd(assets, [str(d / 'g1.png'), '--youtube', 'abcdefghijk', '--prefix', 'kit '])
        [body] = fake.bodies(':mutate')
        self.assertTrue(body['validateOnly'])
        img, vid = body['operations']
        self.assertEqual(img['create']['type'], 'IMAGE')
        self.assertEqual(img['create']['name'], 'kit g1')
        self.assertEqual(base64.b64decode(img['create']['imageAsset']['data']), (d / 'g1.png').read_bytes())
        self.assertEqual(vid['create']['youtubeVideoAsset'], {'youtubeVideoId': 'abcdefghijk'})
        self.assertIn('Nothing was uploaded', out)
        self.run_cmd(assets, [str(d / 'g1.png'), '--youtube', 'abcdefghijk', '--commit', '--out', str(d / 'o.json')])
        self.assertEqual(json.loads((d / 'o.json').read_text()),
                         {'images': ['customers/1234567890/assets/9'], 'videos': ['customers/1234567890/assets/10']})

    def test_app_ad_set_add_merges_and_masks(self):
        fake = self.fake(self.routes())
        fake.routes[1] = (('POST', 'googleAds:searchStream'),
                          lambda body, url: [{'results': [AD if 'ad_group_ad' in body['query'] else CAMPAIGN]}])
        d = Path(tempfile.mkdtemp())
        (d / 'a.json').write_text(json.dumps({'images': ['customers/1234567890/assets/9'],
                                              'videos': ['customers/1234567890/assets/10']}))
        self.run_cmd(app_ad, ['set', 'iOS Tier-1', '--assets', str(d / 'a.json'), '--add'])
        op = fake.bodies(':mutate')[-1]['operations'][0]
        self.assertEqual(op['update']['resourceName'], 'customers/1234567890/ads/77')
        self.assertEqual(op['updateMask'], 'app_ad.images,app_ad.youtube_videos')
        self.assertEqual(op['update']['appAd']['images'],
                         [{'asset': 'customers/1234567890/assets/1'}, {'asset': 'customers/1234567890/assets/9'}])
        self.assertEqual(op['update']['appAd']['youtubeVideos'], [{'asset': 'customers/1234567890/assets/10'}])

    def test_app_ad_limits(self):
        with self.assertRaises(SystemExit) as caught:
            app_ad.check({'headlines': ['x' * 31, 'ok']})
        self.assertIn('31 characters', str(caught.exception))
        with self.assertRaises(SystemExit):
            app_ad.check({'headlines': ['only one']})
        app_ad.check({'headlines': ['a', 'b'], 'descriptions': ['d']})
