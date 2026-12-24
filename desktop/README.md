## Windows 日常入口与构建保留

使用 `desktop/scripts/launch-windows-dev.cmd` 启动。当前版本由 `config/windows_dev.json` 指定，回退清单在当前版本目录的 `previous-windows-dev.json`。更新必须先验证新包，并把上一个稳定版清单写入新包目录再切换。回退前检查目标 EXE 与 SHA256 一致。

Windows 每次更新后自动清理旧版。通常只保留已验证的当前版和清单指定的上一可回退版。过期的候选标记不再固定旧包。只在受管开发包目录内清理，保留正在验证的更高版本、运行中的程序及含未知文件的目录。校验失败先保留，不影响当前窗口和业务数据。 `desktop/scripts/windows.ps1 build` 成功后执行清理，统一启动器在正式选用的新程序窗口可见后再次执行，补清构建与切换之间产生的旧版。安全启动和候选预览不触发启动后清理。可在仓库根目录用 `.venv/Scripts/python.exe -I -B desktop/scripts/retain_windows_builds.py` 预览，加 `--apply` 执行。清理不触碰业务工作区。

下方各阶段命令和版本号用于追溯历史。已归档的旧程序不再作为日常入口。D13 隔离测试复用校验过的当前程序，仍单独准备隔离数据。

D10（2026-10-23）当前结论：**READY_PENDING_EXTERNAL_APPROVAL**。已完成有界 OSM 包接收/既有审批与 Worker/独立 ODbL 事务的本地技术准备，以及 Windows 待批准界面与历史查询验证；没有执行新的外部采集，没有真实新加坡 OSM 入库或生产授权。详见 [D10统一报告](../docs/acceptance/d-series/D10_ACCEPTANCE.md) 和 `docs/d10/SOURCE_LICENSE_REVIEW.md`。开发版使用 `desktop/scripts/launch-d10.ps1`，选择工作区 `9bb9baac-ea99-49d5-bf5a-73ed8f400d63`；保持旧工作区不变。

## D9 当前 Windows 开发入口

仓库根目录执行 `./desktop/scripts/launch-d9.ps1 -Role admin`，在管理器选择 `3078ca80-8476-4c1c-b822-41707f007c39`。独立开发EXE为 `desktop/artifacts/windows/verdantrock-desktop-d9.exe`。真实来源准备入口位于“线索采集 → 数据来源管理 → 真实多来源准备”，交叉核验在候选详情“去重记录”。地图未获准入时保持禁用/未知；不自动联网或签发权限。详见 [D9_ACCEPTANCE.md](../docs/acceptance/d-series/D9_ACCEPTANCE.md)。下方旧阶段操作保留历史含义。

## 最新开发版：D4 持久隔离工作区（2026-10-20）

[统一实施、证据、重要遗留及安全边界](../docs/acceptance/d-series/D4_ACCEPTANCE.md)。项目根目录运行：

```powershell
./desktop/scripts/launch-d4.ps1 -Role admin
```

打开 `artifacts/windows/verdantrock-desktop-d4.exe` 本机debug独立副本。管理器可创建/命名/查看/接纳/选择已有工作区；退出再启动不重建原资料，过期身份通过原fixture流程取得新合法会话，不复活旧token。默认researcher仍被CRM拒绝，只有明确主机开发角色与后端RBAC允许的操作可执行。后台Worker默认暂停；关闭窗口不停止服务，使用管理器“停止本工作区”仅停止所属进程。

恢复本次原D3资料选择 `1d1403b7-2124-4a9b-aa11-36dd11d47aaf`（绿磐持续开发资料 D4）。若只学习页面，模板演示入口不提供API身份。首次只提供缺管理身份的旧D1.3目录时显示不可用，不自动补建或迁移数据。

热更新沿用React/Vite与Tauri dev，先选择合法工作区，再运行：

```powershell
./desktop/scripts/launch-d4.ps1 -Dev -WorkspaceId 1d1403b7-2124-4a9b-aa11-36dd11d47aaf -Role admin
```

该宿主流程启动独立Python API并将受控配置传给现有 `windows.ps1 dev`。本轮主要原生验收来自嵌入前端资源的debug副本；未另做HMR完整原生取证。Cargo目标EXE有硬链接，不作为工作区选择器直接打开；正常选择器使用独立副本。构建仍为 `./desktop/scripts/windows.ps1 build`（debug/no-bundle），复制目标EXE到D4开发副本后使用。项目可安装 `.[desktop-dev]` 获得既有psutil范围；当前电脑已具备。

