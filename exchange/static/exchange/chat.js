async function refreshThread() {
  try {
    if (document.visibilityState !== "visible") return;
    const response = await fetch(location.href, {cache: "no-store"});
    if (!response.ok || response.redirected) return;
    const updated = new DOMParser().parseFromString(await response.text(), "text/html").getElementById("thread");
    const thread = document.getElementById("thread");
    if (updated && !thread.isEqualNode(updated)) thread.replaceChildren(...updated.childNodes);
  } catch {
    // The next poll retries when the connection returns.
  } finally {
    setTimeout(refreshThread, 4000);
  }
}
setTimeout(refreshThread, 4000);
