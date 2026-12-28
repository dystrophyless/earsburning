import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button, Card, Chip, Icon, Notice, SuggestionChip, TextAreaField, TextField, Tray, TrayFoot, useFeedback } from "@ds";
import {
  api,
  ApiError,
  type CompetitorSearchStatus,
  type CompetitorSuggestion,
  type ProfileDraftRequest,
  type ProfileDraftResult,
  type ProfileItem,
} from "../api";
import { COMPETITORS_MAX, competitorNameError, foldName, tidyName } from "../competitor-names";
import { navigate } from "../router";
import { useProduct } from "../product";
import { useSession } from "../session";

/* Limits mirror discover/profile.py so the founder sees problems before saving. */
const NAME_MAX = 80;
const URL_MAX = 300;
const DESCRIPTION_MAX = 1000;
/** After this long the waiting state offers a way out. */
const SLOW_AFTER_MS = 60_000;

const URL_ERROR = "Enter a website address, such as https://example.com.";
const PAGE_FAILED = "We couldn't read this page. Check the address, try again, or describe your product instead.";
const PAGE_SPARSE = "We couldn't find enough product details on this page. Check the address, try again, or describe your product instead.";
const MANUAL_SPARSE = "We need a bit more detail about what your product does and who it is for. Edit your description and try again.";
const MODEL_UNAVAILABLE = "Automatic profile drafting is temporarily unavailable. Your input is saved—try again in a moment.";
const SLOW = "This is taking longer than usual. You can keep waiting or describe your product instead.";

type AutoListKey = "capabilities" | "limits" | "plans" | "audience" | "phrases" | "communities";
type DraftedLists = Record<AutoListKey, ProfileItem[]>;

const emptyDraftedLists = (): DraftedLists => ({
  capabilities: [],
  limits: [],
  plans: [],
  audience: [],
  phrases: [],
  communities: [],
});

const tidy = tidyName;
/** A selected chip; a typed one has no link and never returns to the suggestions. */
type SelectedCompetitor = CompetitorSuggestion & { typed?: true };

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

function safeHttpUrl(raw: string): string | null {
  try {
    const parsed = new URL(raw);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.toString() : null;
  } catch {
    return null;
  }
}

