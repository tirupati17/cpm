"""--replace-in-review cancels only the submission that holds the app version."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'lib'), os.path.join(HERE, '..', 'services', 'appstore')]
import release  # noqa: E402


class FakeASC:
    def __init__(self):
        self.cancelled = []

    def get(self, path):
        if path.startswith('/v1/reviewSubmissions?'):
            return {'data': [
                {'id': 'app', 'attributes': {'state': 'WAITING_FOR_REVIEW'}},
                {'id': 'event', 'attributes': {'state': 'WAITING_FOR_REVIEW'}},
                {'id': 'done', 'attributes': {'state': 'COMPLETE'}},
            ]}
        if '/app/items' in path:
            return {'data': [{'relationships': {'appStoreVersion': {'data': {'type': 'appStoreVersions', 'id': 'V1'}}}}]}
        if '/event/items' in path:
            return {'data': [{'relationships': {'appEvent': {'data': {'id': 'E1'}}, 'appStoreVersion': {'data': None}}}]}
        raise AssertionError(path)

    def call(self, method, path, body):
        self.cancelled.append(path)


def test_event_submission_survives_a_version_replace():
    asc = FakeASC()
    release.cancel_review(asc, 'APP', 'V1')
    assert asc.cancelled == ['/v1/reviewSubmissions/app']


if __name__ == '__main__':
    test_event_submission_survives_a_version_replace()
    print('ok')
