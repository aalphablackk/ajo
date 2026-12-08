# AjoCircle Landing Page Visual Redesign

**Branch:** `feature/landing-page-visual-redesign-motion`  
**Base:** `master`  
**Status:** Visual refinement implemented on the feature branch; local browser verification pending.

## Design audit

The initial landing page used several familiar template conventions: a generic stock-style hero photograph, floating promotional cards, many rounded white surfaces, repeated numbered badges, gradient backgrounds, and numerous simultaneous entrance animations.

These conventions were visually consistent but made the page feel like a generic generated SaaS landing page rather than a product with its own identity.

## Refinement decisions

- Removed the generic hero photograph and floating promotional cards.
- Replaced the hero visual with a clearly labelled illustrative Ajo group record, using product-specific concepts rather than invented performance metrics or account data.
- Rewrote the hero message and selected section headings in direct, functional language.
- Removed the decorative number pills from the benefits strip.
- Reduced use of rounded cards, nested panels, gradients and heavy shadows.
- Reworked the product-tour journey as an editorial sequence with simple dividers and plain step numbers.
- Simplified role, feature and financial-disclosure sections so hierarchy comes from typography and spacing rather than repeated containers.
- Changed the closing call to action from a gradient banner to one solid brand surface.
- Reduced scroll motion to a small number of major section reveals. Removed per-card and per-row stagger effects.
- Preserved reduced-motion and data-saving behaviour.
- Kept all changes scoped to the public homepage; application dashboards and business logic were not changed.

## Files

- `templates/core/home.html`
- `static/css/landing-experience.css`
- `static/js/landing-motion.js`
- `docs/LANDING_PAGE_VISUAL_REDESIGN.md`

## Scope preserved

No changes were made to accounts, authentication, group membership, contribution submission, payout confirmation, disputes, notifications, payments, models, database schema, migrations, or Vercel configuration.

The illustrative record in the hero is labelled as an example. It does not claim to display a live user's account or current group data.

## Verification required

On the feature branch, run:

```powershell
python manage.py check
python manage.py test
python manage.py collectstatic --noinput
```

Then inspect the homepage at desktop, tablet and mobile widths. Check that the hero record fits, the eight-step journey remains readable, section reveals happen once, and reduced-motion users see all content immediately.

This refinement has not yet been locally browser-tested or deployed. Do not merge or redeploy until the visual review and test suite are complete.
