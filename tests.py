#!/usr/bin/env python
from datetime import datetime, timezone, timedelta
import unittest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from app import create_app, db
from app.models import User, Post
from config import Config


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite://'
    ELASTICSEARCH_URL = None


class UserModelCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_password_hashing(self):
        u = User(username='susan', email='susan@example.com')
        u.set_password('cat')
        self.assertFalse(u.check_password('dog'))
        self.assertTrue(u.check_password('cat'))

    def test_avatar(self):
        u = User(username='john', email='john@example.com')
        self.assertEqual(u.avatar(128), ('https://www.gravatar.com/avatar/'
                                         'd4c74594d841139328695756648b6bd6'
                                         '?d=identicon&s=128'))

    def test_follow(self):
        u1 = User(username='john', email='john@example.com')
        u2 = User(username='susan', email='susan@example.com')
        db.session.add(u1)
        db.session.add(u2)
        db.session.commit()
        following = db.session.scalars(u1.following.select()).all()
        followers = db.session.scalars(u2.followers.select()).all()
        self.assertEqual(following, [])
        self.assertEqual(followers, [])

        u1.follow(u2)
        db.session.commit()
        self.assertTrue(u1.is_following(u2))
        self.assertEqual(u1.following_count(), 1)
        self.assertEqual(u2.followers_count(), 1)
        u1_following = db.session.scalars(u1.following.select()).all()
        u2_followers = db.session.scalars(u2.followers.select()).all()
        self.assertEqual(u1_following[0].username, 'susan')
        self.assertEqual(u2_followers[0].username, 'john')

        u1.unfollow(u2)
        db.session.commit()
        self.assertFalse(u1.is_following(u2))
        self.assertEqual(u1.following_count(), 0)
        self.assertEqual(u2.followers_count(), 0)

    def test_follow_posts(self):
        # create four users
        u1 = User(username='john', email='john@example.com')
        u2 = User(username='susan', email='susan@example.com')
        u3 = User(username='mary', email='mary@example.com')
        u4 = User(username='david', email='david@example.com')
        db.session.add_all([u1, u2, u3, u4])

        # create four posts
        now = datetime.now(timezone.utc)
        p1 = Post(body="post from john", author=u1,
                  timestamp=now + timedelta(seconds=1))
        p2 = Post(body="post from susan", author=u2,
                  timestamp=now + timedelta(seconds=4))
        p3 = Post(body="post from mary", author=u3,
                  timestamp=now + timedelta(seconds=3))
        p4 = Post(body="post from david", author=u4,
                  timestamp=now + timedelta(seconds=2))
        db.session.add_all([p1, p2, p3, p4])
        db.session.commit()

        # setup the followers
        u1.follow(u2)  # john follows susan
        u1.follow(u4)  # john follows david
        u2.follow(u3)  # susan follows mary
        u3.follow(u4)  # mary follows david
        db.session.commit()

        # check the following posts of each user
        f1 = db.session.scalars(u1.following_posts()).all()
        f2 = db.session.scalars(u2.following_posts()).all()
        f3 = db.session.scalars(u3.following_posts()).all()
        f4 = db.session.scalars(u4.following_posts()).all()
        self.assertEqual(f1, [p2, p4, p1])
        self.assertEqual(f2, [p2, p3])
        self.assertEqual(f3, [p3, p4])
        self.assertEqual(f4, [p4])


class ProxyPrefixCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_absproxy_request_builds_prefixed_links(self):
        rv = self.client.get('/absproxy/5001/auth/register')
        self.assertEqual(rv.status_code, 200)
        html = rv.get_data(as_text=True)
        self.assertIn('href="/absproxy/5001/auth/login"', html)
        self.assertIn("fetch('/absproxy/5001/translate'", html)
        self.assertIn("fetch('/absproxy/5001/user/'", html)

    def test_absproxy_redirect_keeps_prefix(self):
        rv = self.client.get('/absproxy/5001/')
        self.assertEqual(rv.status_code, 302)
        self.assertTrue(rv.headers['Location'].startswith(
            '/absproxy/5001/auth/login'), rv.headers['Location'])

    def test_plain_request_builds_links_without_prefix(self):
        rv = self.client.get('/auth/register')
        self.assertEqual(rv.status_code, 200)
        html = rv.get_data(as_text=True)
        self.assertIn('href="/auth/login"', html)
        self.assertIn("fetch('/translate'", html)
        self.assertIn("fetch('/user/'", html)
        self.assertNotIn('absproxy', html)

    def test_malformed_prefix_is_not_rewritten(self):
        rv = self.client.get('/absproxy/5001auth/login')
        self.assertEqual(rv.status_code, 404)
        self.assertNotIn('absproxy/5001/', rv.get_data(as_text=True))

    def test_prefix_alone_serves_the_root(self):
        rv = self.client.get('/absproxy/5001')
        self.assertEqual(rv.status_code, 302)
        self.assertTrue(rv.headers['Location'].startswith(
            '/absproxy/5001/auth/login'), rv.headers['Location'])


