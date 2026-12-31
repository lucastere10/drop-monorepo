from django.urls import path

from accounts.views_auth import (
    LogoutView,
    MagicLinkRequestView,
    MagicLinkVerifyView,
    MeView,
    RefreshView,
)

urlpatterns = [
    path("magic-link/", MagicLinkRequestView.as_view()),
    path("magic-link/verify/", MagicLinkVerifyView.as_view()),
    path("token/refresh/", RefreshView.as_view()),
    path("logout/", LogoutView.as_view()),
    path("me/", MeView.as_view()),
]
