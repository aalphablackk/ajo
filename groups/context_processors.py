from .models import GroupNotification


def ajo_notifications(request):
    if not request.user.is_authenticated:
        return {
            "ajo_unread_notification_count": 0,
        }

    unread_count = GroupNotification.objects.filter(
        recipient=request.user,
        is_read=False,
    ).count()

    return {
        "ajo_unread_notification_count": unread_count,
    }