from rest_framework import serializers


class CurrentUserSerializer(serializers.Serializer):
    """Expose only the account fields intended for the authenticated user."""

    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    email_verified = serializers.BooleanField(read_only=True)
