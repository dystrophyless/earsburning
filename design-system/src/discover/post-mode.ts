export type PostMode = "full" | "restricted" | "readonly";

export function actionsFor(mode: PostMode) {
  const canSort = mode === "full";
  return {
    edit: mode !== "readonly",
    draft: mode !== "readonly",
    skip: canSort,
    markReplied: canSort,
    restore: canSort,
    undo: canSort,
  };
}

export function copyConfirmation(mode: PostMode, platform: string): string {
  return mode === "full"
    ? `Copied. Paste it in the post on ${platform}, then press Replied.`
    : `Copied. Paste your reply on ${platform}.`;
}
