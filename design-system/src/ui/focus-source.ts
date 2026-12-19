const textEntryTypes = new Set(["email", "number", "password", "search", "tel", "text", "url"]);

function isTextEntry(target: EventTarget | null): boolean {
  if (target instanceof HTMLInputElement) return textEntryTypes.has(target.type);
  return target instanceof HTMLElement && (target instanceof HTMLTextAreaElement || target.isContentEditable);
}

let installed = false;

export function installFocusSource() {
  if (installed || typeof document === "undefined") return;
  installed = true;

  document.addEventListener("pointerdown", () => {
    document.documentElement.dataset.focusSource = "pointer";
  }, true);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Tab" || !isTextEntry(event.target)) {
      document.documentElement.dataset.focusSource = "keyboard";
    }
  }, true);
}
