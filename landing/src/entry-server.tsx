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
      title: "earsburning — Find conversations where people ask for a tool like yours",
      description:
        "Try the earsburning Discover demo. Find a public request, check what your product covers, draft a reply and see which conversations are worth revisiting.",
      html: renderToString(<Landing />),
    },
  ];
  for (const slug of TIER_SLUGS as TierSlug[]) {
    pages.push({
      file: `reserve/${slug}.html`,
      page: "summary",
      title: `Discover ${TIERS[slug].name} — earsburning`,
      html: renderToString(<OrderSummary slug={slug} />),
    });
    pages.push({
      file: `reserved/${slug}.html`,
      page: "reveal",
      title: "Not open yet — earsburning",
      html: renderToString(<Reveal slug={slug} />),
    });
  }
  pages.push({ file: "error.html", page: "error", title: "Page couldn’t open — earsburning", html: renderToString(<CheckoutError />) });
  return pages;
}
