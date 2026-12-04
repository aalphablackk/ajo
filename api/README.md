# AjoCircle API (Internal)

## Status and access boundary

This is a private, internal API implementation. It is not a public integration
or an announcement of external API availability. It currently uses Django
session authentication only. Do not issue API credentials or expose these
routes to external clients.

All endpoints require an authenticated, active account with a verified email
address. Session-authenticated unsafe requests remain protected by DRF/Django
CSRF checks.

Base path: `/api/v1/`

## Endpoints

| Method | Endpoint | Access |
|---|---|---|
| GET | `me/` | Authenticated user; own safe profile |
| GET | `groups/` | Owned groups and groups with approved membership |
| GET | `groups/{group_id}/` | Owner or approved member |
| GET | `groups/{group_id}/memberships/` | Owner sees group memberships; member sees only own approved membership |
| GET | `groups/{group_id}/cycles/` | Owner or approved member |
| GET | `groups/{group_id}/cycles/{cycle_id}/` | Cycle and participant summary; owner or approved member |
| GET | `groups/{group_id}/cycles/{cycle_id}/rounds/` | Owner or approved member |
| GET, POST | `groups/{group_id}/contributions/` | Owner lists all; member lists own; active participant submits own contribution |
| POST | `groups/{group_id}/contributions/{submission_id}/verify/` | Group owner |
| POST | `groups/{group_id}/contributions/{submission_id}/reject/` | Group owner; body includes `reason` |
| GET, POST | `groups/{group_id}/payouts/` | Owner lists/records; recipient lists own payout |
| POST | `groups/{group_id}/payouts/{payout_id}/confirm/` | Designated recipient |
| POST | `groups/{group_id}/payouts/{payout_id}/dispute/` | Designated recipient; body includes `reason` |
| POST | `groups/{group_id}/payouts/{payout_id}/resolve/` | Group owner; body includes `outcome` (`failed` or `reversed`) and `resolution_note` |

### Contribution submission

Send `round_id`, `amount`, and `payment_reference`; `evidence` is optional.
Use multipart form data when uploading evidence. The participant is resolved
from the authenticated user and the selected round; clients cannot submit on
behalf of another participant.

### Payout recording

Send `round_id`, `amount`, `transfer_reference`, and `payout_date`;
`evidence` is optional. The existing `record_payout` service validates the
round, full funding, amount, transfer reference and payout state.

## Business and security rules

- API writes call existing `groups.services` functions. They do not implement
  a parallel contribution or payout workflow.
- Group visibility is limited to the owner and approved members.
- Members can only retrieve their own contribution submissions and payouts.
- Contribution submission is limited to the authenticated active participant.
- Only the owner can verify/reject contributions or record/resolve payouts.
- Only the designated recipient can confirm or dispute a payout.
- Historical imports are not exposed as live contribution or payout records.
- Private evidence files are accepted for authorized submissions but their
  storage URLs and file paths are never serialized.
- AjoCircle records manually performed contributions and payouts. It does not
  receive, hold, safeguard or transfer group funds.

## Development and verification

Run focused tests:

```cmd
python manage.py test api
```

Run the full project suite before merging:

```cmd
python manage.py test
```

Check URL registration and Django configuration:

```cmd
python manage.py check
```

## Not enabled

External-client authentication, API keys/tokens, public rate-limit policy,
public API documentation hosting, external integration onboarding and public
exposure are deliberately out of scope. These require separate security and
product approval after the API implementation and production-readiness audit.
## Current implementation limits

Membership and cycle endpoints are intentionally read-only in this API version. Membership requests, approvals, removals, cycle setup, rotation confirmation and activation continue to use the existing application workflows; this API does not introduce alternate state-changing endpoints for them. Historical-import workflows are also not exposed.

The API test suite covers verified-user access, group visibility, contribution submission and owner review, payout recording, recipient confirmation/dispute, owner dispute resolution, and member-level record visibility. These tests exercise the HTTP endpoints and their existing service-layer rules. A passing local test run is not a substitute for the repository CI checks.

## Security and implementation review

The following boundaries were reviewed against the current views, serializers,
permissions and route configuration:

- The API is mounted only under the versioned `/api/v1/` path. Every view
  inherits authentication plus the verified-and-active account permission.
- The configured authentication mechanism is Django session authentication.
  CSRF middleware remains enabled; no API key, token or Basic authentication
  scheme is configured.
- Group lookups are scoped to the authenticated owner or a user with approved
  membership. A user outside that boundary receives a not-found response for
  group-scoped resources, avoiding disclosure of whether another group's
  records exist.
- Owners can inspect group membership records. A non-owner can only retrieve
  their own approved membership record.
- Approved group members can read cycle and round summaries, including
  participant IDs and names. This is group-scoped roster information; it is
  not exposed to unrelated users. The membership-list endpoint remains more
  restrictive for non-owners.
- Contribution and payout lists are scoped to the owner or the relevant
  participant/recipient. Evidence storage paths and URLs are excluded from
  response serializers.
- Contribution and payout state changes are delegated to the existing
  `groups.services` functions. The API does not bypass those service
  validations or add a second state-transition implementation.
- Group serialization now prefetches the requesting user's membership row,
  avoiding an extra membership query for every group in a group-list response.

## Known limitations before any external exposure

- Collection endpoints currently return unpaginated results. If groups or
  transaction history grow substantially, pagination and query-volume testing
  must be added before external integrations or public exposure.
- Membership management, cycle setup/activation, rotation management and
  historical migration are not writable through this API. They remain in the
  existing application workflows.
- Session authentication is suitable for the current internal web-app boundary,
  not a substitute for a designed external-client authentication and
  authorization model.
- The cycle detail and round responses expose participant names to approved
  group members. Any future external-client scopes or broader data sharing
  require a separate privacy review.
- No public rate-limit policy, API key lifecycle, external onboarding,
  public schema hosting or public API availability is provided.

## API audit verification record

The project owner ran the following checks locally on commit
`8b78ed28c5bde7d5d67ee2520140e9589fe84e54`:

| Command | Recorded result |
|---|---:|
| `python manage.py check` | Passed |
| `python manage.py test api` | 32 tests passed |
| `python manage.py test` | 605 tests passed |

The subsequent audit changes include a group-list query optimization and an
additional cycle-participant visibility test. Re-run the commands above on the
latest branch head before merging so the recorded results cover the final
commit. These are local results; no GitHub Actions run or CI status was
available during this review.
