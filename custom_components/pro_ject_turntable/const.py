"""Constants for Pro-Ject streaming turntables."""

from datetime import timedelta
from enum import StrEnum

DOMAIN = "pro_ject_turntable"
MANUFACTURER = "Pro-Ject"
SCAN_INTERVAL = timedelta(seconds=30)
# While the turntable reports changes itself, reading everything is only a safety net.
SCAN_INTERVAL_PUSH = timedelta(minutes=5)
PUSH_RETRY = 30

CONF_ACCESS = "settings_access"
CONF_USERS = "allowed_users"


class Access(StrEnum):
    """Who may change settings. Everyone may turn the turntable on and off."""

    EVERYONE = "everyone"
    ADMINS = "admins"
    SELECTED = "selected"


DEFAULT_ACCESS = Access.ADMINS
