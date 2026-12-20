/** 仅供隔离工作区的数据源演示页使用。 */
export type SourceStatus = "ok" | "unconfigured" | "unavailable" | "error";

export interface DataSource {
  id: string;
  name: string;
  category: string;
  countries: string[];
  status: SourceStatus;
  lastRun: string;
  lastError?: string;
  quotaUsed?: number; // 0-100
  quotaNote?: string;
}

export const SOURCE_STATUS_TEXT: Record<SourceStatus, string> = {
  ok: "正常",
  unconfigured: "未配置",
  unavailable: "不可用",
  error: "异常",
};

/* ===== 数据源 ===== */
export const MOCK_SOURCES: DataSource[] = [
  { id: "SRC-001", name: "Google Places", category: "地图 POI", countries: ["新加坡", "马来西亚", "印度尼西亚", "泰国", "越南", "阿联酋", "澳大利亚", "菲律宾"], status: "ok", lastRun: "2026-10-15 02:35", quotaUsed: 82, quotaNote: "本月配额已用 82%，预计 5 天后触顶" },
  { id: "SRC-002", name: "Overture Maps", category: "开放地图数据", countries: ["全球"], status: "ok", lastRun: "2026-10-15 01:10", quotaUsed: 0 },
  { id: "SRC-003", name: "高德地图 Amap", category: "地图 POI", countries: ["中国"], status: "ok", lastRun: "2026-10-14 23:55", quotaUsed: 34 },
  { id: "SRC-004", name: "新加坡 ACRA", category: "企业登记", countries: ["新加坡"], status: "ok", lastRun: "2026-10-15 03:05" },
  { id: "SRC-005", name: "马来西亚 SSM 企业名录", category: "企业登记", countries: ["马来西亚"], status: "error", lastRun: "2026-10-14 02:40", lastError: "接口返回 403：API Key 已过期，需联系供应商续期" },
  { id: "SRC-006", name: "印尼 AHU 企业登记", category: "企业登记", countries: ["印度尼西亚"], status: "unconfigured", lastRun: "—" },
  { id: "SRC-007", name: "泰国 DBD 企业名录", category: "企业登记", countries: ["泰国"], status: "unavailable", lastRun: "2026-10-10 05:12", lastError: "目标站点维护中，官方公告预计 10-20 恢复" },
];
