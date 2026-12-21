import { forwardRef, useId, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Button } from "./Button";
import { Icon } from "./Icon";
import { TextField as AffectTextField } from "./affect/text-field";
import { installFocusSource } from "./focus-source";

installFocusSource();

export interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "size"> {
  label?: ReactNode;
  hint?: ReactNode;
  /** Kept for compatibility. Hints always appear below the input. */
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
  /** Use the vendored affectUI eye toggle on password fields. */
  reveal?: boolean;
}

/**
 * Single-line input backed by the vendored affectUI text field.
 * Callers normally provide a visible label; aria-label supports grouped controls.
 */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, hintBelow: _hintBelow, error, leading, trailing, labelAction, size = "md", reveal = false, id, className, type, ...rest },
  ref,
) {
  const auto = useId();
  const fieldId = id ?? auto;
  const labelId = `${fieldId}-label`;
  const hasLabelAction = Boolean(labelAction) && label != null;
  // HTML input types are case-insensitive. The registry's lowercase check
  // would add a second reveal control alongside PasswordField's text button.
  const inputType = type === "password" && !reveal ? "PASSWORD" : type;
  const field = (
    <AffectTextField
      {...rest}
      ref={ref}
      id={fieldId}
      type={inputType}
      size={size}
      label={hasLabelAction ? undefined : label}
      aria-labelledby={rest["aria-labelledby"] ?? (hasLabelAction && !rest["aria-label"] ? labelId : undefined)}
      hint={hint}
      error={error ? (
        <span className="field-error">
          <Icon name="alert" size={12} />
          {error}
        </span>
      ) : undefined}
      prefix={leading ? <span className="input-leading" aria-hidden="true">{leading}</span> : undefined}
      suffix={trailing}
      className={hasLabelAction ? undefined : className}
    />
  );
  if (!hasLabelAction) return field;
  return (
    <div className={["field", className].filter(Boolean).join(" ")}>
      <div className="field-label-row">
        <label className="field-label" id={labelId} htmlFor={fieldId}>{label}</label>
        {labelAction}
      </div>
      {field}
    </div>
  );
});

export type PasswordFieldProps = Omit<TextFieldProps, "type" | "trailing">;

/** Password input with a Show/Hide text toggle. */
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
        <Button
          variant="ghost"
          size="xs"
          disabled={props.disabled}
          aria-pressed={shown}
          aria-label={shown ? "Hide password" : "Show password"}
          onClick={() => setShown((current) => !current)}
        >
          {shown ? "Hide" : "Show"}
        </Button>
      }
    />
  );
});
