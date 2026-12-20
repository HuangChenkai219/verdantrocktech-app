import { Navigate, Route, Routes } from "react-router-dom";
import type { IconComponent } from "../../types/nav";
import {
  MenuRdAchIcon,
  MenuRdExpIcon,
  MenuRdFileIcon,
  MenuRdOverviewIcon,
  MenuRdPlanIcon,
  MenuRdProductIcon,
} from "../../components/ui/icons";
import MatOverviewPage from "./MatOverviewPage";
import MatProductsPage from "./MatProductsPage";
import MatExperimentsPage from "./MatExperimentsPage";
import MatFilesPage from "./MatFilesPage";
import MatPlanPage from "./MatPlanPage";
import MatResultsPage from "./MatResultsPage";
import "../leads/leads.css";
import "./material.css";

interface MatMenuItem {
  path: string;
  label: string;
  icon: IconComponent;
  page: React.ComponentType;
}

interface MatMenuGroup {
  /** 分组标题（可折叠） */
  title: string;
  items: MatMenuItem[];
}

/** 二级菜单：分组可折叠；新增子页面时在对应分组追加一项即可 */
const MENU_GROUPS: MatMenuGroup[] = [
  {
    title: "研发工作区",
    items: [
      { path: "overview", label: "研发总览", icon: MenuRdOverviewIcon, page: MatOverviewPage },
      { path: "products", label: "产品与项目", icon: MenuRdProductIcon, page: MatProductsPage },
    ],
  },
  {
    title: "研发过程",
    items: [
      { path: "experiments", label: "试验记录", icon: MenuRdExpIcon, page: MatExperimentsPage },
      { path: "files", label: "研发文件库", icon: MenuRdFileIcon, page: MatFilesPage },
      { path: "plan", label: "研发计划", icon: MenuRdPlanIcon, page: MatPlanPage },
    ],
  },
  {
    title: "研发沉淀",
    items: [{ path: "results", label: "研发成果", icon: MenuRdAchIcon, page: MatResultsPage }],
  },
];

export const ALL_ITEMS = MENU_GROUPS.flatMap((g) => g.items);


export default function MaterialLayout() {
  return (
    <section className="module-body">
      <Routes>
        <Route index element={<Navigate to="/material/overview" replace />} />
        {ALL_ITEMS.map(({ path, page: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Navigate to="/material/overview" replace />} />
      </Routes>
    </section>
  );
}
