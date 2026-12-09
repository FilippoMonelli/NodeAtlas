"""Admin page for Active Directory / LDAP sign-in: form, saving and connection test."""

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from . import crypto, ldap_config
from .ldap_auth import LDAPBackend
from .models import LDAPSettings

FLAG_FIELDS = ("enabled", *ldap_config.FLAG_DEFAULTS)


class LDAPSettingsForm(forms.Form):
    enabled = forms.BooleanField(label=gettext_lazy("Accesso con Active Directory / LDAP attivo"), required=False)
    server_uri = forms.CharField(
        label=gettext_lazy("Indirizzo del server"), required=False, max_length=300,
        widget=forms.TextInput(attrs={"placeholder": "ldaps://dc01.ente.local:636"}),
        help_text=gettext_lazy("ldap:// (porta 389) oppure ldaps:// (porta 636, consigliato)."))
    bind_dn = forms.CharField(
        label=gettext_lazy("Account di servizio (DN o UPN)"), required=False, max_length=300,
        widget=forms.TextInput(attrs={"placeholder": "svc-nodeatlas@ente.local"}),
        help_text=gettext_lazy("L'account con cui l'app cerca gli utenti. Vuoto = ricerca anonima (di solito Active Directory la rifiuta)."))
    bind_password = forms.CharField(
        label=gettext_lazy("Password dell'account di servizio"), required=False, max_length=300,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}))
    clear_bind_password = forms.BooleanField(label=gettext_lazy("Rimuovi la password salvata"), required=False)
    search_base = forms.CharField(
        label=gettext_lazy("Base di ricerca"), required=False, max_length=300,
        widget=forms.TextInput(attrs={"placeholder": "DC=ente,DC=local"}),
        help_text=gettext_lazy("Da dove cercare gli utenti, es. DC=ente,DC=local o OU=Utenti,DC=ente,DC=local."))
    user_filter = forms.CharField(
        label=gettext_lazy("Filtro utente"), required=False, max_length=500,
        widget=forms.TextInput(attrs={"placeholder": ldap_config.DEFAULT_USER_FILTER}),
        help_text=gettext_lazy("Deve contenere {username}. Vuoto = accesso con nome.utente o nome.utente@dominio."))
    username_attr = forms.CharField(
        label=gettext_lazy("Attributo del nome utente"), required=False, max_length=60,
        widget=forms.TextInput(attrs={"placeholder": ldap_config.DEFAULT_USERNAME_ATTR}),
        help_text=gettext_lazy("Diventa il nome utente nell'app. Vuoto = sAMAccountName."))
    require_group = forms.CharField(
        label=gettext_lazy("Gruppo richiesto (DN)"), required=False, max_length=300,
        help_text=gettext_lazy("Se indicato entrano solo i membri di questo gruppo (in Active Directory anche tramite gruppi annidati)."))
    group_filter = forms.CharField(
        label=gettext_lazy("Filtro del gruppo (avanzato)"), required=False, max_length=500,
        help_text=gettext_lazy("Solo per directory diverse da Active Directory. Deve contenere {group}."))
    start_tls = forms.BooleanField(label=gettext_lazy("Usa StartTLS (con ldap://)"), required=False)
    verify_tls = forms.BooleanField(label=gettext_lazy("Verifica il certificato del server"), required=False)
    ca_certs_file = forms.CharField(
        label=gettext_lazy("File dei certificati CA (sul server dell'app)"), required=False, max_length=300,
        help_text=gettext_lazy("Percorso di un file .pem con la CA aziendale, se il certificato non è di una CA pubblica."))
    create_users = forms.BooleanField(
        label=gettext_lazy("Crea l'utente al primo accesso"), required=False,
        help_text=gettext_lazy("Se spento, entrano solo gli utenti già creati dal pannello."))
    # For the test only: not saved.
    test_username = forms.CharField(label=gettext_lazy("Utente di prova"), required=False, max_length=150)
    test_password = forms.CharField(
        label=gettext_lazy("Password dell'utente di prova (facoltativa)"), required=False, max_length=300,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
        help_text=gettext_lazy("Serve a provare anche l'accesso completo. Non viene salvata."))

    def __init__(self, *args, require_server=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_server = require_server  # the test needs server and search base even if LDAP is off

    def clean(self):
        data = super().clean()
        if data.get("enabled") or self.require_server:
            for name in ("server_uri", "search_base"):
                if not (data.get(name) or "").strip():
                    self.add_error(name, _("Obbligatorio."))
        uri = (data.get("server_uri") or "").strip().lower()
        if uri and not uri.startswith(("ldap://", "ldaps://")):
            self.add_error("server_uri", _("Deve iniziare con ldap:// o ldaps://."))
        for name, placeholder in (("user_filter", "username"), ("group_filter", "group")):
            template = (data.get(name) or "").strip()
            if not template:
                continue
            if "{" + placeholder + "}" not in template:
                self.add_error(name, _("Deve contenere {{{placeholder}}}.").format(placeholder=placeholder))
                continue
            try:
                template.format(**{placeholder: "x"})
            except (KeyError, IndexError, ValueError):
                self.add_error(name, _("Le parentesi graffe non sono valide: l'unico segnaposto ammesso è {{{placeholder}}}.").format(placeholder=placeholder))
        return data


def _initial(kind, value, password):
    if kind == "panel":
        cfg = ldap_config.from_row(value, password)
        cfg["enabled"] = value.enabled
        cfg["user_filter"] = value.user_filter
        cfg["username_attr"] = value.username_attr
        return cfg
    base = {"enabled": bool(value), "start_tls": False, "verify_tls": True, "create_users": True}
    if value:
        base.update({k: v for k, v in value.items() if k != "bind_password"})
        base["enabled"] = True
    return base


def _current_password(kind, value):
    """The service password in use now (from the saved row or from .env); None if the saved one cannot be decrypted."""
    if kind == "panel":
        return crypto.decrypt(value.bind_password_enc)
    return (value or {}).get("bind_password", "")


def ldap_settings_view(request, admin_site, model_admin):
    """Configuration form. Superusers only: choosing a server the app connects to is a sensitive decision."""
    if not (request.user.is_active and request.user.is_superuser):
        raise PermissionDenied
    kind, value = ldap_config.source()
    steps = None
    stored_password = _current_password(kind, value)  # decrypted once
    password_lost = kind == "panel" and bool(value.bind_password_enc) and stored_password is None
    has_password = bool(stored_password)

    if request.method == "POST":
        testing = "_test" in request.POST
        form = LDAPSettingsForm(request.POST, require_server=testing)
        if form.is_valid():
            data = form.cleaned_data
            if data["bind_password"]:
                password = data["bind_password"]
            elif data["clear_bind_password"]:
                password = ""
            else:
                password = stored_password or ""
            if testing:
                steps = LDAPBackend().diagnose(
                    ldap_config.build(data, password), data["test_username"], data["test_password"])
            else:
                row = value if kind == "panel" else LDAPSettings()
                for name in ldap_config.TEXT_FIELDS:
                    setattr(row, name, data[name].strip())
                for name in FLAG_FIELDS:
                    setattr(row, name, data[name])
                row.bind_password_enc = crypto.encrypt(password)
                row.updated_by = request.user
                row.save()
                model_admin.log_change(request, row, _("Configurazione LDAP modificata (i valori, e la password, non sono registrati)."))
                messages.success(request, _("Configurazione salvata."))
                return HttpResponseRedirect(request.path)
    else:
        form = LDAPSettingsForm(initial=_initial(kind, value, stored_password or ""))

    active = ldap_config.effective() is not None
    context = {
        **admin_site.each_context(request),
        "title": LDAPSettings._meta.verbose_name,
        "opts": LDAPSettings._meta,
        "form": form,
        "steps": steps,
        "source": kind,
        "active": active,
        "has_password": has_password,
        "password_lost": password_lost,
        "updated_at": value.updated_at if kind == "panel" else None,
        "updated_by": value.updated_by if kind == "panel" else None,
    }
    return TemplateResponse(request, "admin/boards/ldap_settings.html", context)
