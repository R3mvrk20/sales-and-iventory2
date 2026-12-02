from django import forms
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm, UserCreationForm

from core.forms import BootstrapMixin

from .models import User


class SetupForm(BootstrapMixin, UserCreationForm):
    """First-run form: creates the owner account and names the shop."""

    shop_name = forms.CharField(max_length=120, label="Shop name")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.OWNER
        if commit:
            user.save()
        return user


class UserCreateForm(BootstrapMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "role")


class UserEditForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "role", "is_active")
        labels = {"is_active": "Account is active (can log in)"}

    def __init__(self, *args, acting_user=None, **kwargs):
        self.acting_user = acting_user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        active = cleaned.get("is_active")
        user = self.instance
        if user.pk and self.acting_user and user.pk == self.acting_user.pk:
            if role != User.OWNER or not active:
                raise forms.ValidationError(
                    "You cannot remove your own owner access or switch off your own account. "
                    "Ask another owner to do that."
                )
        if user.pk and user.role == User.OWNER and user.is_active and (role != User.OWNER or not active):
            others = User.objects.filter(role=User.OWNER, is_active=True).exclude(pk=user.pk)
            if not others.exists():
                raise forms.ValidationError("The shop must keep at least one active owner.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        if user.role != User.OWNER:
            user.is_staff = False
            user.is_superuser = False
        if commit:
            user.save()
        return user


class OwnerSetPasswordForm(BootstrapMixin, SetPasswordForm):
    pass


class OwnPasswordChangeForm(BootstrapMixin, PasswordChangeForm):
    pass


class RecoverForm(BootstrapMixin, forms.Form):
    username = forms.CharField(label="Owner username")
    code = forms.CharField(label="Recovery code", help_text="Looks like ABCD-EFGH-JKLM-NPQR")
    new_password1 = forms.CharField(label="New password", widget=forms.PasswordInput)
    new_password2 = forms.CharField(label="New password (again)", widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("new_password1") != cleaned.get("new_password2"):
            self.add_error("new_password2", "The two passwords do not match.")
        return cleaned


class RegisterForm(BootstrapMixin, UserCreationForm):
    """Self-service sign-up that only works with an owner's username and password."""

    owner_username = forms.CharField(label="Owner username")
    owner_password = forms.CharField(label="Owner password", widget=forms.PasswordInput)

    field_order = ["username", "first_name", "last_name", "role", "password1", "password2",
                   "owner_username", "owner_password"]

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "role")
