/*
 * AjoCircle homepage section reveals.
 * Deliberately limited to a few meaningful sections; no per-card cascade.
 */
(() => {
    "use strict";

    const initialiseLandingMotion = () => {
        const targets = Array.from(
            document.querySelectorAll(".public-body [data-scroll-reveal]")
        );

        if (!targets.length) return;

        const reduceMotion = window.matchMedia &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const saveData = Boolean(
            navigator.connection && navigator.connection.saveData
        );

        if (
            reduceMotion ||
            saveData ||
            !("IntersectionObserver" in window)
        ) {
            return;
        }

        const observer = new IntersectionObserver((entries, activeObserver) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;
                entry.target.classList.add("is-revealed");
                activeObserver.unobserve(entry.target);
            });
        }, {
            root: null,
            rootMargin: "0px 0px -5% 0px",
            threshold: 0.08,
        });

        // Activate hidden initial states only after observer support is known.
        document.documentElement.classList.add("has-ajo-scroll-motion");
        targets.forEach((target) => observer.observe(target));
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialiseLandingMotion, {
            once: true,
        });
    } else {
        initialiseLandingMotion();
    }
})();
