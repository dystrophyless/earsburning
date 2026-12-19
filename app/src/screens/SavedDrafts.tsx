import { useCallback, useEffect, useState } from "react";
import { AppLink, Button, buttonClass, EmptyState, Match, Skeleton, TextAreaField, useFeedback } from "@ds";
import { fitOf } from "@ds/discover/fit";
import { platformName } from "@ds/discover/platforms";
import { copyConfirmation } from "@ds/discover/post-mode";
import { api, type SavedDraft } from "../api";
import { mediumDate } from "../free-check-view";

type Load = { status: "loading" } | { status: "error" } | { status: "ok"; rows: SavedDraft[] };

export function SavedDrafts() {
  const { announce } = useFeedback();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [copied, setCopied] = useState<{ key: string; ok: boolean }>();

  const fetchRows = useCallback(async () => {
    setLoad({ status: "loading" });
    try {
      const rows = await api.savedDrafts();
      setLoad({ status: "ok", rows: [...rows].sort((a, b) => b.updated.localeCompare(a.updated)) });
    } catch {
      setLoad({ status: "error" });
    }
  }, []);
  useEffect(() => { void fetchRows(); }, [fetchRows]);

  const copy = async (row: SavedDraft, key: string) => {
    try {
      await navigator.clipboard.writeText(row.text);
    } catch {
      setCopied({ key, ok: false });
      return;
    }
    setCopied({ key, ok: true });
    announce(copyConfirmation("restricted", platformName(row.post.platform)));
  };

  return (
    <div className="feed free-check saved-drafts">
      <header className="feed-head free-check-heading">
        <h1 className="t-h3">Saved drafts</h1>
        <nav className="free-check-links" aria-label="Feed views">
          <AppLink href="/feed" className={buttonClass({ variant: "ghost" })}>Back to feed</AppLink>
        </nav>
      </header>
      <p className="t-meta saved-drafts-intro">
        Replies you wrote or drafted with AI during your free checks. They stay here even when the post is no longer in your results.
      </p>
      {load.status === "loading" ? (
        <div className="feed-loading">
          <p className="visually-hidden" role="status">Loading your saved drafts…</p>
          {[0, 1, 2].map((i) => (
            <div className="post post-skeleton" key={i} aria-hidden="true">
              <Skeleton width="40%" /><Skeleton width="85%" height={18} /><Skeleton /><Skeleton width="70%" />
            </div>
          ))}
        </div>
      ) : load.status === "error" ? (
        <EmptyState title="We couldn't load your saved drafts." icon="alert"
          actions={<Button onClick={() => void fetchRows()}>Try again</Button>} />
      ) : !load.rows.length ? (
        <EmptyState title="No saved drafts yet." icon="feed">Replies you write during a free check appear here.</EmptyState>
      ) : (
        <div className="posts">
          {load.rows.map((row) => {
            const key = `${row.check_id}:${row.item}`;
            const platform = platformName(row.post.platform);
            const titleId = `draft-${key.replace(/\W/g, "-")}`;
            const match = row.post.match ? fitOf({ match: row.post.match }) : null;
            return (
              <article className="card saved-draft" key={key} aria-labelledby={titleId}>
                <h2 className="t-h3" id={titleId}>
                  <a href={row.post.url} target="_blank" rel="noopener noreferrer">
                    {row.post.title}<span className="visually-hidden"> (opens in a new tab)</span>
                  </a>
                </h2>
                <p className="t-meta">{platform} · {mediumDate(row.post.posted)} · from your check on {mediumDate(row.updated)}</p>
                {match?.band && <p><Match c={{ match }} /></p>}
                <TextAreaField label={`Your reply to ${platform}`} value={row.text} readOnly rows={4} />
                <div className="saved-draft-actions">
                  <Button onClick={() => void copy(row, key)}>Copy</Button>
                </div>
                {copied?.key === key && (copied.ok
                  ? <p className="t-meta" role="status">{copyConfirmation("restricted", platform)}</p>
                  : <p className="t-meta" role="alert">Couldn't copy. Select the text and copy it yourself.</p>)}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
