from django.urls import path, reverse_lazy
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required

from . import views

app_name = "accounts"

urlpatterns = [
    path("privacy/", views.privacy_policy_view, name="privacy_policy"),
    path("terms/", views.terms_of_service_view, name="terms_of_service"),
    path("support/", views.support_ticket_list_view, name="support_tickets"),
    path("support/new/", views.support_ticket_create_view, name="support_ticket_create"),
    path("support/<uuid:reference>/", views.support_ticket_detail_view, name="support_ticket_detail"),
    path("support/<uuid:reference>/reply/", views.support_ticket_reply_view, name="support_ticket_reply"),
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("owner-access/request/", views.owner_access_request_view, name="owner_access_request"),
    path("profile/edit/", views.profile_edit_view, name="profile_edit"),
    path("verify-email/<uidb64>/<token>/", views.verify_email, name="verify_email"),
    path("email-verification/resend/", views.resend_email_verification, name="resend_email_verification"),
    path(
        "password-reset/",
        views.RateLimitedPasswordResetView.as_view(
            template_name="accounts/password_reset_form.html",
            email_template_name="accounts/password_reset_email.txt",
            html_email_template_name="accounts/password_reset_email.html",
            subject_template_name="accounts/password_reset_subject.txt",
            success_url=reverse_lazy("accounts:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="accounts/password_reset_done.html",
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html",
            success_url=reverse_lazy("accounts:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "password-reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="accounts/password_reset_complete.html",
        ),
        name="password_reset_complete",
    ),
    path(
        "password-change/",
        auth_views.PasswordChangeView.as_view(
            template_name="accounts/password_change_form.html",
            success_url=reverse_lazy("accounts:password_change_done"),
        ),
        name="password_change",
    ),
    path(
        "password-change/done/",
        login_required(
            auth_views.PasswordChangeDoneView.as_view(
                template_name="accounts/password_change_done.html",
            )
        ),
        name="password_change_done",
    ),
]
