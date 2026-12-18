import { forwardRef, useId, type ReactNode, type TextareaHTMLAttributes } from "react";

export interface TextAreaFieldProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: ReactNode;
  /** Shown above the field, e.g. the posting identity. Read before the field. */
  context?: ReactNode;
  hint?: ReactNode;
  error?: string;
  /** Status line under the field, left side (draft saved, etc.). */
  status?: ReactNode;
  limit?: number;
}

/**
 * Text area at reading size (16/24) that grows with its content and shows
 * a character count. The label is always visible; the placeholder never
 * carries information.
 */
export const TextAreaField = forwardRef<HTMLTextAreaElement, TextAreaFieldProps>(function TextAreaField(
  { label, context, hint, error, status, limit, id, value, ...rest },
  ref,
) {
  const auto = useId();
  const fieldId = id ?? auto;
  const hintId = `${fieldId}-hint`;
  const errorId = `${fieldId}-error`;
  const countId = `${fieldId}-count`;
  const length = typeof value === "string" ? value.length : 0;
  const describedBy = [context && `${fieldId}-context`, hint && hintId, error && errorId, limit && countId].filter(Boolean).join(" ");
  return (
    <div className="field">
      <label className="field-label" htmlFor={fieldId}>{label}</label>
      {context && <div id={`${fieldId}-context`}>{context}</div>}
      {hint && <p className="field-hint" id={hintId}>{hint}</p>}
      <textarea
        ref={ref}
        id={fieldId}
        className="textarea"
        value={value}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        {...rest}
      />
      {error && <p className="field-error" id={errorId}>{error}</p>}
      <div className="field-meta t-meta">
        <span>{status}</span>
        {limit && (
          <span id={countId} className="tnum">
            {length} / {limit}
          </span>
        )}
      </div>
    </div>
  );
});
