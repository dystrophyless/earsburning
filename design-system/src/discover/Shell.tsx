import { useEffect, useId, useRef, type ReactNode } from "react";
import { Badge, Icon, IconButton } from "../ui";
import type { Product } from "./fixtures";

interface ShellProps {
  products: Product[];
  product: Product;
  onProduct: (id: string) => void;
  reviewCount?: number;
  /** ≥1200 px: persistent sidebar; below: compact header and a navigation drawer. */
  wide: boolean;
  children: ReactNode;
}

/**
 * Application frame: 232 px sidebar and an inset page (DESIGN.md Layout).
 * Product identity is always visible (UX28). Planned modules are shown as
 * planned and cannot be opened.
 */
export function AppShell({ products, product, onProduct, reviewCount, wide, children }: ShellProps) {
  const drawer = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (wide) drawer.current?.close();
  }, [wide]);

  const nav = <Nav reviewCount={reviewCount} onNavigate={() => drawer.current?.close()} />;
  return (
    <div className="app">
      <a className="skip" href="#workspace" onClick={(e) => { e.preventDefault(); document.getElementById("workspace")?.focus(); }}>
        Skip to workspace
      </a>
      {wide ? (
        <aside className="sidebar" aria-label="Application">
          <span className="logo" role="img" aria-label="earsburning" />
          <ProductSelect products={products} product={product} onProduct={onProduct} />
          {nav}
        </aside>
      ) : (
        <header className="compact-header">
          <IconButton icon="menu" label="Open navigation" tooltipPlacement="start" onClick={() => drawer.current?.showModal()} aria-haspopup="dialog" />
          <span className="logo logo-compact" role="img" aria-label="earsburning" />
          <ProductSelect products={products} product={product} onProduct={onProduct} compact />
        </header>
      )}
      {!wide && (
        <dialog ref={drawer} className="drawer" aria-label="Navigation" onClick={(e) => e.target === drawer.current && drawer.current?.close()}>
          <div className="drawer-inner">
            <div className="drawer-head">
              <span className="logo" role="img" aria-label="earsburning" />
              <IconButton icon="close" label="Close navigation" tooltipPlacement="end" onClick={() => drawer.current?.close()} />
            </div>
            {nav}
          </div>
        </dialog>
      )}
      <main className="inset" id="workspace" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}

function Nav({ reviewCount, onNavigate }: { reviewCount?: number; onNavigate: () => void }) {
  return (
    <nav className="nav" aria-label="Modules">
      <ul>
        <li>
          <a className="nav-item hit" href="#/app/discover" aria-current="page" onClick={(e) => { e.preventDefault(); onNavigate(); }}>
            <Icon name="search" />
            <span className="nav-name">Discover</span>
            {reviewCount !== undefined && <span className="nav-count tnum" aria-label={`${reviewCount} to review`}>{reviewCount}</span>}
          </a>
        </li>
        <li>
          <span className="nav-item nav-planned" aria-disabled="true">
            <span className="nav-name">Monitor</span>
            <Badge tone="planned">Planned · stage 2</Badge>
          </span>
        </li>
        <li>
          <span className="nav-item nav-planned" aria-disabled="true">
            <span className="nav-name">Showcase</span>
            <Badge tone="planned">Planned · stage 3</Badge>
          </span>
        </li>
      </ul>
    </nav>
  );
}

function ProductSelect({ products, product, onProduct, compact }: { products: Product[]; product: Product; onProduct: (id: string) => void; compact?: boolean }) {
  const id = useId();
  return (
    <div className={compact ? "product-select product-select-compact" : "product-select"}>
      <label htmlFor={id} className={compact ? "visually-hidden" : "t-label product-select-label"}>Product</label>
      <span className="select-wrap">
        <select id={id} className="select" value={product.id} onChange={(e) => onProduct(e.target.value)}>
          {products.map((p) => (
            <option key={p.id} value={p.id}>{p.name}{p.setupComplete ? "" : " (setup incomplete)"}</option>
          ))}
        </select>
        <Icon name="switcher" />
      </span>
    </div>
  );
}
