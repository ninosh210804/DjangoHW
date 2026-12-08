from django.test import TestCase

from apps.blog import queries
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_tag,
    create_user,
)
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


class AuthorPublishedPostsTests(TestCase):
    def test_published_posts_of_the_author_only(self) -> None:
        author = create_user('ann@example.com')
        mine = create_post(author=author)
        create_post(author=author, status=DRAFT)
        create_post(author=create_user('bob@example.com'))

        with self.assertNumQueries(1):
            result = list(queries.author_published_posts('ann@example.com'))

        self.assertEqual(result, [mine])

    def test_letter_case_of_the_email_does_not_matter(self) -> None:
        author = create_user('Ann@example.com')
        post = create_post(author=author)

        result = queries.author_published_posts('ANN@Example.COM')

        self.assertEqual(list(result), [post])

    def test_unknown_email(self) -> None:
        create_post()

        self.assertEqual(
            list(queries.author_published_posts('nobody@example.com')), []
        )


class PostsWithTagTests(TestCase):
    def test_posts_with_the_tag(self) -> None:
        wanted, other = create_tag('Wanted'), create_tag('Other')
        with_tag = create_post(tags=[wanted, other])
        create_post(tags=[other])
        create_post()

        with self.assertNumQueries(1):
            result = list(queries.posts_with_tag(wanted.slug))

        self.assertEqual(result, [with_tag])

    def test_unknown_tag(self) -> None:
        create_post(tags=[create_tag()])

        self.assertEqual(list(queries.posts_with_tag('unknown')), [])


class CommentsInCategoryTests(TestCase):
    def test_comments_on_posts_of_the_category(self) -> None:
        news, sport = create_category('News'), create_category('Sport')
        news_post = create_post(category=news)
        wanted = [create_comment(post=news_post) for _ in range(2)]
        create_comment(post=create_post(category=sport))
        create_comment(post=create_post(category=None))

        with self.assertNumQueries(1):
            result = list(queries.comments_in_category(news.slug))

        self.assertCountEqual(result, wanted)

    def test_category_without_posts(self) -> None:
        category = create_category()

        self.assertEqual(list(queries.comments_in_category(category.slug)), [])


class UsersWithPublishedPostsTests(TestCase):
    def test_every_user_appears_once(self) -> None:
        busy = create_user()
        for _ in range(7):
            create_post(author=busy)
        single = create_user()
        create_post(author=single)

        with self.assertNumQueries(1):
            result = list(queries.users_with_published_posts())

        self.assertCountEqual(result, [busy, single])

    def test_users_with_only_drafts_or_no_posts_are_left_out(self) -> None:
        drafter = create_user()
        create_post(author=drafter, status=DRAFT)
        create_user()

        self.assertEqual(list(queries.users_with_published_posts()), [])

    def test_a_draft_does_not_hide_a_published_post(self) -> None:
        author = create_user()
        create_post(author=author, status=DRAFT)
        create_post(author=author)

        self.assertEqual(list(queries.users_with_published_posts()), [author])


class PostsWithoutTagsTests(TestCase):
    def test_only_posts_without_tags(self) -> None:
        bare = create_post()
        create_post(tags=[create_tag(), create_tag()])

        with self.assertNumQueries(1):
            result = list(queries.posts_without_tags())

        self.assertEqual(result, [bare])


class UsersWithoutCommentsTests(TestCase):
    def test_only_users_who_never_commented(self) -> None:
        silent = create_user()
        talker = create_user()
        post = create_post()
        create_comment(post=post, author=talker)
        create_comment(post=post, author=talker)

        with self.assertNumQueries(1):
            result = list(queries.users_without_comments())

        self.assertIn(silent, result)
        self.assertNotIn(talker, result)
        self.assertEqual(len(result), len(set(result)))


class PostsWithBothTagsTests(TestCase):
    def setUp(self) -> None:
        self.first, self.second = create_tag('First'), create_tag('Second')
        self.third = create_tag('Third')

    def test_only_posts_that_have_both_tags(self) -> None:
        both = create_post(tags=[self.first, self.second])
        create_post(tags=[self.first])
        create_post(tags=[self.second, self.third])
        create_post()

        with self.assertNumQueries(1):
            result = list(
                queries.posts_with_both_tags(self.first.slug, self.second.slug)
            )

        self.assertEqual(result, [both])

    def test_extra_tags_do_not_matter_and_posts_are_not_repeated(self) -> None:
        post = create_post(tags=[self.first, self.second, self.third])

        result = queries.posts_with_both_tags(
            self.first.slug, self.second.slug
        )

        self.assertEqual(list(result), [post])

    def test_the_order_of_the_tags_does_not_matter(self) -> None:
        post = create_post(tags=[self.first, self.second])

        result = queries.posts_with_both_tags(
            self.second.slug, self.first.slug
        )

        self.assertEqual(list(result), [post])

    def test_unknown_tag_finds_nothing(self) -> None:
        create_post(tags=[self.first, self.second])

        result = queries.posts_with_both_tags(self.first.slug, 'unknown')

        self.assertEqual(list(result), [])
