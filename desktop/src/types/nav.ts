import type { ComponentType, CSSProperties } from "react";

/** SVG 图标组件接收的通用 props */
export interface IconProps {
  size?: number;
  className?: string;
  style?: CSSProperties;
  onClick?: () => void;
}

export type IconComponent = ComponentType<IconProps>;

/** 侧边导航项配置 */
export interface NavItem {
  /** 路由路径，如 "/customers" */
  path: string;
  /** 导航文字标签 */
  label: string;
  /** 图标组件 */
  icon: import("lucide-react").LucideIcon;
  /** 对应页面组件（懒加载或直引均可） */
  page: ComponentType;
  /** 该模块是否包含嵌套子路由（路由会注册为 path/*） */
  items?: ReadonlyArray<{path: string; label: string; icon: IconComponent; page: ComponentType}>;
}
