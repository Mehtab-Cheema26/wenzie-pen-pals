from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods
from rest_framework.authtoken.models import Token

from send.forms import CustomUserCreationForm


class AccountLoginView(LoginView):
    template_name = "send/login.html"

    def wants_json(self):
        accept = self.request.headers.get("Accept", "")
        return (
            "application/json" in accept or accept == "*/*"
            or self.request.headers.get("X-Requested-With") == "XMLHttpRequest"
        )

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.wants_json():
            token, _ = Token.objects.get_or_create(user=form.get_user())
            return JsonResponse({"token": token.key})
        return response

    def form_invalid(self, form):
        if self.wants_json():
            return JsonResponse({"error": "Invalid credentials"}, status=400)
        return super().form_invalid(form)


@require_http_methods(["GET", "POST"])
def register(request):
    next_url = request.POST.get("next") or request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = ""
    form = CustomUserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError:
            form.add_error("username", "That username is already taken.")
        else:
            login(request, user)
            return redirect(next_url or "letter")
    return render(request, "send/register.html", {"form": form, "next": next_url})
