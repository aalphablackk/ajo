from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsVerifiedActiveUser
from .serializers import CurrentUserSerializer


class CurrentUserView(APIView):
    """
    Return the authenticated account's safe profile fields.

    Session authentication is intentionally used for this first internal
    foundation. A separate external-client authentication mechanism must
    be designed and reviewed before any public API exposure.
    """

    permission_classes = [IsAuthenticated, IsVerifiedActiveUser]

    def get(self, request):
        serializer = CurrentUserSerializer(request.user)
        return Response({"data": serializer.data})
