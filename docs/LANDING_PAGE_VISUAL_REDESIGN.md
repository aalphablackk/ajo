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

## 7. Shared template and usability pass

A small template-focused pass was added after the visual work:

- Added a keyboard-accessible “Skip to main content” link to both public and authenticated layouts. The link appears only when focused, so it does not change the normal visual design.
- Added matching main-content targets so keyboard users can bypass repeated navigation.
- Added a preconnect hint for the existing Bootstrap CDN host.
- Added explicit dimensions to shared brand-logo images to help reserve their layout space.
- Updated remaining “Digital Ajo” references on invitation and contribution pages to the AjoCircle brand.
- Added accessible progress text to the verified-contribution progress bar.
- Improved the contribution account-number copy button with a Clipboard API path, a fallback copy method, and an accessible success/failure message.
- Kept Bootstrap and shared app script loading order unchanged because page-specific scripts may depend on Bootstrap being available.

No Django views, models, permissions, payment handling, group lifecycle logic, or database schema were changed.

### Verification

Still required locally on the feature branch:

```powershell
python manage.py check
python manage.py test
```

Manually verify keyboard tab navigation on both shared layouts and test account-number copy on the contribution page in a secure browser context. Also test the manual fallback where the Clipboard API is unavailable.


## 8. Horizontal Ajo journey slider

The eight lifecycle steps now sit in one horizontal track instead of wrapping into a second row.

- Desktop shows up to four steps at a time; tablet shows two; mobile shows one full step with a preview of the next.
- Visitors can move one step at a time with previous/next controls, horizontal trackpad scrolling, or touch swipes.
- The track uses scroll snapping so each step settles cleanly into place.
- A live status indicates which steps are currently in view.
- The slider supports keyboard focus and left/right arrow navigation.
- Reduced-motion preferences disable smooth programmatic sliding.
- Native horizontal scrolling remains available if JavaScript is disabled; navigation buttons appear only when the slider script is active.

No group lifecycle, contribution, payout, membership, account, payment, database, or production configuration logic was changed.

### Verification for the slider

After pulling this commit, review the homepage at desktop, tablet and mobile widths. Confirm the steps remain in one row, the controls disable correctly at either end, touch/trackpad scrolling works, and the journey finish panel remains below the slider. Also check the browser console for JavaScript errors.

The full Django test suite was run by the user before this slider change: 688 tests passed in 108.935 seconds, and `python manage.py check` reported no issues. The slider change is front-end only and has not yet been browser-tested or re-tested locally.


## 9. Automatic journey movement

The horizontal journey now advances automatically, one step at a time, every 4.2 seconds.

- A duplicated set of steps sits before and after the original sequence so automatic movement can loop continuously in either direction without an obvious jump.
- A pause/play control lets visitors stop or restart automatic movement.
- Previous and next arrows remain available.
- Movement pauses while the visitor hovers over or focuses the slider, while touch interaction is taking place, and when the browser tab is hidden or the slider is outside the viewport.
- Automatic movement is disabled when the visitor has enabled the operating system's reduced-motion preference.
- The duplicated cards are hidden from assistive technology; the original eight steps remain the accessible sequence.
- The status shows the leading step number without announcing every automatic movement to screen readers.

The automatic movement is implemented only in the homepage slider. It does not affect application pages or group workflows.

### Verification

After pulling, check that the slider starts moving when it enters view, advances one step at a time, loops back smoothly, pauses on hover/focus, and responds to the pause/play button. Check reduced-motion behavior and phone touch scrolling as well.
