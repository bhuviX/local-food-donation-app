import { initializeApp } from "https://www.gstatic.com/firebasejs/12.7.0/firebase-app.js";
import { getAuth, GoogleAuthProvider, signInWithPopup } from "https://www.gstatic.com/firebasejs/12.7.0/firebase-auth.js";

const googleButton = document.getElementById("googleLoginBtn");
const roleSelect = document.getElementById("googleRole");
const errorBox = document.getElementById("googleLoginError");

function showError(message) {
    if (!errorBox) {
        return;
    }

    errorBox.textContent = message;
    errorBox.classList.remove("d-none");
}

function clearError() {
    if (!errorBox) {
        return;
    }

    errorBox.textContent = "";
    errorBox.classList.add("d-none");
}

if (googleButton) {
    if (!window.firebaseEnabled) {
        googleButton.disabled = true;
    } else {
        const firebaseApp = initializeApp(window.firebaseConfig);
        const auth = getAuth(firebaseApp);
        const provider = new GoogleAuthProvider();

        googleButton.addEventListener("click", async () => {
            clearError();

            if (!roleSelect.value) {
                showError("Choose a role before continuing with Google.");
                return;
            }

            googleButton.disabled = true;
            googleButton.textContent = "Connecting to Google...";

            try {
                const result = await signInWithPopup(auth, provider);
                const idToken = await result.user.getIdToken();

                const response = await fetch("/auth/firebase-login", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    credentials: "same-origin",
                    body: JSON.stringify({
                        idToken,
                        role: roleSelect.value,
                    }),
                });

                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.error || "Google sign-in failed.");
                }

                window.location.href = data.next || "/dashboard";
            } catch (error) {
                showError(error.message || "Google sign-in failed.");
                googleButton.disabled = false;
                googleButton.textContent = "Continue with Google";
            }
        });
    }
}
