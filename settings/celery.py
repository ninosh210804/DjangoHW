"""The Celery app of the project; the queue lives in Redis."""

from celery import Celery

from settings.env import configure_settings_module

# The same choice of the settings module as in manage.py (BLOG_ENV_ID).
configure_settings_module()

app = Celery('blog')
# Every Django setting that starts with CELERY_ is a Celery setting.
app.config_from_object('django.conf:settings', namespace='CELERY')
# Find tasks.py in every installed app.
app.autodiscover_tasks()
