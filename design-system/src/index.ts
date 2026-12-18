/*
 * Public entry for application code, e.g. `import { AppShell } from "@ds"`
 * with an alias to this folder. Styles: `import "@ds/styles/index.css"`.
 * Fixtures and the catalog are not exported.
 */
export * from "./ui";
export * from "./app";
export { applyTheme, readTheme, type ThemeChoice } from "./theme";
export { FeedPost, type FeedPostHandle, type PostActions, type CopyResult } from "./discover/FeedPost";
export { PostCard, PostReading, highlight, MARK_COLORS, type PostMark } from "./discover/PostCard";
export { Match, PostMetrics, ageLabel, matchBand } from "./discover/PostMetrics";
export { PlatformLogo, platformName } from "./discover/platforms";
export { FeedPreferences, readPreferences, matches, DEFAULT_MINIMUM, DEFAULT_SOURCES, type Preferences } from "./discover/FeedPreferences";
export { fitOf, fitHint, passesMinimum, relevance, reasonFor, WEAK_CAP, type FitResult, type MatchBand } from "./discover/fit";
export * from "./discover/composer";
export type { Conversation, Replies, Outcome, View } from "./discover/fixtures";
export type { Requirement, Fit } from "./discover/fit";
