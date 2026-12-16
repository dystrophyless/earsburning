// Runs before first paint so no-JS fallbacks never flash (DR12).
// If the app bundle fails to start, fall back to the static version.
document.documentElement.classList.add("js");
window.setTimeout(function () {
  if (document.documentElement.dataset.demoReady !== "true" && document.getElementById("demo-title")) {
    document.documentElement.classList.remove("js");
  }
}, 5000);
