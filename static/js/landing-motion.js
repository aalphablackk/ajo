/*
 * AjoCircle homepage scroll reveals.
 * This script is loaded only by the public homepage.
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

        // Leave content fully visible when motion is reduced, data saving is
        // enabled, or IntersectionObserver is unavailable.
        if (
            reduceMotion ||
            saveData ||
            !("IntersectionObserver" in window)
        ) {
            return;
        }

        document.querySelectorAll("[data-scroll-stagger]").forEach((group) => {
            const children = Array.from(group.children).filter((child) =>
                child.hasAttribute("data-scroll-reveal")
            );

            children.forEach((child, index) => {
                const delay = Math.min(index * 75, 300);
                child.style.setProperty("--ajo-reveal-delay", delay + "ms");
            });
        });

        const observer = new IntersectionObserver((entries, activeObserver) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;

                entry.target.classList.add("is-revealed");
                activeObserver.unobserve(entry.target);
            });
        }, {
            root: null,
            rootMargin: "0px 0px -7% 0px",
            threshold: 0.08,
        });

        // Enable hidden initial states only after an observer is ready. This
        // prevents content from remaining hidden when JavaScript is disabled.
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