本轮未生成安装器、未启动真实外部采集，生产SSO及Release未授权。CRM原生CSV保存/取消缺证保留，不以其他文件保存成功替代。下面D3等启动方式属于历史单次fixture流程；长期使用优先上述D4管理器。

## 历史开发版：D3 材料研发（2026-10-19）

[统一实施验收](../docs/acceptance/d-series/D3_ACCEPTANCE.md)｜[重要遗留](../docs/acceptance/d-series/D3_OPEN_ISSUES.md)。项目根目录：

```powershell
./desktop/scripts/launch-d13.ps1 -Materials -Role admin
```

启动 `artifacts/windows/verdantrock-desktop-d3.exe`，仅创建隔离 `material.sqlite3`、API和离线fixture Worker。产品类别可扩展，研发记录及文件版本真实持久化；同一事务保存内容、历史、审计及回执。admin/researcher可写，readonly读及下载，sales拒绝。追加 `-Crm` 可在同一新隔离环境保留CRM。关闭窗口不停止后台，用输出的精确StopDirectory停止所属环境。

**此启动命令每次新建空副本，旧研发库不会被删除或自动迁移。** 同一有效会话内继续查看原数据时，复用已有运行API及输出目录：

```powershell
# $rdDirectory 填写首次启动输出的精确 data/test_tmp/d1_3_* 目录。
$env:VERDANTROCK_D13_CONFIG = Join-Path ($rdDirectory + '_admin') 'desktop-connection.json'
Start-Process -FilePath (Resolve-Path desktop/artifacts/windows/verdantrock-desktop-d3.exe).Path
```

默认researcher配置位于原目录，不加 `_admin`。身份到期后保持拒绝，不自动续签；已存数据保留，原库续期/恢复入口待DI-049。不要复制覆盖正式库或修改旧许可。Vite热更新沿用下方 `windows.ps1 dev`，使用上述可信配置和独立Python API；可单独执行 `python scripts/d1_3_desktop.py prepare --material-writes` / `serve --directory` 调试，无安装器需求。

真实工作区不回退Mock；原六页在明确“模板交互演示”模式独立保留。PDF/Office仅元数据预览；图片有界预览、复杂解析、全文搜索、删除/回滚、科研自动判定和审批发布的具体证据/延期见报告。D2 CSV专门原生证据仍保持未完整验证；研发PDF保存不能替代它。Release继续Deferred / Pending Owner Approval。

## 历史开发版：D2 CRM（2026-10-19）

[统一实施验收与证据范围](../docs/acceptance/d-series/D2_ACCEPTANCE.md)｜[限制及重要遗留](../docs/acceptance/d-series/D2_OPEN_ISSUES.md)。项目根目录执行：

```powershell
./desktop/scripts/launch-d13.ps1 -Crm -Role admin
```

创建独立crm.sqlite3、API与离线fixture Worker，启动 `artifacts/windows/verdantrock-desktop-d2.exe`。CRM默认为空，历史线索不自动转客户；admin可在国家范围管理，sales仅本人，readonly只读，researcher被服务端CRM拒绝。跟进/商机继承客户主档负责人。源转客户重新检查来源许可、字段权、独立Sales门禁；7历史候选保持阻断。原生文件保存及合格线索正向桌面关联仍缺完整证据，不能据实现代码宣称通过。未制作正式安装包；窗口关闭不停止共享后台，用输出精确StopDirectory停止本轮所属环境。React/Vite与独立Python开发方式沿用下文，`prepare --crm-writes`可独立装配，无Provider联网或生产迁移。以下保留历史命令语义。

## 最新开发版：D1.5（2026-10-18）

[统一验收](../docs/acceptance/d-series/D1_5_ACCEPTANCE.md)｜[遗留与许可边界](../docs/acceptance/d-series/D1_5_OPEN_ISSUES.md)。项目根目录：

```powershell
./desktop/scripts/launch-d13.ps1 -Experience -Role admin
```

