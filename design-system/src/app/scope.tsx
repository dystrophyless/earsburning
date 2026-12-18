import { createContext, useContext, type ReactNode } from "react";

const Ctx = createContext(true);

/**
 * App screens own the page landmarks (`main`, `nav`, the skip link). The
 * catalog shows several screens on one page, so it renders them inside
 * <PreviewScope> and the screens use plain containers instead.
 */
export function PreviewScope({ children }: { children: ReactNode }) {
  return <Ctx.Provider value={false}>{children}</Ctx.Provider>;
}

export const useLandmarks = () => useContext(Ctx);
