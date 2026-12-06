self.addEventListener("push", event => {
  const message = event.data.json();
  event.waitUntil(self.registration.showNotification(message.title, {
    body: "Откройте «Тайный Санта», чтобы посмотреть.",
    icon: message.icon,
    tag: message.tag,
    data: {url: message.url}
  }));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  const url = new URL(event.notification.data.url, self.location.origin);
  if (url.origin === self.location.origin) event.waitUntil(clients.openWindow(url.href));
});
