"""Data needed by every page: the application name, and the signed-in user's theme, profile picture, display name."""

import re

from django.conf import settings
from django.urls import reverse

from .models import UserProfile


def initials(user) -> str:
    parts = [p for p in (user.first_name.strip(), user.last_name.strip()) if p]
    if parts:
        return "".join(p[0] for p in parts[:2]).upper()
    return (user.get_username()[:2] or "?").upper()


def account(request):
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False):
        return {"account": None}
    profile = UserProfile.of_request(request)
    full_name = user.get_full_name().strip()
    avatar_url = ""
    if profile and profile.avatar_type:
        stamp = int(profile.avatar_updated.timestamp()) if profile.avatar_updated else 0
        avatar_url = f"{reverse('profile-avatar')}?v={stamp}"
    return {"account": {
        "theme": profile.theme if profile else "",
        "avatar_url": avatar_url,
        "initials": initials(user),
        "display_name": full_name or user.get_username(),
        "full_name": full_name,
        "email": user.email,
        "job_title": profile.job_title if profile else "",
        "themes": UserProfile.THEMES,
    }}


def logo_parts(name: str) -> tuple[str, str]:
    """
    The logo draws the first part of the name in bold: what comes before the first "-" ("ACME-Infra" -> "ACME",
    "-Infra"), otherwise the first word of a name in camel case ("NodeAtlas" -> "Node", "Atlas").
    """
    head, dash, tail = name.partition("-")
    if dash:
        return head, dash + tail
    match = re.match(r"^([A-Z][a-z0-9]+)([A-Z].*)$", name)
    return (match.group(1), match.group(2)) if match else ("", name)


def branding(request):
    """
    APP_NAME for titles; FEATURES (config/features.py) for the menus; APP_NAME_HEAD/APP_NAME_TAIL for the logo;
    SOURCE_CODE_URL for the link to the source code (user menu, sign-in page).
    """
    head, tail = logo_parts(settings.APP_NAME)
    return {"APP_NAME": settings.APP_NAME, "APP_NAME_HEAD": head, "APP_NAME_TAIL": tail,
            "FEATURES": settings.FEATURES, "SOURCE_CODE_URL": settings.SOURCE_CODE_URL}
