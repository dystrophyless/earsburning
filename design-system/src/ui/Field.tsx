import { forwardRef, useId, type ReactNode, type TextareaHTMLAttributes } from "react";
import { Icon } from "./Icon";
import { TextArea as AffectTextArea } from "./affect/text-area";
import { installFocusSource } from "./focus-source";

installFocusSource();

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
  { label, context, hint, error, status, limit, id, value, rows, className, ...rest },
  ref,
) {
  const auto = useId();
  const fieldId = id ?? auto;
  const contextId = `${fieldId}-context`;
  const countId = `${fieldId}-count`;
  const length = typeof value === "string" ? value.length : 0;
  const describedBy = [context && contextId, limit !== undefined && countId, rest["aria-describedby"]].filter(Boolean).join(" ");
  return (
    <div className="field">
      {context && <div id={contextId}>{context}</div>}
      <AffectTextArea
        {...rest}
        ref={ref}
        id={fieldId}
        label={label}
        hint={hint}
        error={error ? (
          <span className="field-error">
            <Icon name="alert" size={12} />
            {error}
          </span>
        ) : undefined}
        inputClassName={className}
        minRows={rows}
        value={value}
        aria-describedby={describedBy || undefined}
      />
      {(status != null || limit !== undefined) && (
        <div className="field-meta t-meta">
          <span>{status}</span>
          {limit !== undefined && (
            <span id={countId} className="tnum">
              {length} / {limit}
            </span>
          )}
        </div>
      )}
    </div>
  );
});