# Hashtags, slice 1. The new modules and models are imported inside the tests,
# so that until they exist only these cases fail and the rest of the suite runs.

def parse_tags(text):
    from app.hashtags import parse_tags as real_parse_tags
    return real_parse_tags(text)


class HashtagParserCase(unittest.TestCase):
    def test_lowercases_and_finds_each_tag(self):
        self.assertEqual(parse_tags('I like #Python and #python_3'),
                         ['python', 'python_3'])

    def test_duplicates_collapse_in_order_of_first_appearance(self):
        self.assertEqual(parse_tags('#a #A #b'), ['a', 'b'])

    def test_text_without_tags(self):
        self.assertEqual(parse_tags('no tags here'), [])
        self.assertEqual(parse_tags(''), [])

    def test_hello_flask(self):
        self.assertEqual(parse_tags('Hello #Flask'), ['flask'])

    def test_digits_only_tags_are_tags(self):
        self.assertEqual(parse_tags('#py_3 #2024'), ['py_3', '2024'])

    def test_not_tags(self):
        for text in ['#', '# x', '##', 'foo#bar']:
            with self.subTest(text=text):
                self.assertEqual(parse_tags(text), [])

    def test_trailing_punctuation_is_excluded(self):
        self.assertEqual(parse_tags('(#x), #y.'), ['x', 'y'])

    def test_length_limit_is_64(self):
        self.assertEqual(parse_tags('#' + 'a' * 64), ['a' * 64])
        self.assertEqual(parse_tags('#' + 'a' * 65), [])

    def test_unicode_word_characters(self):
        self.assertEqual(parse_tags('#café'), ['café'])


class TagStorageCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def count(self, table):
        return db.session.scalar(sa.select(sa.func.count()).select_from(table))

    def make_user(self):
        u = User(username='john', email='john@example.com')
        db.session.add(u)
        db.session.commit()
        return u

    def test_repeated_tag_is_stored_once(self):
        from app.models import Tag, post_tag
        u = self.make_user()
        db.session.add(Post(body='#Flask #flask', author=u))
        db.session.commit()
        names = db.session.scalars(sa.select(Tag.name)).all()
        self.assertEqual(names, ['flask'])
        self.assertEqual(self.count(post_tag), 1)

    def test_posts_share_one_tag_row(self):
        from app.models import Tag, post_tag
        u = self.make_user()
        db.session.add(Post(body='first #flask', author=u))
        db.session.add(Post(body='second #Flask', author=u))
        db.session.commit()
        self.assertEqual(self.count(Tag), 1)
        self.assertEqual(self.count(post_tag), 2)

    def test_post_without_tags_creates_no_rows(self):
        from app.models import Tag, post_tag
        u = self.make_user()
        db.session.add(Post(body='nothing to see', author=u))
        db.session.commit()
        self.assertEqual(self.count(Tag), 0)
        self.assertEqual(self.count(post_tag), 0)

    def test_post_tags_relationship(self):
        u = self.make_user()
        p = Post(body='#b #a', author=u)
        db.session.add(p)
        db.session.commit()
        self.assertEqual(sorted(t.name for t in p.tags), ['a', 'b'])

    def test_duplicate_tag_name_violates_unique_index(self):
        from app.models import Tag
        db.session.add(Tag(name='flask'))
        db.session.commit()
        db.session.add(Tag(name='flask'))
        with self.assertRaises(IntegrityError):
            db.session.commit()


class TagApiCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.user = User(username='john', email='john@example.com')
        db.session.add(self.user)
        db.session.commit()
        self.token = self.user.get_token()
        db.session.commit()
        self.headers = {'Authorization': f'Bearer {self.token}'}

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def add_posts(self, *bodies):
        # timestamps increase with each body, so the last one is the newest
        now = datetime.now(timezone.utc)
        posts = []
        for i, body in enumerate(bodies):
            p = Post(body=body, author=self.user,
                     timestamp=now + timedelta(seconds=i))
            db.session.add(p)
            posts.append(p)
        db.session.commit()
        return posts

    def get(self, url, headers=True):
        return self.client.get(url, headers=self.headers if headers else {})

    def test_returns_tagged_post_with_users_api_meta(self):
        self.add_posts('#Python')
        rv = self.get('/api/tags/python/posts')
        self.assertEqual(rv.status_code, 200)
        data = rv.get_json()
        self.assertEqual([i['body'] for i in data['items']], ['#Python'])
        self.assertEqual(data['_meta'], {'page': 1, 'per_page': 10,
                                         'total_pages': 1, 'total_items': 1})

    def test_requires_token(self):
        self.add_posts('#Python')
        rv = self.get('/api/tags/python/posts', headers=False)
        self.assertEqual(rv.status_code, 401)
        self.assertEqual(rv.get_json()['error'], 'Unauthorized')

    def test_only_tagged_posts_newest_first(self):
        p1, p2, p3, p4 = self.add_posts('#flask one', 'other #django',
                                        '#flask two', 'plain')
        data = self.get('/api/tags/flask/posts').get_json()
        self.assertEqual([i['id'] for i in data['items']], [p3.id, p1.id])
        self.assertEqual(data['_meta']['total_items'], 2)

    def test_name_is_case_insensitive(self):
        self.add_posts('Shipping #Flask today')
        upper = self.get('/api/tags/FLASK/posts')
        lower = self.get('/api/tags/flask/posts')
        self.assertEqual(upper.status_code, 200)
        self.assertEqual(upper.get_json(), lower.get_json())
        self.assertEqual(upper.get_json()['_links']['self'],
                         '/api/tags/flask/posts?page=1&per_page=10')

    def test_unknown_tag_is_404(self):
        self.add_posts('#flask')
        rv = self.get('/api/tags/nosuchtag/posts')
        self.assertEqual(rv.status_code, 404)
        self.assertEqual(rv.get_json()['error'], 'Not Found')

    def test_invalid_name_is_404(self):
        rv = self.get('/api/tags/a-b/posts')
        self.assertEqual(rv.status_code, 404)

    def test_per_page_default_and_clamp(self):
        self.add_posts('#flask')
        self.assertEqual(
            self.get('/api/tags/flask/posts').get_json()['_meta']['per_page'],
            10)
        self.assertEqual(
            self.get('/api/tags/flask/posts?per_page=1000'
                     ).get_json()['_meta']['per_page'], 100)

    def test_paging_links(self):
        self.add_posts('#flask 1', '#flask 2', '#flask 3')
        page1 = self.get('/api/tags/flask/posts?page=1&per_page=2').get_json()
        self.assertEqual(len(page1['items']), 2)
        self.assertIsNotNone(page1['_links']['next'])
        self.assertIsNone(page1['_links']['prev'])
        page2 = self.get('/api/tags/flask/posts?page=2&per_page=2').get_json()
        self.assertEqual(len(page2['items']), 1)
        self.assertIsNotNone(page2['_links']['prev'])
        self.assertIsNone(page2['_links']['next'])

    def test_item_shape_lists_all_tags_sorted(self):
        (p,) = self.add_posts('Shipping #Flask and #Alpha')
        item = self.get('/api/tags/flask/posts').get_json()['items'][0]
        self.assertEqual(set(item), {'id', 'body', 'timestamp', 'language',
                                     'tags', 'user_id', '_links'})
        self.assertEqual(item['id'], p.id)
        self.assertEqual(item['tags'], ['alpha', 'flask'])
        self.assertEqual(item['user_id'], self.user.id)
        self.assertEqual(item['_links'],
                         {'author': f'/api/users/{self.user.id}'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
