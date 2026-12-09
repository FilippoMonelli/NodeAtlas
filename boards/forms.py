"""Forms for the server pages. For now: the user profile."""

from django import forms
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import UserProfile


class ProfileForm(forms.Form):
    """
    Personal details and preferences. First name, last name and email go on the User model; the rest on UserProfile.
    For users who sign in with LDAP, first name, last name and email come from the directory at each sign-in:
    the form shows them read-only instead of letting users edit them only to lose the changes.
    """

    first_name = forms.CharField(label=gettext_lazy("Nome"), max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "given-name"}))
    last_name = forms.CharField(label=gettext_lazy("Cognome"), max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "family-name"}))
    email = forms.EmailField(label=gettext_lazy("Email"), required=False, widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    phone = forms.CharField(label=gettext_lazy("Telefono"), max_length=40, required=False, widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}))
    job_title = forms.CharField(label=gettext_lazy("Ruolo o mansione"), max_length=120, required=False)
    language = forms.ChoiceField(label=gettext_lazy("Lingua dell’interfaccia"), choices=UserProfile.LANGUAGES, required=False)
    theme = forms.ChoiceField(label=gettext_lazy("Tema"), choices=UserProfile.THEMES, required=False, widget=forms.RadioSelect)
    avatar = forms.FileField(
        label=gettext_lazy("Immagine del profilo"), required=False,
        widget=forms.FileInput(attrs={"accept": ",".join(UserProfile.AVATAR_TYPES), "class": "visually-hidden"}),
    )
    remove_avatar = forms.BooleanField(label=gettext_lazy("Rimuovi l’immagine"), required=False)

    DIRECTORY_FIELDS = ("first_name", "last_name", "email")

    def __init__(self, *args, user, profile, **kwargs):
        initial = {
            "first_name": user.first_name, "last_name": user.last_name, "email": user.email,
            "phone": profile.phone, "job_title": profile.job_title,
            "language": profile.language, "theme": profile.theme,
        }
        super().__init__(*args, initial=initial, **kwargs)
        self.user, self.profile = user, profile
        self.from_directory = not user.has_usable_password()
        if self.from_directory:
            for name in self.DIRECTORY_FIELDS:
                self.fields[name].disabled = True
                self.fields[name].help_text = _("Arriva dalla directory aziendale (LDAP) a ogni accesso.")

    def clean_avatar(self):
        upload = self.cleaned_data.get("avatar")
        if not upload:
            return None
        if upload.size > UserProfile.AVATAR_MAX_BYTES:
            raise forms.ValidationError(_("L’immagine è troppo grande (massimo {size} MB).").format(size=UserProfile.AVATAR_MAX_BYTES // (1024 * 1024)))
        data = upload.read()
        if not UserProfile.sniff_image(data):
            raise forms.ValidationError(_("Formato non supportato: usa un’immagine PNG, JPEG, WebP o GIF."))
        return data

    def save(self):
        data = self.cleaned_data
        if not self.from_directory:
            for name in self.DIRECTORY_FIELDS:
                setattr(self.user, name, data[name].strip())
            self.user.save(update_fields=list(self.DIRECTORY_FIELDS))
        profile = self.profile
        profile.phone = data["phone"].strip()
        profile.job_title = data["job_title"].strip()
        profile.language = data["language"]
        profile.theme = data["theme"]
        if data.get("avatar"):
            profile.set_avatar(data["avatar"])
        elif data.get("remove_avatar"):
            profile.set_avatar(b"")
        profile.save()
        return profile
