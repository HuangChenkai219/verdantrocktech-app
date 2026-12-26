# 单人开发与 Windows 运行政策

生效日：2026-11-09。适用于绿磐科技内部软件的 Windows 开发。正式发行仍待负责人批准。已接受的 ADR 及 `single_owner_governance.v1` 保持原适用范围。

## 运行模式与数据边界

| 模式 | 入口和身份 | 存储及授权 |
| --- | --- | --- |
| `DEV_LOCAL_NORMAL` | 双击 `desktop/scripts/launch-windows-dev.cmd` 或使用 `normal`。本机 API 复用绑定的 Windows Owner、管理会话和 Worker Authority。 | 已获来源权利、执行范围及预算内的手动采集和 Owner 显式启用的计划可重复运行。真实线索及 CRM 动作使用已装配本机库，检查去向权利、角色、业务准入与原回执。CRM 转换由负责人主动发起。 |
| `SAFE_START` | 同一启动器使用 `safe-start`，用于安全诊断。 | 关闭自动调度宿主，真实来源和写入按该启动模式的实际权限控制。 |
| 隔离合成测试 | 同一启动器使用 `worker-enabled`，专用测试可使用临时工作区。 | 原测试委托、合成数据和隔离队列。Mock 身份及证据限测试。 |
| 正式生产部署及发行 | 依已有独立批准和受控服务执行。 | 生产库、发布签名、部署与发行按单独授权。 |

启动器使用 `config/windows_dev.json` 的现有 `DEV_LOCAL` 工作区绑定。源数据进入批准的隔离接收区，正式线索及 CRM 的写入分别校验。历史工作区仍按原绑定及升级规则处理。

## Windows 启动与构建

桌面开发定位与环境说明见[桌面开发说明](../../desktop/README.md)。命令入口及在用参数见[命令行映射](../acceptance/platform/generated/CLI_MAP.md)，历史线索采集、来源试运行及操作手册由[正式验收索引](../acceptance/INDEX.md)导航。旧根 README 含历史 PowerShell 示例和旧入口说明，可在其产品化改版前的 Git 版本追溯。真实操作以当前本机策略、来源权利和已批准执行范围为准。

日常只使用一个 DEV_LOCAL 主窗口。系统设置 → 线索采集提供来源权利与执行范围审阅，原生确认由 Windows 提供。历史 `launch-d*.ps1` 等脚本用于追溯或专项隔离验收。活动 EXE 由现有配置的路径与 SHA256 决定。新版通过安全启动验证后切换，上一版及其配置快照作为回退依据。

