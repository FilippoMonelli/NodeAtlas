import pytest
from django.contrib.auth import get_user_model


@pytest.fixture(autouse=True)
def _isolated_media(settings, tmp_path):
    settings.DATA_DIR = tmp_path
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast, tests only


@pytest.fixture
def users(db):
    User = get_user_model()
    return {name: User.objects.create_user(name, password="pw-" + name * 3) for name in ("anna", "bruno", "carla")}


@pytest.fixture
def login(client):
    def _login(user):
        client.force_login(user)
        return client
    return _login


def board_payload(base_rev=0, **extra):
    data = {"name": "Prova", "nodes": [{"id": "n1", "type": "source"}], "edges": []}
    data.update(extra)
    return {"data": data, "base_rev": base_rev}
