import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, IconButton, Notice, TextAreaField, TextField, useFeedback } from "@ds";
import { api, type ProfileDraftResult, type ProfileItem, type ProfileSource } from "../api";
import { navigate } from "../router";
import { useProduct } from "../product";
import { useSession } from "../session";

/* Limits mirror discover/profile.py so the founder sees problems before saving. */
const NAME_MAX = 80;
const URL_MAX = 300;
const DESCRIPTION_MAX = 1000;
const ITEM_MAX = 80;
const COMMUNITY_RE = /^[A-Za-z0-9_]{2,21}$/;

/** One editable row. `from` keeps the draft text and source so an unchanged item keeps its source. */
interface Row { id: string; text: string; source: ProfileSource; from?: ProfileItem }
type Editable = "capabilities" | "phrases" | "communities" | "audience" | "competitors";

interface ListSpec { label: string; hint: string; min: number; max: number; placeholder: string; add: string }

const LISTS: Record<Editable, ListSpec> = {
  capabilities: { label: "What your product does", hint: "Short facts buyers might ask about, such as \"queues posts for 5 networks\".", min: 1, max: 20, placeholder: "Schedules posts in advance", add: "Add a capability" },
  phrases: { label: "Search phrases", hint: "What people write when they ask for a product like yours. Discover searches for these.", min: 1, max: 10, placeholder: "free social media scheduler", add: "Add a phrase" },
  communities: { label: "Communities", hint: "Subreddits where your buyers ask for help, without r/.", min: 1, max: 15, placeholder: "smallbusiness", add: "Add a community" },
  audience: { label: "Who it is for", hint: "Optional.", min: 0, max: 10, placeholder: "Solo creators", add: "Add an audience" },
  competitors: { label: "Alternatives buyers compare", hint: "Optional.", min: 0, max: 15, placeholder: "Buffer", add: "Add an alternative" },
};
const ORDER: Editable[] = ["capabilities", "phrases", "communities", "audience", "competitors"];