Windows 每次更新后自动清理旧版。通常只保留已验证的当前版和清单指定的上一可回退版。过期的候选标记不再固定旧包。只在受管开发包目录内清理，保留正在验证的更高版本、运行中的程序及含未知文件的目录。校验失败先保留，不影响当前窗口和业务数据。 详见[桌面构建保留规则](../../desktop/README.md#windows-日常入口与构建保留)。

双击 `desktop/scripts/launch-windows-dev.cmd`。启动器验证项目 Python、开发 EXE 的 SHA256、所属工作区和监听进程，再检查本机 API、lead/Worker 契约和 DEV_LOCAL Owner 管理会话。可见桌面窗口出现后结束启动检查。最后一次启动记录位于 `data/test_tmp/windows-dev-launch.json`，所属 API 和 Worker 日志继续由原工作区管理器保存。关闭窗口后后台可复用。仅调试后台时运行 `./.venv/Scripts/python.exe -I -X utf8 scripts/windows_dev.py --prepare-only`。

正常模式仅在 Owner 已配置并取得执行授权时运行 ACRA 自动计划。后台运行和 Windows 登录启动由 Owner 明确启用。暂停、停止与未决请求恢复沿用原账本及任务围栏。正常启动不变更现有计划配置。

D24 合成配置继续使用原 Worker。日常启动器在原默认委托自然到期后为新合成任务续发同范围委托，外部请求及费用上限为零。手工撤销继续有效，已有任务保留原委托、运行和回执。关闭自动只阻止后续自动时隙；停止任务和查询旧运行从采集任务页进入。

日常启动器按 `config/windows_dev.json` 中的版本化路径及 SHA256 加载受管开发包的 `verdantrock-desktop.exe`。当前为 [线索自动维护修复](../acceptance/lead-collection/LEAD-REFRESH-01.1_ACCEPTANCE_REPORT.md) r80，直接回退版为 [r79](../product/LEAD_COLLECTION_DAILY_OPERATIONS.md#企业卡片与客户档案)。如需退回 r79，先暂停维护并核对未决回执，旧后台不支持新预约和过期后的增强身份校验。自动维护沿用正常后台，关闭窗口后可继续检查。完整退出或关机时停运，下一次正常启动核对未决请求后补查。安全启动不派发。长期档案库与企业主键、原工作区及本人身份绑定。版本清理只处理受管程序目录，不得对长期档案、恢复包或旧业务库执行统一限期清理。重建时沿用项目 Tauri `--debug --no-bundle`，在独立目录构建并完成原生验收后再更新开发包及摘要。[原生构建与启动验收](../acceptance/platform/OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE_ACCEPTANCE_REPORT.md)

D22 的 `RID 4096` 已追到工作区继承的 Low 文件标签。Explorer 即使是 Medium，低标签 Python 或 EXE 仍会以 Low 运行。`DEV_LOCAL` 允许原隔离上下文打开应用，因为该配置不装配真实 Owner。涉及真实身份的构建，应由本人在正常 Windows 用户上下文下，从已审阅源码和可信依赖在普通用户受保护位置构建。记录 EXE 摘要和完整性，按既有宿主契约处理绑定，再由本人验证凭据。普通用户构建位置须与 Low 可写的开发目录分离。仅当受信单个产物确实需要更正标签并通过变更审查时，才考虑最小范围变更。

## 单一管理员体验

DEV_LOCAL 首次启动先备份本地 Management 数据库，使用当前 Windows TokenUser 派生的工作区绑定登记 Owner，并沿用原 admin 的 UUID 和本地管理权限。后续启动校验相同 Windows 用户，复用或按原规则签发有期限的会话，并自动进入工作台。显式注销会撤销当前会话，保留退出状态直至关闭窗口并用日常入口重开。[首次登记验收](../acceptance/platform/OWNER-DEV-BOOTSTRAP_ACCEPTANCE_REPORT.md) · [原生验收](../acceptance/platform/OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE_ACCEPTANCE_REPORT.md)

D22 状态为 `LEGACY_RETIRED / READ_ONLY_ARCHIVE`。保留原目录、数据库、Host、EXE 和审计。旧入口提示使用 DEV_LOCAL，历史记录通过只读核验访问。开发工作区之间不建设跨工作区签发通道。Owner 身份、来源权利、具体执行授权、预算及实际执行分别验证。[GLOBAL-07 验收](../acceptance/global-leads/GLOBAL-LEADS-ACCELERATION-07_ACCEPTANCE_REPORT.md)

## 常设来源授权设计

以 ADR-0003、架构契约与现有授权账本为权威。新的真实常设授权沿用现有审批和 Worker 权限链，授予某个范围内的重复执行权。每项提案包含以下数据，审批前保持草案状态。

| 字段组 | 要求 |
| --- | --- |
| 来源和用途 | Provider、明确产品与数据集、可用端点、国家/地区、行业、用途、版本发现或锁定策略 |
| 权利证据 | 当前 RightsGrant 及审阅修订、外部法律或许可与合同引用、处理字段和持久化字段分别列出、保留期和署名要求、凭据或订阅验证引用 |
| 预算与节流 | 总调用量、每日及每次上限、费用上限、并发槽位、最小间隔、执行次数、必要的页数及字节上限 |
| 生命周期 | 有效起止、负责人及权限、作用域摘要、不可变修订、批准与撤销事件、权限/许可/端点/字段/版本变化后的复审条件 |

有效授权按原 Worker 运行 ID、授权修订和幂等键复用。每次外部调用前检查当前许可、授权状态和 RBAC，按原账本原子预留共享额度和并发。撤销、过期、超额或条件漂移停止受影响的外部执行。新增数据集、用途、查询方式、预算或字段按实际变化集中审阅。实际授权状态以签发记录与来源运行证据为准。

## 开发节奏

- 日常改动只执行受影响模块测试、相关构建及必要的启动或安全检查。覆盖状态只在实际能力、证据或检查映射变化时更新。
- 中型任务集中开发，统一更新唯一 `docs/coverage/features.json`，生成派生矩阵和一份简明摘要。
- 大阶段集中运行受影响集成验收，以真实状态、受保护资料完整性和对应证据写一份统一报告。未受影响且仍适用的历史验收可引用其范围。
- 非关键阻塞记录根因、影响和恢复条件，继续不受影响的工作。真实身份、来源许可、正式写入和数据完整性门禁按原契约验收。涉及已接受 ADR 或安全契约变更时，先列出差异、迁移步骤与影响，由负责人按原程序决定。
