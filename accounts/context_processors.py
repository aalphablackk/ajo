from accounts.models import AjoOwnerAccessRequest


def ajo_owner_access(request):
    user = request.user
    has_access = False
    if user.is_authenticated:
        has_access = user.is_superuser or AjoOwnerAccessRequest.objects.filter(
            user=user,
            status=AjoOwnerAccessRequest.Status.APPROVED,
        ).exists()
    return {"has_ajo_owner_access": has_access}
