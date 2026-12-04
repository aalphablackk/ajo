from django.urls import path

from .views import (
    CurrentUserView, GroupListView, GroupDetailView, GroupMembershipListView,
    CycleListView, CycleDetailView, RoundListView,
    ContributionListCreateView, ContributionReviewView,
    PayoutListCreateView, PayoutRecipientActionView,
)

app_name = "api"

urlpatterns = [
    path("me/", CurrentUserView.as_view(), name="current_user"),
    path("groups/", GroupListView.as_view(), name="group_list"),
    path("groups/<int:group_id>/", GroupDetailView.as_view(), name="group_detail"),
    path("groups/<int:group_id>/memberships/", GroupMembershipListView.as_view(), name="membership_list"),
    path("groups/<int:group_id>/cycles/", CycleListView.as_view(), name="cycle_list"),
    path("groups/<int:group_id>/cycles/<int:cycle_id>/", CycleDetailView.as_view(), name="cycle_detail"),
    path("groups/<int:group_id>/cycles/<int:cycle_id>/rounds/", RoundListView.as_view(), name="round_list"),
    path("groups/<int:group_id>/contributions/", ContributionListCreateView.as_view(), name="contribution_list_create"),
    path("groups/<int:group_id>/contributions/<int:submission_id>/<str:action>/", ContributionReviewView.as_view(), name="contribution_review"),
    path("groups/<int:group_id>/payouts/", PayoutListCreateView.as_view(), name="payout_list_create"),
    path("groups/<int:group_id>/payouts/<int:payout_id>/<str:action>/", PayoutRecipientActionView.as_view(), name="payout_action"),
]
