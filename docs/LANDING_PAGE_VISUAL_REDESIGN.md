# AjoCircle Landing Page Visual Redesign

**Branch:** `feature/landing-page-visual-redesign-motion`  
**Base:** `master`  
**Starting commit:** `e2733de575f2606f41eda414b9da7aa1de6c40fa`  
**Status:** Initial implementation committed; local browser verification pending.

## 1. Audit findings

The landing page is rendered by `templates/core/home.html`, extending `templates/public_base.html`. Its page-specific styles are in `static/css/landing-tour.css`, while the shared visual system is in `static/css/app.css`.

The original product-tour section used eight repeated white, rounded cards. The roles and feature sections also relied heavily on similar bordered surfaces. This made the page orderly, but visually repetitive.

The shared stylesheet contains older animation keyframes and entrance-animation rules. A later performance-first override intentionally neutralises several page-wide animations and transforms. The shared `static/js/app.js` contains no homepage scroll-reveal implementation. Re-enabling those shared animations would risk changing dashboards and authenticated workflows.

## 2. Initial implementation

- Added `static/css/landing-experience.css`, loaded only by the homepage.
- Reworked the eight-step journey from repeated elevated cards into a lighter editorial grid with numbered markers and restrained dividers.
- Refined the product-tour heading to describe the full group lifecycle.
- Reduced the visual weight of the role and financial-disclosure surfaces.
- Added opt-in scroll-reveal attributes to homepage sections and grouped items.
- Added `static/js/landing-motion.js` using `IntersectionObserver`.
- Reveals run once as elements enter the viewport and use short, low-distance transitions.
- Animation is skipped when reduced motion is requested, data saving is enabled, or `IntersectionObserver` is unavailable.
- Content remains visible when JavaScript is disabled because the hidden state is activated only after observer setup.
- Kept the changes isolated from the authenticated application and shared application JavaScript.

## 3. Scope deliberately not changed

- No group, contribution, payout, membership, notification, account, or payment logic.
- No changes to Django views, models, URLs, permissions, database schema, or migrations.
- No global re-enabling of legacy animations.
- No changes to Vercel or production environment configuration.

## 4. Verification still required

Run locally on this branch:

```powershell
python manage.py check
python manage.py test
```

Then review the homepage at desktop, tablet, and mobile widths. Confirm that each reveal happens once, all content remains visible with reduced motion enabled, and the hero and primary calls to action remain immediately available.

This change has not yet been browser-tested locally or deployed to production. Do not merge until local tests and visual review are complete.

## 5. Next design work

- Replace generic stock imagery with authentic product UI screenshots where appropriate.
- Refine the hero composition and typography so the brand feels less template-driven.
- Add a distinctive product demonstration for contribution review and payout records.
- Audit remaining spacing, contrast, mobile navigation, and footer destinations.

## 6. Design rollback note

On 2026-12-08, the subsequent template-pattern cleanup was rolled back at the user's request. The homepage, landing styles, and scroll-motion script have been restored to the first redesign pass. The earlier cleanup was considered too far from the previously approved appearance. This restoration is confined to the feature branch; `master` and the production deployment were not changed.
