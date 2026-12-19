import { useEffect, useState } from "react";
import { api } from "../api";
import { Button, FactsUnavailable, Notice, PageHeader, ProductForm, Skeleton, useFeedback } from "@ds";
import { navigate, setLeaveGuard, type Path } from "../router";
import { useProduct } from "../product";

export function ProductScreen() {
  const { product, error: loadError, save } = useProduct();
  const { toast } = useFeedback();
  const [dirty, setDirty] = useState(false);
  const [leaving, setLeaving] = useState<Path>();
  const [rerunStatus, setRerunStatus] = useState("");
  const first = product === null;

  // Unsaved edits: ask before an in-app link leaves the page, and let the browser ask on reload or close.
  useEffect(() => {
    if (!dirty) return;
    setLeaveGuard((to) => { setLeaving(to); return true; });
    const unload = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", unload);
    return () => {
      setLeaveGuard(null);
      window.removeEventListener("beforeunload", unload);
    };
  }, [dirty]);
  useEffect(() => { if (!dirty) setLeaving(undefined); }, [dirty]);

  return (
    <div className="page page-narrow">
      <PageHeader title="Product" lead="What you sell and the phrases buyers use when they ask for it." />
      {loadError && <Notice tone="error" role="alert">{loadError}</Notice>}
      {leaving && (
        <Notice tone="info" role="alert" title="You have unsaved changes to your product." actions={
          <>
            <Button size="sm" variant="primary" onClick={() => setLeaving(undefined)}>Keep editing</Button>
            <Button size="sm" onClick={() => { setLeaveGuard(null); navigate(leaving, { force: true }); }}>Discard changes</Button>
          </>
        }>Save them first, or discard them to leave this page.</Notice>
      )}
      {product === undefined ? (
        <div className="form-skeleton" aria-busy="true">
          <span className="visually-hidden" role="status">Loading your product</span>
          {[0, 1, 2].map((i) => <div key={i} aria-hidden="true"><Skeleton width="120px" /><Skeleton height={40} /></div>)}
        </div>
      ) : (
        <ProductForm
          key={product ? "saved" : "new"}
          initial={product ? { name: product.product, phrases: product.phrases, facts: [] } : undefined}
          onDirtyChange={setDirty}
          factsSlot={
            <FactsUnavailable>
              Facts about your product let the fit check confirm what buyers ask for. They come from the
              product profile, which is not in the app yet: set it up on
              the <a className="link" href="/classic">classic setup page</a>.
            </FactsUnavailable>
          }
          onSave={async ({ name, phrases }) => {
            try {
              await save(name, phrases);
            } catch (e) {
              throw { title: "Couldn't save the product.", text: e instanceof Error ? e.message : undefined };
            }
            if (!first) {
              try {
                const access = await api.access();
                setRerunStatus(access.payments && access.mode === "restricted" && access.free_check.rerun === "available"
                  ? "Saved. You can run one more free check from the feed." : "");
              } catch {
                setRerunStatus("");
              }
            }
            if (first) {
              toast({ text: "Product saved. Searching your sources…" });
              navigate("/feed", { force: true });
            }
          }}
        />
      )}
      <p className="t-meta product-rerun-status" role="status" aria-live="polite">{rerunStatus}</p>
    </div>
  );
}
