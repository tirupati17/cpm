import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    'appstore_accessibility', Path(__file__).parents[1] / 'services/appstore/accessibility.py')
a11y = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a11y)


def write(obj):
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(obj, f)
    f.close()
    return f.name


class AccessibilitySpecTests(unittest.TestCase):
    def test_listed_features_on_everything_else_off(self):
        path = write({'devices': {'IPHONE': ['voiceover', 'larger_text']}})
        _, wanted = a11y.load_spec(path)
        os.unlink(path)
        self.assertTrue(wanted['IPHONE']['supportsVoiceover'])
        self.assertTrue(wanted['IPHONE']['supportsLargerText'])
        self.assertFalse(wanted['IPHONE']['supportsCaptions'])
        self.assertEqual(len(wanted['IPHONE']), len(a11y.FEATURES))

    def test_unknown_device_feature_or_empty_spec(self):
        for bad in [{'devices': {'PHONE': []}}, {'devices': {'IPHONE': ['voice_over']}}, {'devices': {}}, {}]:
            path = write(bad)
            with self.assertRaises(ValueError):
                a11y.load_spec(path)
            os.unlink(path)

    def test_replaced_declarations_are_ignored(self):
        decls = [{'attributes': {'deviceFamily': 'MAC', 'state': 'REPLACED'}},
                 {'attributes': {'deviceFamily': 'MAC', 'state': 'PUBLISHED'}}]
        self.assertEqual(list(a11y.by_device(decls)['MAC']), ['PUBLISHED'])

    def test_differs_treats_missing_as_false(self):
        wanted = {attr: False for attr in a11y.FEATURES.values()}
        self.assertFalse(a11y.differs({}, wanted))
        wanted['supportsVoiceover'] = True
        self.assertTrue(a11y.differs({'supportsVoiceover': False}, wanted))


if __name__ == '__main__':
    unittest.main()
