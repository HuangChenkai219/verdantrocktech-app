# GIT-PARALLEL-DEV-MIGRATION 双模块并行开发环境迁移验收

2026-12-11（北京时间）。**Git 工作树迁移和隔离核验 PASS。** Codex 在原目录使用 `dev/lead-collection`。WorkBuddy 在指定的 `GitWorktrees` 内使用干净的 `dev/research-development` 工作树。两条分支从同一指定提交建立。授权和前置基线见 [准备阶段验收](GIT-PARALLEL-DEV-PREPARATION_ACCEPTANCE_REPORT.md)。

## 一、实际分支及目录

| 用途 | 实际绝对路径 | 分支 | HEAD |
| --- | --- | --- | --- |
| Codex 全球线索采集 | `D:\Thoma\Codex files\verdantrock-tech-app` | `dev/lead-collection` | `8c975e08563566ea1cca2be83e52034feecbec00` |
| WorkBuddy 实验研发 | `D:\Thoma\Codex files\GitWorktrees\verdantrock-tech-app\research-development` | `dev/research-development` | `8c975e08563566ea1cca2be83e52034feecbec00` |

`GitWorktrees` 是负责人指定的既有普通目录，位于原仓库的父目录，迁移时已核实中间及目标目录不存在。实际创建了必要的中间目录和研发检出目录。使用 Git Worktree 检出研发分支，先通过 Codex 工具的临时目录入口写入指定物理目录，再用 `git worktree repair` 确认登记为实际 D 盘绝对路径，随后移除该临时入口。最终 `git worktree list --porcelain` 只有上表两条记录。两个物理目录互不嵌套，Git 共享对象库和分支引用，工作树各有独立索引和 HEAD。研发检出路径已附加到当前 Codex 聊天便于定位，Codex 当前工作目录仍是原目录。 [Git Worktree 官方说明](https://git-scm.com/docs/git-worktree)

## 二、前置检查与文件保留

| 核验 | 切换前 | 切换后、归档前 | 最终 |
| --- | ---: | ---: | ---: |
| Codex 已暂存 | 0 | 0 | 0 |
| Codex 已跟踪未暂存 | 13 | 13 | 13 |
| Codex 未跟踪且未忽略 | 353 | 353 | 354 |
| WorkBuddy 状态条目 | 无工作树 | 0 | 0 |

- 前置核对本地 `main`、HEAD 和只读查询的远端 `main`，均为指定 SHA。两个目标分支原先不存在，Git 无未完成合并、重放或索引锁。Codex 聊天列表未见另一条同目录活动聊天；未检测到相关写入进程，原工作区状态及文件摘要的连续两次取样一致。
- 核对准备阶段恢复点 `.git-recovery/GIT-PARALLEL-DEV-PREPARATION-20261211-123446/` 的清单、备份、补丁及增量 bundle。清单所列 468 个原位资料／缓存摘要一致，`git bundle verify` 通过。
- 13 个已跟踪改动与 353 个未跟踪文件的路径、大小、SHA256 在切换后及研发检出后均逐一匹配。归档前的 13 个文件原字节另存于本机忽略目录 `.git-recovery/GIT-PARALLEL-DEV-MIGRATION-20261211/tracked-before-archive/`，本地 `manifest.json` 的 SHA256 为 `a449d60885246f9ed02cc6ee5c4bf14bd8b05f866768b1ccab954c4afa985911`。
- 最终新增的第 354 个未跟踪文件是本报告。现有交接、catalog、INDEX、`features.json` 及派生文档仅同步本次治理登记；既有任务结论及业务功能状态继续沿用。原 353 个未跟踪文件保持原字节，没有暂存、提交或清理。
- 研发工作树的 4,704 个已跟踪路径均来自固定提交，原目录的 353 个未跟踪文件均未进入研发工作树；原目录 13 个改动对应文件在研发侧使用提交中的版本。含忽略项的研发 Git 状态为空。未发现本机业务 SQLite、环境密钥、Owner/DPAPI 凭据文件或正式运行目录。仓库提交自带的 `config/windows_dev.json` 可见，内容来自固定提交，属于通用启动定义；无复制的活动工作区指针、EXE、Provider 凭据或 Worker 授权。
- 本轮没有提交、发布分支、推送、合并或改写历史。本地及远端 `main` 均保留指定 SHA，远端无两个新开发分支。

## 三、GitHub Desktop 核验

在已有 GitHub Desktop 3.6.11 窗口核验，**Worktree** 列表显示原目录对应 `dev/lead-collection`，研发目录对应 `dev/research-development`。选择研发视图后显示 **No local changes**，随后把视图切回原目录。随附 Git 也能列出两个绝对路径和分支。本次只切换界面视图，未触碰提交或发布操作。若后续窗口未即时刷新，可重新选择当前仓库再打开 **Worktree** 列表。 [GitHub Desktop Worktree 说明](https://docs.github.com/en/desktop/making-changes-in-a-branch/managing-worktrees-in-github-desktop)

## 四、运行隔离与后续边界

| 检查项 | 本次结果及下一阶段条件 |
| --- | --- |
| Python、前端及构建 | 研发侧没有原目录的 `.venv`、`node_modules`、构建或 EXE 产物。下一阶段在研发工作树独立准备依赖和构建目录。 |
| API 及前端开发端口 | 未分配或启动。下一阶段选择互不冲突的回环地址端口，并核对实际监听进程和 DEV_LOCAL 指向。 |
| 数据和本机工作区 | 研发侧没有原运行库、日志、导出和活动指针；使用现有 D3 隔离入口和合成测试数据库，在研发根目录维护各自的日志、导出及指针。 |
| DEV_LOCAL 启动和授权 | 保留所有原架构与通用启动定义。后续在启动前核对配置解析后的数据库、日志、EXE、端口与工作区绝对路径，使用 D3 合成模式，不移植 Owner、DPAPI、凭据或 Worker 授权。 |

绿磐科技业务应用、API、Worker 和 Scheduler 均未启动。依赖安装、业务回归、研发运行验收及 RD-00 尚未执行。

## 五、文档与交接

既有 Obsidian 项目主页、开发规则、开发路线、模块状态和运行交接已追加实际路径、分支、SHA、界面核验及运行隔离边界。准备阶段内容保留，五处与本报告互链。 [项目主页](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F00-%E9%A1%B9%E7%9B%AE%E7%AE%A1%E7%90%86%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%E4%B8%BB%E9%A1%B5) · [开发规则](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F00-%E9%A1%B9%E7%9B%AE%E7%AE%A1%E7%90%86%2F%E9%A1%B9%E7%9B%AE%E5%BC%80%E5%8F%91%E4%B8%8E%E6%95%B0%E6%8D%AE%E8%B4%A8%E9%87%8F%E8%A7%84%E5%88%99%202) · [开发路线](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F01-%E9%9C%80%E6%B1%82%E4%B8%8E%E8%A7%84%E5%88%92%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%E6%80%BB%E4%BD%93%E8%A7%84%E5%88%92%E4%B8%8E%E5%BC%80%E5%8F%91%E8%B7%AF%E7%BA%BF) · [模块状态](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F03-%E5%BC%80%E5%8F%91%E4%BB%BB%E5%8A%A1%E4%B8%8E%E5%86%B3%E7%AD%96%2F%E5%8A%9F%E8%83%BD%E6%A8%A1%E5%9D%97%E8%AE%BE%E8%AE%A1%E4%B8%8E%E5%BC%80%E5%8F%91%E7%8A%B6%E6%80%81) · [运行交接](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F05-%E7%89%88%E6%9C%AC%E4%B8%8E%E9%83%A8%E7%BD%B2%2F%E5%BD%93%E5%89%8D%E5%BC%80%E5%8F%91%E4%BA%A4%E6%8E%A5%E4%B8%8E%E8%BF%90%E8%A1%8C%E6%A3%80%E6%9F%A5%E7%82%B9)

仓库通过 [交接文档](../../HANDOVER.md)、[正式索引](../INDEX.md)及现有 `COVERAGE-GOVERNANCE` 追溯。归档、功能目录及派生资料一致性检查已通过。架构、业务代码和功能验收状态保持原有范围。

## 六、迁移后现状复核

本节为后续现场复核。上表和文件保留结论记录迁移当时的状态。

- 两个工作树仍登记在原来的 D 盘路径中，研发工作树使用独立索引，基础提交仍是 `8c975e08563566ea1cca2be83e52034feecbec00`。研发当前有 RD-00 规划及审阅文档，Git 状态显示 2 个已跟踪未暂存文件、9 个未跟踪文件、0 个已暂存文件。检查未发现研发侧有被忽略的本机运行文件或原目录迁移前的 353 个未跟踪文件。
- Codex 仍在原目录的 `dev/lead-collection`。迁移后该分支增加 3 个本地提交，当前 HEAD 为 `c39760b08f764998f7179482893e6b380992079b`。当前有 13 个已跟踪未暂存和 354 个未跟踪文件，暂存为 0。353 个迁移前的未跟踪文件逐一核对 SHA256 和大小一致。原 13 个已跟踪文件的归档前恢复副本也逐一匹配，现行版本中 11 个有迁移归档及后续治理更新。
- 实时只读核对远端 `main`，与本地 `main` 一致，均为指定基础提交。远端现在存在同样指向基础提交的 `dev/lead-collection`，未查到远端 `dev/research-development`。原报告的远端分支记录适用于迁移当时。
- GitHub Desktop 3.6.11 本次确认原目录正在显示 `dev/lead-collection`。两个工作树均可识别的历史界面证据见第三节和原本机迁移清单。Obsidian 五份原归档均可定位，已修正项目主页和运行交接两处开发规则笔记链接，以及本报告对应链接。
- 本次复核未切换分支、创建工作树、暂存、提交、推送或启动业务应用。研发当前文档属于既有工作，本次未改动研发目录。
