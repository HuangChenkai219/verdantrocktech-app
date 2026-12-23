# GIT-PARALLEL-DEV-PREPARATION 并行开发准备验收

2026-12-11（北京时间）。**准备阶段 PASS，正式迁移待负责人确认。** 已核对现有代码和验收、分辨未提交内容、建立并验证本机恢复副本、收窄忽略规则并同步既有 Obsidian 文档。

## 一、Git 快照与现有改动

| 指标 | 整理前 | 最终工作区 |
| --- | ---: | ---: |
| 当前分支／工作树 | `main`／原目录，1 个工作树 | 同左 |
| 本地 `main` | `8c975e08563566ea1cca2be83e52034feecbec00` | 同左 |
| 远端 `main`，实时只读查询 | `63cae6001bc729dcdd0384df847e565371cb103a` | `8c975e08563566ea1cca2be83e52034feecbec00` |
| 相对远端领先／落后 | 1／0 | 0／0 |
| 已暂存 | 0 | 0 |
| 已跟踪、未暂存 | 11 | 13 |
| 未跟踪、未忽略 | 468 | 353 |
| Git 状态条目合计 | 479 | 366 |

GitHub Desktop 此前显示 484。上表使用当时本机 `git status --porcelain=v1 -uall` 的逐路径结果。整理后保留原 352 个未跟踪证据，并新增本报告一份；根及桌面两份忽略文件产生 2 个已跟踪改动。核对 Git for Windows 2.55.0，仓库 `core.filemode=false`、`core.ignorecase=true`，系统 `core.autocrlf=true`，`main` 跟踪 `origin/main`。远端目标开发分支未查到，本地也未建立。本轮仅以只读命令查询远端。开始及一次中间查询返回 `63cae60`；最终检查期间远端已快进至 `8c975e0`，`origin/main` 的 reflog 记录 `update by push`，最终现场只读查询确认一致。本任务的命令未执行推送，推送者未核实。

| 整理前的类别 | 数量 | 处置及判断 |
| --- | ---: | --- |
| 已跟踪的登记、索引与交接 | 11 | 验收 catalog、INDEX、HANDOVER、功能登记源及 7 个派生文档。相对 HEAD，catalog 增补 12 个前序任务，无既有任务结论被替换；功能 ID 与后端、UI、接线、权限、生产和 E2E 状态未变。分别保留前序文件字节。 |
| `desktop/.tmp-formal-check/node-compile-cache/` | 116 | 仅含十六进制文件名的缓存，合计 1,394,520 字节；无已跟踪文件。桌面级 `/.tmp-formal-check/` 只忽略这个本地检查目录。物理文件原位保留。 |
| 旧 OSS 工作目录的原始证据 | 323 | 原始输出、网页正文和机器记录，保留原位与摘要。迁移时逐项核对原报告引用和可提交范围。 |
| 正式验收目录的未跟踪证据 | 29 | D22／原生构建、全球线索和 OSS 等原始日志、截图及机器证据。保留原位与摘要，按原任务的证据要求审查。 |
| 未提交业务源码、迁移、正式发布包 | 0 | 当前可见改动中无此类文件。额外本地提交属于线索归属的离线验收。 |

## 二、本机恢复与敏感资料

初次尝试创建用户 AppData 恢复目录因本机权限失败，改用仓库根目录下独立忽略的 `/.git-recovery/`。实际恢复点为 `.git-recovery/GIT-PARALLEL-DEV-PREPARATION-20261211-123446/`。其中 `files/` 保存 11 个前序改动及两份原始忽略文件的逐字节副本，`unstaged.patch` 只覆盖 11 个前序改动；使用载入原 HEAD 的临时 Git 索引验证 `git apply --cached --check`。增量 `local-ahead.bundle` 保存领先的一个提交，`git bundle verify` 通过，先决提交为上述 `63cae60`。`manifest.json` 保存副本以及原 468 个未跟踪文件的路径、大小和 SHA256；原始日志、截图、缓存继续留在原位。清单 SHA256 为 `a2792fbf1725892552e613e12f0b8d5d83f02f2ed5f35e20423d1ebf4e2662ba`。恢复时先将副本与当前版本比对，向需要恢复的目标逐文件应用，保留恢复点之后新增的治理内容。恢复目录仅限本机使用。

