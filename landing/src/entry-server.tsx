import { renderToString } from "react-dom/server";
import { Landing } from "./pages/Landing";
import { CheckoutError, OrderSummary, Reveal } from "./pages/Checkout";
import { TIERS, TIER_SLUGS, type TierSlug } from "./content";

export interface PrerenderedPage {
  file: string; // path inside dist/
  page: "landing" | "summary" | "reveal" | "error";
  title: string;
  description?: string;
  html: string;
}

// Every page is rendered to static HTML at build time, so the checkout works
// without JavaScript (DR12, DR42) and the server only serves files.
export function renderAll(): PrerenderedPage[] {
  const pages: PrerenderedPage[] = [
    {
      file: "index.html",
      page: "landing",
      title: "EarsBurning — Find conversations where people ask for a tool like yours",
      description:
        "Discover finds public conversations where people ask for a tool like yours and checks what they need against your product. Try the interactive example and see the proposed plans.",
      html: renderToString(<Landing />),
    },
  ];
  for (const slug of TIER_SLUGS as TierSlug[]) {
    pages.push({
      file: `reserve/${slug}.html`,
      page: "summary",
      title: `Discover ${TIERS[slug].name} — EarsBurning`,
      html: renderToString(<OrderSummary slug={slug} />),
    });
    pages.push({
      file: `reserved/${slug}.html`,
      page: "reveal",
      title: "Not open yet — EarsBurning",
      html: renderToString(<Reveal slug={slug} />),
    });
  }
  pages.push({ file: "error.html", page: "error", title: "Page couldn’t open — EarsBurning", html: renderToString(<CheckoutError />) });
  return pages;
}
