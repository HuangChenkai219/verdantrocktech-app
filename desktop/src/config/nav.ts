import type { NavItem } from "../types/nav";
import { LayoutDashboard, Layers3, UsersRound, FlaskConical, Settings2 } from "lucide-react";
import WorkbenchPage from "../pages/WorkbenchPage";
import LeadsLayout, { SUB_MENU } from "../pages/leads/LeadsLayout";
import CustomersLayout, { MENU_ITEMS } from "../pages/customers/CustomersLayout";
import SettingsLayout, { SETTINGS_ITEMS } from "../pages/settings/SettingsLayout";
import MaterialLayout, { ALL_ITEMS } from "../pages/material/MaterialLayout";

/** 路由与侧栏共用各模块的页面清单，保留既有 Hash 深链接。 */
export const NAV_ITEMS: NavItem[] = [
  { path: "/workbench", label: "工作台", icon: LayoutDashboard, page: WorkbenchPage },
  { path: "/leads", label: "线索采集", icon: Layers3, page: LeadsLayout, items: SUB_MENU },
  { path: "/customers", label: "客户管理", icon: UsersRound, page: CustomersLayout, items: MENU_ITEMS },
  { path: "/material", label: "实验研发", icon: FlaskConical, page: MaterialLayout, items: ALL_ITEMS },
  { path: "/settings", label: "系统设置", icon: Settings2, page: SettingsLayout, items: SETTINGS_ITEMS },
];
