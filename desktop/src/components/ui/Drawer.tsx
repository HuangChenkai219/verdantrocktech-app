import { useEffect, useId, type ReactNode } from "react";
import {useForeground} from '../../layouts/page-activity'
import { CloseIcon } from "./icons";

interface DrawerProps {
  open: boolean;
  title: ReactNode;
  width?: number;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}

/**
 * 右侧滑出详情面板：不使用遮罩层，主列表保持可见可操作。
 * Esc 或点击右上角关闭。
 */
export function Drawer({ open, title, width = 520, onClose, children, footer }: DrawerProps) {
  const titleId = useId();
  const foreground=useForeground()
  useEffect(() => {
    if (!open||!foreground) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || e.isComposing) return;
      // A customizable select receives Escape in the document before its picker closes.
      if (CSS.supports("selector(select:open)") && document.querySelector("select:open")) return;
      if (document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]')) return;
      onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose,foreground]);

  if (!open) return null;

  return (
    <aside className="drawer" style={{ width }} role="dialog" aria-modal="false" aria-labelledby={titleId}>
      <header className="drawer__header">
        <div id={titleId} className="drawer__title">{title}</div>
        <button className="btn btn--icon" onClick={onClose} aria-label="关闭">
          <CloseIcon size={16} />
        </button>
      </header>
      <div className="drawer__body">{children}</div>
      {footer && <footer className="drawer__footer">{footer}</footer>}
    </aside>
  );
}
