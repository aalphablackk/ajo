# AjoCircle Landing Page Visual Redesign

**Branch:** `feature/landing-page-visual-redesign-motion`  
**Base:** `master`  
**Starting commit:** `e2733de575f2606f41eda414b9da7aa1de6c40fa`  
**Status:** Feature implementation complete on the feature branch. Django checks and the 688-test suite passed locally; final browser review of the marquee spacing remains pending. Not yet deployed from this branch.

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

## 4. Verification status

Local verification completed by the user on 2026-12-08:

```text
python manage.py check
System check identified no issues (0 silenced).

python manage.py test
Found 688 test(s).
Ran 688 tests in 108.935s
OK
```

The successful full-suite run included the shared-template improvements and preceded the final CSS/template-only marquee and content-height refinements. Those later edits do not change Django models, views, URLs, permissions, database schema, payment processing, or group lifecycle logic, but they still require a final browser check at desktop, tablet, and mobile widths. The branch's Vercel status for the `ajoocircle` project is successful; a separate `ajocircle` project status is failing and its deployment details were not accessible during review.

This branch has not been deployed to production.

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



## 8. Continuous horizontal Ajo journey marquee

The eight lifecycle steps are displayed as a single continuous horizontal track.

- The track translates steadily from right to left using a linear CSS animation.
- A second identical set of the eight steps follows the first set, allowing the animation to repeat seamlessly.
- Hovering anywhere over the journey pauses the track; moving the pointer away resumes it.
- There are no carousel buttons, step controls, manual slide actions, snapping, or JavaScript timers.
- Card widths adapt for smaller screens while all eight steps remain on the same horizontal line.
- The duplicate set is hidden from assistive technology so screen readers encounter the eight actual steps only.
- The movement is isolated to the homepage journey section.

No group lifecycle, contribution, payout, membership, account, payment, database, or production configuration logic was changed.

### Verification

After pulling, review the journey at desktop, tablet, and mobile widths. Confirm that it glides continuously, the repeated sequence has no visible gap or jump, and hovering over the section pauses the animation. Moving the pointer away should resume movement automatically.

The full Django test suite previously passed 688 tests in 108.935 seconds. That test run predates this CSS/template-only marquee correction; the current change still requires a local browser check.


## 9. Journey marquee content-height refinement

The journey marquee no longer forces the cards to fill an oversized shared row.

- The marquee track and each duplicated card group align to the top rather than stretching vertically.
- Each journey item uses natural content height, with no forced minimum height.
- The description row sizes to its text instead of expanding to fill unused grid space.
- Top and bottom marquee padding are reduced.
- Individual vertical dividers now end with the corresponding card content.

The continuous translate animation and hover-to-pause behavior are unchanged.

### Verification

Review the section on desktop and mobile widths. Confirm the card separators end at their own content height and there is no unnecessary empty space beneath the content. Confirm the marquee continues moving and pauses only while hovered.


## 10. Pre-merge review — 2026-12-08

- Feature branch: `feature/landing-page-visual-redesign-motion`.
- Target branch: `master`.
- The feature branch is based on the current master tip and contains 10 changed files.
- Pull request: [#9 — Landing page redesign and Ajo journey marquee](https://github.com/aalphablackk/ajo/pull/9).
- GitHub reports the pull request as mergeable, with no review threads or submitted reviews.
- No GitHub Actions workflow runs were reported for the branch.
- Commit status includes a successful Vercel check for `ajoocircle` and a failed check for a separate `ajocircle` project. The failed project's deployment details could not be inspected.
- Local Django system check and 688-test suite passed before the final presentation-only marquee refinements.
- Final confirmation of the latest marquee appearance and hover-pause behavior remains a browser-level check.

The merge does not itself deploy the application to Vercel. Review the production deployment separately after merge.


## 11. Mobile marquee responsiveness

A follow-up responsive pass adjusts the continuous journey marquee for phone-sized viewports.

- Journey cards use a viewport-relative width with safe side spacing so a card stays within the phone screen.
- The step content column and typography are tightened for narrow screens to prevent horizontal text clipping.
- The continuous linear animation is slowed on phone widths to make the content easier to read as it passes.
- The same eight-step single-row loop is preserved; there are no slider arrows or controls.
- Reduced-motion users get a stationary, horizontally scrollable track instead of automatic movement.

The standard animation still pauses only on hover. On touch devices, where hover is not available, it continues moving without adding tap controls.

### Mobile verification

Check at 320px, 360px, 390px, and 430px widths. Confirm there is no page-level horizontal scrolling, card text remains inside its card, the marquee loops continuously, and the final payout step appears after step 07 without a blank seam.
