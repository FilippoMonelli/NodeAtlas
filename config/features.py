"""
Optional features. The core (boards, documentation, inventory of what is drawn) is always there; the parts
below can be switched off, and an installation without their code (such as a release without them)
simply does not have them.

    NODEATLAS_FEATURES unset          every feature whose code is present
    NODEATLAS_FEATURES=vault,scan     only these (and only if their code is present)
    NODEATLAS_FEATURES=none           none of them

Code of the core must not import a feature's modules directly: it asks `enabled(name)` first, or the feature
plugs itself in (URLs, apps, middleware) through the lists below.
"""

import importlib.util
import os

# name -> what the feature brings. `module` tells whether its code is present.
FEATURES = {
    # KeePass vaults (vault/, web/js/vault/)
    "vault": {"module": "vault", "apps": ["vault"], "urls": [("vault/", "vault.urls")]},
    # Network scan, discovered devices, live status of the nodes (scanning/, netscan/, agent/)
    "scan": {"module": "scanning", "apps": ["scanning"], "urls": [("", "scanning.urls")]},
    # Agents on the machines that push their inventory and metrics (hostagent/, inventory/host_agent*.py)
    "agents": {"module": "inventory.host_agent_api", "apps": [], "urls": [("", "inventory.host_agent_urls")]},
    # Network status dashboard and office screen (dashboard/)
    "dashboard": {
        "module": "dashboard", "apps": ["dashboard"], "urls": [("", "dashboard.urls")],
        "middleware": ["dashboard.middleware.KioskMiddleware"],
    },
}


def present(name: str) -> bool:
    try:
        return importlib.util.find_spec(FEATURES[name]["module"]) is not None
    except ModuleNotFoundError:  # a parent package is missing
        return False


def from_environment(value: str | None = None) -> frozenset[str]:
    """The features switched on: asked for (all by default) and with their code present."""
    value = os.environ.get("NODEATLAS_FEATURES") if value is None else value
    if value is None or not value.strip():
        wanted = set(FEATURES)
    elif value.strip().lower() == "none":
        wanted = set()
    else:
        wanted = {item.strip().lower() for item in value.split(",") if item.strip()}
        unknown = wanted - set(FEATURES)
        if unknown:
            from django.core.exceptions import ImproperlyConfigured

            raise ImproperlyConfigured(
                f"NODEATLAS_FEATURES: unknown feature(s) {', '.join(sorted(unknown))}; "
                f"known: {', '.join(FEATURES)} (or 'none')."
            )
    return frozenset(name for name in FEATURES if name in wanted and present(name))


def collect(enabled_features, key: str) -> list:
    return [item for name in FEATURES if name in enabled_features for item in FEATURES[name].get(key, [])]


def enabled(name: str) -> bool:
    """For code running inside Django: is this feature on?"""
    from django.conf import settings

    return name in settings.FEATURES
