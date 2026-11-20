// Overlays: modal dialog (focus trap, Esc, backdrop click), toasts and the shared [data-tip] tooltip.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { useI18n } from "../i18n";
import { Icon } from "./Icon";
import { ToastContext } from "./toast";

export function Modal({
  title,
  sub,
  onClose,
  children,
  foot,
  wide = false,
}: {
  title: string;
  sub?: string;
  onClose: () => void;
  children: ReactNode;
  foot: ReactNode;
  wide?: boolean;
}) {
  const { t } = useI18n();
  const ref = useRef<HTMLElement>(null);
  const opener = useRef<Element | null>(document.activeElement);

  useEffect(() => {
    const node = ref.current;
    const first = node?.querySelector<HTMLElement>(
      ".modal__body input:not([disabled]), .modal__body select, .modal__body textarea, .modal__foot .btn--primary",
    );
    first?.focus();
    const previous = opener.current;
    return () => {
      if (previous instanceof HTMLElement && document.body.contains(previous)) previous.focus();
    };
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
        return;
      }
      if (event.key !== "Tab" || !ref.current) return;
      const items = ref.current.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled]), select, textarea, a[href]");
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section ref={ref} className={`modal${wide ? " modal--wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby="mTitle">
        <div className="modal__head">
          <div>
            <h2 id="mTitle">{title}</h2>
            {sub ? <p>{sub}</p> : null}
          </div>
          <button className="icon-btn" type="button" onClick={onClose} aria-label={t("close")}>
            <Icon name="close" />
          </button>
        </div>
        <div className="modal__body">{children}</div>
        <div className="modal__foot">{foot}</div>
      </section>
    </div>
  );
}

// ------------------------------------------------------------------ toasts

interface ToastItem {
  id: number;
  title: string;
  sub: string;
}


export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);
  const push = useCallback((title: string, sub = "") => {
    seq.current += 1;
    const id = seq.current;
    setItems((list) => [...list, { id, title, sub }]);
    window.setTimeout(() => setItems((list) => list.filter((x) => x.id !== id)), 4200);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite" aria-atomic="true">
        {items.map((x) => (
          <div className="toast" role="status" key={x.id}>
            <Icon name="check" />
            <div>
              <strong>{x.title}</strong>
              <span>{x.sub}</span>
            </div>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// ------------------------------------------------------------------ tooltip

/** One tooltip for every element with ``data-tip`` (first line bold, "\n" separates lines). Plain text only. */
export function TipLayer() {
  const ref = useRef<HTMLDivElement>(null);
  const [lines, setLines] = useState<string[]>([]);

  const place = useCallback((x: number, y: number) => {
    const el = ref.current;
    if (!el) return;
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    let px = x + 14;
    let py = y + 14;
    if (px + w > window.innerWidth - 8) px = x - w - 14;
    if (py + h > window.innerHeight - 8) py = y - h - 14;
    el.style.left = `${px}px`;
    el.style.top = `${py}px`;
  }, []);

  useEffect(() => {
    let anchor: Element | null = null;
    function show(target: Element | null, x: number, y: number) {
      const el = target?.closest("[data-tip]") ?? null;
      if (!el) {
        hide();
        return;
      }
      anchor = el;
      setLines((el.getAttribute("data-tip") ?? "").split("\n"));
      ref.current?.classList.add("is-on");
      window.requestAnimationFrame(() => place(x, y));
      el.setAttribute("aria-describedby", "tip");
    }
    function hide() {
      ref.current?.classList.remove("is-on");
      anchor?.removeAttribute("aria-describedby");
      anchor = null;
    }
    const over = (e: MouseEvent) => show(e.target as Element, e.clientX, e.clientY);
    const move = (e: MouseEvent) => {
      if (anchor) place(e.clientX, e.clientY);
    };
    const out = (e: MouseEvent) => {
      const to = e.relatedTarget as Element | null;
      if (!to || !to.closest("[data-tip]")) hide();
    };
    const focus = (e: FocusEvent) => {
      const el = e.target as Element;
      const box = el.getBoundingClientRect();
      if (el.closest("[data-tip]")) show(el, box.left + box.width / 2, box.bottom);
    };
    document.addEventListener("mouseover", over);
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseout", out);
    document.addEventListener("focusin", focus);
    document.addEventListener("focusout", hide);
    return () => {
      document.removeEventListener("mouseover", over);
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseout", out);
      document.removeEventListener("focusin", focus);
      document.removeEventListener("focusout", hide);
    };
  }, [place]);

  const [head, ...rest] = lines;
  return (
    <div className="tip" id="tip" role="tooltip" ref={ref}>
      {head ? <b>{head}</b> : null}
      {rest.map((line, i) => (
        <div key={i}>{line}</div>
      ))}
    </div>
  );
}
