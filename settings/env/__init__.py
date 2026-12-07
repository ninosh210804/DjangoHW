"""Environment overrides and the helper that selects one of them."""

import os

from settings.conf import ENV_ID, ENV_LOCAL, ENV_PROD

SETTINGS_MODULE_VARIABLE = 'DJANGO_SETTINGS_MODULE'
SETTINGS_MODULES = {
    ENV_LOCAL: 'settings.env.local',
    ENV_PROD: 'settings.env.prod',
}


def get_settings_module() -> str:
    """Return the settings module selected by ``BLOG_ENV_ID``."""
    try:
        return SETTINGS_MODULES[ENV_ID]
    except KeyError:
        choices = ', '.join(sorted(SETTINGS_MODULES))
        raise ValueError(
            f'Unknown BLOG_ENV_ID={ENV_ID!r}; expected one of: {choices}'
        ) from None


def configure_settings_module() -> None:
    """Set DJANGO_SETTINGS_MODULE unless it is already set."""
    os.environ.setdefault(SETTINGS_MODULE_VARIABLE, get_settings_module())
