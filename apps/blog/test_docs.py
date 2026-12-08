"""The Postman collection and the README describe the API that exists."""

import json
import re

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import ResolverMatch, resolve

COLLECTION = settings.BASE_DIR / 'docs' / 'blog-api.postman_collection.json'
README = settings.BASE_DIR / 'README.md'
API_PREFIXES = ('/api/auths/v1/', '/api/blog/v1/')
ENDPOINTS = {
    ('POST', '/api/auths/v1/users/register'),
    ('POST', '/api/auths/v1/users/login'),
    ('POST', '/api/auths/v1/token/refresh'),
    ('GET', '/api/auths/v1/users/me'),
    ('PATCH', '/api/auths/v1/users/me'),
    ('GET', '/api/blog/v1/categories'),
    ('GET', '/api/blog/v1/tags'),
    ('GET', '/api/blog/v1/posts'),
    ('GET', '/api/blog/v1/posts/{{post_id}}'),
    ('POST', '/api/blog/v1/posts'),
    ('PATCH', '/api/blog/v1/posts/{{post_id}}'),
    ('DELETE', '/api/blog/v1/posts/{{post_id}}'),
    ('GET', '/api/blog/v1/posts/{{post_id}}/comments'),
    ('POST', '/api/blog/v1/posts/{{post_id}}/comments'),
}
BASE_URL = '{{base_url}}'


def supports(match: ResolverMatch, method: str) -> bool:
    """Does the view behind the URL answer this HTTP method?"""
    actions = getattr(match.func, 'actions', None)  # a ViewSet route
    if actions is not None:
        return method.lower() in actions
    return hasattr(match.func.view_class, method.lower())


def requests_of(items: list[dict]) -> list[dict]:
    """Every request of the collection, also the ones inside folders."""
    found = []
    for item in items:
        if 'item' in item:
            found += requests_of(item['item'])
        else:
            found.append(item['request'])
    return found


def path_of(request: dict) -> str:
    """``{{base_url}}/api/x/{{post_id}}?page=1`` -> ``/api/x/{{post_id}}``."""
    raw = request['url']['raw']
    assert raw.startswith(BASE_URL), raw
    return raw.removeprefix(BASE_URL).split('?')[0]


class PostmanCollectionTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.text = COLLECTION.read_text()
        cls.collection = json.loads(cls.text)
        cls.requests = requests_of(cls.collection['item'])

    def test_it_is_a_postman_v21_collection(self) -> None:
        self.assertIn('/collection/v2.1.0/', self.collection['info']['schema'])
        self.assertTrue(self.collection['info']['name'])

    def test_every_endpoint_is_in_the_collection(self) -> None:
        found = {(r['method'], path_of(r)) for r in self.requests}
        self.assertEqual(found, ENDPOINTS)

    def test_urls_are_api_urls_without_a_slash_at_the_end(self) -> None:
        for request in self.requests:
            path = path_of(request)
            with self.subTest(path=path):
                self.assertTrue(path.startswith(API_PREFIXES))
                self.assertFalse(path.endswith('/'))

    def test_every_request_matches_a_real_view_and_method(self) -> None:
        for request in self.requests:
            path = path_of(request).replace('{{post_id}}', '1')
            with self.subTest(method=request['method'], path=path):
                match = resolve(path)
                self.assertTrue(supports(match, request['method']))

    def test_every_variable_that_is_used_is_defined(self) -> None:
        defined = {variable['key'] for variable in self.collection['variable']}
        used = set(re.findall(r'\{\{(\w+)\}\}', self.text))
        self.assertLessEqual(used, defined)

    def test_login_saves_the_tokens_from_the_headers(self) -> None:
        (login,) = [r for r in self.requests if path_of(r).endswith('/login')]
        script = '\n'.join(
            line
            for event in self.find_events(login)
            for line in event['script']['exec']
        )
        self.assertIn('X-Access-Token', script)
        self.assertIn('X-Refresh-Token', script)

    def find_events(self, request: dict) -> list[dict]:
        for item in self.walk(self.collection['item']):
            if item['request'] is request:
                return item.get('event', [])
        return []

    def walk(self, items: list[dict]) -> list[dict]:
        found = []
        for item in items:
            found += self.walk(item['item']) if 'item' in item else [item]
        return found

    def test_the_collection_sends_the_bearer_token(self) -> None:
        auth = self.collection['auth']
        self.assertEqual(auth['type'], 'bearer')
        self.assertEqual(auth['bearer'][0]['value'], '{{access_token}}')


class ReadmeTests(SimpleTestCase):
    def test_every_endpoint_is_in_the_readme(self) -> None:
        readme = README.read_text()
        for _, path in ENDPOINTS:
            url = path.replace('{{post_id}}', '<id>')
            with self.subTest(url=url):
                self.assertIn(f'`{url}`', readme)

    def test_the_readme_has_the_api_and_redis_sections(self) -> None:
        headings = re.findall(r'^#{2,3} (.+)$', README.read_text(), re.M)
        for heading in ('API', 'How to get a token', 'Redis and Celery'):
            self.assertIn(heading, headings)

    def test_the_readme_has_the_commands_of_the_task(self) -> None:
        readme = README.read_text()
        self.assertIn('celery -A settings worker --loglevel=info', readme)
        self.assertIn('redis-cli ping', readme)
        self.assertIn('--pool=solo', readme)
        self.assertIn('docs/blog-api.postman_collection.json', readme)