按文件名检查 4,704 个已跟踪路径，未发现环境密钥文件、数据库、原生安装包或已被忽略但仍跟踪的文件。高置信凭据格式抽查覆盖 4,492 个已跟踪文本文件，唯一候选位于测试夹具；对 11 个原始改动、领先提交及 347 个未跟踪文本证据的同类扫描无命中。二进制、截图、未知凭据形式及全部 Git 历史未纳入内容扫描。旧日志、签名 URL、真实数据和审批记录在任何后续暂存之前仍按字段和用途核验，不批量纳入。未读取本机 `.env` 或业务 SQLite 内容，也未复制这些文件。

## 三、共同稳定基线和未完成事项

**WorkBuddy 推荐从 `8c975e08563566ea1cca2be83e52034feecbec00` 创建工作树。** 这是最终实时核验的远端 `main`，含已完成离线验收的线索归属提交。它的直接父提交 `63cae60` 是审计开始时的远端基线。对两提交逐对象核对，桌面共享导航、材料研发布局与 Rust 桥、材料 API 路由、D3 OpenAPI、统一 API 装配、Windows DEV_LOCAL 入口及配置等锚点内容一致。前序 [D3 验收](../d-series/D3_ACCEPTANCE.md) 已验证五主导航、22 路由、六个研发页面及 Windows 开发版材料研发核心隔离闭环；[Windows 原生包验收](OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE_ACCEPTANCE_REPORT.md) 提供统一宿主和本机入口的历史依据。共同基线已包含必要桌面及研发代码，无需先提交本机缓存、产物或未跟踪证据才能从该提交开始。远端未含本机待提交的前序登记更新。共享治理合入时单独提交审阅过的 catalog、交接、功能登记与派生文档，以恢复干净工作树上的登记一致性。工作树仍需各自有可信的开发依赖和运行配置；其他目录中被忽略的本机依赖、运行配置和二进制不会随分支复制。

`8c975e0` 相对父提交只增加网页声明归属代码、合成回归和验收证据，适用范围为离线。最终两条开发线可从相同的已提交基线起步。未提交的采集登记和证据仍留在 Codex 的原工作目录。真实归属质量和原生运行未测，BA Contracts 资料权利仍受阻。研发的试验计算和报告导出、复杂资料预览、项目级权限、成果审批等继续沿用 [D3 遗留项](../d-series/D3_OPEN_ISSUES.md)。正式发布继续按既有审批。此次未重复启动、构建、运行原生或业务测试。

## 四、已确认的治理与待批准的迁移计划

**已确认。** Codex 管理全球线索采集，WorkBuddy 管理实验研发；同一仓库、各自分支和独立工作目录，`main` 接收通过阶段验收及集成验证的稳定成果。公共组件、全局导航、共享 API、员工权限、迁移、全局配置和架构由统一维护方审阅；跨模块仅复用现有公共契约和经过协调的共享能力。原 WorkBuddy 模板仅供只读参考。按业务阶段验收，先复用已有或成熟方案。统一后台和唯一业务权威与本地测试隔离分别适用。 [现行架构基线](../../architecture/ARCHITECTURE_BASELINE.md) · [Windows 运行政策](../../development/WINDOWS_DEVELOPMENT_POLICY.md)

**以下步骤待批准，本轮均未执行。**

