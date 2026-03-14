function formatRemainingTime(totalSeconds) {
    const days = Math.floor(totalSeconds / 86400);
    const hours = Math.floor((totalSeconds % 86400) / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;

    if (days > 0) {
        return `${days}d ${hours}h ${minutes}m left`;
    }
    if (hours > 0) {
        return `${hours}h ${minutes}m ${seconds}s left`;
    }
    return `${minutes}m ${seconds}s left`;
}

function updateCountdowns() {
    const countdownElements = document.querySelectorAll("[data-expiry]");

    countdownElements.forEach((element) => {
        const expiryTime = new Date(element.dataset.expiry);
        const secondsRemaining = Math.floor((expiryTime - new Date()) / 1000);
        element.classList.remove("text-bg-danger", "text-bg-warning");

        if (Number.isNaN(expiryTime.getTime())) {
            element.textContent = "Invalid time";
            return;
        }

        if (secondsRemaining <= 0) {
            element.textContent = "Expired";
            element.classList.add("text-bg-danger");
            return;
        }

        element.textContent = formatRemainingTime(secondsRemaining);

        if (secondsRemaining < 3600) {
            element.classList.add("text-bg-danger");
        } else if (secondsRemaining < 14400) {
            element.classList.add("text-bg-warning");
        }
    });
}

function setFutureDateMinValue() {
    const inputs = document.querySelectorAll(".future-datetime");
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    const minValue = now.toISOString().slice(0, 16);

    inputs.forEach((input) => {
        input.min = minValue;
    });
}

function setupRegisterFormValidation() {
    const form = document.querySelector("#registerForm");
    const passwordInput = document.querySelector("#password");
    const confirmPasswordInput = document.querySelector("#confirmPassword");
    const message = document.querySelector("#passwordMatchMessage");

    if (!form || !passwordInput || !confirmPasswordInput || !message) {
        return;
    }

    function passwordsMatch() {
        return passwordInput.value.trim() === confirmPasswordInput.value.trim();
    }

    function updatePasswordMessage() {
        const hasValue = passwordInput.value.length > 0 || confirmPasswordInput.value.length > 0;
        const showError = hasValue && !passwordsMatch();
        message.classList.toggle("d-none", !showError);
        confirmPasswordInput.setCustomValidity(showError ? "Passwords do not match." : "");
    }

    passwordInput.addEventListener("input", updatePasswordMessage);
    confirmPasswordInput.addEventListener("input", updatePasswordMessage);

    form.addEventListener("submit", (event) => {
        updatePasswordMessage();
        if (!passwordsMatch()) {
            event.preventDefault();
            confirmPasswordInput.reportValidity();
        }
    });
}

document.addEventListener("DOMContentLoaded", () => {
    updateCountdowns();
    setFutureDateMinValue();
    setupRegisterFormValidation();
    window.setInterval(updateCountdowns, 1000);
});
