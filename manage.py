#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import sys

from settings.env import configure_settings_module


def main() -> None:
    """Pick the settings module from BLOG_ENV_ID and run the command."""
    configure_settings_module()
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Is it installed and is the virtual "
            'environment activated?'
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
