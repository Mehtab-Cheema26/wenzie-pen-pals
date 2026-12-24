document.querySelectorAll(".show-password").forEach((button) => {
  const input = document.getElementById(button.getAttribute("aria-controls"));
  const label = input.labels[0].textContent.toLowerCase();
  button.hidden = false;
  button.addEventListener("click", () => {
    const reveal = input.type === "password";
    input.type = reveal ? "text" : "password";
    button.textContent = reveal ? "Hide" : "Show";
    button.setAttribute("aria-label", button.textContent + " " + label);
    button.setAttribute("aria-pressed", String(reveal));
  });
});
