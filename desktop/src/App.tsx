import { useEffect, useState } from "react";
import { HashRouter, Routes, Route, Navigate } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { NAV_ITEMS } from "./config/nav";
import { LoginScreen } from "./pages/settings/LoginScreen";
import { isAuthed, onSignOut, signIn } from "./utils/prefs";
import { WorkspacePicker } from "./workspaces/WorkspacePicker";
import { WindowControls } from "./desktop/WindowControls";
import { useConnection } from "./api/connection";
import { useSystemRead } from "./system/client";
import { isDevLocalOwnerProfile, sessionProfile, type Employee } from "./system/flow";

export default function App() {
  const [authed, setAuthed] = useState(isAuthed);
  const [signedOut, setSignedOut] = useState(false);
  const connection=useConnection();
  const checkLocalOwner = !authed && !signedOut && !connection.error && connection.session?.role === 'admin';
  const initial = connection.health?.startup_profile==='DEV_LOCAL_NORMAL'
    ? sessionProfile(connection.session?.desktop_profile,connection.session?.employee_id) : null;
  const profile = useSystemRead<Employee>(checkLocalOwner && !initial ? { operation: 'profile' } : null);
  const localOwnerEntry = checkLocalOwner && !profile.error
    && isDevLocalOwnerProfile(initial ?? profile.data, connection.session?.employee_id);
  const [workspaceSlot,setWorkspaceSlot]=useState<HTMLDivElement|null>(null);
  const workspaces=<WorkspacePicker slot={workspaceSlot} initialOpen={connection.error?.code==='connection_not_configured'}/>;

  useEffect(() => onSignOut(() => {
    setAuthed(false);
    setSignedOut(true);
  }), []);

  if (!authed && !localOwnerEntry) {
    return (
      <><WindowControls standalone/>{workspaces}<LoginScreen
        onSuccess={() => {
          signIn();
          setAuthed(true);
        }}
      /></>
    );
  }

  return (
    <>{workspaces}<HashRouter>
      <Routes>
        <Route element={<AppLayout workspaceSlot={setWorkspaceSlot} />}>
          {/* 路由由导航配置驱动；带子页的模块注册为 path/* 以承载子路由 */}
          {NAV_ITEMS.map(({ path, page: Page, items }) => (
            <Route
              key={path}
              path={items ? `${path}/*` : path}
              element={<Page />}
            />
          ))}
          <Route path="*" element={<Navigate to="/workbench" replace />} />
        </Route>
      </Routes>
    </HashRouter></>
  );
}
