import { Navigate, Route, Routes } from "react-router-dom";
import type { IconComponent } from "../../types/nav";
import {
  MenuAppearanceIcon,
  MenuModuleIcon,
  MenuNotifyIcon,
} from "../../components/ui/icons";
import AccountPage from "./AccountPage";
import NotificationsPage from "./NotificationsPage";
import LeadsSettingsPage from "./LeadsSettingsPage";
import AppearancePage from "./AppearancePage";
import "./settings.css";

interface SettingsMenuItem {
  path: string;
  label: string;
  icon: IconComponent;
  page: React.ComponentType;
}

/** 账户保留原深链接，从左下角身份入口访问。 */
export const ACCOUNT_PAGE = { path: "account", label: "账户设置", page: AccountPage };

export const SETTINGS_ITEMS: SettingsMenuItem[] = [
  { path: "notifications", label: "通知设置", icon: MenuNotifyIcon, page: NotificationsPage },

  { path: "module/leads", label: "线索偏好", icon: MenuModuleIcon, page: LeadsSettingsPage },
  { path: "appearance", label: "外观设置", icon: MenuAppearanceIcon, page: AppearancePage },
];

export default function SettingsLayout() {
  return (
    <section className="settings-body">
      <Routes>
        <Route index element={<Navigate to="/settings/appearance" replace />} />
        <Route path={ACCOUNT_PAGE.path} element={<AccountPage />} />
        {SETTINGS_ITEMS.map(({ path, page: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Navigate to="/settings/appearance" replace />} />
      </Routes>
    </section>
  );
}