1. 先在原工作目录核对恢复点、`git status`、实际分支、两端 SHA 和活动任务状态；按有效管理流程维持原采集环境。GitHub Desktop 的 **Changes** 对照 13 个修改及 1 份报告；其余 352 个证据保持未选中。用 **History** 识别 `8c975e0` 和父提交 `63cae60`。远端状态若已变化，先重新核对祖先关系与基线。
2. 在原目录从 `8c975e0` 建 `dev/lead-collection`。GitHub Desktop 选择 **Current Branch → New Branch**，名称填写 `dev/lead-collection`，起点选当前本地 `main` 并核对 SHA。若弹出改动归属提示，选择 **Bring my changes to dev/lead-collection**。切换后核对未提交清单和恢复点，前序登记、准备报告及忽略规则可分别审阅；研发线不得继承这些未提交内容。
3. 从固定 `8c975e08563566ea1cca2be83e52034feecbec00` 创建尚未签出的 `dev/research-development`，例如在原仓库终端运行 `git branch dev/research-development 8c975e08563566ea1cca2be83e52034feecbec00`。支持 Worktree 的 GitHub Desktop 可用 **Repository → New Worktree**，明确选已有的 `dev/research-development`，检查显示的完整路径。若版本不支持该菜单，或自动路径不符合隔离要求，使用 `git worktree add "C:/Users/Thoma/.codex/worktrees/research-development/verdantrock-tech-app" dev/research-development`，再从 GitHub Desktop 核对或添加该目录。整个过程都在负责人确认后执行。WorkBuddy 接手前用 `git -C "<研发目录>" rev-parse HEAD` 和 `git -C "<研发目录>" status --short --branch` 核验固定 SHA 和干净工作树。 [GitHub Desktop 分支操作](https://docs.github.com/en/desktop/making-changes-in-a-branch/managing-branches-in-github-desktop?platform=windows) · [GitHub Desktop Worktree 操作](https://docs.github.com/en/desktop/making-changes-in-a-branch/managing-worktrees-in-github-desktop)
4. 研发工作树使用独立的 `.venv`、前端依赖及构建目录、应用测试工作区、数据库、日志、导出和本地服务端口。先用现有 D3 隔离入口和合成资料，核对 API 仅监听回环地址并正确连接研发测试库。前端开发端口也需与 Codex 区分。现有 DEV_LOCAL 启动器按仓库根目录查找本机工作区指针和 EXE，新工作树须核对空指针／隔离配置、实际监听和数据库绝对路径后才启动，不复制现用 Owner、DPAPI、真实数据库、Provider 凭据或 Worker 授权。共用 Git 对象和引用不代表共用本机运行配置。
5. 两端 `main` 已同步于 `8c975e0`，保留现有历史。以后先审阅待集成提交、共享文档和批次边界，通过影响范围内的集成检查再按批准方式快进或合并。GitHub Desktop 的 **Publish branch / Push origin** 按单独授权操作。共用文件的合并与冲突处理由统一维护方负责。

## 五、归档与核验

Obsidian 在既有项目主页、开发与数据质量规则、总体规划与开发路线、功能模块设计与开发状态、当前开发交接与运行检查点中追加本次决策、拟迁移方案或实际状态。新段落互链并指向本报告，历史记录保持完整。 [项目主页](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F00-%E9%A1%B9%E7%9B%AE%E7%AE%A1%E7%90%86%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%E4%B8%BB%E9%A1%B5) · [开发规则](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F00-%E9%A1%B9%E7%9B%AE%E7%AE%A1%E7%90%86%2F%E9%A1%B9%E7%9B%AE%E5%BC%80%E5%8F%91%E4%B8%8E%E6%95%B0%E6%8D%AE%E8%B4%A8%E9%87%8F%E8%A7%84%E5%88%99) · [开发路线](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F01-%E9%9C%80%E6%B1%82%E4%B8%8E%E8%A7%84%E5%88%92%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%E6%80%BB%E4%BD%93%E8%A7%84%E5%88%92%E4%B8%8E%E5%BC%80%E5%8F%91%E8%B7%AF%E7%BA%BF) · [模块状态](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F03-%E5%BC%80%E5%8F%91%E4%BB%BB%E5%8A%A1%E4%B8%8E%E5%86%B3%E7%AD%96%2F%E5%8A%9F%E8%83%BD%E6%A8%A1%E5%9D%97%E8%AE%BE%E8%AE%A1%E4%B8%8E%E5%BC%80%E5%8F%91%E7%8A%B6%E6%80%81) · [运行交接](obsidian://open?vault=%E4%B8%AA%E4%BA%BA%E7%9F%A5%E8%AF%86%E5%BA%93&file=%E8%BD%AF%E4%BB%B6%E9%A1%B9%E7%9B%AE%2F%E7%BB%BF%E7%A3%90%E7%A7%91%E6%8A%80%E8%BD%AF%E4%BB%B6%2F05-%E7%89%88%E6%9C%AC%E4%B8%8E%E9%83%A8%E7%BD%B2%2F%E5%BD%93%E5%89%8D%E5%BC%80%E5%8F%91%E4%BA%A4%E6%8E%A5%E4%B8%8E%E8%BF%90%E8%A1%8C%E6%A3%80%E6%9F%A5%E7%82%B9)

项目同步范围为两份忽略文件、本报告、[HANDOVER](../../HANDOVER.md)、[验收索引](../INDEX.md)及其 catalog、功能登记源与受影响的派生资料。`COVERAGE-GOVERNANCE` 只登记治理追溯，无业务状态晋级。验证以 Git 状态、只读远端查询、文件摘要、忽略规则、恢复校验、正式归档及功能目录一致性检查为准。本任务未切换或创建开发分支和工作树，未操作数据库、应用进程和正式发布。未暂存、未提交或推送本次工作。