let counter = 0;
const newId = () => `row-${++counter}`;
const blankRow = (): Row => ({ id: newId(), text: "", source: "founder" });
const tidy = (text: string) => text.split(/\s+/).filter(Boolean).join(" ");
const community = (text: string) => tidy(text).replace(/^\/?r\//i, "");

function rowsFrom(draft: ProfileDraftResult["draft"], name: Editable): Row[] {
  const items = draft?.[name] ?? [];
  const rows: Row[] = items.map((item) => ({ id: newId(), text: item.text, source: item.source, from: item }));
  const minimum = Math.max(LISTS[name].min, name === "audience" || name === "competitors" ? 0 : 1);
  while (rows.length < minimum) rows.push(blankRow());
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
  if (items.length < spec.min) return { error: spec.min === 1 ? "Add at least one item." : `Add at least ${spec.min} items.` };
  if (items.length > spec.max) return { error: `Use at most ${spec.max} items.` };
  return { items };
}

function validUrl(url: string) {
  try {
    const parsed = new URL(url);
    return (parsed.protocol === "http:" || parsed.protocol === "https:") && Boolean(parsed.hostname);
  } catch {
    return false;
  }
}

/**
 * First-run onboarding: the founder describes the product, an AI draft fills
 * the profile when a model is configured, and the founder reviews it. Saving
 * the profile creates the product and its search phrases; the feed is next.
 */
export function OnboardingScreen({ email }: { email: string }) {
  const { reload } = useProduct();
  const { signOut } = useSession();
  const { toast } = useFeedback();
  const [step, setStep] = useState<1 | 2>(1);
  const [details, setDetails] = useState({ product: "", url: "", description: "" });
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [listErrors, setListErrors] = useState<Partial<Record<Editable, string>>>({});
  const [lists, setLists] = useState<Record<Editable, Row[]>>(() => ({
    capabilities: [blankRow()], phrases: [blankRow()], communities: [blankRow()], audience: [], competitors: [],
  }));
  const [draftInfo, setDraftInfo] = useState<ProfileDraftResult>();
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<string>();
  const heading = useRef<HTMLHeadingElement>(null);
  const firstRender = useRef(true);

  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; }
    heading.current?.focus();
    window.scrollTo({ top: 0 });
  }, [step]);

  const setDetail = (key: keyof typeof details, value: string) => {
    setDetails((d) => ({ ...d, [key]: value }));
    setFieldErrors((e) => ({ ...e, [key]: "", source: "" }));
  };

  const checkDetails = () => {
    const errors: Record<string, string> = {};
    const name = tidy(details.product);
    const url = details.url.trim();
    if (!name) errors.product = "Enter your product's name.";
    else if (name.length > NAME_MAX) errors.product = `Use at most ${NAME_MAX} characters.`;
    if (url.length > URL_MAX) errors.url = `Use at most ${URL_MAX} characters.`;
    else if (url && !validUrl(url)) errors.url = "Enter a full address starting with https://";
    if (details.description.length > DESCRIPTION_MAX) errors.description = `Use at most ${DESCRIPTION_MAX} characters.`;
    if (!url && !tidy(details.description)) errors.source = "Add your website or a short description.";
    setFieldErrors(errors);
    return Object.values(errors).every((e) => !e) ? { product: name, url, description: tidy(details.description) } : null;
  };

  const submitDetails = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    const checked = checkDetails();
    if (!checked) return;
    setPending(true);
    setFailure(undefined);
    try {
      const result = await api.draftProfile(checked);
      setDraftInfo(result);
      if (result.draft) {
        setLists(Object.fromEntries(ORDER.map((name) => [name, rowsFrom(result.draft, name)])) as Record<Editable, Row[]>);
      }
      setListErrors({});
      setStep(2);
    } catch (e) {
      setFailure(e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      setPending(false);
    }
  };

  const submitProfile = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    const checked = checkDetails();
    if (!checked) { setStep(1); return; }
    const errors: Partial<Record<Editable, string>> = {};
    const items = {} as Record<Editable, ProfileItem[]>;
    for (const name of ORDER) {
      const result = collect(name, lists[name]);
      if ("error" in result) errors[name] = result.error;
      else items[name] = result.items;
    }
    setListErrors(errors);
    if (Object.keys(errors).length) {
      setFailure("Fix the highlighted lists, then save again.");
      return;
    }
    setPending(true);
    setFailure(undefined);
    try {
      await api.saveProfile({ confirmed: true, ...checked, ...items, limits: [], plans: [] });
      await reload();
      toast({ text: "Profile saved. Collecting posts from your sources…" });
      navigate("/feed", { replace: true, force: true });
    } catch (e) {
      setFailure(e instanceof Error ? e.message : "Couldn't save your profile. Try again.");
      setPending(false);
    }
  };

  const updateRows = (name: Editable, rows: Row[]) => {
    setLists((l) => ({ ...l, [name]: rows }));
    setListErrors((e) => ({ ...e, [name]: undefined }));
  };

  return (
    <div className="auth">
      <main className="auth-main onboarding-main">
        <span className="logo auth-logo" role="img" aria-label="earsburning" />
        <div className="auth-card onboarding-card">
          <p className="t-meta onboarding-step">Step {step} of 2</p>
          <h1 className="t-h3 auth-title" ref={heading} tabIndex={-1}>
            {step === 1 ? "Tell us about your product" : "Review your product profile"}
          </h1>
          <div className="auth-lead">
            {step === 1
              ? "Discover uses this to find people who are asking for a product like yours."
              : "Check what Discover will look for. You can change it later on the Product page."}
          </div>

          {failure && <Notice tone="error" role="alert">{failure}</Notice>}

          {step === 1 ? (
            <form className="form" noValidate onSubmit={(e) => void submitDetails(e)}>
              <TextField label="Product name" value={details.product} maxLength={NAME_MAX + 20} autoComplete="organization"
                autoFocus error={fieldErrors.product || undefined} onChange={(e) => setDetail("product", e.target.value)} />
              <TextField label="Website" hint="Optional. We read the public page to draft your profile." type="url" inputMode="url"
                placeholder="https://" value={details.url} error={fieldErrors.url || undefined}
                onChange={(e) => setDetail("url", e.target.value)} />
              <TextAreaField label="What it does and who it is for" hint="A sentence or two is enough." rows={4}
                limit={DESCRIPTION_MAX} value={details.description} error={fieldErrors.description || undefined}
                onChange={(e) => setDetail("description", e.target.value)} />
              {fieldErrors.source && <Notice tone="error" role="alert">{fieldErrors.source}</Notice>}
              <div className="form-actions">
                <Button variant="primary" type="submit" loading={pending}>
                  {pending ? "Preparing your profile…" : "Continue"}
                </Button>
              </div>
            </form>
          ) : (
            <form className="form" noValidate onSubmit={(e) => void submitProfile(e)}>
              <DraftNotice info={draftInfo} />
              {ORDER.map((name) => (
                <ListEditor key={name} name={name} rows={lists[name]} error={listErrors[name]}
                  onChange={(rows) => updateRows(name, rows)} />
              ))}
              <div className="form-actions">
                <Button type="button" variant="ghost" onClick={() => { setFailure(undefined); setStep(1); }} disabled={pending}>Back</Button>
                <Button variant="primary" type="submit" loading={pending}>
                  {pending ? "Saving…" : "Save and open my feed"}
                </Button>
              </div>
            </form>
          )}
        </div>
        <p className="auth-footer t-body">
          Signed in as <span className="auth-email">{email}</span>.{" "}
          <button type="button" className="link-button" onClick={() => void signOut().catch(() => toast({ text: "Couldn't sign out. Try again." }))}>Sign out</button>
        </p>
      </main>
    </div>
  );
}

