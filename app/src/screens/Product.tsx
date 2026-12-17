import { FactsUnavailable, Notice, PageHeader, ProductForm, Skeleton, useFeedback } from "@ds";
import { navigate } from "../router";
import { useProduct } from "../product";

const FACTS_ISSUE = "https://github.com/dystrophyless/earsburning/issues/143";

export function ProductScreen() {
  const { product, error: loadError, save } = useProduct();
  const { toast } = useFeedback();
  const first = product === null;

  return (
    <div className="page page-narrow">
      <PageHeader title="Product" lead="What you sell and the phrases buyers use when they ask for it." />
      {loadError && <Notice tone="error" role="alert">{loadError}</Notice>}
      {product === undefined ? (
        <div aria-busy="true"><p className="t-meta" role="status">Loading your product…</p><Skeleton width="60%" /><Skeleton /></div>
      ) : (
        <ProductForm
          key={product ? "saved" : "new"}
          initial={product ? { name: product.product, phrases: product.phrases, facts: [] } : undefined}
          factsSlot={
            <FactsUnavailable>
              Facts about your product let the fit check confirm what buyers ask for. Entering them here
              comes with <a className="link" href={FACTS_ISSUE} target="_blank" rel="noreferrer">Issue #143 (new tab)</a>.
            </FactsUnavailable>
          }
          onSave={async (draft) => {
            try {
              await save(draft.name, draft.phrases);
            } catch (e) {
              throw { title: "Couldn't save the product.", text: e instanceof Error ? e.message : undefined };
            }
            if (first) {
              toast({ text: "Product saved. Searching your sources…" });
              navigate("/feed");
            }
          }}
        />
      )}
    </div>
  );
}
