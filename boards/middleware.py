"""Interface language: the one chosen in the user's profile; if nothing was chosen, the browser's."""

from django.middleware.locale import LocaleMiddleware
from django.utils import translation

SUPPORTED = ("it", "en")


def profile_language(request) -> str:
    """The language saved in the profile ('' if not chosen or if the user is not authenticated)."""
    from .models import UserProfile

    profile = UserProfile.of_request(request)
    value = profile.language if profile else ""
    return value if value in SUPPORTED else ""


class UserLanguageMiddleware(LocaleMiddleware):
    """
    Replaces LocaleMiddleware: first the profile language, then the browser's (Accept-Language
    header, Italian or English only; any other language → Italian). Must come after authentication.
    """

    def process_request(self, request):
        language = profile_language(request)
        if not language:
            language = translation.get_language_from_request(request, check_path=False)
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()
