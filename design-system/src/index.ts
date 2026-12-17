/*
 * Public entry for application code, e.g. `import { AppShell } from "@ds"`
 * with an alias to this folder. Styles: `import "@ds/styles/index.css"`.
 * Fixtures and the catalog are not exported.
 */
export * from "./ui";
export * from "./app";
export { applyTheme, readTheme, type ThemeChoice } from "./theme";
export { FeedPost, type FeedPostHandle, type PostActions, type CopyResult } from "./discover/FeedPost";
export { Match, PostMetrics, ageLabel, matchBand } from "./discover/PostMetrics";
export { PlatformLogo } from "./discover/platforms";
export * from "./discover/composer";
export type { Conversation, Requirement, Fit, Replies, Outcome, View } from "./discover/fixtures";
