import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, type Product } from "./api";

/** undefined while loading, null when the account has not set up a product yet. */
type Loaded = { product: Product | null | undefined; error?: string };

interface ProductApi extends Loaded {
  reload: () => Promise<void>;
  save: (name: string, phrases: string[]) => Promise<Product>;
}

const Ctx = createContext<ProductApi | null>(null);

export function useProduct() {
  const value = useContext(Ctx);
  if (!value) throw new Error("useProduct outside ProductProvider");
  return value;
}

export function ProductProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Loaded>({ product: undefined });
  const reload = useCallback(async () => {
    try {
      setState({ product: await api.product() });
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setState({ product: null });
      else setState((s) => ({ product: s.product ?? null, error: e instanceof Error ? e.message : String(e) }));
    }
  }, []);
  const save = useCallback(async (name: string, phrases: string[]) => {
    const saved = await api.saveProduct(name, phrases);
    setState({ product: saved });
    return saved;
  }, []);
  useEffect(() => { void reload(); }, [reload]);
  return <Ctx.Provider value={{ ...state, reload, save }}>{children}</Ctx.Provider>;
}
