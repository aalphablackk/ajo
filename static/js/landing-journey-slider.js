/*
 * Accessible horizontal slider for the eight-step AjoCircle homepage journey.
 * Native horizontal scrolling remains available when JavaScript is unavailable.
 */
(() => {
    "use strict";

    const initialiseJourneySliders = () => {
        document.querySelectorAll("[data-journey-carousel]").forEach((carousel) => {
            const viewport = carousel.querySelector("[data-journey-viewport]");
            const track = carousel.querySelector("[data-journey-track]");
            const status = carousel.querySelector("[data-journey-status]");
            const previous = carousel.querySelector("[data-journey-previous]");
            const next = carousel.querySelector("[data-journey-next]");
            const steps = track ? Array.from(track.children) : [];

            if (!viewport || !track || !status || !previous || !next || !steps.length) {
                return;
            }

            const reducedMotion = window.matchMedia &&
                window.matchMedia("(prefers-reduced-motion: reduce)").matches;

            const getVisibleIndexes = () => {
                const viewportRect = viewport.getBoundingClientRect();
                const visible = [];

                steps.forEach((step, index) => {
                    const rect = step.getBoundingClientRect();
                    if (rect.right > viewportRect.left + 2 &&
                        rect.left < viewportRect.right - 2) {
                        visible.push(index);
                    }
                });

                return visible.length ? visible : [0];
            };

            const updateControls = () => {
                const visible = getVisibleIndexes();
                const first = visible[0];
                const last = visible[visible.length - 1];

                status.textContent = `Showing steps ${first + 1}–${last + 1} of ${steps.length}`;
                previous.disabled = viewport.scrollLeft <= 2;
                next.disabled = viewport.scrollLeft >=
                    viewport.scrollWidth - viewport.clientWidth - 2;
            };

            const moveOneStep = (direction) => {
                const firstStep = steps[0];
                const stepStyle = window.getComputedStyle(track);
                const gap = parseFloat(stepStyle.columnGap || stepStyle.gap || "0") || 0;
                const distance = firstStep.getBoundingClientRect().width + gap;

                viewport.scrollBy({
                    left: direction * distance,
                    behavior: reducedMotion ? "auto" : "smooth",
                });
            };

            previous.addEventListener("click", () => moveOneStep(-1));
            next.addEventListener("click", () => moveOneStep(1));

            let scrollUpdatePending = false;
            viewport.addEventListener("scroll", () => {
                if (scrollUpdatePending) return;
                scrollUpdatePending = true;
                window.requestAnimationFrame(() => {
                    scrollUpdatePending = false;
                    updateControls();
                });
            }, { passive: true });

            viewport.addEventListener("keydown", (event) => {
                if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
                event.preventDefault();
                moveOneStep(event.key === "ArrowRight" ? 1 : -1);
            });

            window.addEventListener("resize", updateControls, { passive: true });

            carousel.classList.add("is-enhanced");
            updateControls();
        });
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialiseJourneySliders, {
            once: true,
        });
    } else {
        initialiseJourneySliders();
    }
})();
