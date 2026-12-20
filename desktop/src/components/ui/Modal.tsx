import type { ReactNode } from "react";

interface ModalProps {
  open: boolean;
  title: string;
  onClose: () => void;
  onConfirm?: () => void;
  confirmText?: string;
  danger?: boolean;
  focusCancel?: boolean;
  width?: number;
  children: ReactNode;
}

/** 居中弹窗：用于删除确认、分步表单等需要聚焦操作的场景 */
export function Modal({
  open,
  title,
  onClose,
  onConfirm,
  confirmText = "确定",
  danger = false,
  focusCancel = false,
  width = 480,
  children,
}: ModalProps) {
  if (!open) return null;
  return (
    <div className="modal-mask" onClick={onClose}>
      <div
        className="modal"
        style={{ width }}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onKeyDown={focusCancel ? event => {
          if (event.key === "Escape" && !event.nativeEvent.isComposing) {
            event.stopPropagation();
            onClose();
          }
        } : undefined}
        onClick={(e) => e.stopPropagation()}
      >
        <header className="modal__header">{title}</header>
        <div className="modal__body">{children}</div>
        <footer className="modal__footer">
          <button className="btn" autoFocus={focusCancel} onClick={onClose}>
            取消
          </button>
          {onConfirm && (
            <button
              className={`btn ${danger ? "btn--danger" : "btn--primary"}`}
              onClick={onConfirm}
            >
              {confirmText}
            </button>
          )}
        </footer>
      </div>
    </div>
  );
}
