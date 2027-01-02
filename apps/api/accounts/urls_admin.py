from django.urls import path

from accounts.views_admin import (
    OverviewView,
    ReportsView,
    UserCreditsView,
    UserDetailView,
    UsersView,
)

urlpatterns = [
    path("overview/", OverviewView.as_view()),
    path("users/", UsersView.as_view()),
    path("users/<uuid:user_id>/", UserDetailView.as_view()),
    path("users/<uuid:user_id>/credits/", UserCreditsView.as_view()),
    path("reports/", ReportsView.as_view()),
]
