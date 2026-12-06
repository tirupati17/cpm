import datetime
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'appstore_nominate', Path(__file__).parents[1] / 'services/appstore/nominate.py')
nominate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nominate)

TODAY = datetime.date(2026, 12, 7)
BASE = {'name': 'Update', 'type': 'APP_ENHANCEMENTS', 'description': 'New things.',
        'publishStartDate': '2027-01-06', 'deviceFamilies': ['IPHONE', 'MAC']}


def write(obj):
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(obj, f)
    f.close()
    return f.name


def load(obj):
    path = write(obj)
    try:
        return nominate.load_spec(path, today=TODAY)
    finally:
        os.unlink(path)


class NominateSpecTests(unittest.TestCase):
    def test_date_gets_apples_time_and_no_warning_with_lead(self):
        _, attrs, warnings = load(BASE)
        self.assertEqual(attrs['publishStartDate'], '2027-01-06T11:00:01Z')
        self.assertEqual(warnings, [])
        self.assertNotIn('bundleId', attrs)

    def test_short_lead_warns(self):
        _, _, warnings = load({**BASE, 'publishStartDate': '2026-12-10'})
        self.assertTrue(warnings and '3 days' in warnings[0])
        _, _, warnings = load({**BASE, 'type': 'APP_LAUNCH'})
        self.assertTrue(warnings)

    def test_bad_specs_refused(self):
        for bad in [{**BASE, 'type': 'UPDATE'}, {**BASE, 'deviceFamilies': ['PHONE']},
                    {**BASE, 'description': ''}, {**BASE, 'colour': 'red'},
                    {k: v for k, v in BASE.items() if k != 'name'},
                    {**BASE, 'publishStartDate': '6 Jan'}]:
            with self.assertRaises(ValueError):
                load(bad)

    def test_differs_ignores_list_order_and_date_precision(self):
        current = {'deviceFamilies': ['MAC', 'IPHONE'], 'publishStartDate': '2027-01-06T11:00:01.000Z',
                   'description': 'New things.'}
        wanted = {'deviceFamilies': ['IPHONE', 'MAC'], 'publishStartDate': '2027-01-06T11:00:01Z',
                  'description': 'New things!'}
        self.assertEqual(nominate.differs(current, wanted), ['description'])


if __name__ == '__main__':
    unittest.main()
