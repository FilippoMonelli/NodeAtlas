"""
Where the LDAP configuration comes from: the row saved from the panel, otherwise the .env variables.

The format is always that of settings.LDAP_AUTH (a dict), or None if LDAP is off.
"""

from django.conf import settings

from . import crypto

DEFAULT_USER_FILTER = "(|(sAMAccountName={username})(userPrincipalName={username}))"
DEFAULT_USERNAME_ATTR = "sAMAccountName"

TEXT_FIELDS = ("server_uri", "bind_dn", "search_base", "user_filter", "username_attr", "ca_certs_file", "require_group", "group_filter")
FLAG_DEFAULTS = {"start_tls": False, "verify_tls": True, "create_users": True}


def build(values, password: str = "") -> dict:
    """
    The configuration dict from the field values (a mapping: the .env variables, the admin form
    or a saved row), with the defaults for what is empty.
    """
    text = {name: str(values.get(name) or "").strip() for name in TEXT_FIELDS}
    text["user_filter"] = text["user_filter"] or DEFAULT_USER_FILTER
    text["username_attr"] = text["username_attr"] or DEFAULT_USERNAME_ATTR
    flags = {name: bool(values.get(name, default)) for name, default in FLAG_DEFAULTS.items()}
    return {**text, **flags, "bind_password": password or ""}


def from_row(row, password: str | None = None) -> dict:
    """The configuration dict of an LDAPSettings row (the password decrypted, unless given; '' if that fails)."""
    if password is None:
        password = crypto.decrypt(row.bind_password_enc)
    return build({name: getattr(row, name) for name in (*TEXT_FIELDS, *FLAG_DEFAULTS)}, password)


def source():
    """('panel', row) if there is a saved configuration, ('env', dict|None) otherwise."""
    from .models import LDAPSettings

    row = LDAPSettings.load()
    if row is not None:
        return "panel", row
    return "env", getattr(settings, "LDAP_AUTH", None)


def effective():
    """The configuration in use now, or None if LDAP sign-in is off or incomplete."""
    kind, value = source()
    if kind == "panel":
        if not value.enabled:
            return None
        cfg = from_row(value)
    else:
        cfg = value
    if not cfg or not cfg.get("server_uri") or not cfg.get("search_base"):
        return None
    return cfg
