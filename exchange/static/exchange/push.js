async function configurePush(form) {
  const button = form.querySelector("button");
  const status = form.querySelector('[role="status"]');
  if (!("serviceWorker" in navigator && "PushManager" in window && "Notification" in window)) {
    status.textContent = "Для push на iPhone добавьте сайт на экран «Домой». На других устройствах откройте сайт в браузере с поддержкой уведомлений.";
    return;
  }

  async function save(data) {
    const result = await fetch(form.action, {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRFToken": form.elements.csrfmiddlewaretoken.value},
      body: JSON.stringify(data)
    });
    if (!result.ok || result.redirected) throw new Error("subscription");
    return result.json();
  }

  try {
    await navigator.serviceWorker.register("/sw.js");
    const worker = await navigator.serviceWorker.ready;
    let subscription = await worker.pushManager.getSubscription();
    let enabled = subscription && (await save({endpoint: subscription.endpoint, status: true})).enabled;
    function showState() {
      button.textContent = enabled ? "Отключить на этом устройстве" : "Включить на этом устройстве";
      button.hidden = false;
    }
    showState();
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        if (enabled) {
          await save({endpoint: subscription.endpoint, remove: true});
          await subscription.unsubscribe();
          subscription = null;
          enabled = false;
        } else {
          if (await Notification.requestPermission() !== "granted") {
            status.textContent = "Чтобы включить уведомления, разрешите их в настройках сайта.";
            return;
          }
          if (subscription) await subscription.unsubscribe();
          const raw = atob(form.dataset.key.replace(/-/g, "+").replace(/_/g, "/"));
          subscription = await worker.pushManager.subscribe({
            userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, ch => ch.charCodeAt(0))
          });
          await save(subscription.toJSON());
          enabled = true;
        }
        showState();
        status.textContent = enabled ? "Уведомления включены." : "Уведомления отключены.";
      } catch {
        status.textContent = "Не удалось сохранить настройки. Попробуйте ещё раз.";
      } finally {
        button.disabled = false;
      }
    });
  } catch {
    status.textContent = "Не удалось подключить уведомления. Обновите страницу и попробуйте ещё раз.";
  }
}

configurePush(document.getElementById("push-settings"));
