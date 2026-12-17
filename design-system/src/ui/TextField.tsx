import { forwardRef, useId, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Icon } from "./Icon";

export interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "size"> {
  label: ReactNode;
  hint?: ReactNode;
  /** Field-level error. Shown under the field and linked with aria-describedby. */
  error?: string;
  /** Content at the right edge of the input, e.g. a show-password button. */
  trailing?: ReactNode;
  /** Right side of the label row, e.g. "Forgot password?". */
  labelAction?: ReactNode;
}

/**
 * Single-line input at reading size (16/24), so phones do not zoom on focus.
 * The label is always visible and the placeholder never carries information.
 */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, error, trailing, labelAction, id, className, ...rest },
  ref,
) {
  const auto = useId();
  const fieldId = id ?? auto;
  const hintId = `${fieldId}-hint`;
  const errorId = `${fieldId}-error`;
  const describedBy = [hint && hintId, error && errorId, rest["aria-describedby"]].filter(Boolean).join(" ");
  return (
    <div className={["field", className].filter(Boolean).join(" ")}>
      <div className="field-label-row">
        <label className="field-label" htmlFor={fieldId}>{label}</label>
        {labelAction}
      </div>
      {hint && <p className="field-hint" id={hintId}>{hint}</p>}
      <div className={`input-wrap${trailing ? " has-trailing" : ""}`}>
        <input
          ref={ref}
          id={fieldId}
          className="input"
          {...rest}
          aria-invalid={error ? true : rest["aria-invalid"]}
          aria-describedby={describedBy || undefined}
        />
        {trailing && <span className="input-trailing">{trailing}</span>}
      </div>
      {error && (
        <p className="field-error" id={errorId}>
          <Icon name="alert" size={12} />
          {error}
        </p>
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

export interface CodeFieldProps extends Omit<TextFieldProps, "type" | "inputMode" | "autoComplete" | "maxLength" | "onChange" | "value"> {
  /** Number of digits in the email code. */
  length?: number;
  value: string;
  onChange: (digits: string) => void;
}

/**
 * One input for the one-time code from the email. It accepts a pasted code
 * with spaces or dashes and keeps only digits; phones offer the code from the
 * message through autocomplete="one-time-code".
 */
export const CodeField = forwardRef<HTMLInputElement, CodeFieldProps>(function CodeField(
  { length = 6, value, onChange, className, ...rest },
  ref,
) {
  return (
    <TextField
      ref={ref}
      className={["code-field", className].filter(Boolean).join(" ")}
      type="text"
      inputMode="numeric"
      autoComplete="one-time-code"
      pattern={`[0-9]{${length}}`}
      maxLength={length + 8}
      spellCheck={false}
      value={value}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, length))}
      style={{ ["--code-length" as string]: length }}
      {...rest}
    />
  );
});
