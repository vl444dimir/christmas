const toggle = document.getElementById("togglePassword");
const password = document.getElementById("current-password");

toggle.addEventListener("click", () => {
  const show = password.type === "password";
  password.type = show ? "text" : "password";
  toggle.setAttribute("aria-pressed", String(show));
  toggle.setAttribute("aria-label", show ? "Скрыть пароль" : "Показать пароль");
});
