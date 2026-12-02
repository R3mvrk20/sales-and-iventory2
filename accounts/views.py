from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from core.models import ShopSettings
from core.services import log_activity

from . import recovery, throttle
from .forms import (OwnerSetPasswordForm, OwnPasswordChangeForm, RecoverForm, RegisterForm,
                    SetupForm, UserCreateForm, UserEditForm)
from .models import User
from .permissions import owner_required


class SISLoginView(LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        # No accounts yet -> first-run setup.
        if not User.objects.exists():
            return redirect("accounts:setup")
        return super().dispatch(request, *args, **kwargs)


def setup(request):
    if User.objects.exists():
        return redirect("accounts:login")
    if request.method == "POST":
        form = SetupForm(request.POST)
        if form.is_valid():
            user = form.save()
            shop = ShopSettings.get()
            shop.shop_name = form.cleaned_data["shop_name"]
            shop.save()
            log_activity(user, "Setup", "Shop created and owner account registered.")
            login(request, user)
            code = recovery.set_new_code()
            return render(request, "accounts/recovery_code.html", {
                "code": code, "intro": "Your shop is ready.",
                "next_url": "core:dashboard", "next_label": "I have saved it - continue",
            })
    else:
        form = SetupForm()
    return render(request, "accounts/setup.html", {"form": form})


# ---------------- owner: manage users ----------------
@owner_required
def user_list(request):
    users = User.objects.order_by("-is_active", "role", "username")
    return render(request, "accounts/user_list.html", {"users": users, "has_code": bool(ShopSettings.get().recovery_code_hash)})


@owner_required
def user_add(request):
    form = UserCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        log_activity(request.user, "User created", f"{user.username} ({user.get_role_display()})")
        messages.success(request, f"Account {user.username} created.")
        return redirect("accounts:user_list")
    return render(request, "form_page.html", {
        "title": "Add user", "subtitle": "Choose a role carefully: it decides what this person can see and do.",
        "form": form, "submit_label": "Create account", "back_url": "accounts:user_list",
    })


@owner_required
def user_edit(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = UserEditForm(request.POST or None, instance=target, acting_user=request.user)
    if request.method == "POST" and form.is_valid():
        changed = ", ".join(form.changed_data)
        form.save()
        if changed:
            log_activity(request.user, "User edited", f"{target.username}: changed {changed}")
        messages.success(request, f"{target.username} updated.")
        return redirect("accounts:user_list")
    return render(request, "form_page.html", {
        "title": f"Edit {target.username}", "form": form, "submit_label": "Save changes",
        "back_url": "accounts:user_list",
        "subtitle": "Switch an account off instead of deleting it, so past sales keep their cashier name.",
    })


@owner_required
def user_set_password(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = OwnerSetPasswordForm(target, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_activity(request.user, "Password reset", f"Owner set a new password for {target.username}")
        messages.success(request, f"New password set for {target.username}.")
        return redirect("accounts:user_list")
    return render(request, "form_page.html", {
        "title": f"Set a new password for {target.username}", "form": form,
        "submit_label": "Set password", "back_url": "accounts:user_list",
        "subtitle": "They will be signed out and must use the new password.",
    })


# ---------------- everyone: change own password ----------------
class SISPasswordChangeView(PasswordChangeView):
    form_class = OwnPasswordChangeForm
    template_name = "form_page.html"
    success_url = reverse_lazy("core:dashboard")
    extra_context = {"title": "Change my password", "submit_label": "Change password", "back_url": "core:dashboard"}

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(self.request.user, "Password changed", "")
        messages.success(self.request, "Your password was changed.")
        return response


# ---------------- recovery code ----------------
@owner_required
@require_POST
def recovery_new(request):
    code = recovery.set_new_code()
    log_activity(request.user, "Recovery code created", "")
    return render(request, "accounts/recovery_code.html", {
        "code": code, "intro": "A new recovery code was created. Any older code no longer works.",
        "next_url": "accounts:user_list", "next_label": "I have saved it - continue",
    })


def recover(request):
    """Forgot the owner password? Reset it with the recovery code."""
    form = RecoverForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        user = User.objects.filter(username=data["username"], is_active=True).first()
        status = recovery.check_code(data["code"], allowed=bool(user and user.is_owner))
        if status == recovery.NONE:
            form.add_error(None, "No recovery code has been created on this computer, so it cannot be used.")
        elif status == recovery.LOCKED:
            form.add_error(None, "Too many wrong tries. Please wait 15 minutes and try again.")
        elif status == recovery.INVALID:
            form.add_error(None, "The username or recovery code is not right.")
        else:
            try:
                validate_password(data["new_password1"], user)
            except ValidationError as error:
                form.add_error("new_password1", error)
            else:
                user.set_password(data["new_password1"])
                user.save(update_fields=["password"])
                new_code = recovery.set_new_code()
                log_activity(user, "Password reset", "Owner password reset with the recovery code.")
                return render(request, "accounts/recovery_code.html", {
                    "code": new_code,
                    "intro": "Your password was changed. The code you just used no longer works.",
                    "next_url": "accounts:login", "next_label": "I have saved it - go to log in",
                })
    return render(request, "accounts/recover.html", {"form": form})


# ---------------- create an account with owner approval ----------------
def register(request):
    """Anyone can fill this in, but an owner must type their own username and password."""
    if not User.objects.exists():
        return redirect("accounts:setup")
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        if throttle.is_locked("register"):
            form.add_error(None, "Too many wrong owner passwords. Please wait 15 minutes and try again.")
        elif form.is_valid():
            data = form.cleaned_data
            owner = authenticate(request, username=data["owner_username"], password=data["owner_password"])
            if owner is None or not owner.is_owner:
                throttle.register_failure("register")
                form.add_error(None, "The owner username or password is not right.")
            else:
                throttle.clear("register")
                user = form.save()
                log_activity(owner, "User created", f"{user.username} ({user.get_role_display()}), approved by {owner.username}")
                messages.success(request, f"Account {user.username} was created. You can log in now.")
                return redirect("accounts:login")
    return render(request, "accounts/register.html", {"form": form})
