import { Fragment, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon, type IconName } from "../ui";
import { DropdownMenu } from "../ui/affect/dropdown-menu";
import { ProfileMenu } from "../ui/affect/profile-menu";
import { AppLink } from "./link";

export interface MenuItem {
  id: string;
  label: ReactNode;
  /** Plain text for screen readers when `label` is not a string. */
  text?: string;
  icon?: IconName;
  /** For a single choice (e.g. the current product): renders a check and uses menuitemradio. */
  checked?: boolean;
  href?: string;
  onSelect?: () => void;
  /** Draw a divider above this item. */
  divider?: boolean;
}

const menuRows = (menu: HTMLElement) =>
  Array.from(menu.querySelectorAll<HTMLElement>(':scope > [role^="menuitem"]:not([aria-disabled="true"])'));

function onMenuKey(event: KeyboardEvent, menu: HTMLElement | null, closeAndFocus: () => void) {
  if (event.key === "Escape" || event.key === "Tab") {
    if (event.key === "Escape") event.preventDefault();
    closeAndFocus();
    return;
  }

  if (!menu) return;
  const rows = menuRows(menu);
  const current = rows.indexOf(document.activeElement as HTMLElement);
  const last = rows.length - 1;
  const next = {
    ArrowDown: current < last ? current + 1 : 0,
    ArrowUp: current > 0 ? current - 1 : last,
    Home: 0,
    End: last,
  };

  if (Object.hasOwn(next, event.key)) {
    event.preventDefault();
    const row = rows[next[event.key as keyof typeof next]];
    row?.focus({ preventScroll: true });
    row?.scrollIntoView({ block: "nearest" });
  }
}

function onLinkClick(event: MouseEvent, close: () => void, onSelect?: () => void) {
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  // AppLink's renderer handles routing in the same click before the menu unmounts.
  queueMicrotask(() => {
    close();
    onSelect?.();
  });
}

export function MenuButton({ label, children, items, className = "", menuClassName = "", up = false, header, nameFromContent = false }: {
  /** Accessible name of the button. */
  label: string;
  /** What the button shows. */
  children: ReactNode;
  items: MenuItem[];
  className?: string;
  menuClassName?: string;
  up?: boolean;
  /** Non-interactive line at the top of the menu, e.g. the signed-in email. */
  header?: ReactNode;
  /** The button's visible text is its name; `label` then names only the menu. */
  nameFromContent?: boolean;
}) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [list, setList] = useState<HTMLElement | null>(null);
  const actions = items.filter((item) => !item.href).map((item) => ({
    label: item.text ?? (typeof item.label === "string" ? item.label : item.id),
    icon: item.icon && <Icon name={item.icon} />,
    checked: item.checked,
    divider: item.divider,
    onSelect: () => {
      trigger.current?.focus({ preventScroll: true });
      item.onSelect?.();
    },
  }));

  useLayoutEffect(() => {
    // The registry puts the trigger and this instance's menu in one wrapper.
    setList(open ? trigger.current?.parentElement?.querySelector<HTMLElement>('.ui-dm__list[role="menu"]') ?? null : null);
  }, [open]);

  const close = () => setOpen(false);
  const closeAndFocus = () => {
    trigger.current?.focus({ preventScroll: true });
    close();
  };

  return (
    <>
      <DropdownMenu
        open={open}
        onOpenChange={setOpen}
        items={actions}
        empty={items.length ? null : undefined}
        className={`menu ${className}`}
        menuClassName={menuClassName}
        side={up ? "top" : "bottom"}
        header={header}
        aria-label={label}
        trigger={({ triggerProps }) => (
          <button type="button" ref={trigger} className="menu-trigger hit" aria-label={nameFromContent ? undefined : label} {...triggerProps}>
            {children}
          </button>
        )}
      />
      {open && list && createPortal(items.map((item) => item.href && (
        <Fragment key={item.id}>
          {item.divider && <span className="ui-dm__sep" role="separator" />}
          <AppLink
            href={item.href}
            role="menuitem"
            tabIndex={-1}
            className="ui-dm__item"
            data-menu-link=""
            aria-label={item.text}
            onKeyDown={(event) => onMenuKey(event, list, closeAndFocus)}
            onClick={(event) => onLinkClick(event, close, item.onSelect)}
            onBlur={(event) => {
              if (event.relatedTarget && !trigger.current?.parentElement?.contains(event.relatedTarget)) close();
            }}
          >
            {item.icon && <span className="ui-dm__icon" aria-hidden="true"><Icon name={item.icon} /></span>}
            <span className="ui-dm__label"><span className="ui-dm__text">{item.label}</span></span>
          </AppLink>
        </Fragment>
      )), list)}
    </>
  );
}

