// Client-side helpers for demo quick-fill and confirmation prompts
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-demo-user]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idInput = document.getElementById("identifier");
      const pwInput = document.getElementById("password");
      if (idInput && pwInput) {
        idInput.value = btn.getAttribute("data-demo-user") || "";
        pwInput.value = btn.getAttribute("data-demo-pass") || "";
        idInput.focus();
      }
    });
  });

  document.querySelectorAll("[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      const msg = form.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) {
        event.preventDefault();
      }
    });
  });
});
