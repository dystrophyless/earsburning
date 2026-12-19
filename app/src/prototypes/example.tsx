import { Button, Card, EmptyState, Tray, TrayHead } from "@ds";
import type { PrototypeModule } from "./types";

const LONG =
  "A very long product description that keeps going to check how the layout wraps, " +
  "truncates or grows when a founder pastes a whole paragraph instead of one short line. ".repeat(3);

function Page({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <main style={{ padding: "var(--space-6, 24px)", maxWidth: 720, margin: "0 auto" }}>
      <h1>{title}</h1>
      {children}
    </main>
  );
}

function List({ items }: { items: string[] }) {
  if (items.length === 0) {
    return <EmptyState title="Nothing here yet">Add the first item to see it listed.</EmptyState>;
  }
  return (
    <Tray>
      <TrayHead>Items</TrayHead>
      {items.map((t) => (
        <Card key={t}>{t}</Card>
      ))}
    </Tray>
  );
}

export const screens: PrototypeModule["screens"] = {
  S1: {
    title: "S1 List",
    states: {
      default: () => (
        <Page title="List">
          <List items={["First item", "Second item"]} />
        </Page>
      ),
      empty: () => (
        <Page title="List">
          <List items={[]} />
        </Page>
      ),
      "long-text": () => (
        <Page title="List">
          <List items={[LONG]} />
        </Page>
      ),
    },
  },
  S2: {
    title: "S2 Detail",
    states: {
      default: () => (
        <Page title="Detail">
          <Card>Short description.</Card>
          <Button variant="primary">Continue</Button>
        </Page>
      ),
      empty: () => (
        <Page title="Detail">
          <EmptyState title="No details">Pick an item first.</EmptyState>
        </Page>
      ),
      "long-text": () => (
        <Page title="Detail">
          <Card>{LONG}</Card>
          <Button variant="primary">Continue</Button>
        </Page>
      ),
    },
  },
};
