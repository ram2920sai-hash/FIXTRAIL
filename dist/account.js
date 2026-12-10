"use strict";

const account = id => document.getElementById(id);
const accountDialog = account("accountDialog");
const accountForm = account("accountForm");
let accountUser = null;
let accountMode = "login";

function setAccount(user) {
  if (typeof setRepairAccount !== "function" || typeof clearAssessment !== "function") {
    throw new Error("Your account session is saved. Refresh FixTrail to load the updated page.");
  }
  const previous = accountUser?.id;
  accountUser = user;
  account("loginButton").hidden = Boolean(user);
  account("accountIdentity").hidden = !user;
  account("accountName").textContent = user?.name || "";
  if (previous !== user?.id) {
    setRepairAccount(user?.id);
    if (previous) clearAssessment();
  }
}

function openAccount(mode = "login") {
  const register = mode === "register";
  accountMode = mode;
  account("accountHeading").textContent = register ? "Create account" : "Sign in to FixTrail";
  account("accountNameField").hidden = !register;
  accountForm.elements.name.required = register;
  accountForm.elements.password.minLength = register ? 8 : 1;
  accountForm.elements.password.autocomplete = register ? "new-password" : "current-password";
  account("accountSubmit").textContent = register ? "Create account" : "Sign in";
  account("switchAccountMode").textContent = register ? "Have an account? Sign in" : "New to FixTrail? Create an account";
  account("accountError").textContent = "";
  if (!accountDialog.open) {
    accountForm.reset();
    accountDialog.showModal();
  }
}

async function accountRequest(action, body) {
  const response = await fetch("/api/account" + (action ? "/" + action : ""), action ? {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body || {}),
  } : {cache: "no-store"});
  if (!response.headers.get("Content-Type")?.includes("application/json")) {
    throw new Error("Restart FixTrail to enable accounts.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Account request failed.");
  return data.user;
}

account("loginButton").addEventListener("click", () => openAccount());
account("switchAccountMode").addEventListener("click", () => openAccount(accountMode === "login" ? "register" : "login"));
account("closeAccount").addEventListener("click", () => accountDialog.close());
accountForm.addEventListener("submit", async event => {
  event.preventDefault();
  const submit = account("accountSubmit");
  submit.disabled = true;
  account("accountError").textContent = "";
  try {
    const fields = Object.fromEntries(new FormData(accountForm));
    setAccount(await accountRequest(accountMode, fields));
    accountForm.reset();
    accountDialog.close();
    scan("feedback").textContent = "Signed in. Choose a product photo to begin.";
  } catch (error) {
    account("accountError").textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});
account("logoutButton").addEventListener("click", async () => {
  try {
    setAccount(await accountRequest("logout"));
    scan("feedback").textContent = "Signed out.";
  } catch {
    scan("feedback").textContent = "Could not sign out. Please try again.";
  }
});
accountRequest().then(setAccount).catch(() => {});

