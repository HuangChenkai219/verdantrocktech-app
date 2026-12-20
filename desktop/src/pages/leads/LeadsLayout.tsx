import { Navigate, Route, Routes } from "react-router-dom";
import type { IconComponent } from "../../types/nav";
import {
  MenuOverviewIcon,
  MenuTasksIcon,
  MenuDatabaseIcon,
  MenuConfigIcon,
  MenuSourcesIcon,
  MenuLogsIcon,
} from "../../components/ui/icons";
import OverviewPage from "./OverviewPage";
import TasksPage from "./TasksPage";
import DatabasePage from "./DatabasePage";
import ConfigPage from "./ConfigPage";
import SourcesPage from "./SourcesPage";
import LogsPage from "./LogsPage";
import FusionMapPage from "./FusionMapPage";
import "./leads.css";

interface SubMenuItem {
  path: string;
  label: string;
  icon: IconComponent;
  page: React.ComponentType;
}

/** 二级菜单配置：增删子页面改这一个数组 */
export const SUB_MENU: SubMenuItem[] = [
  { path: "overview", label: "采集总览", icon: MenuOverviewIcon, page: OverviewPage },
  { path: "tasks", label: "采集任务", icon: MenuTasksIcon, page: TasksPage },
  { path: "database", label: "线索数据库", icon: MenuDatabaseIcon, page: DatabasePage },
  { path: "map", label: "企业地图", icon: MenuSourcesIcon, page: FusionMapPage },
  { path: "config", label: "采集配置", icon: MenuConfigIcon, page: ConfigPage },
  { path: "sources", label: "数据源管理", icon: MenuSourcesIcon, page: SourcesPage },
  { path: "logs", label: "运行日志", icon: MenuLogsIcon, page: LogsPage },
];

/** 全球线索自动采集模块：左侧二级菜单 + 右侧工作区 */

export default function LeadsLayout() {
  return (
    <section className="module-body">
      <Routes>
        <Route index element={<Navigate to="/leads/overview" replace />} />
        {SUB_MENU.map(({ path, page: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Navigate to="/leads/overview" replace />} />
      </Routes>
    </section>
  );
}
