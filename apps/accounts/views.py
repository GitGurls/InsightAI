from django import forms
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction
from django.shortcuts import redirect, render

from .models import UserProfile, Workspace


class Registration(UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = get_user_model()
        fields = ("username", "email")

    def clean_username(self):
        name = super().clean_username()
        if name.startswith(("__insight_", "guest_")):
            raise forms.ValidationError("Choose another username.")
        return name

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email


class Profile(forms.Form):
    first_name = forms.CharField(label="Display name", max_length=80)
    role = forms.CharField(max_length=80, required=False)
    workspace = forms.CharField(max_length=80)


@transaction.atomic
def signup(request):
    form = Registration(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        Workspace.objects.create(owner=user)
        UserProfile.objects.create(user=user)
        login(request, user)
        return redirect("/app/")
    return render(request, "registration/login.html", {"form": form, "signup": True})


@login_required
def profile(request):
    ws, _ = Workspace.objects.get_or_create(owner=request.user)
    info, _ = UserProfile.objects.get_or_create(user=request.user)
    form = Profile(
        request.POST or None,
        initial=dict(
            first_name=request.user.first_name or request.user.username,
            role=info.role,
            workspace=ws.name,
        ),
    )
    if request.method == "POST" and form.is_valid():
        request.user.first_name = form.cleaned_data["first_name"]
        info.role = form.cleaned_data["role"]
        ws.name = form.cleaned_data["workspace"]
        for record in [request.user, info, ws]:
            record.save()
        return redirect("/app/")
    return render(request, "registration/login.html", dict(form=form, profile=True))
