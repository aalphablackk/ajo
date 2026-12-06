
/* =========================================================
   DIGITAL AJO — SHARED JAVASCRIPT
========================================================= */

window.showAppModal = function (title, message, variant = "info") {
    const modalElement = document.getElementById("appFeedbackModal");
    if (!modalElement || !window.bootstrap) {
        console.error(message);
        return;
    }

    const header = document.getElementById("appFeedbackModalHeader");
    const titleElement = document.getElementById("appFeedbackModalLabel");
    const bodyElement = document.getElementById("appFeedbackModalBody");

    titleElement.textContent = title;
    bodyElement.textContent = message;
    header.classList.remove("border-danger", "border-success", "border-warning", "border-info");
    header.classList.add(
        variant === "danger" ? "border-danger" :
        variant === "success" ? "border-success" :
        variant === "warning" ? "border-warning" : "border-info"
    );

    bootstrap.Modal.getOrCreateInstance(modalElement).show();
};

document.addEventListener("DOMContentLoaded", () => {
    // Prevent accidental duplicate POSTs. Keep the clicked submit control
    // disabled and show progress until the browser receives the response.
    // Forms that manage their own AJAX state opt out and handle it locally.
    document.querySelectorAll('form[method="post" i]:not([data-no-loading])').forEach((form) => {
        if (form.id === "paymentDetailsForm") return;

        form.addEventListener("submit", (event) => {
            if (form.dataset.submitting === "true") {
                event.preventDefault();
                event.stopImmediatePropagation();
                return;
            }

            form.dataset.submitting = "true";
            const submitControls = form.querySelectorAll(
                'button[type="submit"], input[type="submit"], button:not([type])'
            );

            submitControls.forEach((control) => {
                if (control.disabled) return;
                control.dataset.wasEnabled = "true";
                control.disabled = true;
                control.setAttribute("aria-busy", "true");

                if (control.tagName === "BUTTON") {
                    const label = control.dataset.loadingText || "Processing...";
                    control.dataset.originalHtml = control.innerHTML;

                    const loader = document.createElement("span");
                    loader.className = "app-button-loader";
                    loader.setAttribute("aria-hidden", "true");

                    const loadingLabel = document.createElement("span");
                    loadingLabel.textContent = label;

                    control.replaceChildren(loader, loadingLabel);
                } else {
                    control.dataset.originalValue = control.value;
                    control.value = control.dataset.loadingText || "Processing...";
                }
            });
        });
    });


    // Optional notification chime. The user enables it explicitly so the
    // browser can unlock audio playback after a real interaction.
    const soundToggle = document.getElementById("notificationSoundToggle");
    const soundStorageKey = "ajoCircleNotificationSoundEnabled";
    let soundEnabled = false;
    try {
        soundEnabled = window.localStorage.getItem(soundStorageKey) === "true";
    } catch (error) {
        soundEnabled = false;
    }

    const updateSoundToggle = () => {
        if (!soundToggle) return;
        soundToggle.textContent = soundEnabled
            ? "Notification sound: On"
            : "Enable notification sound";
        soundToggle.setAttribute("aria-pressed", soundEnabled ? "true" : "false");
    };

    const playNotificationChime = () => {
        const AudioContextClass = window.AudioContext || window.webkitAudioContext;
        if (!AudioContextClass) return;
        try {
            const audioContext = new AudioContextClass();
            const now = audioContext.currentTime;
            [660, 880].forEach((frequency, index) => {
                const oscillator = audioContext.createOscillator();
                const gain = audioContext.createGain();
                oscillator.type = "sine";
                oscillator.frequency.setValueAtTime(frequency, now + index * 0.14);
                gain.gain.setValueAtTime(0.0001, now + index * 0.14);
                gain.gain.exponentialRampToValueAtTime(0.12, now + index * 0.14 + 0.025);
                gain.gain.exponentialRampToValueAtTime(0.0001, now + index * 0.14 + 0.18);
                oscillator.connect(gain);
                gain.connect(audioContext.destination);
                oscillator.start(now + index * 0.14);
                oscillator.stop(now + index * 0.14 + 0.2);
            });
            window.setTimeout(() => audioContext.close(), 700);
        } catch (error) {
            console.warn("Notification sound could not be played:", error);
        }
    };

    updateSoundToggle();
    if (soundToggle) {
        soundToggle.addEventListener("click", () => {
            soundEnabled = !soundEnabled;
            try {
                window.localStorage.setItem(soundStorageKey, soundEnabled ? "true" : "false");
            } catch (error) {
                // Sound preference remains available for this page session.
            }
            updateSoundToggle();
            if (soundEnabled) playNotificationChime();
        });
    }

    let previousUnreadCount = Number(document.body.dataset.unreadNotificationCount || 0);
    const checkForNewNotifications = async () => {
        try {
            const statusUrl = document.body.dataset.notificationStatusUrl || "/groups/notifications/status/";
            const response = await fetch(statusUrl, {
                headers: { "Accept": "application/json" },
                credentials: "same-origin",
            });
            if (!response.ok) return;
            const data = await response.json();
            const currentUnreadCount = Number(data.unread_count || 0);
            if (soundEnabled && currentUnreadCount > previousUnreadCount) {
                playNotificationChime();
            }
            previousUnreadCount = currentUnreadCount;
        } catch (error) {
            // A notification poll failure must never interrupt the page.
        }
    };

    if (document.body.dataset.unreadNotificationCount !== undefined) {
        window.setInterval(checkForNewNotifications, 30000);
    }
    // Show Django messages in the shared modal instead of inline alert banners.
    const serverMessages = Array.from(
        document.querySelectorAll(".app-server-message")
    );

    if (serverMessages.length) {
        const firstTags = serverMessages[0].dataset.tags || "";
        const variant = firstTags.includes("error") ? "danger" :
            firstTags.includes("success") ? "success" :
            firstTags.includes("warning") ? "warning" : "info";
        const title = variant === "danger" ? "Something needs your attention" :
            variant === "success" ? "Completed successfully" :
            variant === "warning" ? "Please note" : "AjoCircle update";
        const message = serverMessages.map((item) => item.textContent.trim()).join("\n\n");
        window.showAppModal(title, message, variant);
    }

    // Existing Ajo: selected paid members automatically switch to Basic migration.
    const activationForm = document.getElementById("activationForm");
    if (activationForm) {
        const paidCheckboxes = Array.from(
            activationForm.querySelectorAll('input[name="already_paid_participants"]')
        );
        const startCard = document.getElementById("startTrackingCard");
        const basicCard = document.getElementById("basicMigrationCard");
        const startState = document.getElementById("startTrackingState");
        const basicState = document.getElementById("basicMigrationState");
        const countBadge = document.getElementById("paidParticipantCount");
        const liveNote = document.getElementById("migrationLiveNote");

        const updateMigrationChoice = () => {
            const selectedCount = paidCheckboxes.filter((checkbox) => checkbox.checked).length;
            const basicSelected = selectedCount > 0;

            if (countBadge) {
                countBadge.textContent = selectedCount + " selected";
                countBadge.className = "status-pill " + (basicSelected ? "status-success" : "status-neutral");
            }
            if (startCard) startCard.classList.toggle("is-selected", !basicSelected);
            if (basicCard) basicCard.classList.toggle("is-selected", basicSelected);
            if (startState) startState.textContent = basicSelected ? "Not selected" : "Selected by default";
            if (basicState) basicState.textContent = basicSelected ? "Selected automatically" : "Not selected";
            if (liveNote) {
                liveNote.textContent = basicSelected
                    ? selectedCount + (selectedCount === 1
                        ? " participant will be marked as already paid. Basic migration is selected."
                        : " participants will be marked as already paid. Basic migration is selected.")
                    : "No members selected. The app will start tracking from the first payout.";
                liveNote.classList.toggle("is-basic", basicSelected);
            }
        };

        paidCheckboxes.forEach((checkbox) => {
            checkbox.addEventListener("change", updateMigrationChoice);
        });
        updateMigrationChoice();
    }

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
                        "Accept": "application/json",
                    },
                });

                const contentType = response.headers.get("content-type") || "";
                if (!contentType.includes("application/json")) {
                    // A completed save can sometimes be followed by a normal
                    // HTML redirect response. Reload instead of showing a false
                    // network error after the server has already saved the data.
                    if (response.ok) {
                        window.location.reload();
                        return;
                    }
                    throw new Error("The server returned an unexpected response.");
                }

                const responseText = await response.text();
                let data;

                try {
                    data = JSON.parse(responseText);
                } catch (parseError) {
                    // The server may have saved the account but returned an
                    // HTML response (for example, after a redirect). Refresh
                    // the page so the saved details are displayed correctly.
                    if (response.ok) {
                        feedback.textContent = "Your bank details were saved. Refreshing the page...";
                        feedback.classList.add("text-success");
                        window.location.reload();
                        return;
                    }
                    throw new Error("The server returned an unexpected response.");
                }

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
                const bankNameElement = document.getElementById("paymentBankName");
                const accountNameElement = document.getElementById("paymentAccountName");
                const accountNumberElement = document.getElementById("paymentAccountNumber");
                const versionElement = document.getElementById("paymentDetailsVersion");

                // On the first save, these display elements do not exist yet
                // because the template only renders them for saved accounts.
                // The save has succeeded, so reload to render the new account.
                if (
                    !bankNameElement ||
                    !accountNameElement ||
                    !accountNumberElement ||
                    !versionElement
                ) {
                    window.location.reload();
                    return;
                }

                bankNameElement.textContent = details.bank_name;
                accountNameElement.textContent = details.account_name;
                accountNumberElement.textContent = details.account_number;
                versionElement.textContent = details.version;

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

