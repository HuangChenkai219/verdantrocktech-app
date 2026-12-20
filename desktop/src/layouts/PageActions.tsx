import {createContext, useContext, type ReactNode} from 'react';
import {createPortal} from 'react-dom';

// null: the shell is mounting. undefined: this page is rendered in isolation.
export const PageActionHost = createContext<HTMLDivElement | null | undefined>(undefined);

/** Mount real controls in the title bar without losing the page's router,
 * form state, callbacks or permissions. Keep forms and dialogs in the page. */
export function PageActions({children}: {children: ReactNode}) {
  const host = useContext(PageActionHost);
  if (host === undefined) return <>{children}</>;
  return host ? createPortal(children, host) : null;
}
