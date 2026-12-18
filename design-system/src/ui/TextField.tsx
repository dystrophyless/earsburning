import { forwardRef, useId, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Icon } from "./Icon";

export interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "size"> {
  label: ReactNode;
  hint?: ReactNode;
  /** Render the hint under the input instead of under the label; an error replaces it. */
  hintBelow?: boolean;
  /** Field-level error. Shown under the field and linked with aria-describedby. */
  error?: string;
  /** Content at the left edge of the input, e.g. a line icon. */
  leading?: ReactNode;
  /** Content at the right edge of the input, e.g. a show-password button. */
  trailing?: ReactNode;
  /** Right side of the label row, e.g. "Forgot password?". */
  labelAction?: ReactNode;
  /** Visual height: default 36 px ("md") or 44 px ("lg"). */
  size?: "md" | "lg";
}

/**
 * Single-line input at reading size (16/24), so phones do not zoom on focus.
 * The label is always visible and the placeholder never carries information.
 */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, hintBelow, error, leading, trailing, labelAction, size = "md", id, className, ...rest },
  ref,
) {
  const auto = useId();
  const fieldId = id ?? auto;
  const hintId = `${fieldId}-hint`;
  const errorId = `${fieldId}-error`;
  const showHint = Boolean(hint && (!hintBelow || !error));
  const describedBy = [showHint && hintId, error && errorId, rest["aria-describedby"]].filter(Boolean).join(" ");
  const wrapClass = ["input-wrap", leading && "has-leading", trailing && "has-trailing"].filter(Boolean).join(" ");
  const inputClass = ["input", size === "lg" && "input-lg"].filter(Boolean).join(" ");
  return (
    <div className={["field", className].filter(Boolean).join(" ")}>
      <div className="field-label-row">
        <label className="field-label" htmlFor={fieldId}>{label}</label>
        {labelAction}
      </div>
      {hint && !hintBelow && <p className="field-hint" id={hintId}>{hint}</p>}
      <div className={wrapClass}>
        {leading && <span className="input-leading" aria-hidden="true">{leading}</span>}
        <input
          ref={ref}
          id={fieldId}
          className={inputClass}
          {...rest}
          aria-invalid={error ? true : rest["aria-invalid"]}
          aria-describedby={describedBy || undefined}
        />
        {trailing && <span className="input-trailing">{trailing}</span>}
      </div>
      {error ? (
        <p className="field-error" id={errorId}>
          <Icon name="alert" size={12} />
          {error}
        </p>
      ) : (
        hint && hintBelow && <p className="field-hint" id={hintId}>{hint}</p>
      )}
    </div>
  );
});

export type PasswordFieldProps = Omit<TextFieldProps, "type" | "trailing">;

/** Password input with a Show/Hide toggle that keeps focus and caret in place. */
export const PasswordField = forwardRef<HTMLInputElement, PasswordFieldProps>(function PasswordField(props, ref) {
  const [shown, setShown] = useState(false);
  return (
    <TextField
      ref={ref}
      type={shown ? "text" : "password"}
      spellCheck={false}
      autoCapitalize="off"
      {...props}
      trailing={
        <button
          type="button"
          className="input-toggle hit"
          aria-pressed={shown}
          aria-label={shown ? "Hide password" : "Show password"}
          onClick={() => setShown(!shown)}
        >
          {shown ? "Hide" : "Show"}
        </button>
      }
    />
  );
});
