
/* =========================================================
   DIGITAL AJO — SHARED JAVASCRIPT
========================================================= */

document.addEventListener("DOMContentLoaded", () => {
    /*
     * Close the mobile navigation after a user selects a link.
     * This only runs when the Bootstrap offcanvas component exists.
     */
    const mobileNavigation = document.getElementById("mobileNavigation");

    if (mobileNavigation && window.bootstrap) {
        const navigationLinks = mobileNavigation.querySelectorAll("a");

        navigationLinks.forEach((link) => {
            link.addEventListener("click", () => {
                const offcanvas = bootstrap.Offcanvas.getInstance(
                    mobileNavigation
                );

                if (offcanvas) {
                    offcanvas.hide();
                }
            });
        });
    }
});
