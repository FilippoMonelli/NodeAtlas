"""Optional features (config/features.py): chosen with NODEATLAS_FEATURES, only when their code is present."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from config import features


def test_all_present_features_by_default(monkeypatch):
    monkeypatch.setattr(features, "present", lambda name: name != "vault")
    assert features.from_environment("") == {"scan", "agents", "dashboard"}


def test_only_the_listed_ones_and_none(monkeypatch):
    monkeypatch.setattr(features, "present", lambda name: True)
    assert features.from_environment(" Vault , scan ") == {"vault", "scan"}
    assert features.from_environment("none") == frozenset()


def test_a_listed_feature_without_its_code_stays_off(monkeypatch):
    monkeypatch.setattr(features, "present", lambda name: name == "scan")
    assert features.from_environment("vault,scan") == {"scan"}


def test_unknown_names_are_refused():
    with pytest.raises(ImproperlyConfigured, match="scna"):
        features.from_environment("scna")


def test_a_missing_package_is_not_present(monkeypatch):
    monkeypatch.setitem(features.FEATURES, "ghost", {"module": "no_such_package.sub"})
    assert features.present("ghost") is False


def test_collect_keeps_the_order_of_the_features():
    assert features.collect({"dashboard", "vault"}, "apps") == ["vault", "dashboard"]
    assert features.collect(set(), "urls") == []


@pytest.mark.django_db
def test_switched_off_features_leave_no_menu_entries(settings, users, login):
    import config.urls  # noqa: F401 - the URLs are built once, with the features of the test settings

    settings.FEATURES = frozenset()
    page = login(users["anna"]).get("/").content.decode()
    assert "/vault/" not in page and "/dashboard/" not in page


def test_the_core_imports_no_feature_package():
    """
    boards, wiki, inventory and config never import a feature's code (it may not be installed), except inside an
    `if features.enabled("..."):` block.
    """
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    feature_modules = {"vault", "scanning", "dashboard", "netscan", "inventory.host_agent_api", "inventory.host_agents"}
    allowed = {"inventory/host_agent_api.py", "inventory/host_agents.py", "inventory/host_agent_urls.py", "config/features.py"}
    wrong = []
    for package in ("boards", "wiki", "inventory", "config"):
        for path in (root / package).rglob("*.py"):
            rel = path.relative_to(root).as_posix()
            if rel in allowed:
                continue
            tree = ast.parse(path.read_text())
            guarded = set()
            for node in ast.walk(tree):
                if (isinstance(node, ast.If) and isinstance(node.test, ast.Call)
                        and getattr(node.test.func, "attr", "") == "enabled"):
                    guarded.update(id(child) for part in node.body for child in ast.walk(part))
            for node in ast.walk(tree):
                if id(node) in guarded:
                    continue
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    base = node.module
                    if node.level:  # relative import inside the package
                        base = ".".join([*rel.split("/")[: -node.level], node.module])
                    names = [base, *(f"{base}.{alias.name}" for alias in node.names)]
                for name in names:
                    if any(name == m or name.startswith(m + ".") for m in feature_modules):
                        wrong.append(f"{rel}: {name}")
    assert wrong == []