使用 `artifacts/windows/verdantrock-desktop-d15.exe`（Windows未签名debug开发版本），自动创建独立副本/API/离线Worker。researcher是默认隔离角色，admin仅在副本装配；演示登录不授予API身份。普通Experience不注入合成地点或新关系许可；没有相应业务数据时显示真实空值/阻断。按输出的精确StopDirectory停止所属进程，窗口关闭不停止共享后台。原Vite/HMR及独立Python调试流程继续适用。测试结果和最终SHA见报告，未实施正式发行。以下阶段命令/结论保留历史语义。

## D1.4-C当前开发版本

[统一验收与证据边界](../docs/acceptance/d-series/D1_4C_ACCEPTANCE.md)。`./scripts/launch-d13.ps1 -ControlWrites -Role admin`创建独立副本并启动本机开发EXE；`admin2`仅为第二管理员fixture，默认不会批准任何申请。C3精确离线协议；真实Provider与生产授权未开放。

# 绿磐科技 D1 桌面开发版

## 当前版本：D1.4-C1 隔离配置管理（2026-10-18）

七类Typed配置草稿的新增、编辑、保存后读取、版本冲突、权限拒绝、批量及历史/激活状态已通过Windows开发EXE验收。项目根目录执行：

```powershell
./desktop/scripts/launch-d13.ps1 -ConfigurationWrites -Role admin
```

启动新隔离API/fixture Worker/管理库与 `artifacts/windows/verdantrock-desktop-d14c1.exe`，admin是明确的隔离开发身份；省略Role时默认researcher，配置页真实403。模板演示进入不授予API身份。C1显式保留A/B开发接线，但不开放任务、授权、发布或员工写操作。关闭窗口不停止共享后台，使用输出的精确StopDirectory只清理本轮进程。

配置记录UUID由服务器生成，地区来自已保存草稿，非官方目录；保存及草稿enabled不发布、不激活、不改变Worker。源码热更新沿用下文流程，prepare显式加 `--configuration-writes --review-writes --export-writes`，选用其admin配置路径（目录名加 `_admin`）。结果未知时仅查询原key回执，不清pending或盲目重发。

见 [实施](../docs/acceptance/d-series/D1_4C1_IMPLEMENTATION.md)、[Windows验收](../docs/acceptance/d-series/D1_4C1_ACCEPTANCE.md)、[已接通/未接通API清单](../docs/acceptance/d-series/D1_4C1_API_COVERAGE.md)、[功能矩阵](../docs/acceptance/platform/generated/FEATURE_MATRIX.md)。C2/C3未启动，Release仍Deferred / Pending Owner Approval。以下B/A/D1.3段落保留各自历史范围。

## 当前版本：D1.4-B 隔离合规导出（2026-10-18）

Review申请、本人历史/审计、操作回执、原生用户主动保存及取消已通过Windows隔离验收。项目根目录执行：

```powershell
./desktop/scripts/launch-d13.ps1 -ExportWrites
```

入口创建新的隔离API/Worker/管理库，打开 `artifacts/windows/verdantrock-desktop-d14b.exe`；显式B模式同时保留A人工复核。默认researcher只可Review；`-Role sales`仅切换新隔离身份，7候选仍被真实Sales资格门禁拒绝。Mock登录仅演示，不是API身份。关闭桌面不停止共享后台，使用启动输出的精确 `-StopDirectory` 命令只停止本轮进程。

源码热更新沿用下文流程，prepare显式加 `--review-writes --export-writes`。配置及短时token不进入React或EXE；开发会话到期新建环境，不改旧授权。结果不确定时只查询原key回执，不清除pending/换key重发。保存仅新建用户所选本地CSV，不覆盖已有文件，断电/进程崩溃后的本地结果需人工核验。

见 [实施](../docs/acceptance/d-series/D1_4B_IMPLEMENTATION.md)、[Windows验收](../docs/acceptance/d-series/D1_4B_ACCEPTANCE.md)、[API覆盖](../docs/acceptance/d-series/D1_4B_API_COVERAGE.md)、[后续准备（未启动）](../docs/acceptance/d-series/D1_4C_READINESS.md)。功能目录与本机覆盖门禁已同步；生产身份/真实采集/销售准入仍未开放，Release仍Deferred / Pending Owner Approval。下方A/D1.3为各自历史范围。

## 当前版本：D1.4-A 隔离人工复核（2026-10-18）

