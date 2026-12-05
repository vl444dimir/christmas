const copyButton = document.querySelector(".copy-invite");
const inviteLink = document.getElementById("invite-link");
if (copyButton && navigator.clipboard) {
  copyButton.hidden = false;
  copyButton.addEventListener("click", async () => {
    const status = document.querySelector(".copy-status");
    try {
      await navigator.clipboard.writeText(inviteLink.value);
      status.textContent = "Ссылка скопирована";
    } catch {
      inviteLink.select();
      status.textContent = "Ссылка выделена для копирования";
    }
  });
}
