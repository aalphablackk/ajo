
/* =========================================================
   DIGITAL AJO — SHARED JAVASCRIPT
========================================================= */

document.addEventListener("DOMContentLoaded", () => {

    // Mobile navigation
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

    // AJAX: Group payment details
    const paymentForm = document.getElementById("paymentDetailsForm");

    if (paymentForm) {
        const feedback = document.getElementById(
            "paymentDetailsFeedback"
        );

        const submitButton = paymentForm.querySelector(
            'button[type="submit"]'
        );

        paymentForm.addEventListener("submit", async (event) => {
            event.preventDefault();

            const originalText = submitButton.textContent.trim();

            // Clear previous feedback
            feedback.textContent = "";
            feedback.className = "mt-3";

            // Clear validation errors from previous submissions
            paymentForm.querySelectorAll(".ajax-field-error").forEach((error) => {
                error.remove();
            });

            paymentForm.querySelectorAll(".is-invalid").forEach((input) => {
                input.classList.remove("is-invalid");
            });

            submitButton.disabled = true;
            submitButton.textContent = "Updating...";

            try {
                const response = await fetch(paymentForm.action, {
                    method: "POST",
                    body: new FormData(paymentForm),
                    headers: {
                        "X-Requested-With": "XMLHttpRequest",
                    },
                });

                const data = await response.json();

                if (!response.ok || !data.success) {
                    feedback.textContent =
                        data.message || "Unable to update payment details.";

                    feedback.classList.add("text-danger");

                    if (data.service_errors?.length) {
                        feedback.textContent +=
                            " " + data.service_errors.join(" ");
                    }

                    if (data.errors) {
                        Object.entries(data.errors).forEach(
                            ([field, errors]) => {
                                const input = paymentForm.querySelector(
                                    `[name="${field}"]`
                                );

                                if (input && errors.length) {
                                    const errorElement =
                                        document.createElement("div");

                                    errorElement.className = "field-error ajax-field-error";
                                    errorElement.textContent =
                                        errors[0].message;

                                    input.insertAdjacentElement(
                                        "afterend",
                                        errorElement
                                    );
                                }
                            }
                        );
                    }

                    return;
                }

                const details = data.payment_details;

                document.getElementById("paymentBankName").textContent =
                    details.bank_name;

                document.getElementById("paymentAccountName").textContent =
                    details.account_name;

                document.getElementById("paymentAccountNumber").textContent =
                    details.account_number;

                document.getElementById("paymentDetailsVersion").textContent =
                    details.version;

                feedback.textContent = data.message;
                feedback.classList.add("text-success");
                paymentForm.querySelectorAll(".ajax-field-error").forEach((error) => {
                    error.remove();
                });

                paymentForm.querySelectorAll(".is-invalid").forEach((input) => {
                    input.classList.remove("is-invalid");
                });
                paymentForm.reset();

            } catch (error) {
                feedback.textContent =
                    "A network error occurred. Please try again.";

                feedback.classList.add("text-danger");

                console.error("Payment details update failed:", error);

            } finally {
                submitButton.disabled = false;
                submitButton.textContent = originalText;
            }
        });
    }
});
