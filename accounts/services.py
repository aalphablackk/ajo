from django.core.exceptions import ValidationError
from django.db import transaction

from .models import AjoOwnerAccessRequest, User


@transaction.atomic
def submit_ajo_owner_request(*, user, cleaned_data):
    """Create one pending request per account, safely handling repeat submits."""
    locked_user = User.objects.select_for_update().get(pk=user.pk)

    if AjoOwnerAccessRequest.objects.filter(
        user=locked_user,
        status=AjoOwnerAccessRequest.Status.APPROVED,
    ).exists():
        raise ValidationError("You already have permission to create Ajo groups.")

    if AjoOwnerAccessRequest.objects.filter(
        user=locked_user,
        status=AjoOwnerAccessRequest.Status.PENDING,
    ).exists():
        raise ValidationError("You already have a request waiting for review.")

    return AjoOwnerAccessRequest.objects.create(
        user=locked_user,
        **cleaned_data,
    )
