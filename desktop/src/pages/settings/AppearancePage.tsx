import {PageActions} from "../../layouts/PageActions";
import { useState } from "react";
import { Switch } from "../../components/ui/Switch";
import { Tag } from "../../components/ui/Tag";
import { toast } from "../../components/ui/Toast";
import { CheckIcon } from "../../components/ui/icons";
import {
  DEFAULT_PREFS,
  loadPrefs,
  savePrefs,
  type Density,
  type FontSize,
  type Prefs,
  type ThemeMode,
} from "../../utils/prefs";

const THEMES: { key: ThemeMode; label: string; desc: string }[] = [
  { key: "light", label: "浅色模式", desc: "明亮背景，适合日间办公" },
  { key: "dark", label: "深色模式", desc: "深色背景，低光环境更舒适" },
  { key: "system", label: "跟随系统", desc: "随 Windows / macOS 自动切换" },
];

const DENSITIES: { key: Density; label: string; desc: string }[] = [
  { key: "compact", label: "紧凑", desc: "行高更小，单屏展示更多数据" },
  { key: "standard", label: "标准", desc: "默认密度，适合大多数场景" },
  { key: "comfortable", label: "宽松", desc: "间距更大，阅读更轻松" },
];

const FONT_SIZES: { key: FontSize; label: string }[] = [
  { key: "small", label: "小" },
  { key: "standard", label: "标准" },
  { key: "large", label: "大" },
];

/** 外观设置：即时预览，跟随个人账户保存 */
export default function AppearancePage() {
  const [prefs, setPrefs] = useState<Prefs>(loadPrefs);

  const apply = (patch: Partial<Prefs>) => {
    const next = { ...prefs, ...patch };
    setPrefs(next);
    savePrefs(next); // 即时生效并持久化
  };

  return (
    <div className="settings-page"><PageActions><button
          className="btn"
          onClick={() => {
            setPrefs({ ...DEFAULT_PREFS });
            savePrefs({ ...DEFAULT_PREFS });
            toast.success("已恢复默认外观设置");
          }}
        >
          恢复默认设置
        </button></PageActions>
      <div>
        <div className="settings-page__title">外观设置</div>
        <div className="settings-page__desc">即时预览，保存于本机演示空间；未接入员工账户隔离</div>
      </div>

      {/* 主题模式 */}
      <div className="setting-group">
        <div className="setting-group__title">主题模式</div>
        <div className="theme-cards">
          {THEMES.map((t) => (
            <div
              key={t.key}
              className={`theme-card${prefs.theme === t.key ? " theme-card--active" : ""}`}
              onClick={() => apply({ theme: t.key })}
              role="radio"
              aria-checked={prefs.theme === t.key}
              tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && apply({ theme: t.key })}
            >
              <div className={`theme-card__preview theme-card__preview--${t.key}`} />
              <div className="theme-card__label">
                {t.label}
                {prefs.theme === t.key && <CheckIcon size={14} className="theme-card__check" />}
              </div>
              <div style={{ fontSize: "var(--font-size-sm)", color: "var(--color-text-tertiary)", marginTop: 2 }}>
                {t.desc}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 主题颜色 */}
      <div className="setting-group">
        <div className="setting-group__title">主题颜色</div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">品牌主色</div>
            <div className="setting-row__desc">
              绿磐科技企业标准色，全模块统一，暂不开放自定义
            </div>
          </div>
          <div className="setting-row__control">
            <span
              style={{
                width: 22, height: 22, borderRadius: "50%",
                background: "#0B5A34", border: "1px solid var(--color-border)",
              }}
            />
            <span style={{ fontSize: "var(--font-size-sm)", color: "var(--color-text-secondary)" }}>
              #0B5A34
            </span>
            <Tag tone="neutral">企业统一</Tag>
          </div>
        </div>
      </div>

      {/* 界面显示 */}
      <div className="setting-group">
        <div className="setting-group__title">界面显示</div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">显示密度</div>
            <div className="setting-row__desc">影响表格行高、卡片间距与列表密度，即时生效</div>
          </div>
          <div className="setting-row__control">
            {DENSITIES.map((d) => (
              <button
                key={d.key}
                className={`btn btn--sm${prefs.density === d.key ? " btn--primary" : ""}`}
                title={d.desc}
                onClick={() => apply({ density: d.key })}
              >
                {d.label}
              </button>
            ))}
          </div>
        </div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">字体大小</div>
            <div className="setting-row__desc">调整全局界面文字字号，即时生效</div>
          </div>
          <div className="setting-row__control">
            {FONT_SIZES.map((f) => (
              <button
                key={f.key}
                className={`btn btn--sm${prefs.fontSize === f.key ? " btn--primary" : ""}`}
                onClick={() => apply({ fontSize: f.key })}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">界面缩放</div>
            <div className="setting-row__desc">整体缩放界面元素，桌面端即时生效</div>
          </div>
          <div className="setting-row__control">
            <select
              className="select"
              value={prefs.zoom}
              onChange={(e) => apply({ zoom: Number(e.target.value) })}
            >
              <option value={90}>90%</option>
              <option value={100}>100%</option>
              <option value={110}>110%</option>
            </select>
          </div>
        </div>
      </div>

      {/* 导航与动画 */}
      <div className="setting-group">
        <div className="setting-group__title">导航与动画</div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">
              侧边栏自动折叠 <Tag tone="neutral">待接入</Tag>
            </div>
            <div className="setting-row__desc">窄窗口下自动收起侧边导航，需桌面框架支持</div>
          </div>
          <div className="setting-row__control">
            <Switch
              checked={prefs.autoCollapseSidebar}
              label="侧边栏自动折叠"
              onChange={(v) => {
                apply({ autoCollapseSidebar: v });
                toast.info("偏好已保存，将在桌面版支持后生效");
              }}
            />
          </div>
        </div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">界面过渡动画</div>
            <div className="setting-row__desc">页面切换与弹窗的轻量过渡效果</div>
          </div>
          <div className="setting-row__control">
            <Switch
              checked={prefs.transitions}
              label="界面过渡动画"
              onChange={(v) => apply({ transitions: v, reduceMotion: v ? prefs.reduceMotion : true })}
            />
          </div>
        </div>
        <div className="setting-row">
          <div className="setting-row__main">
            <div className="setting-row__name">减少动态效果</div>
            <div className="setting-row__desc">关闭所有动画与过渡，适合对动效敏感的用户</div>
          </div>
          <div className="setting-row__control">
            <Switch
              checked={prefs.reduceMotion}
              label="减少动态效果"
              onChange={(v) => apply({ reduceMotion: v })}
            />
          </div>
        </div>
      </div>

      <div className="setting-actions">
        <span className="setting-actions__hint">外观偏好自动保存并即时生效</span>
      </div>
    </div>
  );
}
