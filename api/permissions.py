from rest_framework.permissions import BasePermission


class IsVerifiedActiveUser(BasePermission):
    """
    Require an authenticated, active account with a verified email address.

    API access follows the same email-verification boundary as the
    AjoCircle account workflow.
    """

    message = "An active account with a verified email address is required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.email_verified
        )
