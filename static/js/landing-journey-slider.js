/*
 * Accessible, looping horizontal slider for the AjoCircle homepage journey.
 * Motion pauses for hover, keyboard focus, touch interaction, hidden tabs and
 * reduced-motion preferences. Manual scrolling remains available.
 */
(() => {
    "use strict";

    const AUTOPLAY_DELAY = 4200;
    const TOUCH_RESUME_DELAY = 5000;
    const SCROLL_SETTLE_DELAY = 180;

    const initialiseJourneySliders = () => {
        document.querySelectorAll("[data-journey-carousel]").forEach((carousel) => {
            const viewport = carousel.querySelector("[data-journey-viewport]");
            const track = carousel.querySelector("[data-journey-track]");
            const status = carousel.querySelector("[data-journey-status]");
            const previous = carousel.querySelector("[data-journey-previous]");
            const next = carousel.querySelector("[data-journey-next]");
            const toggle = carousel.querySelector("[data-journey-toggle]");
            const toggleIcon = carousel.querySelector("[data-journey-toggle-icon]");
            const originalSteps = track ? Array.from(track.children) : [];

            if (!viewport || !track || !status || !previous || !next ||
                !toggle || !toggleIcon || originalSteps.length < 2) {
                return;
            }

            const motionQuery = window.matchMedia
                ? window.matchMedia("(prefers-reduced-motion: reduce)")
                : null;
            let reducedMotion = Boolean(motionQuery && motionQuery.matches);
            let autoplayEnabled = !reducedMotion;
            let hovering = false;
            let focused = false;
            let touching = false;
            let inView = !("IntersectionObserver" in window);
            let cycleWidth = 0;
            let originalStarts = [];
            let autoplayTimer = null;
            let touchResumeTimer = null;
            let scrollSettleTimer = null;
            let scrollFramePending = false;

            const clearAutoplayTimer = () => {
                if (autoplayTimer !== null) {
                    window.clearTimeout(autoplayTimer);
                    autoplayTimer = null;
                }
            };

            const canAutoplay = () =>
                autoplayEnabled &&
                !reducedMotion &&
                !hovering &&
                !focused &&
                !touching &&
                !document.hidden &&
                inView;

            const updateToggle = () => {
                toggle.disabled = reducedMotion;
                toggle.setAttribute("aria-pressed", String(autoplayEnabled && !reducedMotion));
                if (reducedMotion) {
                    toggle.setAttribute("aria-label", "Automatic movement disabled by reduced-motion preference");
                    toggle.title = "Automatic movement is disabled by your motion preference";
                    toggleIcon.textContent = "Ⅱ";
                } else if (autoplayEnabled) {
                    toggle.setAttribute("aria-label", "Pause automatic movement");
                    toggle.title = "Pause automatic movement";
                    toggleIcon.textContent = "Ⅱ";
                } else {
                    toggle.setAttribute("aria-label", "Play automatic movement");
                    toggle.title = "Play automatic movement";
                    toggleIcon.textContent = "▶";
                }
            };

            const relativeScrollLeft = (element) => {
                const viewportRect = viewport.getBoundingClientRect();
                return element.getBoundingClientRect().left -
                    viewportRect.left - viewport.clientLeft + viewport.scrollLeft;
            };

            const makeClones = () => originalSteps.map((step) => {
                const clone = step.cloneNode(true);
                clone.setAttribute("aria-hidden", "true");
                clone.setAttribute("inert", "");
                clone.removeAttribute("role");
                clone.removeAttribute("aria-roledescription");
                clone.removeAttribute("aria-label");
                clone.removeAttribute("data-scroll-reveal");
                clone.setAttribute("data-journey-clone", "");
                return clone;
            });

            // Duplicate one full set at each end so the loop can wrap without
            // a visible jump. Clones are hidden from assistive technology.
            const leadingClones = makeClones();
            const trailingClones = makeClones();
            const leadingFragment = document.createDocumentFragment();
            leadingClones.forEach((clone) => leadingFragment.appendChild(clone));
            track.insertBefore(leadingFragment, track.firstChild);
            trailingClones.forEach((clone) => track.appendChild(clone));

            const measureTrack = () => {
                const leadingStart = relativeScrollLeft(leadingClones[0]);
                originalStarts = originalSteps.map(relativeScrollLeft);
                cycleWidth = originalStarts[0] - leadingStart;
                return cycleWidth > 0;
            };

            const normaliseLoopPosition = () => {
                if (!cycleWidth) return;

                if (viewport.scrollLeft < cycleWidth - 1) {
                    viewport.scrollLeft += cycleWidth;
                } else if (viewport.scrollLeft >= (cycleWidth * 2) - 1) {
                    viewport.scrollLeft -= cycleWidth;
                }
            };

            const getCurrentIndex = () => {
                if (!cycleWidth || !originalStarts.length) return 0;

                let position = viewport.scrollLeft;
                while (position < cycleWidth) position += cycleWidth;
                while (position >= cycleWidth * 2) position -= cycleWidth;

                let currentIndex = 0;
                originalStarts.forEach((start, index) => {
                    if (start <= position + 3) currentIndex = index;
                });
                return currentIndex;
            };

            const updateControls = () => {
                status.textContent = "Step " + (getCurrentIndex() + 1) +
                    " of " + originalSteps.length;
                // The duplicated ends make both directions continuously available.
                previous.disabled = false;
                next.disabled = false;
            };

            const moveOneStep = (direction) => {
                if (!cycleWidth) return;

                const currentIndex = getCurrentIndex();
                let target;

                if (direction > 0) {
                    target = currentIndex === originalSteps.length - 1
                        ? originalStarts[0] + (cycleWidth * 2)
                        : originalStarts[currentIndex + 1];
                } else {
                    target = currentIndex === 0
                        ? originalStarts[originalSteps.length - 1] - cycleWidth
                        : originalStarts[currentIndex - 1];
                }

                viewport.scrollTo({
                    left: target,
                    behavior: reducedMotion ? "auto" : "smooth",
                });
            };

            const scheduleAutoplay = () => {
                clearAutoplayTimer();
                if (!canAutoplay()) return;

                autoplayTimer = window.setTimeout(() => {
                    autoplayTimer = null;
                    moveOneStep(1);
                    scheduleAutoplay();
                }, AUTOPLAY_DELAY);
            };

            const restartAutoplay = () => {
                clearAutoplayTimer();
                scheduleAutoplay();
            };

            previous.addEventListener("click", () => {
                clearAutoplayTimer();
                moveOneStep(-1);
                scheduleAutoplay();
            });

            next.addEventListener("click", () => {
                clearAutoplayTimer();
                moveOneStep(1);
                scheduleAutoplay();
            });

            toggle.addEventListener("click", () => {
                if (reducedMotion) return;
                autoplayEnabled = !autoplayEnabled;
                updateToggle();
                restartAutoplay();
            });

            viewport.addEventListener("scroll", () => {
                if (!scrollFramePending) {
                    scrollFramePending = true;
                    window.requestAnimationFrame(() => {
                        scrollFramePending = false;
                        updateControls();
                    });
                }

                if (scrollSettleTimer !== null) {
                    window.clearTimeout(scrollSettleTimer);
                }
                scrollSettleTimer = window.setTimeout(() => {
                    scrollSettleTimer = null;
                    normaliseLoopPosition();
                    updateControls();
                }, SCROLL_SETTLE_DELAY);
            }, { passive: true });

            viewport.addEventListener("keydown", (event) => {
                if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
                event.preventDefault();
                clearAutoplayTimer();
                moveOneStep(event.key === "ArrowRight" ? 1 : -1);
            });

            viewport.addEventListener("pointerenter", (event) => {
                if (event.pointerType !== "mouse") return;
                hovering = true;
                clearAutoplayTimer();
            });

            viewport.addEventListener("pointerleave", (event) => {
                if (event.pointerType !== "mouse") return;
                hovering = false;
                scheduleAutoplay();
            });

            viewport.addEventListener("focusin", () => {
                focused = true;
                clearAutoplayTimer();
            });

            viewport.addEventListener("focusout", (event) => {
                if (viewport.contains(event.relatedTarget)) return;
                focused = false;
                scheduleAutoplay();
            });

            viewport.addEventListener("touchstart", () => {
                touching = true;
                clearAutoplayTimer();
                if (touchResumeTimer !== null) window.clearTimeout(touchResumeTimer);
            }, { passive: true });

            const resumeAfterTouch = () => {
                if (touchResumeTimer !== null) window.clearTimeout(touchResumeTimer);
                touchResumeTimer = window.setTimeout(() => {
                    touching = false;
                    scheduleAutoplay();
                }, TOUCH_RESUME_DELAY);
            };
            viewport.addEventListener("touchend", resumeAfterTouch, { passive: true });
            viewport.addEventListener("touchcancel", resumeAfterTouch, { passive: true });

            document.addEventListener("visibilitychange", () => {
                if (document.hidden) clearAutoplayTimer();
                else scheduleAutoplay();
            });

            if (motionQuery) {
                const handleMotionChange = (event) => {
                    reducedMotion = event.matches;
                    if (reducedMotion) autoplayEnabled = false;
                    updateToggle();
                    restartAutoplay();
                };
                if (typeof motionQuery.addEventListener === "function") {
                    motionQuery.addEventListener("change", handleMotionChange);
                } else if (typeof motionQuery.addListener === "function") {
                    motionQuery.addListener(handleMotionChange);
                }
            }

            if ("IntersectionObserver" in window) {
                const visibilityObserver = new IntersectionObserver((entries) => {
                    entries.forEach((entry) => {
                        inView = entry.isIntersecting;
                        if (inView) scheduleAutoplay();
                        else clearAutoplayTimer();
                    });
                }, { threshold: 0.15 });
                visibilityObserver.observe(carousel);
            }

            window.addEventListener("resize", () => {
                const currentIndex = getCurrentIndex();
                window.requestAnimationFrame(() => {
                    if (!measureTrack()) return;
                    viewport.scrollLeft = originalStarts[currentIndex] || originalStarts[0];
                    updateControls();
                });
            }, { passive: true });

            window.requestAnimationFrame(() => {
                if (!measureTrack()) return;
                // Start with the original first step between the two clone sets.
                viewport.scrollLeft = originalStarts[0];
                carousel.classList.add("is-enhanced");
                updateToggle();
                updateControls();
                scheduleAutoplay();
            });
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
