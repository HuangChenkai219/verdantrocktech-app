import { Component, type ReactNode } from "react";
import { WindowControls } from "./WindowControls";

export class ShellBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { console.error("D1_RENDER_FAILED"); }
  render() {
    if (this.state.failed) return <div role="alert" style={{ padding: 48 }}>
      <WindowControls standalone/>
      <h1>页面暂时无法打开</h1><p>诊断代码：D1_RENDER_FAILED。可重新加载，演示业务不会提交到后台。</p>
      <button className="btn" onClick={() => location.reload()}>重新加载</button>
      <button className="btn" onClick={() => { location.hash = "/workbench"; location.reload(); }}>返回工作台</button>
    </div>;
    return this.props.children;
  }
}