已在真实Windows Tauri程序验收人工复核、撤销、审计与异常结果查询。项目根目录启动（创建全新隔离副本，默认researcher）：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File desktop/scripts/launch-d13.ps1 -ReviewWrites
```

复用D1.3启动器，交付EXE为 `artifacts/windows/verdantrock-desktop-d14a.exe`。Mock口令仅进入演示UI，API身份来自隔离宿主配置。关闭窗口不停止共享后台，使用输出的精确StopDirectory命令清理所属环境。`-ReviewWrites`只启用登记复核industry/production/factory；不启用销售、导出、计划调度或真实Provider。

需要源码热更新时，下面长期开发步骤的prepare命令显式加 `--review-writes`，再用该目录配置启动 `windows.ps1 dev`。未加开关仍保持D1.3只读，直接打开EXE且无可信配置会显示未连接。已经pending的未知操作只能查询结果，不可换key或清除标记重发。

见 [实施](../docs/acceptance/d-series/D1_4A_IMPLEMENTATION.md)、[验收/证据](../docs/acceptance/d-series/D1_4A_ACCEPTANCE.md)、[API与未接线范围](../docs/acceptance/d-series/D1_4A_API_COVERAGE.md)、[后续准备](../docs/acceptance/d-series/D1_4B_READINESS.md)。以下D1.3及D1.1/D1.2段落保留各自历史范围；D1.5 Release仍Deferred / Pending Owner Approval。

## Windows 长期开发约定

2026-10-18负责人决定：当前以这台Windows电脑持续开发/运行，D1.3隔离只读已验收，下一阶段D1.4，再逐步完善线索与其他模块。**D1.5正式打包和跨平台发行：Deferred / Pending Owner Approval**，移至Release、未取消；正式安装器/macOS实机/签名公证/更新/员工分发/最终发行兼容性不阻挡业务开发，恢复须负责人明确批准。本次只更新文档，未重新执行热更新、构建或端到端验收。

以下命令均从项目根目录执行。复用当前 `.venv`、desktop/node_modules及项目本地工具链；缺依赖时才在desktop中运行 `npm.cmd ci`，不覆盖正式数据。日常开发无需安装包。

1. 在终端A创建本轮隔离副本，记下输出目录（开发身份有有效期，到期新建环境，不修改旧授权）：

   ```powershell
   $d13DevDirectory = (.\.venv\Scripts\python.exe -B scripts/d1_3_desktop.py prepare | ConvertFrom-Json).directory
   $d13DevDirectory
   .\.venv\Scripts\python.exe -B scripts/d1_3_desktop.py serve --directory $d13DevDirectory
   ```

   `serve` 独立运行受控API/Worker，仅管理自己创建的开发子进程；日志在输出目录api.log/worker.log，适合独立调试Python。它保持D1.3 GET-only、fixture Worker和禁止真实联网边界；D1.4写入不得通过临时绕过中间件来启用。

2. 在终端B将下面占位符换成终端A的真实目录，启动Tauri/Vite开发模式。宿主继承可信配置，React/Vite负责前端热更新：

   ```powershell
   $env:VERDANTROCK_D13_CONFIG = Join-Path '<终端A输出的隔离目录>' 'desktop-connection.json'
   .\desktop\scripts\windows.ps1 dev
   ```

   配置/token不复制进源码、前端环境变量或包。退出开发窗口不停止后台；停止所属API/Worker在另一个终端执行：

   ```powershell
   .\.venv\Scripts\python.exe -B scripts/d1_3_desktop.py stop --directory '<终端A输出的隔离目录>'
   ```

3. 按改动执行必要检查和开发构建，无需每次全部重跑：

   ```powershell
   .\desktop\scripts\windows.ps1 test
   .\desktop\scripts\windows.ps1 rust-test
   npm.cmd --prefix desktop run build
   .\desktop\scripts\windows.ps1 build
   ```

   最后一条只构建 `--debug --no-bundle` 本机开发EXE，不生成正式安装器。已构建的最新版本可在配置环境变量的同一终端运行 ` .\desktop\scripts\windows.ps1 run`。原有 `launch-d13.ps1` 启动的是已冻结验收交付EXE，不会自动替换为最新源码构建。

Python按实际修改执行相关离线pytest，使用新的basetemp目录；不要对正式数据库跑演示。原生端到端脚本 `desktop/scripts/verify-d13.mjs` 仍依赖项目隔离环境清单、独立故障夹具和测试用Playwright路径，不能当无前置的一键生产健康检查，也不能用Mock替代实机证据。后续维护流程应复用这些断言，并为每轮保留独立证据；本次没有扩大为测试脚本重构。

模块沿用desktop/src的页面/共享组件/API Client/薄ViewModel，以及Python模块化服务/公开API；不从页面直读SQLite或另建权限/预算逻辑。共享契约先稳定，模块独立开发后逐步集成。Workbuddy导航、组件和设计系统继续复用，UI优化保留基线与差异证据。路径使用Path/平台API、用户数据与安装目录分离，只停止所属进程；macOS路径、WebView/权限及依赖继续记录未验证。

## 当前版本：D1.3 隔离API只读集成（2026-10-18）

在项目现有Python环境、Node与WebView2可用的本机，从项目根目录运行：

```powershell
.\desktop\scripts\launch-d13.ps1
```

该入口自动创建全新隔离数据副本，启动其拥有的localhost API和独立Worker，再打开 `artifacts/windows/verdantrock-desktop-d13.exe`。默认短时researcher只读接线；预算403为真实权限拒绝。需要查看隔离预算可显式用 `-Role admin`，该身份只属于新合成环境，不能当企业管理员。口令画面仅演示进入，不能决定API身份。

桌面关闭不停止共享后台。入口会打印本轮隔离目录和精确停止命令；`-StopDirectory <打印的目录>`只停止该环境拥有的子进程，不按端口杀未知进程。直接打开EXE而未提供可信运行配置时显示未连接，不自动连接正式服务或回退Mock。

真实接线是线索数据库、采集任务、运行日志的只读部分；其他页面和业务写操作仍Mock/未接入。详细范围见 `D1_3_API_COVERAGE.md`，验收见 `D1_3_ACCEPTANCE.md`。Python环境与开发身份不嵌入EXE。

---

以下为D1.1/D1.2交付记录，旧EXE保留。

范围：D1.1/D1.2，Tauri 2 + 原 Workbuddy React 18/TypeScript。全部五主导航、22业务页面保留。所有业务是隔离 Mock，未连接 Python、Worker、正式身份或数据库。

Windows 本机直接双击 `artifacts/windows/verdantrock-desktop-d1.exe`。需要已安装 WebView2；本机已实测。没有安装器、签名、更新或正式发布声明。输入演示昵称与任意演示口令进入；不要输入真实凭据。

从本目录执行（PowerShell）：

```powershell
npm.cmd ci
npm.cmd test
.\scripts\windows.ps1 build
.\scripts\windows.ps1 run
```

本机会自动复用项目 `.desktop-tools` 中的隔离 Rust/MSVC；其他机器需按 Tauri 官方要求安装 MSVC Rust、C++ Build Tools 和 WebView2。`npm.cmd run desktop:dev` 启动127.0.0.1:1420开发服务器；正常打开EXE不需要Vite服务器。macOS可在具备Xcode/Rust的实机运行 `npm run tauri -- build --no-bundle`，当前未实测。

诊断：React渲染失败显示 `D1_RENDER_FAILED`；静态入口未载入显示 `D1_UI_NOT_READY`；宿主启动错误显示消息框并写入系统临时目录 `verdantrock-d1-startup.log`。偏好仅保存在本机D1命名空间，窗口状态由官方插件保存；不储存密码、Bearer或业务数据。

验收与限制见 `D1_1_D1_2_ACCEPTANCE_REPORT.md`、`VISUAL_CHECKS.md` 与 `D1_3_READINESS.md`。

截图回归使用 Codex 已有 Playwright/pngjs（测试工具不随包）：设置环境变量 `CODEX_NODE_MODULES` 指向这些包所在的 node_modules，执行 `node scripts/verify.mjs native`。验证使用随机回环调试端口及独立WebView2资料目录；普通启动不启用这些参数。


## D5 当前开发入口

执行 `./desktop/scripts/launch-d5.ps1 -Role admin`（仓库根目录），复用原工作区管理器；EXE为 `desktop/artifacts/windows/verdantrock-desktop-d5.exe`。本轮仅隔离开发技术验收，完整范围、证据、未接线和延期见 [D5_ACCEPTANCE.md](../docs/acceptance/d-series/D5_ACCEPTANCE.md)。
