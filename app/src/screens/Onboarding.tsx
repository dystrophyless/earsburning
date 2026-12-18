import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button, Card, Icon, IconButton, Notice, Skeleton, TextAreaField, TextField, Tray, TrayHead, useFeedback } from "@ds";
import { api, ApiError, type ProfileDraftRequest, type ProfileDraftResult, type ProfileItem, type ProfileSource } from "../api";
import { navigate } from "../router";
import { useProduct } from "../product";
import { useSession } from "../session";

/* Limits mirror discover/profile.py so the founder sees problems before saving. */
const NAME_MAX = 80;
const URL_MAX = 300;
const DESCRIPTION_MAX = 1000;
const ITEM_MAX = 80;
const COMMUNITY_RE = /^[A-Za-z0-9_]{2,21}$/;
/** After this long the waiting state offers a way out. */
const SLOW_AFTER_MS = 60_000;

const URL_ERROR = "Enter a website address, such as https://example.com.";
const PAGE_FAILED = "We couldn't read this page. Check the address or describe your product instead.";
const SLOW = "This is taking longer than usual. You can keep waiting or enter your details instead.";

/** One editable row. `from` keeps the draft text and source so an unchanged item keeps its source. */
interface Row { id: string; text: string; source: ProfileSource; from?: ProfileItem }
type Editable = "capabilities" | "phrases" | "communities" | "audience" | "competitors";
type Lists = Record<Editable, Row[]>;

interface ListSpec { label: string; hint?: string; min: number; max: number; placeholder: string; add: string; one: string; count?: boolean }

const LISTS: Record<Editable, ListSpec> = {
  competitors: { label: "Competitors", hint: "Alternatives buyers compare you with.", min: 0, max: 15, placeholder: "Buffer", add: "Add competitor", one: "competitor" },
  capabilities: { label: "Capabilities", hint: "Short facts buyers might ask about, such as \"queues posts for 5 networks\".", min: 1, max: 20, placeholder: "Schedules posts in advance", add: "Add capability", one: "capability" },
  phrases: { label: "Search phrases", hint: "What people write when they ask for a product like yours. Discover searches for these.", min: 1, max: 10, placeholder: "free social media scheduler", add: "Add phrase", one: "search phrase", count: true },
  communities: { label: "Communities", hint: "Subreddits where your buyers ask for help, without r/.", min: 1, max: 15, placeholder: "smallbusiness", add: "Add community", one: "community" },
  audience: { label: "Audience", hint: "Who buys it, such as \"solo creators\".", min: 0, max: 10, placeholder: "Solo creators", add: "Add audience", one: "audience" },
};
/* Validation and focus order follow the page: product details, what to look for, then the optional audience. */
const ORDER: Editable[] = ["competitors", "capabilities", "phrases", "communities", "audience"];

