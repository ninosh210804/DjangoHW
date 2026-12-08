"""Constants of the blog app."""

from datetime import timedelta

CATEGORY_NAME_MAX_LENGTH = 100
TAG_NAME_MAX_LENGTH = 50
POST_TITLE_MAX_LENGTH = 200
# Long enough for the longest status value ("published").
POST_STATUS_MAX_LENGTH = 10

# --- Seed command (python manage.py seed) ---------------------------------
DEFAULT_USERS = 20
DEFAULT_POSTS = 100
DEFAULT_COMMENTS = 500

# One password for every seeded user (hashed once, see the seed command).
SEED_PASSWORD = 'seed-password-123'
SEED_EMAIL_DOMAIN = 'example.com'

INACTIVE_USER_RATIO = 0.15
STAFF_USER_RATIO = 0.05
PUBLISHED_POST_RATIO = 0.7
NO_CATEGORY_POST_RATIO = 0.1

MAX_TAGS_PER_POST = 5
TITLE_WORDS = 6
MIN_BODY_PARAGRAPHS = 3
MAX_BODY_PARAGRAPHS = 6
MIN_COMMENT_SENTENCES = 1
MAX_COMMENT_SENTENCES = 3

# Realistic dates: posts and comments are spread over the last year.
SEED_PERIOD_DAYS = 365
EDITED_POST_RATIO = 0.3  # share of posts that were edited later
MIN_EDIT_DELAY_DAYS = 1  # an edit comes 1 to 30 days after creation
MAX_EDIT_DELAY_DAYS = 30

SEED_BATCH_SIZE = 500
SLUG_MAX_LENGTH = 50  # default SlugField length
SLUG_SUFFIX_START = 2  # my-post, my-post-2, my-post-3, ...
SLUG_SUFFIX_RESERVE = 6  # room for a suffix like -99999
SLUG_CREATE_ATTEMPTS = 3  # tries when two posts take one slug at once
FALLBACK_SLUG = 'post'

CATEGORY_NAMES = [
    'Python',
    'Django',
    'DevOps',
    'Databases',
    'Web Development',
    'Machine Learning',
    'Testing',
    'Career',
]

TAG_NAMES = [
    'API',
    'REST',
    'ORM',
    'PostgreSQL',
    'Docker',
    'Kubernetes',
    'Git',
    'Linux',
    'Security',
    'Performance',
    'Caching',
    'Async',
    'Tutorial',
    'Best Practices',
    'Debugging',
    'Deployment',
    'Refactoring',
    'Open Source',
    'Type Hints',
    'Automation',
]

SEED_NEGATIVE_ERROR = '--{option} must not be negative (got {value}).'
SEED_NO_USERS_ERROR = (
    'Cannot create posts or comments: there are no users. '
    'Use --users or create a user first.'
)
SEED_NO_PUBLISHED_POSTS_ERROR = (
    'Cannot create comments: there are no published posts. '
    'Use --posts to create some.'
)

# --- Admin ----------------------------------------------------------------
# Posts shown when a category row is expanded in the admin list.
CATEGORY_SECTION_POSTS_LIMIT = 10
# Characters of a comment body shown in the admin list (with the ellipsis).
COMMENT_BODY_PREVIEW_LENGTH = 60
# Comments shown when a post row is expanded in the admin list.
POST_SECTION_COMMENTS_LIMIT = 10
# Comments per page in the inline on the post edit page.
POST_COMMENTS_INLINE_PER_PAGE = 10
# Dashboard
TOP_AUTHORS_LIMIT = 5
PERCENT_TOTAL = 100
CHART_HEIGHT = 320  # px
CHART_BAR_RADIUS = 6  # px
# Unfold draws bars at most 4 px wide by default, which looks like lines.
CHART_BAR_MAX_THICKNESS = 40  # px
UNCATEGORIZED_LABEL = 'No category'

# --- ORM queries (python manage.py queries) -------------------------------
POSTS_PER_PAGE = 10
POSTS_API_PAGE_SIZE = 10  # posts of one page of the API list

# --- Cache (Redis) ----------------------------------------------------
CACHE_TIMEOUT_SECONDS = 10 * 60  # categories and tags: 10 minutes
CATEGORIES_CACHE_KEY = 'categories'
TAGS_CACHE_KEY = 'tags'

# --- Email about a new comment (Celery task) ---------------------------
NEW_COMMENT_SUBJECT = 'New comment on "{title}"'
NEW_COMMENT_BODY = '{name} commented on your post "{title}":\n\n{body}\n'

NEWEST_POSTS_LIMIT = 5
TOP_AUTHORS_COUNT = 5  # users shown by query 33
PUBLISHED_FEED_SIZE = 50  # posts of query 45
NEWEST_POSTS_WITH_TAGS_SIZE = 20  # posts of query 46
FEED_SEPARATOR = ' | '  # "title | author email | category name"
TAGS_SEPARATOR = ', '  # "title: tag1, tag2"
# Newest first; the id breaks ties so that pages never overlap.
NEWEST_FIRST = ('-created_at', '-id')
OLDEST_FIRST = ('created_at', 'id')

UNCATEGORIZED_NAME = 'Uncategorized'  # shown for posts without a category

AVERAGE_DIGITS = 2  # digits after the point in the average of query 30

# Query 39: a post is hot from 10 comments, normal from 3, otherwise quiet.
POPULARITY_HOT_COMMENTS = 10
POPULARITY_NORMAL_COMMENTS = 3
POPULARITY_HOT = 'hot'
POPULARITY_NORMAL = 'normal'
POPULARITY_QUIET = 'quiet'

# A post counts as edited when updated_at is later than this after created_at.
EDITED_AFTER = timedelta(hours=1)

# The command: rows shown for a list, width of a printed row.
QUERIES_PREVIEW_ROWS = 5
QUERIES_ROW_WIDTH = 160
# Queries 40-44 change the data, so only --number runs them.
MUTATING_QUERY_NUMBERS = frozenset(range(40, 45))
UNKNOWN_QUERY_ERROR = 'There is no query #{number}. Choose from {numbers}.'
MISSING_DATA_ERROR = (
    'Query #{number} needs data that is not in the database ({error}). '
    'Run python manage.py seed first.'
)
# Statements that only control a transaction are not counted as queries.
TRANSACTION_STATEMENTS = (
    'BEGIN',
    'COMMIT',
    'ROLLBACK',
    'SAVEPOINT',
    'RELEASE',
)

# Sample arguments for the queries that need some.
SAMPLE_MISSING = 'missing'  # used when the database has no suitable row
SAMPLE_PAGE = 2
SAMPLE_DAYS = 30
SAMPLE_PERIOD_DAYS = 90  # the date range of query 14: the last 90 days
SAMPLE_CATEGORIES = 2  # categories whose slugs query 11 looks for
SAMPLE_MIN_POSTS = 10  # a tag must be used in at least 10 posts (query 34)
SAMPLE_LAST_NAME_LETTERS = 3  # letters of the last name in query 37
SAMPLE_TAG_NAME = 'Django ORM'  # query 40 creates this tag the first time
SAMPLE_OLD_DRAFT_DAYS = 90  # query 41 publishes drafts older than this
