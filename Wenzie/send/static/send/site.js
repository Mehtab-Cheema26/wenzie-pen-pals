/* Browser API calls share the Django session used by the pages. */
window.wenzieRequest = async function (url, { method = "GET", body, signal } = {}) {
  const headers = { Accept: "application/json" };
  if (method !== "GET" && method !== "HEAD") {
    headers["X-CSRFToken"] = document.querySelector('meta[name="csrf-token"]').content;
  }
  const options = { method, headers, signal, mode: "same-origin", credentials: "same-origin" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  if (response.status === 204) return null;
  const data = response.headers.get("Content-Type")?.includes("application/json")
    ? await response.json() : null;
  if (!response.ok || data === null) {
    const fieldError = data && Object.values(data).flat().find(value => typeof value === "string");
    const reason = data?.error || data?.detail || data?.non_field_errors?.[0] || fieldError;
    const error = new Error(typeof reason === "string" ? reason : "Wenzie couldn’t complete your request. Please try again.");
    error.status = response.status;
    throw error;
  }
  return data;
};

window.wenzieSetPending = function (count) {
  const badge = document.getElementById("pending-letter-count");
  if (badge) {
    badge.textContent = String(count);
    badge.hidden = count === 0;
  }
};

const accountMenu = document.querySelector(".account-menu");
if (accountMenu) {
  document.addEventListener("click", (event) => {
    if (!accountMenu.contains(event.target)) accountMenu.open = false;
  });
  accountMenu.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      accountMenu.open = false;
      accountMenu.querySelector("summary").focus();
    }
  });
}
