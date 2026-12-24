from django.contrib import admin
from django.contrib.auth.views import LogoutView
from django.urls import include, path
from django.views.generic import RedirectView
from rest_framework.authtoken.views import obtain_auth_token

from send import views as send_views

from . import views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="letter"), name="home"),
    path("admin/", admin.site.urls),
    path("api/", include("send.urls")),
    path("api-token-auth/", obtain_auth_token, name="api_token_auth"),
    path("login/", views.AccountLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="home"), name="logout"),
    path("register/", views.register, name="register"),
    path("inbox/", send_views.inbox_view, name="inbox"),
    path("letter/", send_views.letter_view, name="letter"),
    path("notifications/", send_views.notifications_view, name="notifications"),
]
