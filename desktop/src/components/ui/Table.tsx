import {
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
} from "react";
import { ChevronLeftIcon, ChevronRightIcon } from "./icons";

export interface Column<T> {
  key: string;
  title: ReactNode;
  width?: number;
  sortable?: boolean;
  align?: "left" | "center" | "right";
  render?: (row: T, index: number) => ReactNode;
}

interface TableProps<T> {
  columns: Column<T>[];
  data: T[];
  rowKey: (row: T) => string;
  selectable?: boolean;
  selectedKeys?: string[];
  onSelectionChange?: (keys: string[]) => void;
  onRowClick?: (row: T) => void;
  /** 传入则启用内置分页 */
  pageSize?: number;
  resizable?: boolean;
  emptyTitle?: string;
  emptyDesc?: string;
}

type SortOrder = "asc" | "desc" | null;

/**
 * 企业级数据表格：排序、多选、内置分页、列宽拖拽、横向滚动、空状态。
 * 数据量大时由调用方换服务端分页（pageSize 不传即可）。
 */
export function Table<T>({
  columns,
  data,
  rowKey,
  selectable = false,
  selectedKeys = [],
  onSelectionChange,
  onRowClick,
  pageSize,
  resizable = false,
  emptyTitle = "暂无数据",
  emptyDesc = "当前筛选条件下没有匹配的记录",
}: TableProps<T>) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortOrder, setSortOrder] = useState<SortOrder>(null);
  const [page, setPage] = useState(1);
  const [widths, setWidths] = useState<Record<string, number>>({});
  const resizeRef = useRef<{ key: string; startX: number; startW: number } | null>(null);

  const sorted = useMemo(() => {
    if (!sortKey || !sortOrder) return data;
    const arr = [...data];
    arr.sort((a, b) => {
      const va = (a as Record<string, unknown>)[sortKey];
      const vb = (b as Record<string, unknown>)[sortKey];
      let cmp = 0;
      if (typeof va === "number" && typeof vb === "number") cmp = va - vb;
      else cmp = String(va ?? "").localeCompare(String(vb ?? ""), "zh-CN");
      return sortOrder === "asc" ? cmp : -cmp;
    });
    return arr;
  }, [data, sortKey, sortOrder]);

  const totalPages = pageSize ? Math.max(1, Math.ceil(sorted.length / pageSize)) : 1;
  const currentPage = Math.min(page, totalPages);
  const paged = pageSize
    ? sorted.slice((currentPage - 1) * pageSize, currentPage * pageSize)
    : sorted;
  const viewport = useRef<HTMLDivElement>(null);
  const firstKey = paged.length ? rowKey(paged[0]) : null;
  useLayoutEffect(() => {
    viewport.current?.scrollTo({ top: 0 });
  }, [currentPage, firstKey, sortKey, sortOrder]);

  const toggleSort = (key: string) => {
    if (sortKey !== key) {
      setSortKey(key);
      setSortOrder("asc");
    } else {
      setSortOrder(sortOrder === "asc" ? "desc" : sortOrder === "desc" ? null : "asc");
      if (sortOrder === "desc") setSortKey(null);
    }
  };

  const allChecked = paged.length > 0 && paged.every((r) => selectedKeys.includes(rowKey(r)));
  const toggleAll = () => {
    if (!onSelectionChange) return;
    const pageKeys = paged.map(rowKey);
    onSelectionChange(
      allChecked
        ? selectedKeys.filter((k) => !pageKeys.includes(k))
        : Array.from(new Set([...selectedKeys, ...pageKeys]))
    );
  };
  const toggleOne = (key: string) => {
    if (!onSelectionChange) return;
    onSelectionChange(
      selectedKeys.includes(key)
        ? selectedKeys.filter((k) => k !== key)
        : [...selectedKeys, key]
    );
  };

  const startResize = (e: ReactMouseEvent, key: string, currentW: number) => {
    e.preventDefault();
    e.stopPropagation();
    resizeRef.current = { key, startX: e.clientX, startW: currentW };
    const onMove = (ev: MouseEvent) => {
      const r = resizeRef.current;
      if (!r) return;
      const w = Math.max(60, r.startW + ev.clientX - r.startX);
      setWidths((s) => ({ ...s, [r.key]: w }));
    };
    const onUp = () => {
      resizeRef.current = null;
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseup", onUp);
    };
    document.addEventListener("mousemove", onMove);
    document.addEventListener("mouseup", onUp);
  };

  const colWidth = (c: Column<T>) => widths[c.key] ?? c.width;

  return (
    <div className="table-wrap" ref={viewport} tabIndex={0}>
      <table className="table" style={{minWidth:columns.reduce((sum,c)=>sum+(colWidth(c)??112),selectable?36:0)}}>
        <colgroup>
          {selectable && <col style={{ width: 36 }} />}
          {columns.map((c) => (
            <col key={c.key} style={colWidth(c) ? { width: colWidth(c) } : undefined} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {selectable && (
              <th>
                <input
                  type="checkbox"
                  checked={allChecked}
                  onChange={toggleAll}
                  aria-label="全选本页"
                />
              </th>
            )}
            {columns.map((c) => (
              <th
                key={c.key}
                style={{ textAlign: c.align }}
                className={c.sortable ? "table__th--sortable" : ""}
                onClick={c.sortable ? () => toggleSort(c.key) : undefined}
              >
                <span className="table__th-inner">
                  {c.title}
                  {c.sortable && (
                    <span className="table__sort">
                      {sortKey === c.key && sortOrder === "asc" && "↑"}
                      {sortKey === c.key && sortOrder === "desc" && "↓"}
                      {(sortKey !== c.key || !sortOrder) && "↕"}
                    </span>
                  )}
                </span>
                {resizable && (
                  <span
                    className="table__resizer"
                    onMouseDown={(e) =>
                      startResize(e, c.key, colWidth(c) ?? e.currentTarget.closest("th")!.offsetWidth)
                    }
                  />
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {paged.map((row, i) => {
            const key = rowKey(row);
            return (
              <tr
                key={key}
                tabIndex={onRowClick?0:undefined}
                onKeyDown={event=>{if(onRowClick&&event.target===event.currentTarget&&event.key==='Enter')onRowClick(row)}}
                className={onRowClick ? "table__tr--clickable" : ""}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
              >
                {selectable && (
                  <td onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      checked={selectedKeys.includes(key)}
                      onChange={() => toggleOne(key)}
                      aria-label="选择行"
                    />
                  </td>
                )}
                {columns.map((c) => (
                  <td key={c.key} title={c.render?undefined:String((row as Record<string,unknown>)[c.key]??"—")} style={{ textAlign: c.align }}>
                    {c.render ? c.render(row, i) : String((row as Record<string, unknown>)[c.key] ?? "—")}
                  </td>
                ))}
              </tr>
            );
          })}
          {paged.length === 0 && (
            <tr>
              <td colSpan={columns.length + (selectable ? 1 : 0)}>
                <div className="empty">
                  <div className="empty__title">{emptyTitle}</div>
                  <div className="empty__desc">{emptyDesc}</div>
                </div>
              </td>
            </tr>
          )}
        </tbody>
      </table>
      {pageSize && sorted.length > 0 && (
        <div className="pager">
          <span className="pager__info">
            共 {sorted.length} 条 · 第 {currentPage}/{totalPages} 页
          </span>
          <button
            className="btn btn--icon"
            disabled={currentPage <= 1}
            onClick={() => setPage(currentPage - 1)}
            aria-label="上一页"
          >
            <ChevronLeftIcon size={14} />
          </button>
          <button
            className="btn btn--icon"
            disabled={currentPage >= totalPages}
            onClick={() => setPage(currentPage + 1)}
            aria-label="下一页"
          >
            <ChevronRightIcon size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
