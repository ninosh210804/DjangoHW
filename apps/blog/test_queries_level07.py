from django.test import TestCase

from apps.blog import queries
from apps.blog.constants import TOP_AUTHORS_COUNT
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_tag,
    create_user,
)
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


def make_posts(count: int, **kwargs: object) -> list[Post]:
    return [create_post(**kwargs) for _ in range(count)]


class CategoriesWithPostCountTests(TestCase):
    def test_counts_all_posts_most_first(self) -> None:
        big, small = create_category('Big'), create_category('Small')
        create_category('Empty')
        make_posts(3, category=big)
        make_posts(1, category=small)
        create_post(category=small, status=DRAFT)  # drafts are counted too

        with self.assertNumQueries(1):
            result = [
                (category.name, category.post_count)
                for category in queries.categories_with_post_count()
            ]

        self.assertEqual(result, [('Big', 3), ('Small', 2), ('Empty', 0)])

    def test_same_count_is_sorted_by_name(self) -> None:
        for name in ('Zebra', 'Apple', 'Mango'):
            make_posts(2, category=create_category(name))

        names = [c.name for c in queries.categories_with_post_count()]

        self.assertEqual(names, ['Apple', 'Mango', 'Zebra'])


class CategoriesWithPublishedCountTests(TestCase):
    def test_counts_only_published_posts(self) -> None:
        news = create_category('News')
        make_posts(2, category=news)
        make_posts(3, category=news, status=DRAFT)

        with self.assertNumQueries(1):
            result = list(queries.categories_with_published_count())

        self.assertEqual(result[0].published_count, 2)

    def test_categories_with_no_published_posts_are_kept(self) -> None:
        only_drafts = create_category('Drafts')
        make_posts(2, category=only_drafts, status=DRAFT)
        create_category('Empty')

        counts = {
            category.name: category.published_count
            for category in queries.categories_with_published_count()
        }

        self.assertEqual(counts, {'Drafts': 0, 'Empty': 0})


class TopAuthorsTests(TestCase):
    def test_top_users_by_published_posts(self) -> None:
        users = [
            create_user(f'user{number}@example.com') for number in range(7)
        ]
        for number, user in enumerate(users, start=1):
            make_posts(number, author=user)

        with self.assertNumQueries(1):
            result = list(queries.top_authors())

        self.assertEqual(len(result), TOP_AUTHORS_COUNT)
        self.assertEqual(result, users[::-1][:TOP_AUTHORS_COUNT])
        self.assertEqual([u.published_count for u in result], [7, 6, 5, 4, 3])

    def test_drafts_do_not_count(self) -> None:
        busy_with_drafts = create_user('drafts@example.com')
        make_posts(5, author=busy_with_drafts, status=DRAFT)
        published = create_user('published@example.com')
        create_post(author=published)

        result = list(queries.top_authors())

        self.assertEqual(result[0], published)
        self.assertEqual(result[0].published_count, 1)

    def test_equal_counts_are_sorted_by_email(self) -> None:
        zed = create_user('zed@example.com')
        abe = create_user('abe@example.com')
        create_post(author=zed)
        create_post(author=abe)

        self.assertEqual(list(queries.top_authors()), [abe, zed])


class PopularTagsTests(TestCase):
    def test_tags_used_in_at_least_min_posts(self) -> None:
        popular, borderline, rare = (
            create_tag('Popular'),
            create_tag('Borderline'),
            create_tag('Rare'),
        )
        make_posts(3, tags=[popular])
        make_posts(2, tags=[borderline, popular])
        create_post(tags=[rare])

        with self.assertNumQueries(1):
            result = list(queries.popular_tags(2))

        self.assertEqual(result, [popular, borderline])
        self.assertEqual([tag.post_count for tag in result], [5, 2])

    def test_a_high_limit_finds_nothing(self) -> None:
        create_post(tags=[create_tag()])

        self.assertEqual(list(queries.popular_tags(5)), [])


class PostsPerStatusTests(TestCase):
    def test_one_dict_per_status(self) -> None:
        make_posts(3, status=DRAFT)
        make_posts(7)

        with self.assertNumQueries(1):
            result = queries.posts_per_status()

        self.assertEqual(
            result,
            [
                {'status': 'draft', 'count': 3},
                {'status': 'published', 'count': 7},
            ],
        )

    def test_empty_database(self) -> None:
        self.assertEqual(queries.posts_per_status(), [])


class UsersActivityTests(TestCase):
    def test_both_counts_are_correct(self) -> None:
        # Two counts over two "many" relations would give 4 x 26 = 104 twice.
        busy = create_user('busy@example.com')
        posts = make_posts(4, author=busy)
        for _ in range(26):
            create_comment(post=posts[0], author=busy)

        with self.assertNumQueries(1):
            result = {
                user.email: (user.post_count, user.comment_count)
                for user in queries.users_activity()
            }

        self.assertEqual(result['busy@example.com'], (4, 26))

    def test_users_without_activity_have_zeros(self) -> None:
        quiet = create_user('quiet@example.com')

        user = queries.users_activity().get(pk=quiet.pk)

        self.assertEqual((user.post_count, user.comment_count), (0, 0))

    def test_comments_on_other_peoples_posts_are_counted_for_the_commenter(
        self,
    ) -> None:
        writer = create_user('writer@example.com')
        reader = create_user('reader@example.com')
        post = create_post(author=writer)
        create_comment(post=post, author=reader)

        result = {
            u.email: (u.post_count, u.comment_count)
            for u in queries.users_activity()
        }

        self.assertEqual(result['writer@example.com'], (1, 0))
        self.assertEqual(result['reader@example.com'], (0, 1))