export function ProfileMenuButton({ label, up = false, account, items, children, nameFromContent = false }: {
  label: string;
  up?: boolean;
  account: { name?: string; email: string };
  items: MenuItem[];
  children: ReactNode;
  nameFromContent?: boolean;
}) {
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [openingFocus, setOpeningFocus] = useState<"first" | "last" | null>(null);
  const [list, setList] = useState<HTMLElement | null>(null);
  const open = openingFocus !== null;
  const name = account.name?.trim() || "";
  const initials = ((name || account.email).split(/\s+/).slice(0, 2).map((part) => part[0]).join("") || "?").toUpperCase();

  useLayoutEffect(() => {
    const menu = open ? root.current?.querySelector<HTMLElement>('.ui-pm__items[role="menu"]') ?? null : null;
    if (menu) {
      menu.id = id;
      menu.setAttribute("aria-label", "Account menu");
    }
    setList(menu);
  }, [open, id]);

  useLayoutEffect(() => {
    if (!openingFocus || !list) return;
    const rows = menuRows(list);
    rows.at(openingFocus === "last" ? -1 : 0)?.focus({ preventScroll: true });
  }, [openingFocus, list]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpeningFocus(null);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  const close = () => setOpeningFocus(null);
  const closeAndFocus = () => {
    trigger.current?.focus({ preventScroll: true });
    close();
  };

  return (
    <div
      className={up ? "menu shell-profile" : "menu profile-compact"}
      ref={root}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
      }}
      onKeyDown={(event) => {
        if (open) onMenuKey(event, list, closeAndFocus);
        else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          setOpeningFocus(event.key === "ArrowUp" && up ? "last" : "first");
        }
      }}
    >
      <button type="button" ref={trigger} className="menu-trigger hit" aria-label={nameFromContent ? undefined : label}
        aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined}
        onClick={() => setOpeningFocus(open ? null : "first")}>
        {children}
      </button>
      {open && <ProfileMenu className="ui-pm--account" name={name} email={account.email} items={[]} />}
      {open && list && createPortal(
        <>
          <div className="ui-pm__user" role="presentation">
            <span className="ui-pm__avatar" aria-hidden="true">
              <span><span className="profile-avatar">{initials}</span></span>
            </span>
            <span className="ui-pm__who">
              {name && <span className="ui-pm__name" dir="auto" title={name}>{name}</span>}
              <span className={name ? "ui-pm__email" : "ui-pm__name"} dir="auto" title={account.email}>{account.email}</span>
            </span>
          </div>
          {items.map((item) => {
            const common = {
              className: "ui-pm__item",
              role: "menuitem",
              tabIndex: -1,
              "aria-label": item.text,
            };
            const body = (
              <>
                <span className="ui-pm__icon" aria-hidden="true">{item.icon && <Icon name={item.icon} />}</span>
                <span className="ui-pm__label" dir="auto">{item.label}</span>
              </>
            );
            return item.href ? (
              <AppLink key={item.id} href={item.href} {...common} onClick={(event) => onLinkClick(event, close, item.onSelect)}>
                {body}
              </AppLink>
            ) : (
              <button key={item.id} type="button" {...common} onClick={() => { closeAndFocus(); item.onSelect?.(); }}>
                {body}
              </button>
            );
          })}
        </>,
        list,
      )}
    </div>
  );
}