document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-copy-target]");

    if (!button) return;

    const targetId = button.dataset.copyTarget;
    const input = document.getElementById(targetId);

    if (!input || !input.value) {
        window.showAppModal("Invitation link unavailable", "The invitation link could not be found. Refresh the page and try again.", "warning");
        return;
    }

    const originalText = button.textContent.trim();

    try {
        if (navigator.clipboard && window.isSecureContext) {
            await navigator.clipboard.writeText(input.value);
        } else {
            input.focus();
            input.select();
            input.setSelectionRange(0, input.value.length);

            const copied = document.execCommand("copy");

            if (!copied) {
                throw new Error("Copy command failed");
            }
        }

        button.textContent = "Copied!";
        button.classList.add("btn-success");

        setTimeout(() => {
            button.textContent = originalText;
            button.classList.remove("btn-success");
        }, 2000);

    } catch (error) {
        console.error("Copy failed:", error);
        window.showAppModal("Unable to copy link", "Automatic copying was unsuccessful. You can still select and copy the invitation link manually.", "warning");
    }
});
// Move modal elements to the document body before Bootstrap opens them.
document.addEventListener("click", (event) => {
    const trigger = event.target.closest('[data-bs-toggle="modal"]');

    if (!trigger) return;

    const target = trigger.getAttribute("data-bs-target");

    if (!target || !target.startsWith("#")) return;

    const modal = document.getElementById(target.slice(1));

    if (modal && modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
}, true);
});
