"""Celery tasks of the blog app."""

import logging

from celery import shared_task

from django.conf import settings
from django.core.mail import send_mail

from apps.blog.constants import NEW_COMMENT_BODY, NEW_COMMENT_SUBJECT
from apps.blog.models import Comment

logger = logging.getLogger(__name__)


@shared_task
def send_new_comment_email(comment_id: int) -> None:
    """Tell the author of a post that somebody commented on it.

    The task gets an id, not the comment: it runs in another process, and
    the arguments travel through Redis as JSON.
    """
    try:
        # One query: the comment, its author, the post and the post's author.
        comment = Comment.objects.select_related('author', 'post__author').get(
            pk=comment_id
        )
    except Comment.DoesNotExist:
        logger.warning('Comment %s is gone, no email is sent', comment_id)
        return

    post = comment.post
    if comment.author_id == post.author_id:
        return  # nobody needs a message about their own comment

    # A line break in the title would be a bad email header.
    title = ' '.join(post.title.split())
    send_mail(
        subject=NEW_COMMENT_SUBJECT.format(title=title),
        message=NEW_COMMENT_BODY.format(
            name=f'{comment.author.first_name} {comment.author.last_name}',
            title=title,
            body=comment.body,
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[post.author.email],
    )