let counter = 0;
const newId = () => `onboarding-row-${++counter}`;
const blankRow = (): Row => ({ id: newId(), text: "", source: "founder" });
const tidy = (text: string) => text.split(/\s+/).filter(Boolean).join(" ");
const community = (text: string) => tidy(text).replace(/^\/?r\//i, "");
const blankLists = (): Lists => ({
  competitors: [], capabilities: [blankRow()], phrases: [blankRow()], communities: [blankRow()], audience: [],
});

function rowsFrom(draft: NonNullable<ProfileDraftResult["draft"]>, name: Editable): Row[] {
  const rows: Row[] = (draft[name] ?? []).map((item) => ({ id: newId(), text: item.text, source: item.source, from: item }));
  // Required lists always show one row to fill; optional ones show only their Add button when empty.
  while (rows.length < LISTS[name].min) rows.push(blankRow());
  return rows;
}

/** The items to send, or an error message for the list. */
function collect(name: Editable, rows: Row[]): { items: ProfileItem[] } | { error: string } {
  const spec = LISTS[name];
  const items: ProfileItem[] = [];
  const seen = new Set<string>();
  for (const row of rows) {
    const text = name === "communities" ? community(row.text) : tidy(row.text);
    if (!text) continue;
    if (text.length > ITEM_MAX) return { error: `Keep each item to ${ITEM_MAX} characters.` };
    if (name === "communities" && !COMMUNITY_RE.test(text)) return { error: `"${text}" is not a subreddit name. Use 2 to 21 letters, digits or underscores.` };
    const key = text.toLowerCase();
    if (seen.has(key)) return { error: `"${text}" appears twice. Remove one.` };
    seen.add(key);
    items.push({ text, source: row.from && row.from.text === text ? row.from.source : "founder" });
  }
  if (items.length < spec.min) return { error: `Add at least one ${spec.one}.` };
  if (items.length > spec.max) return { error: `Use at most ${spec.max} items.` };
  return { items };
}

/** A full http(s) address, with https:// added to a bare domain; null when it is not a website address. */
function websiteUrl(input: string): string | null {
  const text = input.trim();
  if (!text || /\s/.test(text)) return null;
  const url = /^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `https://${text}`;
  try {
    const parsed = new URL(url);
    const ok = (parsed.protocol === "http:" || parsed.protocol === "https:")
      && (parsed.hostname.includes(".") || parsed.hostname === "localhost");
    return ok ? url : null;
  } catch {
    return null;
  }
}

const hostOf = (url: string) => {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
};

type Phase = "form" | "waiting";
/** Why step 2 opened without a full draft, or where the draft came from. */
type Outcome = { kind: "drafted"; from: string } | { kind: "unavailable" } | { kind: "failed" } | { kind: "manual" };

/**
 * First-run onboarding. Step 1: the product's website (or a name and
 * description), which an AI drafts into a search profile when a model is
 * configured. Step 2: the founder reviews and edits that profile; saving it
 * creates the product and its search phrases, and the feed is next.
 */
export function OnboardingScreen({ email }: { email: string }) {
  const { reload } = useProduct();
  const { signOut } = useSession();
  const { toast, announce } = useFeedback();
  const [step, setStep] = useState<1 | 2>(1);
  const [phase, setPhase] = useState<Phase>("form");
  const [slow, setSlow] = useState(false);
  const [mode, setMode] = useState<"website" | "manual">("website");
  const [details, setDetails] = useState({ product: "", url: "", description: "" });
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [pageFailed, setPageFailed] = useState(false);
  const [failure, setFailure] = useState<string>();
  const [replace, setReplace] = useState<ProfileDraftRequest>();
  const [profile, setProfile] = useState({ product: "", description: "" });
  const [profileErrors, setProfileErrors] = useState<Record<string, string>>({});
  const [lists, setLists] = useState<Lists>(blankLists);
  const [listErrors, setListErrors] = useState<Partial<Record<Editable, string>>>({});
  const [audienceOpen, setAudienceOpen] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>();
  const [saving, setSaving] = useState(false);
  const [saveFailure, setSaveFailure] = useState<string>();
  const [checkFailed, setCheckFailed] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const urlField = useRef<HTMLInputElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const firstRender = useRef(true);
  /** Only the latest draft request may change the screen; an escape or a new request ignores older answers. */
  const request = useRef(0);
  /** The input the review step was last built from, and whether the founder has edited it since. */
  const draftedFor = useRef<string>(undefined);
  const edited = useRef(false);
  const uid = useId();

  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; }
    heading.current?.focus();
    window.scrollTo({ top: 0 });
  }, [step, phase]);

  useEffect(() => {
    if (phase !== "waiting") return;
    const timer = window.setTimeout(() => { setSlow(true); announce(SLOW); }, SLOW_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [phase, announce]);

  const setDetail = (key: keyof typeof details, value: string) => {
    setDetails((d) => ({ ...d, [key]: value }));
    setFieldErrors((e) => ({ ...e, [key]: "" }));
    setReplace(undefined);
  };

  const switchMode = (next: "website" | "manual") => {
    setMode(next);
    setFieldErrors({});
    setFailure(undefined);
    setPageFailed(false);
    setReplace(undefined);
  };

  /** Step 1: a website, or a name and description without one. Focuses the first problem. */
  const checkDetails = (): ProfileDraftRequest | null => {
    if (mode === "website") {
      const url = websiteUrl(details.url);
      const error = !url ? URL_ERROR : url.length > URL_MAX ? `Use at most ${URL_MAX} characters.` : "";
      setFieldErrors({ url: error });
      if (error || !url) { urlField.current?.focus(); return null; }
      if (url !== details.url) setDetails((d) => ({ ...d, url }));
      return { url };
    }
    const errors: Record<string, string> = {};
    const name = tidy(details.product);
    const description = tidy(details.description);
    if (!name) errors.product = "Enter your product's name.";
    else if (name.length > NAME_MAX) errors.product = `Use at most ${NAME_MAX} characters.`;
    if (!description) errors.description = "Add a sentence about what it does and who it is for.";
    else if (details.description.length > DESCRIPTION_MAX) errors.description = `Use at most ${DESCRIPTION_MAX} characters.`;
    setFieldErrors(errors);
    const first = ["product", "description"].find((k) => errors[k]);
    if (first) { form.current?.querySelector<HTMLElement>(`[data-key="${first}"]`)?.focus(); return null; }
    return { product: name, description };
  };

  const submitDetails = (event: FormEvent) => {
    event.preventDefault();
    if (phase === "waiting") return;
    const checked = checkDetails();
    if (!checked) return;
    const key = JSON.stringify(checked);
    // The same input as the review step: go back to it with every edit kept, no new draft.
    if (key === draftedFor.current) { setStep(2); return; }
    // A different input would replace the founder's edits: ask first.
    if (edited.current) { setReplace(checked); return; }
    void draft(checked);
  };

  const draft = async (input: ProfileDraftRequest) => {
    const id = ++request.current;
    setReplace(undefined);
    setFailure(undefined);
    setPageFailed(false);
    setSlow(false);
    setPhase("waiting");
    let result: ProfileDraftResult;
    try {
      result = await api.draftProfile(input);
    } catch (e) {
      if (id !== request.current) return;
      setPhase("form");
      const message = e instanceof Error ? e.message : "Something went wrong. Try again.";
      if (input.url && e instanceof ApiError && e.status === 400) {
        if (/read/i.test(message)) setPageFailed(true);
        else { setFieldErrors({ url: message }); urlField.current?.focus(); }
      } else {
        setFailure(message);
      }
      return;
    }
    if (id !== request.current) return;
    if (result.page_failed && !result.draft) {
      setPhase("form");
      setPageFailed(true);
      return;
    }
    // The founder's own words win; then what the AI read; then whatever step 2 already holds.
    setProfile((p) => ({
      product: input.product || result.details?.product || p.product,
      description: input.description || result.details?.description || p.description,
    }));
    if (result.draft) {
      const drafted = result.draft;
      setLists(Object.fromEntries(ORDER.map((name) => [name, rowsFrom(drafted, name)])) as Lists);
      setAudienceOpen(false);
    }
    setOutcome(
      result.draft ? { kind: "drafted", from: result.page && input.url ? hostOf(input.url) : "your description" }
        : !result.model ? { kind: "unavailable" }
          : { kind: "failed" },
    );
    setProfileErrors({});
    setListErrors({});
    setCheckFailed(false);
    setSaveFailure(undefined);
    draftedFor.current = JSON.stringify(input);
    edited.current = false;
    setPhase("form");
    setStep(2);
  };

  /** Leave a long wait for the review step; the late answer is ignored. */
  const enterManually = () => {
    request.current++;
    setProfile((p) => ({ product: p.product || tidy(details.product), description: p.description || tidy(details.description) }));
    setOutcome({ kind: "manual" });
    draftedFor.current = undefined;
    setPhase("form");
    setStep(2);
  };

  /** Back to the review step without a new draft; step 1 words fill only fields that are still empty. */
  const keepEdits = () => {
    setReplace(undefined);
    setProfile((p) => ({ product: p.product || tidy(details.product), description: p.description || tidy(details.description) }));
    setStep(2);
  };

  const markEdited = () => {
    edited.current = true;
    setCheckFailed(false);
  };

  const setProfileField = (key: keyof typeof profile, value: string) => {
    setProfile((p) => ({ ...p, [key]: value }));
    setProfileErrors((e) => ({ ...e, [key]: "" }));
    markEdited();
  };

  const updateRows = (name: Editable, rows: Row[]) => {
    setLists((l) => ({ ...l, [name]: rows }));
    setListErrors((e) => ({ ...e, [name]: undefined }));
    markEdited();
  };

  const submitProfile = async (event: FormEvent) => {
    event.preventDefault();
    if (saving) return;
    const website = mode === "website" ? websiteUrl(details.url) ?? "" : "";
    const fields: Record<string, string> = {};
    const name = tidy(profile.product);
    if (!name) fields.product = "Enter your product's name.";
    else if (name.length > NAME_MAX) fields.product = `Use at most ${NAME_MAX} characters.`;
    if (profile.description.length > DESCRIPTION_MAX) fields.description = `Use at most ${DESCRIPTION_MAX} characters.`;
    else if (!website && !tidy(profile.description)) fields.description = "Add a sentence about what it does and who it is for.";
    const errors: Partial<Record<Editable, string>> = {};
    const items = {} as Record<Editable, ProfileItem[]>;
    for (const list of ORDER) {
      const result = collect(list, lists[list]);
      if ("error" in result) errors[list] = result.error;
      else items[list] = result.items;
    }
    setProfileErrors(fields);
    setListErrors(errors);
    setSaveFailure(undefined);
    const problems = [...Object.keys(fields), ...ORDER.filter((l) => errors[l])];
    if (problems.length) {
      setCheckFailed(true);
      if (errors.audience) setAudienceOpen(true);
      announce(`${problems.length} ${problems.length === 1 ? "field needs" : "fields need"} attention.`);
      const first = problems[0] as string;
      // Wait for the audience section to open before focusing inside it.
      window.setTimeout(() => {
        const box = form.current;
        const target = box?.querySelector<HTMLElement>(`[data-key="${first}"]`)
          ?? box?.querySelector<HTMLElement>(`[data-list="${first}"] input, [data-list="${first}"] button`);
        target?.focus();
      });
      return;
    }
    setSaving(true);
    try {
      await api.saveProfile({ confirmed: true, product: name, url: website, description: tidy(profile.description), ...items, limits: [], plans: [] });
      await reload();
      toast({ text: "Profile saved. Collecting posts from your sources…" });
      navigate("/feed", { replace: true, force: true });
    } catch (e) {
      setSaveFailure(e instanceof Error ? e.message : "Couldn't save your profile. Try again.");
      setSaving(false);
    }
  };

  const goBack = () => {
    setSaveFailure(undefined);
    setCheckFailed(false);
    setStep(1);
  };

  const waiting = phase === "waiting";
  const subject = mode === "website" ? hostOf(websiteUrl(details.url) ?? details.url) : tidy(details.product);
  const phraseCount = lists.phrases.filter((r) => tidy(r.text)).length;

  return (
    <div className="auth">
      <main className={`auth-main onboarding-main${step === 2 ? " onboarding-main-wide" : ""}`}>
        <span className="logo auth-logo" role="img" aria-label="earsburning" />
        <p className="sr-only" role="status" aria-live="polite">
          {waiting ? (slow ? SLOW : "Preparing your product profile. Usually 10 to 60 seconds.") : ""}
        </p>

        {step === 1 && waiting && (
          <div className="auth-card onboarding-card" aria-busy="true">
            <p className="t-meta onboarding-step">Step 1 of 2</p>
            <div className="onboarding-title">
              <h1 className="t-h3 auth-title" ref={heading} tabIndex={-1}>Preparing your product profile</h1>
              {subject && <p className="t-body onboarding-subject">{subject}</p>}
            </div>
            <div className="onboarding-preview" aria-hidden="true">
              <div><p className="t-label">Product name</p><Skeleton width="45%" height={14} /></div>
              <div><p className="t-label">What your product does</p><Skeleton width="85%" height={14} /><Skeleton width="60%" height={14} /></div>
              <div><p className="t-label">Search phrases</p><Skeleton width="55%" height={14} /></div>
            </div>
            <Button variant="primary" block loading>Preparing your profile…</Button>
            <p className="t-meta">Usually 10–60 seconds. You'll review everything before your feed starts.</p>
            {slow && (
              <Notice tone="neutral" actions={<Button size="sm" onClick={enterManually}>Enter my details</Button>}>
                {SLOW}
              </Notice>
            )}
          </div>
        )}

        {step === 1 && !waiting && (
          <div className="auth-card onboarding-card">
            <p className="t-meta onboarding-step">Step 1 of 2</p>
            <div className="onboarding-title">
              <h1 className="t-h3 auth-title" ref={heading} tabIndex={-1}>Find conversations about your product</h1>
              <p className="t-body">Share your website so we can find people asking for a product like yours.</p>
            </div>

            {failure && <Notice tone="error" role="alert">{failure}</Notice>}
            {pageFailed && mode === "website" && (
              <Notice tone="error" role="alert" actions={
                <>
                  <Button size="sm" onClick={() => { const c = checkDetails(); if (c) void draft(c); }}>Try again</Button>
                  <Button size="sm" variant="ghost" onClick={() => switchMode("manual")}>Describe my product</Button>
                </>
              }>{PAGE_FAILED}</Notice>
            )}
            {replace && (
              <Notice tone="neutral" role="alert" title="Replace your edited profile?" actions={
                <>
                  <Button size="sm" variant="primary" onClick={() => void draft(replace)}>Draft again</Button>
                  <Button size="sm" onClick={keepEdits}>Keep my edits</Button>
                </>
              }>A new draft replaces the changes you made on the review step.</Notice>
            )}

            <form ref={form} className="form onboarding-form" noValidate onSubmit={submitDetails}>
              {mode === "website" ? (
                <>
                  <TextField key="url" ref={urlField} label="Product website" type="url" inputMode="url"
                    placeholder="https://example.com" autoComplete="url" autoFocus spellCheck={false} autoCapitalize="off"
                    value={details.url} error={fieldErrors.url || undefined}
                    onChange={(e) => { setDetail("url", e.target.value); setPageFailed(false); }} />
                  <p className="t-body">AI reads one public page and drafts your profile. You review it before we start.</p>
                </>
              ) : (
                <>
                  <TextField key="product" label="Product name" data-key="product" value={details.product}
                    maxLength={NAME_MAX + 20} autoComplete="organization" autoFocus error={fieldErrors.product || undefined}
                    onChange={(e) => setDetail("product", e.target.value)} />
                  <TextAreaField label="What does it do, and who is it for?" data-key="description"
                    hint="One or two sentences is enough." rows={3} limit={DESCRIPTION_MAX} value={details.description}
                    error={fieldErrors.description || undefined} onChange={(e) => setDetail("description", e.target.value)} />
                </>
              )}
              <div className="onboarding-cta">
                <Button variant="primary" type="submit" block>Draft my profile</Button>
                <p className="t-meta">Usually 10–60 seconds</p>
              </div>
              <p className="t-body onboarding-switch">
                <button type="button" className="link-button hit"
                  onClick={() => switchMode(mode === "website" ? "manual" : "website")}>
                  {mode === "website" ? "Describe my product instead" : "Use my website instead"}
                </button>
              </p>
            </form>
          </div>
        )}

        {step === 2 && (
          <div className="onboarding-review">
            <div className="onboarding-title">
              <p className="t-meta">Step 2 of 2</p>
              <h1 className="t-h3 auth-title" ref={heading} tabIndex={-1}>Review your search profile</h1>
              <p className="t-body">Check what Discover will look for. You can edit these details later in Product.</p>
              {outcome?.kind === "drafted" && <p className="t-meta">Drafted with AI from {outcome.from}</p>}
            </div>
            {outcome?.kind === "unavailable" && (
              <Notice tone="info">Automatic drafting is unavailable. Enter your product details to set up your feed.</Notice>
            )}
            {outcome?.kind === "failed" && (
              <Notice tone="info">We couldn't draft your profile. You can fill it in yourself.</Notice>
            )}

            <form ref={form} className="form" noValidate onSubmit={(e) => void submitProfile(e)} aria-busy={saving || undefined}>
              <Tray className="settings-section" aria-labelledby={`${uid}-product`}>
                <TrayHead className="settings-section-head"><h2 className="t-title" id={`${uid}-product`}>Your product</h2></TrayHead>
                <Card className="settings-card">
                  <TextField label="Product name" data-key="product" value={profile.product} maxLength={NAME_MAX + 20}
                    autoComplete="organization" error={profileErrors.product || undefined}
                    onChange={(e) => setProfileField("product", e.target.value)} />
                  <TextAreaField label="What it does and who it's for" data-key="description"
                    hint={mode === "website" ? "Optional. One or two sentences is enough." : "One or two sentences is enough."}
                    rows={3} limit={DESCRIPTION_MAX} value={profile.description} error={profileErrors.description || undefined}
                    onChange={(e) => setProfileField("description", e.target.value)} />
                  <ListEditor name="competitors" optional rows={lists.competitors} error={listErrors.competitors}
                    onChange={(rows) => updateRows("competitors", rows)} />
                </Card>
              </Tray>

              <Tray className="settings-section" aria-labelledby={`${uid}-look`}>
                <TrayHead className="settings-section-head"><h2 className="t-title" id={`${uid}-look`}>What to look for</h2></TrayHead>
                <Card className="settings-card">
                  <ListEditor name="capabilities" rows={lists.capabilities} error={listErrors.capabilities}
                    onChange={(rows) => updateRows("capabilities", rows)} />
                  <ListEditor name="phrases" rows={lists.phrases} error={listErrors.phrases} count={phraseCount}
                    onChange={(rows) => updateRows("phrases", rows)} />
                  <ListEditor name="communities" rows={lists.communities} error={listErrors.communities}
                    onChange={(rows) => updateRows("communities", rows)} />
                </Card>
              </Tray>

              <details className="onboarding-optional" open={audienceOpen}
                onToggle={(e) => setAudienceOpen(e.currentTarget.open)}>
                <summary className="disclosure-button hit">
                  Audience · Optional{lists.audience.length > 0 && ` (${lists.audience.length})`}
                  <Icon name="chevronDown" size={12} />
                </summary>
                <Tray as="div">
                  <Card className="settings-card">
                    <ListEditor name="audience" rows={lists.audience} error={listErrors.audience} hideLabel
                      onChange={(rows) => updateRows("audience", rows)} />
                  </Card>
                </Tray>
              </details>

              {saveFailure && <Notice tone="error" role="alert" title="Couldn't save your profile.">{saveFailure} Your edits are still here.</Notice>}

              <div className="form-actions form-actions-sticky">
                <Button variant="ghost" onClick={goBack} disabled={saving}>Back</Button>
                <span className="t-meta form-status" role="status">
                  {checkFailed && <span className="form-status-error">Fix the highlighted fields, then save again.</span>}
                </span>
                <Button variant="primary" type="submit" loading={saving}>{saving ? "Saving…" : "Save and start my feed"}</Button>
              </div>
            </form>
          </div>
        )}

        <p className="auth-footer t-meta">
          Signed in as <span className="auth-email">{email}</span> ·{" "}
          <button type="button" className="link-button hit" onClick={() => void signOut().catch(() => toast({ text: "Couldn't sign out. Try again." }))}>Sign out</button>
        </p>
      </main>
    </div>
  );
}

function ListEditor({ name, rows, error, count, optional, hideLabel, onChange }: {
  name: Editable; rows: Row[]; error?: string; count?: number; optional?: boolean; hideLabel?: boolean; onChange: (rows: Row[]) => void;
}) {
  const spec = LISTS[name];
  const uid = useId();
  const labelId = `${uid}-label`;
  const hintId = `${uid}-hint`;
  const errorId = `${uid}-error`;
  const addRef = useRef<HTMLButtonElement>(null);
  const focusNext = useRef<string | null>(null);

  useEffect(() => {
    if (!focusNext.current) return;
    const target = focusNext.current === "add" ? addRef.current : document.getElementById(focusNext.current);
    target?.focus();
    focusNext.current = null;
  });

  const setText = (id: string, text: string) =>
    onChange(rows.map((r) => (r.id === id ? { ...r, text, source: r.from && r.from.text === tidy(text) ? r.from.source : "founder" } : r)));
  const add = () => {
    const row = blankRow();
    focusNext.current = row.id;
    onChange([...rows, row]);
  };
  const remove = (index: number) => {
    const next = rows.filter((_, i) => i !== index);
    focusNext.current = next.length ? next[Math.min(index, next.length - 1)].id : "add";
    onChange(next);
  };

  return (
    <div className="onboarding-list" role="group" data-list={name} aria-labelledby={labelId}
      aria-describedby={[spec.hint && hintId, error && errorId].filter(Boolean).join(" ") || undefined}>
      <div className={`onboarding-list-head${hideLabel ? " sr-only" : ""}`}>
        <span className="field-label" id={labelId}>
          {spec.label}{optional && " · Optional"}
        </span>
        {count !== undefined && (
          <span className="t-meta tnum">{count}/{spec.max}<span className="sr-only"> phrases</span></span>
        )}
      </div>
      {spec.hint && <p className="field-hint" id={hintId}>{spec.hint}</p>}
      {rows.map((row, index) => (
        <div className="onboarding-row" key={row.id}>
          <TextField id={row.id} label="" aria-label={`${spec.label} ${index + 1}`} value={row.text}
            placeholder={index === 0 ? spec.placeholder : undefined} maxLength={ITEM_MAX + 20}
            aria-invalid={error ? true : undefined} autoComplete="off"
            onChange={(e) => setText(row.id, e.target.value)} />
          <IconButton icon="remove" label={`Remove ${row.text.trim() || `${spec.one} ${index + 1}`}`} size="sm"
            tooltipPlacement="end" onClick={() => remove(index)} />
        </div>
      ))}
      {error && <p className="field-error" id={errorId}><Icon name="alert" size={12} />{error}</p>}
      {rows.length < spec.max && (
        <div>
          <Button ref={addRef} type="button" size="sm" variant="ghost" icon="add" onClick={add}>{spec.add}</Button>
        </div>
      )}
    </div>
  );
}