function hostnameOf(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

const hostOf = (url: string) => {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
};

function sameCompetitor(a: CompetitorSuggestion, b: CompetitorSuggestion): boolean {
  if (foldName(a.name) === foldName(b.name)) return true;
  const ua = safeHttpUrl(a.url);
  const ub = safeHttpUrl(b.url);
  return Boolean(ua && ub && ua.toLowerCase() === ub.toLowerCase());
}

function dedupeCompetitors(items: CompetitorSuggestion[]): CompetitorSuggestion[] {
  const result: CompetitorSuggestion[] = [];
  for (const item of items) {
    if (!item.name.trim()) continue;
    if (!result.some((existing) => sameCompetitor(existing, item))) {
      result.push(item);
    }
  }
  return result;
}

type Phase = "form" | "waiting";
type NeedsDetailsNotice = { message: string; showDescribeAction: boolean };

/**
 * First-run onboarding. Step 1: the product's website (or a name and
 * description), which an AI drafts into a search profile when a model is
 * ready. Step 2: only opened for `draft_status === "ready"`; the founder
 * reviews the editable name and description. Step 3: the founder selects
 * suggested competitors, then confirms to save the profile and open the feed.
 */
export function OnboardingScreen({ email }: { email: string }) {
  const { reload } = useProduct();
  const { signOut } = useSession();
  const { toast, announce } = useFeedback();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [phase, setPhase] = useState<Phase>("form");
  const [slow, setSlow] = useState(false);
  const [mode, setMode] = useState<"website" | "manual">("website");
  const [details, setDetails] = useState({ product: "", url: "", description: "" });
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [needsDetails, setNeedsDetails] = useState<NeedsDetailsNotice | null>(null);
  const [failure, setFailure] = useState<string>();
  const [replace, setReplace] = useState<ProfileDraftRequest>();
  const [profile, setProfile] = useState({ product: "", description: "" });
  const [profileErrors, setProfileErrors] = useState<Record<string, string>>({});
  const [draftedLists, setDraftedLists] = useState<DraftedLists>(emptyDraftedLists);
  const [competitorSearchStatus, setCompetitorSearchStatus] = useState<CompetitorSearchStatus>("not_run");
  const [suggestions, setSuggestions] = useState<CompetitorSuggestion[]>([]);
  const [selectedCompetitors, setSelectedCompetitors] = useState<SelectedCompetitor[]>([]);
  const [competitorInput, setCompetitorInput] = useState("");
  const [competitorError, setCompetitorError] = useState<string | undefined>();
  const competitorField = useRef<HTMLInputElement>(null);
  const chipsRef = useRef<HTMLDivElement>(null);
  const [draftSource, setDraftSource] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [saveFailure, setSaveFailure] = useState<string>();
  const [payments, setPayments] = useState(false);
  useEffect(() => {
    let live = true;
    api.access().then((a) => { if (live) setPayments(a.payments); }, () => {});
    return () => { live = false; };
  }, []);
  const [checkFailed, setCheckFailed] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const urlField = useRef<HTMLInputElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const firstRender = useRef(true);
  /** Only the latest draft request may change the screen; an escape or a new request ignores older answers. */
  const request = useRef(0);
  /** Last full URL actually submitted by the founder, or "" if no URL has been submitted. */
  const lastSubmittedUrl = useRef("");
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
    setNeedsDetails(null);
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
    const req: ProfileDraftRequest = { product: name, description };
    if (lastSubmittedUrl.current) {
      const host = hostnameOf(lastSubmittedUrl.current);
      if (host) req.exclude_host = host;
    }
    return req;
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
    if (input.url) lastSubmittedUrl.current = input.url;
    setReplace(undefined);
    setFailure(undefined);
    setNeedsDetails(null);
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
        setFieldErrors({ url: message });
        urlField.current?.focus();
      } else {
        setFailure(message);
      }
      return;
    }
    if (id !== request.current) return;

    if (result.draft_status === "needs_details") {
      setPhase("form");
      if (result.details) {
        setDetails((d) => ({
          ...d,
          product: d.product || result.details?.product || "",
          description: d.description || result.details?.description || "",
        }));
      }
      setNeedsDetails({
        message: input.url ? (result.page_failed ? PAGE_FAILED : PAGE_SPARSE) : MANUAL_SPARSE,
        showDescribeAction: Boolean(input.url),
      });
      return;
    }

    if (result.draft_status !== "ready" || !result.draft) {
      setPhase("form");
      setFailure(MODEL_UNAVAILABLE);
      return;
    }

    // The founder's own words win; then what the AI read; then whatever step 2 already holds.
    setProfile((p) => ({
      product: input.product || result.details?.product || p.product,
      description: input.description || result.details?.description || p.description,
    }));
    const drafted = result.draft;
    setDraftedLists({
      capabilities: drafted.capabilities ?? [],
      limits: drafted.limits ?? [],
      plans: drafted.plans ?? [],
      audience: drafted.audience ?? [],
      phrases: drafted.phrases ?? [],
      communities: drafted.communities ?? [],
    });
    setCompetitorSearchStatus(result.competitor_search?.status ?? "not_run");
    setSuggestions(dedupeCompetitors(result.competitor_search?.items ?? []));
    setSelectedCompetitors([]);
    setCompetitorInput("");
    setCompetitorError(undefined);
    setDraftSource(result.page && input.url ? hostOf(input.url) : "your description");
    setProfileErrors({});
    setCheckFailed(false);
    setSaveFailure(undefined);
    draftedFor.current = JSON.stringify(input);
    edited.current = false;
    setPhase("form");
    setStep(2);
  };

  /** Leave a long wait back to step 1 manual entry; the late answer is ignored. */
  const cancelSlowToManual = () => {
    request.current++;
    setPhase("form");
    switchMode("manual");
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

  // A chip can match the product after the founder renames it on step 2; Brand Signals would drop it.
  const productConflict = selectedCompetitors.find((c) => foldName(c.name) === foldName(profile.product));

  const refuseCompetitor = (message: string) => {
    setCompetitorError(message);
    announce(message);
    competitorField.current?.focus();
  };

  const limitMessage = `You can track at most ${COMPETITORS_MAX} competitors. Remove one to add another.`;

  const selectCompetitor = (item: CompetitorSuggestion) => {
    if (savingRef.current || saving) return;
    if (selectedCompetitors.length >= COMPETITORS_MAX && !selectedCompetitors.some((c) => sameCompetitor(c, item))) {
      refuseCompetitor(limitMessage);
      return;
    }
    setSuggestions((prev) => prev.filter((c) => !sameCompetitor(c, item)));
    setSelectedCompetitors((prev) => (prev.some((c) => sameCompetitor(c, item)) ? prev : [...prev, item]));
    markEdited();
  };

  const unselectCompetitor = (item: SelectedCompetitor) => {
    if (savingRef.current || saving) return;
    setSelectedCompetitors((prev) => prev.filter((c) => !sameCompetitor(c, item)));
    if (!item.typed) setSuggestions((prev) => (prev.some((c) => sameCompetitor(c, item)) ? prev : [...prev, item]));
    markEdited();
  };

  const addTypedCompetitor = () => {
    if (savingRef.current || saving) return;
    const name = tidyName(competitorInput);
    const error = competitorNameError(competitorInput, profile.product, selectedCompetitors.map((c) => c.name));
    if (error) {
      refuseCompetitor(error);
      return;
    }
    const match = suggestions.find((c) => foldName(c.name) === foldName(name));
    if (match) selectCompetitor(match);
    else {
      setSelectedCompetitors((prev) => [...prev, { name, url: "", typed: true }]);
      markEdited();
    }
    setCompetitorInput("");
    setCompetitorError(undefined);
    competitorField.current?.focus();
    announce(`${name} added.`);
  };

  const validateProductFields = (): { name: string; description: string } | null => {
    const website = lastSubmittedUrl.current;
    const fields: Record<string, string> = {};
    const name = tidy(profile.product);
    if (!name) fields.product = "Enter your product's name.";
    else if (name.length > NAME_MAX) fields.product = `Use at most ${NAME_MAX} characters.`;
    if (profile.description.length > DESCRIPTION_MAX) fields.description = `Use at most ${DESCRIPTION_MAX} characters.`;
    else if (!website && !tidy(profile.description)) fields.description = "Add a sentence about what it does and who it is for.";
    setProfileErrors(fields);
    const problems = Object.keys(fields);
    if (problems.length) {
      setCheckFailed(true);
      announce(`${problems.length} ${problems.length === 1 ? "field needs" : "fields need"} attention.`);
      const first = problems[0];
      form.current?.querySelector<HTMLElement>(`[data-key="${first}"]`)?.focus();
      return null;
    }
    return { name, description: tidy(profile.description) };
  };

  const advanceToCompetitors = (event: FormEvent) => {
    event.preventDefault();
    if (!validateProductFields()) return;
    setCheckFailed(false);
    setSaveFailure(undefined);
    setStep(3);
  };

  const submitProfile = async (event: FormEvent) => {
    event.preventDefault();
    if (savingRef.current || saving) return;
    const valid = validateProductFields();
    if (!valid) {
      setStep(2);
      return;
    }
    if (productConflict) {
      // The alert under the chips already tells the founder; focus goes to the chip to remove.
      const index = selectedCompetitors.indexOf(productConflict);
      chipsRef.current?.children[index]?.querySelector<HTMLElement>(".chip-remove")?.focus();
      return;
    }
    const website = lastSubmittedUrl.current;
    savingRef.current = true;
    setSaveFailure(undefined);
    setSaving(true);
    try {
      await api.saveProfile({
        confirmed: true,
        product: valid.name,
        url: website,
        description: valid.description,
        capabilities: draftedLists.capabilities,
        limits: draftedLists.limits,
        plans: draftedLists.plans,
        audience: draftedLists.audience,
        competitors: selectedCompetitors.map((c) => ({ text: c.name, source: "founder" as const })),
        phrases: draftedLists.phrases,
        communities: draftedLists.communities,
      });
      await reload();
      toast({ text: "Profile saved. Collecting posts from your sources…" });
      navigate("/feed", { replace: true, force: true });
    } catch (e) {
      savingRef.current = false;
      setSaveFailure(e instanceof Error ? e.message : "Couldn't save your profile. Try again.");
      setSaving(false);
    }
  };

  const goBack = (target: 1 | 2) => {
    if (savingRef.current || saving) return;
    setSaveFailure(undefined);
    setCheckFailed(false);
    setStep(target);
  };

  const waiting = phase === "waiting";
  const subject = mode === "website" ? hostOf(websiteUrl(details.url) ?? details.url) : tidy(details.product);

  return (
    <div className="auth">
      <main className={`auth-main onboarding-main${step > 1 ? " onboarding-main-wide" : ""}`}>
        <span className="logo auth-logo" role="img" aria-label="earsburning" />
        <p className="sr-only" role="status" aria-live="polite">
          {waiting ? (slow ? SLOW : "Preparing your product profile. Usually 10 to 60 seconds.") : ""}
        </p>

        {step === 1 && (
          <>
            <header className="onboarding-head">
              <h1 className="t-h1" ref={heading} tabIndex={-1}>
                {waiting ? "Analyzing your product…" : "Welcome to earsburning"}
              </h1>
              <p className="t-body onboarding-lead">
                {waiting
                  ? (subject ? `Reading ${subject}…` : "Drafting your profile…")
                  : (mode === "website"
                    ? "Paste your product URL and we'll find people on Reddit asking for a product like yours."
                    : "Tell us what you make and we'll find people on Reddit asking for a product like yours.")}
              </p>
            </header>

            {!waiting && failure && (
              <Notice tone="error" role="alert" actions={
                <Button size="sm" onClick={() => { const c = checkDetails(); if (c) void draft(c); }}>Try again</Button>
              }>{failure}</Notice>
            )}
            {!waiting && needsDetails && (
              <Notice tone="error" role="alert" actions={
                <>
                  <Button size="sm" onClick={() => { const c = checkDetails(); if (c) void draft(c); }}>Try again</Button>
                  {needsDetails.showDescribeAction && (
                    <Button size="sm" variant="ghost" onClick={() => switchMode("manual")}>Describe my product</Button>
                  )}
                </>
              }>{needsDetails.message}</Notice>
            )}
            {!waiting && replace && (
              <Notice tone="neutral" role="alert" title="Replace your edited profile?" actions={
                <>
                  <Button size="sm" variant="primary" onClick={() => void draft(replace)}>Draft again</Button>
                  <Button size="sm" onClick={keepEdits}>Keep my edits</Button>
                </>
              }>A new draft replaces the changes you made on the review step.</Notice>
            )}

            <form ref={form} className="form onboarding-body" noValidate onSubmit={submitDetails} aria-busy={waiting || undefined}>
              {mode === "website" ? (
                <TextField
                  ref={urlField}
                  size="lg"
                  label="Product URL"
                  leading={<Icon name="link" />}
                  hintBelow
                  hint={waiting
                    ? "Usually 10–60 seconds. You'll review everything before your feed starts."
                    : "We'll read your site and draft your product details, competitors and subreddits."}
                  type="url"
                  inputMode="url"
                  placeholder="https://yourproduct.com"
                  autoComplete="url"
                  autoFocus
                  spellCheck={false}
                  autoCapitalize="off"
                  readOnly={waiting}
                  value={details.url}
                  error={waiting ? undefined : fieldErrors.url || undefined}
                  onChange={(e) => { setDetail("url", e.target.value); setNeedsDetails(null); setFailure(undefined); }}
                />
              ) : (
                <>
                  <TextField key="product" label="Product name" data-key="product" value={details.product}
                    maxLength={NAME_MAX + 20} autoComplete="organization" autoFocus readOnly={waiting}
                    error={waiting ? undefined : fieldErrors.product || undefined}
                    onChange={(e) => { setDetail("product", e.target.value); setNeedsDetails(null); setFailure(undefined); }} />
                  <TextAreaField label="What does it do, and who is it for?" data-key="description"
                    hint={waiting
                      ? "Usually 10–60 seconds. You'll review everything before your feed starts."
                      : "One or two sentences is enough."}
                    rows={3} limit={DESCRIPTION_MAX} readOnly={waiting} value={details.description}
                    error={waiting ? undefined : fieldErrors.description || undefined}
                    onChange={(e) => { setDetail("description", e.target.value); setNeedsDetails(null); setFailure(undefined); }} />
                </>
              )}
              <Button variant="primary" size="lg" block type="submit" loading={waiting}>
                {waiting ? "Analyzing…" : "Analyze my product"}
              </Button>
              {waiting && slow && (
                <Notice tone="neutral" actions={<Button size="sm" onClick={cancelSlowToManual}>Describe my product</Button>}>
                  {SLOW}
                </Notice>
              )}
              {!waiting && (
                <p className="t-meta onboarding-switch">
                  {mode === "website" ? (
                    <>No website? <button type="button" className="link-button hit" onClick={() => switchMode("manual")}>Describe your product instead</button></>
                  ) : (
                    <button type="button" className="link-button hit" onClick={() => switchMode("website")}>Use my website instead</button>
                  )}
                </p>
              )}
            </form>
          </>
        )}

        {step === 2 && (
          <>
            <header className="onboarding-head">
              <p className="t-label">Step 2 of 3</p>
              <h1 className="t-h1" ref={heading} tabIndex={-1}>Review your product</h1>
              <p className="t-body onboarding-lead">
                {draftSource ? `Drafted from ${draftSource}. ` : ""}Edit anything that's off.
              </p>
            </header>

            <form ref={form} className="onboarding-body" noValidate onSubmit={advanceToCompetitors}>
              <Tray>
                <Card className="settings-card">
                  <TextField label="Product name" data-key="product" value={profile.product} maxLength={NAME_MAX + 20}
                    autoComplete="organization" error={profileErrors.product || undefined}
                    onChange={(e) => setProfileField("product", e.target.value)} />
                  <TextAreaField label="What it does and who it's for" data-key="description"
                    hint={lastSubmittedUrl.current ? "Optional. One or two sentences is enough." : "One or two sentences is enough."}
                    rows={3} limit={DESCRIPTION_MAX} value={profile.description} error={profileErrors.description || undefined}
                    onChange={(e) => setProfileField("description", e.target.value)} />
                </Card>
                <TrayFoot>
                  <Button variant="ghost" icon="back" type="button" onClick={() => goBack(1)}>Back</Button>
                  <span role="status" className="t-meta">
                    {checkFailed && <span className="form-status-error">Fix the highlighted fields.</span>}
                  </span>
                  <Button variant="primary" type="submit">Next</Button>
                </TrayFoot>
              </Tray>
            </form>
          </>
        )}

        {step === 3 && (
          <>
            <header className="onboarding-head">
              <p className="t-label">Step 3 of 3</p>
              <h1 className="t-h1" ref={heading} tabIndex={-1}>Choose competitors to track</h1>
              <p className="t-body onboarding-lead">
                Pick any you want us to watch, or skip this step. You can change them later in Product.
              </p>
            </header>

            {saveFailure && <Notice tone="error" role="alert" title="Couldn't save your profile.">{saveFailure} Your edits are still here.</Notice>}

            <form ref={form} className="onboarding-body" noValidate onSubmit={(e) => void submitProfile(e)} aria-busy={saving || undefined}>
              <Tray>
                <Card className="settings-card">
                  {competitorSearchStatus === "empty" && (
                    <Notice tone="neutral" title="No competitors found" />
                  )}
                  {competitorSearchStatus === "failed" && (
                    <Notice tone="info" title="Competitor search didn't finish">You can still start your feed.</Notice>
                  )}
                  <fieldset className="onboarding-groups" disabled={saving}>
                    {competitorSearchStatus !== "empty" && competitorSearchStatus !== "failed" && (
                      <div className="onboarding-group" role="group" aria-labelledby={`${uid}-suggested-label`}>
                        <span className="field-label" id={`${uid}-suggested-label`}>Suggested</span>
                        {suggestions.length > 0 ? (
                          <div className="onboarding-chips" data-competitor-group="suggested">
                            {suggestions.map((item) => (
                              <SuggestionChip key={item.name} disabled={saving} onClick={() => selectCompetitor(item)}>
                                {item.name}
                              </SuggestionChip>
                            ))}
                          </div>
                        ) : (
                          <p className="t-meta" data-competitor-empty="suggested">All suggestions selected.</p>
                        )}
                      </div>
                    )}

                    <div className="onboarding-group" role="group" aria-labelledby={`${uid}-selected-label`}>
                      <span className="field-label" id={`${uid}-selected-label`}>
                        Selected · {selectedCompetitors.length}
                      </span>
                      {selectedCompetitors.length > 0 ? (
                        <div className="onboarding-chips" data-competitor-group="selected" ref={chipsRef}>
                          {selectedCompetitors.map((item) => (
                            <span key={item.name} data-remove={item.name}>
                              <Chip href={safeHttpUrl(item.url)} onRemove={() => unselectCompetitor(item)}>
                                {item.name}
                              </Chip>
                            </span>
                          ))}
                        </div>
                      ) : (
                        <p className="t-meta" data-competitor-empty="selected">
                          {suggestions.length > 0
                            ? "Nothing selected yet. Tap a suggestion or type a name to add it."
                            : "Nothing selected yet. Type a name to add it."}
                        </p>
                      )}
                      {productConflict && (
                        <p className="field-error" id={`${uid}-conflict`} role="alert">
                          <Icon name="alert" size={12} />
                          {productConflict.name} matches your product's name. Remove it to save.
                        </p>
                      )}
                      <div className="onboarding-add">
                        <TextField
                          ref={competitorField}
                          className="onboarding-add-field"
                          label="Add a competitor"
                          value={competitorInput}
                          error={competitorError}
                          disabled={saving}
                          autoComplete="off"
                          onChange={(e) => {
                            if (savingRef.current || saving) return;
                            setCompetitorInput(e.target.value);
                            setCompetitorError(undefined);
                          }}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                              e.preventDefault();
                              addTypedCompetitor();
                            }
                          }}
                        />
                        <Button variant="secondary" type="button" disabled={saving} onClick={addTypedCompetitor}>Add</Button>
                      </div>
                    </div>
                  </fieldset>
                </Card>
                <TrayFoot>
                  <Button variant="ghost" icon="back" type="button" onClick={() => goBack(2)} disabled={saving}>Back</Button>
                  <span role="status" className="t-meta" />
                  <Button variant="primary" type="submit" loading={saving}>{saving ? "Saving…" : payments ? "Save and continue to free check" : "Save and start my feed"}</Button>
                </TrayFoot>
              </Tray>
            </form>
          </>
        )}

        <p className="auth-footer t-meta">
          Signed in as <span className="auth-email">{email}</span> ·{" "}
          <button type="button" className="link-button hit" onClick={() => void signOut().catch(() => toast({ text: "Couldn't sign out. Try again." }))}>Sign out</button>
        </p>
      </main>
    </div>
  );
}
