import { hydrateRoot } from "react-dom/client";
import { Landing } from "./pages/Landing";
import "./style.css";

const root = document.getElementById("root");
const page = root?.dataset.page;

if (root && page === "landing") {
  hydrateRoot(root, <Landing />);
}

// Focus contract on arrival (DR17, DR38). Runs after the browser's own
// fragment scroll, which would otherwise reset focus.
function focusOnArrival() {
  if (page !== "landing") {
    document.getElementById("checkout-title")?.focus({ preventScroll: true });
    return;
  }
  const hash = window.location.hash.slice(1);
  if (/^reserve-(starter|pro|business)$/.test(hash)) {
    const button = document.getElementById(hash);
    button?.scrollIntoView({ block: "center" });
    button?.focus({ preventScroll: true });
  } else if (hash === "pricing") {
    document.getElementById("pricing-title")?.focus({ preventScroll: true });
  } else if (hash === "discover") {
    document.getElementById("discover-title")?.focus({ preventScroll: true });
  }
}
if (document.readyState === "complete") window.setTimeout(focusOnArrival, 0);
else window.addEventListener("load", () => window.setTimeout(focusOnArrival, 0), { once: true });

// Pricing exposure diagnostic (D14.4; definition frozen in landing-plan.md):
// one first-party beacon per page load when the pricing heading enters the
// viewport while the page is visible. No cookies, storage or third parties.
const pricingTitle = document.getElementById("pricing-title");
const hosted = window.location.protocol === "http:" || window.location.protocol === "https:";
if (page === "landing" && hosted && pricingTitle && "IntersectionObserver" in window && "sendBeacon" in navigator) {
  let sent = false;
  const observer = new IntersectionObserver((entries) => {
    if (sent || document.visibilityState !== "visible") return;
    if (entries.some((entry) => entry.isIntersecting)) {
      sent = true;
      observer.disconnect();
      navigator.sendBeacon(`/event/pricing-visible${window.location.search}`, "");
    }
  });
  observer.observe(pricingTitle);
}
