import { Navigate, Route, Routes } from "react-router-dom";
import type { IconComponent } from "../../types/nav";
import {
  MenuOverviewIcon,
  MenuDatabaseIcon,
  MenuFollowIcon,
  MenuOppsIcon,
  MenuAnalysisIcon,
} from "../../components/ui/icons";
import CustOverviewPage from "./CustOverviewPage";
import CustDatabasePage from "./CustDatabasePage";
import CustFollowPage from "./CustFollowPage";
import CustOppsPage from "./CustOppsPage";
import CustAnalysisPage from "./CustAnalysisPage";
import "../leads/leads.css";
import "./customers.css";

interface CustMenuItem {
  path: string;
  label: string;
  icon: IconComponent;
  page: React.ComponentType;
}

/** 客户管理二级菜单：新增子页面时追加一项即可 */
export const MENU_ITEMS: CustMenuItem[] = [
  { path: "overview", label: "客户总览", icon: MenuOverviewIcon, page: CustOverviewPage },
  { path: "database", label: "客户档案", icon: MenuDatabaseIcon, page: CustDatabasePage },
  { path: "follow", label: "跟进管理", icon: MenuFollowIcon, page: CustFollowPage },
  { path: "opps", label: "商机管理", icon: MenuOppsIcon, page: CustOppsPage },
  { path: "analysis", label: "客户分析", icon: MenuAnalysisIcon, page: CustAnalysisPage },
];


export default function CustomersLayout() {
  return (
    <section className="module-body">
      <Routes>
        <Route index element={<Navigate to="/customers/overview" replace />} />
        {MENU_ITEMS.map(({ path, page: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Navigate to="/customers/overview" replace />} />
      </Routes>
    </section>
  );
}