function DraftNotice({ info }: { info?: ProfileDraftResult }) {
  if (!info) return null;
  if (info.draft) {
    return (
      <Notice tone="info" title="We drafted this from your details.">
        Remove anything that is wrong and add what is missing.
        {info.page_failed && " We couldn't read your website, so the draft uses your description."}
      </Notice>
    );
  }
  return (
    <Notice tone="info" title={info.model ? "We couldn't draft your profile automatically." : "Fill in your profile."}>
      Add what your product does, a few phrases buyers write when they ask for it, and the communities where they ask.
      {info.page_failed && " We couldn't read your website."}
    </Notice>
  );
}

function ListEditor({ name, rows, error, onChange }: { name: Editable; rows: Row[]; error?: string; onChange: (rows: Row[]) => void }) {
  const spec = LISTS[name];
  const errorId = `${name}-error`;
  const setText = (id: string, text: string) =>
    onChange(rows.map((r) => (r.id === id ? { ...r, text, source: r.from && r.from.text === tidy(text) ? r.from.source : "founder" } : r)));
  return (
    <fieldset className="onboarding-list" aria-describedby={error ? errorId : undefined}>
      <legend className="field-label">{spec.label}{spec.min > 0 && <span className="sr-only"> (required)</span>}</legend>
      <p className="field-hint">{spec.hint}</p>
      {rows.map((row, index) => (
        <div className="onboarding-row" key={row.id}>
          <TextField label="" aria-label={`${spec.label} ${index + 1}`} value={row.text}
            placeholder={index === 0 ? spec.placeholder : undefined} maxLength={ITEM_MAX + 20}
            onChange={(e) => setText(row.id, e.target.value)} />
          <IconButton icon="remove" label={`Remove ${row.text.trim() || `item ${index + 1}`}`} size="sm"
            onClick={() => onChange(rows.filter((r) => r.id !== row.id))} />
        </div>
      ))}
      {error && <p className="field-error" id={errorId} role="alert">{error}</p>}
      {rows.length < spec.max && (
        <div>
          <Button type="button" size="sm" variant="ghost" icon="add" onClick={() => onChange([...rows, blankRow()])}>{spec.add}</Button>
        </div>
      )}
    </fieldset>
  );
}
