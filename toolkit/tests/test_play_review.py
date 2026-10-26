"""Cover the in-review guard, because the Play API reports 'completed' for a release Google has not approved."""
import datetime
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'services' / 'play'))
from _review import load_last, parse_updated_on, pending, save_last

PAGE = '<div class="lXlx5">Updated on</div><div class="xg1aie">Oct 11, 2026</div>'


class ParseTests(unittest.TestCase):
    def test_reads_the_public_date(self):
        self.assertEqual(parse_updated_on(PAGE), datetime.date(2026, 10, 11))

    def test_a_changed_layout_reads_as_unknown_not_as_a_date(self):
        self.assertIsNone(parse_updated_on('<div>Last updated Oct 11, 2026</div>'))
        self.assertIsNone(parse_updated_on(None))


class PendingTests(unittest.TestCase):
    last = {'versionName': '1.0.51', 'versionCode': 65, 'submitted': '2026-10-26'}

    def test_page_older_than_the_submission_means_still_in_review(self):
        self.assertEqual(pending(datetime.date(2026, 10, 11), self.last), self.last)

    def test_page_on_or_after_the_submission_means_it_went_live(self):
        self.assertIsNone(pending(datetime.date(2026, 10, 26), self.last))
        self.assertIsNone(pending(datetime.date(2026, 10, 30), self.last))

    def test_unknown_page_or_no_record_never_blocks(self):
        self.assertIsNone(pending(None, self.last))
        self.assertIsNone(pending(datetime.date(2026, 10, 11), None))


class LedgerTests(unittest.TestCase):
    def test_round_trip_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'p' / 'play-submissions.json'
            self.assertIsNone(load_last(path))
            save_last(path, '1.0.51', 65, today=datetime.date(2026, 10, 26))
            self.assertEqual(load_last(path), {'versionName': '1.0.51', 'versionCode': 65, 'submitted': '2026-10-26'})


if __name__ == '__main__':
    unittest.main()
