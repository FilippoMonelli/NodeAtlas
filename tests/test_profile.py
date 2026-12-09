"""User profile: personal details, picture, theme (pages, editor, admin) and the user menu in the top bar."""

from django.core.files.uploadedfile import SimpleUploadedFile

from boards.models import Board, UserProfile

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def profile_of(user):
    return UserProfile.objects.get(user=user)


def test_saves_personal_details_and_preferences(users, login):
    anna = login(users["anna"])
    response = anna.post("/profilo/", {
        "first_name": " Anna ", "last_name": "Rossi", "email": "anna@example.org",
        "phone": "+39 0522 123456", "job_title": "Sistemista", "language": "it", "theme": "dark",
    })
    assert response.status_code == 302
    users["anna"].refresh_from_db()
    assert (users["anna"].first_name, users["anna"].last_name, users["anna"].email) == ("Anna", "Rossi", "anna@example.org")
    record = profile_of(users["anna"])
    assert (record.phone, record.job_title, record.theme) == ("+39 0522 123456", "Sistemista", "dark")


def test_invalid_email_saves_nothing(users, login):
    anna = login(users["anna"])
    response = anna.post("/profilo/", {"email": "non-una-email", "phone": "123", "theme": "dark"})
    assert response.status_code == 200
    assert not UserProfile.objects.filter(user=users["anna"], phone="123").exists()


def test_unknown_theme_is_rejected(users, login):
    anna = login(users["anna"])
    anna.post("/profilo/", {"theme": "neon"})
    assert profile_of(users["anna"]).theme == ""


def test_avatar_upload_serve_and_remove(users, login):
    anna = login(users["anna"])
    anna.post("/profilo/", {"avatar": SimpleUploadedFile("me.png", PNG, content_type="image/png")})
    record = profile_of(users["anna"])
    assert record.avatar_type == "image/png" and bytes(record.avatar) == PNG
    image = anna.get("/profilo/immagine/")
    assert image.status_code == 200 and image["Content-Type"] == "image/png" and image.content == PNG
    assert "/profilo/immagine/?v=" in anna.get("/").content.decode()  # in the user menu
    anna.post("/profilo/", {"remove_avatar": "on"})
    assert profile_of(users["anna"]).avatar_type == ""
    assert anna.get("/profilo/immagine/").status_code == 404


def test_avatar_type_comes_from_the_bytes_not_from_the_upload(users, login):
    anna = login(users["anna"])
    anna.post("/profilo/", {"avatar": SimpleUploadedFile("me.png", JPEG, content_type="image/png")})
    assert profile_of(users["anna"]).avatar_type == "image/jpeg"


def test_avatar_rejects_svg_and_large_files(users, login):
    anna = login(users["anna"])
    for upload in (
        SimpleUploadedFile("x.svg", SVG, content_type="image/png"),
        SimpleUploadedFile("big.png", PNG + b"\x00" * UserProfile.AVATAR_MAX_BYTES, content_type="image/png"),
    ):
        response = anna.post("/profilo/", {"avatar": upload})
        assert response.status_code == 200
    assert not UserProfile.objects.filter(user=users["anna"]).exclude(avatar_type="").exists()


def test_avatar_is_private(users, login, client):
    assert client.get("/profilo/immagine/").status_code == 302  # sign-in required
    bruno = login(users["bruno"])
    assert bruno.get("/profilo/immagine/").status_code == 404  # everyone sees only their own


def test_theme_applies_to_pages_and_editor(users, login):
    board = Board.objects.create(name="Rete", owner=users["anna"], kind="network")
    anna = login(users["anna"])
    assert "data-theme=" not in anna.get("/").content.decode()  # automatic: follows the system
    UserProfile.objects.create(user=users["anna"], theme="dark")
    for url in ("/", f"/b/{board.public_id}/", "/profilo/"):
        assert 'data-theme="dark"' in anna.get(url).content.decode(), url


def test_theme_applies_to_admin(users, client):
    admin = users["anna"]
    admin.is_staff = admin.is_superuser = True
    admin.save()
    UserProfile.objects.create(user=admin, theme="light")
    client.force_login(admin)
    assert 'localStorage.setItem("theme", "light")' in client.get("/admin/").content.decode()


def test_quick_theme_switch(users, login):
    anna = login(users["anna"])
    response = anna.post("/profilo/tema/", {"theme": "dark"}, HTTP_X_REQUESTED_WITH="fetch")
    assert response.status_code == 204 and profile_of(users["anna"]).theme == "dark"
    response = anna.post("/profilo/tema/", {"theme": "light", "next": "/profilo/"})
    assert response["Location"] == "/profilo/" and profile_of(users["anna"]).theme == "light"
    assert anna.post("/profilo/tema/", {"theme": "light", "next": "https://evil.example/"})["Location"] == "/"
    assert anna.post("/profilo/tema/", {"theme": "neon"}).status_code == 400
    assert anna.get("/profilo/tema/").status_code == 405


def test_back_link_never_leaves_the_site(users, login):
    anna = login(users["anna"])
    page = anna.get("/profilo/?next=javascript:alert(1)").content.decode()
    assert 'href="javascript:' not in page and '<a href="/">← Indietro</a>' in page


def test_user_menu_in_the_top_bar(users, login):
    users["anna"].first_name, users["anna"].last_name = "Anna", "Rossi"
    users["anna"].save()
    board = Board.objects.create(name="Rete", owner=users["anna"], kind="network")
    anna = login(users["anna"])
    for url in ("/", f"/b/{board.public_id}/"):
        page = anna.get(url).content.decode()
        assert 'id="userMenu"' in page and "Anna Rossi" in page and ">AR<" in page  # initials without a picture
        assert 'action="/esci/"' in page and "Profilo e impostazioni" in page
    assert "Proprietario" in anna.get(f"/b/{board.public_id}/").content.decode()  # role on the board
    assert "Amministrazione" not in anna.get("/").content.decode()  # staff only


def test_directory_users_cannot_edit_name_and_email(users, login):
    user = users["bruno"]
    user.first_name, user.email = "Bruno", "bruno@ad.example"
    user.set_unusable_password()  # like a user created by LDAP sign-in
    user.save()
    bruno = login(user)
    page = bruno.get("/profilo/").content.decode()
    assert "LDAP" in page and "disabled" in page
    bruno.post("/profilo/", {"first_name": "Altro", "email": "altro@example.org", "phone": "42"})
    user.refresh_from_db()
    assert (user.first_name, user.email) == ("Bruno", "bruno@ad.example")
    assert profile_of(user).phone == "42"
