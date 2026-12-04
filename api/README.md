# AjoCircle API (Internal)

## Status

The versioned API is an internal implementation capability. It is not a
public integration, and no external-client access or public availability
is promised by this documentation.

## Version 1 foundation

Base path: `/api/v1/`

### Current-user profile

- `GET /api/v1/me/`
- Requires an authenticated, active account with a verified email address.
- Uses Django session authentication in this initial internal foundation.
- Returns only the authenticated user's ID, email, full name and email
  verification status.

## Security boundaries

- Anonymous requests are rejected.
- Inactive and email-unverified accounts are rejected.
- The endpoint does not accept a user ID and cannot be used to retrieve
  another user's profile.
- Passwords, authentication secrets and private account fields are never
  serialized.
- Session-authenticated unsafe requests remain subject to Django REST
  Framework's CSRF protection.

## Development

Run the focused API tests:

```cmd
python manage.py test api
```

Run the full project test suite before merging.

## Not yet implemented

Group, membership, cycle, round, contribution and payout endpoints are
not available yet. They will be added only after each operation is mapped
to the existing group services and access rules. Contribution and payout
operations remain manual records; AjoCircle does not receive, hold or
transfer group funds.

External-client authentication, rate limiting policy, API version support
policy and any public exposure require separate design and approval.
