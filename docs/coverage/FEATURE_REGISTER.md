# 绿磐科技软件功能总台账

盘点日期 2026-12-07（北京时间）。由 [唯一登记源 features.json](features.json) 生成。

计划功能 **164 项**，已完成 **15 项**，待完成 **149 项**，整体完成率 **9.1%**。

分母按现有稳定功能 ID 去重。一级、二级分类仅用于归组。归档参考项保留在文末并排除在分母外。完成率只计算在登记的适用场景内取得明确验收的功能。跨平台发行、真实来源范围和数据覆盖率分别记录。

Windows DEV_LOCAL 正常模式已核对适用范围 **3/27 项完成（11.1%）**。另有 124 项待逐项核定该模式的适用范围。隔离运行、生产及跨平台发行独立验收。新加坡真实业务结项参见 [正式验收报告](<../acceptance/oss/OSS-01.5.6-LIVE-R21_ACCEPTANCE_REPORT.md>)。

| 状态 | 数量 |
| --- | --- |
| `COMPLETED` 已完成 | 15 |
| `IMPLEMENTED` 已实现待验收 | 58 |
| `PARTIAL` 部分实现 | 68 |
| `BLOCKED` 阻塞 | 16 |
| `PLANNED` 已规划未实现 | 6 |
| `UNKNOWN` 待核实 | 1 |

## 一级模块进度

| 模块 | 计划 | 已完成 | 已实现待验收 | 部分实现 | 阻塞 | 已规划未实现 | 待核实 | 完成率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 工作台 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0.0% |
| 全球线索采集 | 71 | 8 | 18 | 37 | 6 | 1 | 1 | 11.3% |
| 客户管理 | 8 | 0 | 2 | 6 | 0 | 0 | 0 | 0.0% |
| 材料研发 | 9 | 0 | 2 | 6 | 1 | 0 | 0 | 0.0% |
| 系统设置 | 15 | 6 | 3 | 4 | 2 | 0 | 0 | 40.0% |
| 桌面客户端 | 7 | 0 | 4 | 1 | 2 | 0 | 0 | 0.0% |
| 后端与公共基础能力 | 23 | 0 | 16 | 5 | 1 | 1 | 0 | 0.0% |
| 数据治理与系统安全 | 30 | 1 | 13 | 8 | 4 | 4 | 0 | 3.3% |

## 已验收功能

| 功能 ID | 功能 | 验收范围 | 证据 |
| --- | --- | --- | --- |
| `LEAD-LIST` | 隔离候选列表、名称查询、分页 | Windows 新加坡已获准登记候选列表、检索及分页 | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>) |
| `LEAD-DETAIL` | 候选详情与真实空值 | Windows 新加坡受控 ACRA 候选详情及重开读回 | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>) |
| `LEAD-EVIDENCE` | 来源、证据、许可、blocked_fields | Windows 新加坡受控 ACRA 复核投影中的来源与证据 | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>) |
| `REVIEW-CONFIRM` | 确认独立维度 | Windows 隔离副本的行业维度确认、持久回读及审计 | [验收报告](<../acceptance/d-series/D1_4A_ACCEPTANCE.md>) |
| `REVIEW-REJECT` | 标记不符 | Windows 隔离副本标记不符、持久回读及撤销 | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>) |
| `REVIEW-DEFER` | 保留待核实 | Windows 隔离副本保留待核实、持久回读及撤销 | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>) |
| `REVIEW-UNDO` | 撤销后端允许的最近决定 | Windows 隔离副本撤销最近可撤销决定及审计引用回读 | [验收报告](<../acceptance/d-series/D1_4A_ACCEPTANCE.md>) |
| `REVIEW-RECEIPT` | 幂等回执、并发冲突与中断恢复 | Windows 隔离副本版本冲突、重复提交及提交后超时的原回执查询 | [验收报告](<../acceptance/d-series/D1_4A_ACCEPTANCE.md>) |
| `CONFIG-COUNTRY` | 国家 | Windows 隔离采集设置的国家草稿保存与读回 | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>) |
| `CONFIG-REGION` | 多层地区 | Windows 隔离采集设置的地区草稿保存与读回 | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>) |
| `CONFIG-INDUSTRY` | 行业优先级 | Windows 隔离采集设置的行业优先级草稿保存与读回 | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>) |
| `CONFIG-KEYWORD` | 多语言关键词与排除词 | Windows 隔离采集设置的多语言关键词及排除词草稿保存与读回 | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>) |
| `CONFIG-SEARCH_RULE` | 组合搜索规则 | Windows 隔离采集设置的组合搜索规则草稿保存与读回 | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>) |
| `CONFIG-PROVIDER` | Provider用途与优先级 | Windows 隔离采集设置的来源用途和优先级草稿保存与读回 | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>) |
| `EXPORT-REVIEW` | Review合规CSV申请 | Windows 隔离 ACRA Review CSV 合规申请与生成 | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>) |

## 重大阻塞与下一阶段优先事项

| 功能 ID | 状态 | 优先级 | 阻塞或下一步 |
| --- | --- | --- | --- |
| `AUTH-DECIDE` | IMPLEMENTED | P0 | 批准/撤销有原生证据；reject及根撤销元数据修复独立原生证据待补，底层故障测试通过。 长期要求：来源权利审批与员工常设执行授权独立校验，隔离双人审批不表示生产权限。 |
| `AUTH-PUBLISH` | IMPLEMENTED | P0 | publish/handoff/revoke有原生证据；reconcile正向故障收尾仅后端测试，真实生产发布和授权未开放。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：已保存、批准、发布、交接与实际生效分别呈现；保存不启动采集。 |
| `EXPORT-SALES` | PARTIAL | P0 | 已验证销售许可不足时拒绝。合资格正式销售数据的正向实际导出待交付。 |
| `IDENTITY-DEVELOPMENT` | IMPLEMENTED | P0 | B模式装配隔离管理库及短时fixture员工UUID会话；Mock登录不授予API身份，非生产SSO。 D4已实测原库恢复与过期/撤销后的新合法fixture会话；不更改原角色/国家/来源授权，HMR及生产身份不据此通过。 |
| `IDENTITY-LOGIN` | BLOCKED | P0 | 后端适配器能力存在；当前无正式员工身份配置；任意密码不允许作为真实身份 |
| `IDENTITY-OIDC` | BLOCKED | P0 | 隔离协议适配非正式已配置IdP；不得新建密码体系 |
| `IDENTITY-PASSWORD` | BLOCKED | P0 | 服务端无密码/MFA/邀请邮件契约，删除假成功及虚构员工资料；企业SSO另行审批，演示进入不授予API身份。 |
| `IDENTITY-WECOM` | BLOCKED | P0 | M3协议和安全边界已有，正式凭证/组织/回调/Windows业务登录未验收；本轮不接入 |
| `REVIEW-SALES` | BLOCKED | P0 | 历史候选不自动升级销售；登记review不能替代Sales资格及使用权；无桌面正式销售准入流程 |
| `WORKER-AUTHORITY` | IMPLEMENTED | P0 | 仅synthetic隔离授权；生产未开放。 D5已安装m2_fixture授权详情读取实测，安装/撤销未在本轮重测。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：集中常设授权内员工正常执行无需逐次负责人批准；当前synthetic StandingAuthorization及researcher无tasks_write不能冒充正式员工执行。须范围化授权衔接，不能普遍授admin或放宽fixture。 D18新增员工离线委托见COLLECT-STANDING-DELEGATION；旧来源权利审批/Worker绑定不由此放宽，生产依然未授权。 D26.2 只实现独立合成管理授权，未创建 Worker 执行引用或启用预算、真实传输；旧合成和历史实证保留。 D26.3 仅消费预算引用关联 D26.2 合成授权；未创建或启用任何真实 Worker 执行授权。 D26.4 合成发送入口绑定精确授权、Owner 决定、发布、请求哈希及预算；无真实执行引用，未变更 D22 地域和期限。 D26.5 执行引用及当前围栏阻断只读投影，默认 DEV_LOCAL 未装配常设执行。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.2：原Key恢复/回执绑定/受租约检查点补全已完成后端合成验收；本轮无Windows新原生证据、无真实来源或生产授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 |
| `WORKER-RUNTIME` | PARTIAL | P0 | 运行时由宿主装配。整机登录和无人值守恢复，以及多来源联合执行仍待真实验收。 |
| `ACRA-C-ISOLATED-REVIEW` | IMPLEMENTED | P1 | OSS-01.5.2.17 的首次回执保留次要 SSIC 拒绝。复测复用有效 RightsGrant，真实入库 3 条并确认 1 条原生 Owner 复核，重开后读回。覆盖限本次 ACRA C 定向执行及所验复核。 登记名称、获准产品提示与行业侧在分页前筛选。R11 真实候选筛选首段和尾页接口读回。 【r28】r25 登记审核历史、无理由禁用可见，写入未验 |
| `COLLECT-JOINT-SCHEDULE` | PLANNED | P1 | 先合并各来源的有限期执行、停启和跨日恢复，再验收联合实跑。 |
| `COLLECT-MANUAL-TARGET` | PARTIAL | P1 | D18已验证配置引用/原Worker多国家离线创建、回执、范围拒绝、状态与重启。当前只有fixture可执行；真实Provider优先级执行/净新增停止策略、真实重复/质量指标未验收，synthetic永不计真实净新增。 D24：DEV_LOCAL实际手动及受控自动均通过，真实净新增保持0。真实采集、生产权限及D25故障复验不在本轮。 D25 原生切换独立总开关和读取原对账状态，后台保留回执。关闭时手动入口保持可用；手动独立和漏时隙由定向测试验证。 D26.5 全局自动开关与手动入口各自独立，沿用原命令及回执。 【r28】r28 隔离一键 1 新增、1 补全，重复 2 已有；真实预览识别留存 |
| `COLLECT-STANDING-DELEGATION` | IMPLEMENTED | P1 | 当前为明确synthetic的离线委托；生产员工/真实来源常设RightsGrant不在此发放。原生签发与拒绝已验证，撤销/过期/并发/预算由后端定向测试，未独立原生逐分支取证。单人开发政策记录真实来源常设授权设计，未变更执行权限。 D24：短期零额度fixture委托实际可执行，真实来源遭拒。真实采集、生产权限及D25故障复验不在本轮。 OWNER-DEV-BOOTSTRAP：日常入口自然到期后续发SG/MY零网络fixture委托，不覆盖撤销或历史任务绑定；Owner通过现有API创建和控制合成任务的隔离回归通过。 关窗前后派发校验已加权威窗口/后台检查；真实多来源联合执行及登录恢复仍待验收。 已验证窗口关闭或授权变化时，刚持久化的子任务保留在队列，后续沿用原执行 ID。 |
| `CONFIG-EXECUTION_POLICY` | IMPLEMENTED | P1 | 旧模块页证据保留，D4新增设置页只读投影尚未取得本轮原生证据。保存配置不发布/激活/启动Worker；新设置入口只读当前执行策略批次。 长期要求：每日频率/具体多时段/时区、每次目标、每日请求/费用、自动暂停需完整编排；自动关闭不影响合法手动，草稿保存不启用。 D18引用原配置策略预算，任务时刻仍在原Worker权威；不存在设置页第二套执行开关。真实策略发布和生产授权不升级。 【r28】隔离每日计划草稿，未发布 |
| `CONFIG-RECEIPT` | IMPLEMENTED | P1 | 查无回执仍锁定，人工对账终态未接入；整进程崩溃组合未穷尽。 |
| `CONTROL-RECEIPT` | IMPLEMENTED | P1 | 超时及重复IPC原生通过；renderer reload/根撤销部分提交由针对性前后端测试覆盖，当前缺独立原生故障分支证据。 D1.5新增关系同actor/key回执；不确定结果先查回执。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 |
| `DESKTOP-LOGIN-STARTUP` | BLOCKED | P1 | 当前宿主低完整性，Windows 拒绝写入当前用户 Run 项。 |
| `EXPORT-DOWNLOAD` | IMPLEMENTED | P1 | 当前许可/有效期/内容摘要复验有后端回归；实际原生成功证据限本轮ACRA Review数据。 |
| `EXPORT-FILTERS` | IMPLEMENTED | P1 | 名称1条、地区不匹配0条、精确复核状态实测；正向地区/多国无样本。桥只开放ACRA，不承诺Overture/全部字段筛选。 |
| `EXPORT-HISTORY` | IMPLEMENTED | P1 | 作业有分页；审计/尝试明确仅本批。无跨100条历史原生样本，不宣称全集。 |
| `EXPORT-RECEIPT` | IMPLEMENTED | P1 | 提交后超时、并发、renderer重载已测；整原生进程中断的本地文件结果仍须人工对账，查无回执不自动重发。 |
| `EXPORT-SAVE` | IMPLEMENTED | P1 | 原生默认Documents保存/取消通过；自定义目录/中文名/磁盘满/写盘进程崩溃未完整实机验证。可能留下新建部分文件，无成功提示/无覆盖/未知结果不重试；macOS未验。 |
| `GOVERNANCE-SINGLE-OWNER` | PARTIAL | P1 | 保留现行 Owner 原生正向证据。历史 D22 首次注册、正式生产及其他平台独立验证。 |
| `LEAD-FOLLOWUP` | IMPLEMENTED | P1 | 原生表单已取得真实读取。隔离应用验证了跟进写入、非空分页及操作回执；真实原生写入与导出待验。 【r28】r28 隔离跟进记录保存、刷新后回读、条件检索通过，日期和历史分页未跑 |
| `LEAD-FORMAL-ADMISSION` | PARTIAL | P1 | 一个原真实准入继续有效，新规则批次须 Owner 确认，已通过隔离接线测试。真实合资格新增样本、无人值守规则与合法字段导出待验。 |
| `LEAD-FUSION` | PARTIAL | P1 | 自动追加限当前有效正式线索。第三方商业证据、候选自动重算及真实新增准入待验。 |
| `LEGACY-EXPORT` | PARTIAL | P1 | 旧results/export不是桌面管理导出闭环；不允许以旧CSV绕过Review/Sales新门禁 |
| `OVERTURE-FINITE-CAMPAIGN` | PARTIAL | P1 | 原有限期计划已在 203 次请求内完成，跨日执行和合法零命中回执可核验。仍待整机恢复及地图与企业跨来源关系实测。 |
| `RELATION-PROPOSE` | IMPLEMENTED | P1 | 原生验证现存fixture关系的申请审计，不代表新候选地点组合/真实关系或生产许可已验收；无既有许可引用保持阻断。 D9：复用原许可/证据/审核/撤销/幂等权威，D9 fixture及版本/撤权回归通过；没有真实SG跨来源关系正向原生证据，不提升既有状态。 |
| `RELATION-REVIEW` | IMPLEMENTED | P1 | confirm/undo/defer/提交后超时回执已原生验；reject已接但缺独立原生成功证据。仅fixture，不构成实际经营地点认定。 D9：复用原许可/证据/审核/撤销/幂等权威，D9 fixture及版本/撤权回归通过；没有真实SG跨来源关系正向原生证据，不提升既有状态。 |
| `SHELL-CONNECTION` | IMPLEMENTED | P1 | D4增加系统/工作区固定错误解释与system接线状态文案；历史断线/权限证据不代替D4新错误分支原生验收。 D4已实测原库恢复与过期/撤销后的新合法fixture会话；不更改原角色/国家/来源授权，HMR及生产身份不据此通过。 |
| `SOURCE-ACRA-CSV` | IMPLEMENTED | P1 | D20：指定新real_official_csv回执revision0、45802100字节及已登记SHA匹配；原Key完成回执和审计43核验，实际3条有效来源观察通过现有规则。投影内重复/冲突0，但2个UEN已在正式历史7条内，仅1个未见于本轮历史范围，不能称3家净新增。离线独立审核草稿绑定当前subject/双摘要/代码/配置及真实明细；服务器申请/批准0、seal0、Worker业务提交0。现有隔离目标空且尚无BusinessIngress元数据，原D18仍离线Registry，真实批准后才受控装配。D20没有新的原生业务读回，D19历史只读范围保留；生产未授权。 D21保留旧Subject和D20草稿，转Single Owner制度提议待确认。新CSV工厂只做synthetic原元数据/authority装配和重开，真实源拒绝。真实目标未初始化，新治理尚无实际身份/决定及UI，不能记为技术全就绪或真实闭环通过。 D22：确认制度后实现真实Owner登记/政策/分动作决定和原Worker闭合扩展，保留旧Subject/草稿及synthetic分类；实际身份/政策/批准尚未执行，真实seal/commit/原生新增回读仍0。 D24：DEV_LOCAL许可与工作区能力分离，真实接收关闭。真实采集、生产权限及D25故障复验不在本轮。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |
| `SOURCE-ACRA-DATASTORE-CAPTURE` | PARTIAL | P1 | D14单GET实际HTTP200/2527bytes/7records但schema失败、具体条件未知。D15离线兼容及诊断修复；D16只读核验原D15申请/URL/捕获代码SHA不变。本轮0新GET，未登记owner/network批准、窗口或意图，can_execute=false。D16专用seal技术不授予捕获或Worker权限；没有新原生验证。 长期要求不改变D16精确单GET试运行、独立Windows联网及处理门禁，不将未来日常模式追溯用于当前申请。 D17本轮只读预检与D16代码/原申请绑定一致；原宿主拒绝owner_approval_required。无新owner/network批准、窗口/意图/GET/真实投影/封存/Worker或Windows新数据证据，原业务/生产状态不升级。 本轮新增独立CSV协议，详见SOURCE-ACRA-CSV；D14具体失败仍未证实。fields[].type非业务描述兼容已修复；旧D15处理绑定因当前代码变化应拒绝，不更新历史批准。真实封存/提交仍0。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 P 精确核验已实际提交一条隔离登记观察，前置响应指纹、脱敏结构及账本已验证。规模化批次与业务去向独立验收。 |
| `SOURCE-ACRA-RECEPTION` | IMPLEMENTED | P1 | D16专用投影seal/独立当前审批/原事务回执/Worker及查询接口已通过synthetic技术验证，新增拒绝审计、代码/配置漂移与撤权串行保护。原capture_authority不变。尚无新真实投影或业务seal/commit，未取得D16原生新数据证据；原D12/D13native断言仅保留原历史synthetic范围。D14-PENDING-PROJECTION-SEAL父项待外部批准，技术子项已实现。 D17本轮只读预检与D16代码/原申请绑定一致；原宿主拒绝owner_approval_required。无新owner/network批准、窗口/意图/GET/真实投影/封存/Worker或Windows新数据证据，原业务/生产状态不升级。 本轮新增独立CSV协议，详见SOURCE-ACRA-CSV；D14具体失败仍未证实。fields[].type非业务描述兼容已修复；旧D15处理绑定因当前代码变化应拒绝，不更新历史批准。真实封存/提交仍0。 |
| `SOURCE-SG-OSM-CAPTURE` | BLOCKED | P1 | 旧单次端点链的历史超时继续保留。当前新加坡实际 OSM 场所来自已获准 PBF 受控接收路径，见 WORKER-OSM-PACKAGE。 |
| `SOURCE-SG-OSM-TRIAL` | IMPLEMENTED | P1 | D11故障回执UI、刷新与EXE/API重启已实测；未知网络阶段不能恢复，新SG样本/真实Worker事务仍未通过。 |
| `WORKER-CANCEL` | IMPLEMENTED | P1 | 仅等待检查点正向原生验收；在途取消约束沿用Worker。 长期要求：复用cancel验证停止后禁止新请求，在途/事务/未知结果真实收尾；现有检查点证据不泛化为全部真实在途场景。 D18任务级停止取消原子运行，实际状态与请求状态分离；unknown保持对账，不显示假完成。 D24：两个未完成运行取消并保留，父任务停止。真实采集、生产权限及D25故障复验不在本轮。 D25 在途停止和未知保持对账由定向测试覆盖；沿用历史原生操作证据。 D26.5.1 原生停止上层合成任务并在重开后回读；同一在途子运行停止未获本轮原生证据。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 【r28】r28 在安全检查点停止 BCA，未对在途请求执行取消 |
| `WORKER-CREATE` | IMPLEMENTED | P1 |  D5以真实可信地区和schema保存新暂停offline_fixture计划，零联网参数；不是Provider任务执行。 长期一键多国家/净新增目标独立任务缺口见COLLECT-MANUAL-TARGET；不把离线新建计划当真实员工一键采集。 D18一键任务按可信配置派生原子计划/运行，旧新建离线计划入口保留；不会将真实源选择偷偷替换fixture。 |
| `WORKER-EMERGENCY-STOP` | IMPLEMENTED | P1 | 原生隔离门禁变更与后端逐请求/新派发阻断、版本/审计/受限国家管理员拒绝已验证；不代表真实来源被开放。 D26.4 合成交接前重查紧急停止与权利，已交接请求按原用量对账。 D26.5 来源及全局急停保持独立，沿用原命令和 If-Match。 D26.5.1 原生完成全局及 fixture 来源急停和重新开放；停止期间本地 API 拒绝手动派发，自动时隙及其他来源仅有后端证据。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 |
| `WORKER-ENABLE` | PARTIAL | P1 | 已有单项启用。批量启用与适用真实多来源运行仍需交付。 |
| `WORKER-OSM-PACKAGE` | PARTIAL | P1 | 原 Owner 批量接收真实 PBF 投影，新增 2 条 ODbL 场所，独立库累计 2 份接收回执。联合 Worker 的 OSM 执行仍待验收。DEV-AUTHORIZATION-SIMPLIFICATION-01-IMPLEMENT 已验证 BBBike 常设委派和缓存复读，见 docs/HANDOVER.md。不代表正式准入或已验证联系方式。 |
| `WORKER-PAUSE` | PARTIAL | P1 | 已支持计划级单项暂停。批量暂停与适用真实运行尚待交付。 |
| `WORKER-RESUME` | IMPLEMENTED | P1 | unknown外部请求unsafe_resume原生拒绝；不提供强行解锁。 长期需求澄清：当前只支持符合条件的blocked/interrupted安全恢复，非普通运行暂停后继续；不得强制解锁未知请求。 D18普通暂停后继续为独立控制；旧等待/异常安全恢复规则保留，unknown不允许强制恢复。 D25 在原工作区验证 Worker 独立恢复；过期授权与配置冲突由定向测试拒绝，未知未重发。 【r28】r28 同进程恢复 BCA，未知请求不重发 |
| `WORKER-RETAINED-INGRESS` | IMPLEMENTED | P1 | 仅证明2条历史真实资料离线重放，7条适配经测试；无新来源采集、新版本正向或生产入库验收。Overture旧权利映射未完成。 D9：同一D8引擎在唯一新D9工作区真实历史ACRA两候选事务、原回执/重启通过，地图Worker未获准入，非新采集。 D12新接收能力另列SOURCE-ACRA-RECEPTION；不提升本项旧采集/真实新入库/生产状态。 D16新投影协议复用原入库；synthetic Worker及原回执恢复已测，当前审批撤权与目标提交串行验证完成。真实新来源/生产权限未提升，未重测无关retained业务。 长期要求：净新增只计真实允许且成功提交的有效候选；重复/旧记录/更新/未知/synthetic不计目标完成，不扩Sales或CRM资格。 D17本轮只读预检与D16代码/原申请绑定一致；原宿主拒绝owner_approval_required。无新owner/network批准、窗口/意图/GET/真实投影/封存/Worker或Windows新数据证据，原业务/生产状态不升级。 |
| `WORKER-RUN-PAUSE` | IMPLEMENTED | P1 | 原生离线暂停/继续及后端unknown/事务/撤权保护验证；真实HTTP在途正向未执行。状态为pausing/paused/needs_reconciliation分别展示，不能强行继续未知请求。 D24：暂停/继续实际保存同一运行与检查点状态。真实采集、生产权限及D25故障复验不在本轮。 D26.5.1 原生任务暂停与继续均有回执；原子运行届时已完成，在途控制保留未验证。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 【r28】r28 BCA 隔离窗口暂停、继续同一任务通过，未覆盖其他执行器 |
| `WORKER-TEST-INGRESS` | IMPLEMENTED | P1 | 真实Provider DTO及业务候选入库、跨来源法人证据未完成；异常提交恢复有后端证据，未把它标成全矩阵原生测试。 |
| `WORKER-TRIGGER` | IMPLEMENTED | P1 | 无真实Provider；暂停/许可/预算/未知请求门禁保留。 长期需求澄清：现有触发已有计划不等于醒目一键多国家采集及净新增目标；后者另记COLLECT-MANUAL-TARGET。 D18原生关闭自动后仍可手动开始；沿原Worker/同一预算及回执，不绕过D17研究或真实来源批准。 D26.4 合成手动任务使用同一围栏与账本，自动开关不影响手动。 |
| `WORKER-UPDATE` | IMPLEMENTED | P1 |  长期要求：目标/预算/国家/来源变更须现有权限、版本与授权范围验证，不能更新计划绕过执行审批。 D18闲置时刻变更同步更新spec/hash/派生synthetic授权；有在途/排队/暂停/未知运行时改变时刻409，只切自动不改在途定义。 D26.5.1 原生日常启动器的独立验收窗口已编辑合成计划，收到持久回执并核对修订。 |
| `WORKSPACE-DEVELOPMENT` | PARTIAL | P1 | 纯固定本机IPC，按现有目录wired须有HTTP的语义记partial/apis空，不伪挂HTTP或改gate。创建/接纳/命名/真实新窗口连接/恢复旧资料/所属停止已原生验证；无management旧目录、未知schema、跨机/备份/断电磁盘满、第二审批fixture与HMR完整原生仍未覆盖。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 D19增加阶段诊断和60/90/25秒有界预算，所有所属子进程清理及stop_incomplete真实反馈，孤儿归属阻断。原工作区恢复及最终EXE只读重启通过；历史超时精确卡点仍未知，不影响保留原证据。 D20只读核验实际D19 EXE hash、原manager nonce及同目录API/management/Worker绑定；D5为静态窗口标题，不是当前工作区名。未迁移，也未进行新的原生业务验收。 D24：日常启动器在原工作区重开，API run 保留。真实采集、生产权限及D25故障复验不在本轮。 D25 原日常启动器和工作区关闭后重开，保留所属 supervisor；组件退出仅由该 supervisor 有界恢复。电脑停机通过固定时钟验证。 D26.5 日常启动器验证重建开发产物与现有 DEV_LOCAL。 D26.5.1 经日常启动器显式参数启动独立合成验收窗口，并完成关闭重开；原日常进程和工作区保持。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 OWNER-DEV-BOOTSTRAP：实际DEV_LOCAL唯一Owner登记及旧EXE关窗重开复用已验证；更新后原生自动进入需重新打包。D22恢复状态保持原范围。 OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE：新 Debug EXE 已通过候选冷启动、关窗重开、显式注销和恢复；日常启动器已按专用路径与摘要打开工作台。D22 的恢复状态沿用原范围。 |
| `CONFIG-DELETE` | BLOCKED | P2 | M3 Typed API没有DELETE；不调用旧CLI旁路，不伪成功。 |
| `ENRICH-DISCOVER` | BLOCKED | P2 | 已只读核对正式线索和独立目录身份。样本站点的自动访问和字段留存依据仍未核实。 |
| `ENRICH-EXTRACT` | BLOCKED | P2 | 第三方站点实际适用权利、许可任务、原生复核和到期实际验收待完成。 |
| `ENRICH-PERMIT` | BLOCKED | P2 | 新增正式主体的隔离官网库尚未接通物理到期清理，原生签发保持关闭。 |
| `MATERIAL-EXPERIMENT-EXPORT` | BLOCKED | P2 | 试验PDF、批量报告导出无正式服务，真实工作区按钮明确未接线；原模板演示单独保留，无模拟业务成功。 |
| `NOTIFY-PREFS` | BLOCKED | P3 | ProfileWrite无通知偏好字段；邮件/企业微信/OS通知、频率、提示音和投递策略无契约，未接线且未启动投递。 长期要求：异常通知/自动暂停策略复用现有服务，未具备契约的通知项不得伪装保存；外部邮件/企业微信仍未开放。 |
| `RELEASE` | BLOCKED | P3 | 签名、发布批准、自动更新及 macOS 实机证据均未齐备。 |
| `SOURCE-CN` | BLOCKED | P3 | 高德/百度等仍是未来研究与合同准入，不属于已接通适配器；不得自动启用或产生费用。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |
| `WORKFLOW` | BLOCKED | P3 | 仅架构演进要求；无真实业务流程服务/UI，不允许任意用户脚本或自动开发邮件。 |

## 全量功能明细

### 工作台

#### 工作台

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `HOME-SUMMARY` | 真实跨模块KPI、待办与动态 | PARTIAL | P3 | 正常模式读回候选、正式线索及客户统计。研发等跨模块指标仍有缺口。 | partial / partial / partial | 实际候选7/客户1及研发统计读取、独立CRM403不影响研发、窗口布局已原生验证；待办/活动仅有界批次，研发两卡逐值/所有深链点击未独立取证。全量、多国、趋势、全局心跳未知；未跨模块合计。 R9 工作台与采集总览已原生读取真实汇总、账本及转换计数。未装配的跨候选明细、研发和通知维持独立状态。 【r28】r27 刷新见登记 4296、正式 68，r28 初次工作台出现超时，模块未定位 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `HOME-SUMMARY` | 真实跨模块KPI、待办与动态 | /workbench；/leads/overview | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 每个接口执行原域RBAC/国家及销售本人范围；CRM researcher403、研发sales403独立未知，actor/role/countries/generation变化清除旧快照。 | partial_historical_native | [experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[service.py](<../../src/verdantrock_crm/service.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、[owner_workbench.py](<../../src/verdantrock_leads/api/owner_workbench.py>)、`GET /v1/experience/summary`、`GET /v1/crm/stats`、`GET /v1/crm/followups`、`GET /v1/crm/opportunities`、`GET /v1/material/stats`、`GET /v1/material/plans`、`GET /v1/material/projects`、`GET /v1/notifications` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |

</details>

### 全球线索采集

#### 线索查询

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `LEAD-LIST` | 隔离候选列表、名称查询、分页 | COMPLETED | P2 | 已核准登记候选和相应证据可以原生读回。实际批量候选和完整分页另有后续证据。 | implemented / wired / wired | 真实ACRA默认查询保留；新增固定来源筛选及测试持久化标签，OSM字段受限；不代表真实多源业务新入库。 D8增量：历史真实ACRA受控重放2条原生查询/来源及原回执通过；不证明新联网或生产授权。 D10：封闭OSM许可包分支已实现；仅pending准备与历史查询有原生证据，真实源正向待批。原功能状态不提升。 【r28】r25 登记候选筛选、清空、前后页。r27 正式列表 30+30+8。旧来源组合未穷尽 |
| `LEAD-DETAIL` | 候选详情与真实空值 | COMPLETED | P2 | 已核准登记候选和相应证据可以原生读回。实际批量候选和完整分页另有后续证据。 | implemented / wired / wired | 测试存储详情与批次溯源已接线；测试主体/地点不是已确认的法人/工厂，真实来源字段边界保留。 D8增量：历史真实ACRA受控重放2条原生查询/来源及原回执通过；不证明新联网或生产授权。 【r28】r25 核对登记详情。r28 隔离正式资料和原电话回读 |
| `LEAD-EVIDENCE` | 来源、证据、许可、blocked_fields | COMPLETED | P2 | 已核准登记候选和相应证据可以原生读回。实际批量候选和完整分页另有后续证据。 | implemented / wired / wired | 原ACRA来源证据保留；测试来源声明不充当真实证据，不扩大用途或Sales准入。 D8增量：历史真实ACRA受控重放2条原生查询/来源及原回执通过；不证明新联网或生产授权。 【r28】r26 地图点位刷新。r28 隔离正式资料读回，旧证据分支待测 |
| `LEAD-RELATION-READ` | 关系建议与关系状态读取 | IMPLEMENTED | P2 | 已从实际新加坡登记与 OSM 获准证据读回确认关系。跨来源建议质量仍需更多实际样本。 | implemented / wired / wired | 只读取建议与关联；不等于确认同法人或可销售 D9：许可优先建议/冲突/合成标识/版本与撤权需重核；原生只证明真实ACRA无获准地图建议，正向确认仅隔离fixture，非真实交叉核验。 D10：封闭OSM许可包分支已实现；仅pending准备与历史查询有原生证据，真实源正向待批。原功能状态不提升。 OSS-01.3 合成投影下显示获准的分项排序与登记冲突，继续走原关系复核，真实准确率未评估。 |
| `LEAD-REVIEW-READ` | 登记复核历史与完整审计 | IMPLEMENTED | P2 | — | implemented / wired / wired |  D5补真实分页/过滤入口；原历史证据保留，新正向多页/全部游标分支未取得原生证据。 【r28】r25 读取复核历史。r28 接口过滤不可见引用并声明部分结果，未逐项操作 |
| `LEAD-PLACE-READ` | 关联地点数量与许可字段投影 | PARTIAL | P2 | 已读回实际地图地点。具体关系页多页、定位精度展示仍待验。 | implemented / partial / partial | 已补字段UI；缺真实SG地点业务原生证据，无地图底图；不依据注册国家推测工厂位置。 D5补关联地点分页；多页和地图显示不推导通过。 |
| `LEAD-ADVANCED-FILTER` | 多条件与服务端排序 | PARTIAL | P2 | — | implemented / partial / partial | 来源固定enum接线；许可投影在搜索/排序/数量之前，未开放任意过滤SQL或隐藏字段搜索。 【r28】SSIC 23951 匹配 11。隔离正式跟进状态与优先级筛选通过 |
| `LEAD-GLOBAL-REVIEWS` | 跨候选待复核汇总 | IMPLEMENTED | P2 | — | implemented / wired / wired | 当前批次含注册三维状态和关系记录，不把本页当所有待办；大样本跨页未原生穷尽。 【r28】r28 只读接口从 404 恢复至 200 partial，未验完整界面 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `LEAD-LIST` | 隔离候选列表、名称查询、分页 | /leads/database | Windows / SG | UNKNOWN / 现有统一 Windows 主窗口 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 新加坡已获准登记候选列表、检索及分页 | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、`GET /v1/leads` | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d8/e2e.json>) | 2026-12-07 |
| `LEAD-DETAIL` | 候选详情与真实空值 | /leads/database | Windows / SG | UNKNOWN / 现有统一 Windows 主窗口 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 新加坡受控 ACRA 候选详情及重开读回 | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、`GET /v1/leads/{id}` | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d8/e2e.json>) | 2026-12-07 |
| `LEAD-EVIDENCE` | 来源、证据、许可、blocked_fields | /leads/database | Windows / SG | UNKNOWN / 现有统一 Windows 主窗口 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 新加坡受控 ACRA 复核投影中的来源与证据 | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、`GET /v1/leads/{id}/evidence` | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d8/e2e.json>) | 2026-12-07 |
| `LEAD-RELATION-READ` | 关系建议与关系状态读取 | /leads/database | Windows / SG | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、[cross_source.py](<../../src/verdantrock_leads/lead_collection/cross_source.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、`GET /v1/leads/{id}/suggestions`、`GET /v1/relationships`、`GET /v1/experience/cross-source/{id}`、`GET /v1/lead-fusion/relationships/{candidate_id}/{place_id}`、`GET /v1/lead-fusion/relationships/{candidate_id}/{place_id}/operations/{id}`、`POST /v1/lead-fusion/relationships/{candidate_id}/{place_id}` | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d9/e2e.json>) | 2026-12-07 |
| `LEAD-REVIEW-READ` | 登记复核历史与完整审计 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、`GET /v1/reviews/registrations/{id}/history` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4a/e2e.json>) | 2026-12-07（盘点） |
| `LEAD-PLACE-READ` | 关联地点名称、地址、坐标按后台允许字段展示；底图未接。 | /leads/database | Windows / SG | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、`GET /v1/leads/{id}/places` | [验收报告](<../acceptance/d-series/D5_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4a/e2e.json>) | 2026-12-07 |
| `LEAD-ADVANCED-FILTER` | 多条件与服务端排序 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[contracts.py](<../../src/verdantrock_leads/api/contracts.py>)、`GET /v1/leads` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d7/e2e.json>) | 2026-12-07（盘点） |
| `LEAD-GLOBAL-REVIEWS` | 跨候选待复核汇总 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | historical_native | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、`GET /v1/reviews` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_5/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 人工复核

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `RELATION-DETAIL` | 关系详情与审计 | IMPLEMENTED | P2 | — | implemented / wired / wired | 只显示当前关系批次；正向样本为明确标识的隔离fixture地点/证据。 D5补真实分页/过滤入口；原历史证据保留，新正向多页/全部游标分支未取得原生证据。 D9：复用原许可/证据/审核/撤销/幂等权威，D9 fixture及版本/撤权回归通过；没有真实SG跨来源关系正向原生证据，不提升既有状态。 【r28】r28 只读列表返回 200 partial，未证明单项详情 |
| `RELATION-PROPOSE` | 提出有独立证据的企业地点关系 | IMPLEMENTED | P1 | — | implemented / wired / wired | 原生验证现存fixture关系的申请审计，不代表新候选地点组合/真实关系或生产许可已验收；无既有许可引用保持阻断。 D9：复用原许可/证据/审核/撤销/幂等权威，D9 fixture及版本/撤权回归通过；没有真实SG跨来源关系正向原生证据，不提升既有状态。 |
| `RELATION-REVIEW` | 关系确认、拒绝、暂缓与撤销 | IMPLEMENTED | P1 | — | implemented / wired / wired | confirm/undo/defer/提交后超时回执已原生验；reject已接但缺独立原生成功证据。仅fixture，不构成实际经营地点认定。 D9：复用原许可/证据/审核/撤销/幂等权威，D9 fixture及版本/撤权回归通过；没有真实SG跨来源关系正向原生证据，不提升既有状态。 |
| `REVIEW-CONFIRM` | 确认独立维度 | COMPLETED | P1 | — | implemented / wired / wired | — |
| `REVIEW-REJECT` | 标记不符 | COMPLETED | P1 | — | implemented / wired / wired | 本轮原生UI独立执行并撤销，隔离持久化/审计已核验；正式判断与销售资格未改变。 |
| `REVIEW-DEFER` | 保留待核实 | COMPLETED | P1 | — | implemented / wired / wired | 本轮原生UI独立执行并撤销，隔离持久化/审计已核验；正式判断与销售资格未改变。 |
| `REVIEW-UNDO` | 撤销后端允许的最近决定 | COMPLETED | P1 | — | implemented / wired / wired | — |
| `REVIEW-RECEIPT` | 幂等回执、并发冲突与中断恢复 | COMPLETED | P1 | — | implemented / wired / wired | — |
| `REVIEW-SALES` | 销售资格独立审批 | BLOCKED | P0 | — | partial / blocked / blocked | 历史候选不自动升级销售；登记review不能替代Sales资格及使用权；无桌面正式销售准入流程 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `RELATION-DETAIL` | 关系详情与审计 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [relationships.py](<../../src/verdantrock_leads/lead_collection/relationships.py>)、[cross_source.py](<../../src/verdantrock_leads/lead_collection/cross_source.py>)、`GET /v1/relationships/{id}`、`GET /v1/relationships/{id}/history` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_5/e2e.json>) | 2026-12-07（盘点） |
| `RELATION-PROPOSE` | 提出有独立证据的企业地点关系 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | review RBAC/国家/原字段权；服务端复用同地点现存许可及有效期，Key/If-Match/同actor回执，原事务审计，不签发新许可。仅隔离开发身份。 | partial_historical_native | [relationships.py](<../../src/verdantrock_leads/lead_collection/relationships.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[cross_source.py](<../../src/verdantrock_leads/lead_collection/cross_source.py>)、`POST /v1/experience/relationship-proposals`、`GET /v1/experience/relationship-operations/{operation_id}` | [验收报告](<../acceptance/d-series/D9_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_5/e2e.json>) | 2026-12-07（盘点） |
| `RELATION-REVIEW` | 关系确认、拒绝与撤销 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [relationships.py](<../../src/verdantrock_leads/lead_collection/relationships.py>)、[cross_source.py](<../../src/verdantrock_leads/lead_collection/cross_source.py>)、`POST /v1/reviews/relationships/{id}` | [验收报告](<../acceptance/d-series/D9_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_5/e2e.json>) | 2026-12-07（盘点） |
| `REVIEW-CONFIRM` | 确认独立维度 | /leads/database | Windows / SG | 依权限或条件启用 / 历史 Windows 隔离验收装配 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 隔离副本的行业维度确认、持久回读及审计 | [registration_review.py](<../../src/verdantrock_leads/lead_collection/registration_review.py>)、`POST /v1/reviews/registrations/{id}`、`GET /v1/reviews/registrations/{id}/capabilities` | [验收报告](<../acceptance/d-series/D1_4A_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4a/e2e.json>) | 2026-12-07 |
| `REVIEW-REJECT` | 标记不符 | /leads/database | Windows / SG | 依权限或条件启用 / 历史 Windows 隔离验收装配 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 隔离副本标记不符、持久回读及撤销 | [registration_review.py](<../../src/verdantrock_leads/lead_collection/registration_review.py>)、`POST /v1/reviews/registrations/{id}`、`GET /v1/reviews/registrations/{id}/capabilities` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/integrity.json>) | 2026-12-07 |
| `REVIEW-DEFER` | 保留待核实 | /leads/database | Windows / SG | 依权限或条件启用 / 历史 Windows 隔离验收装配 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 隔离副本保留待核实、持久回读及撤销 | [registration_review.py](<../../src/verdantrock_leads/lead_collection/registration_review.py>)、`POST /v1/reviews/registrations/{id}`、`GET /v1/reviews/registrations/{id}/capabilities` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/integrity.json>) | 2026-12-07 |
| `REVIEW-UNDO` | 撤销后端允许的最近决定 | /leads/database | Windows / SG | 依权限或条件启用 / 历史 Windows 隔离验收装配 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 隔离副本撤销最近可撤销决定及审计引用回读 | [registration_review.py](<../../src/verdantrock_leads/lead_collection/registration_review.py>)、`POST /v1/reviews/registrations/{id}`、`GET /v1/reviews/registrations/{id}/capabilities` | [验收报告](<../acceptance/d-series/D1_4A_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4a/e2e.json>) | 2026-12-07 |
| `REVIEW-RECEIPT` | 幂等回执、并发冲突与中断恢复 | /leads/database | Windows / SG | 依权限或条件启用 / 历史 Windows 隔离验收装配 | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | Windows 隔离副本版本冲突、重复提交及提交后超时的原回执查询 | [registration_review.py](<../../src/verdantrock_leads/lead_collection/registration_review.py>)、`GET /v1/reviews/registrations/{id}/operations/{operation_id}`、`POST /v1/reviews/registrations/{id}` | [验收报告](<../acceptance/d-series/D1_4A_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4a/e2e.json>) | 2026-12-07 |
| `REVIEW-SALES` | 销售资格独立审批 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[service.py](<../../src/verdantrock_leads/b2b_sources/acra/service.py>) | — | 2026-12-07（盘点） |

</details>

#### 地图

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `MAP-QUERY` | 独立地点查询与位置详情 | IMPLEMENTED | P2 | R19 真实读回 3 个 OSM、5 个 Overture 地点。当前无严格同址对，显示合并采用隔离回归。 | implemented / wired / wired | 显式国家已补，SG许可点/MY空结果/US403；bbox只在HTTP许可投影后筛选。大样本分页和真实底图仍未验。 D10：封闭OSM许可包分支已实现；仅pending准备与历史查询有原生证据，真实源正向待批。原功能状态不提升。 【r28】r26 地图查询、查看全区域通过，未穷尽筛选 |
| `MAP-DISPLAY` | 真实底图及地图服务 | PARTIAL | P2 | 实际新加坡道路、边界及获准地点已显示。新增两地点独立投影已核验。 | partial / partial / partial | 统一客户端重启后读回 3 个真实 OSM 场所。保留已有道路展示和署名。完整道路及真实企业关联仍未验收。 【r28】r26 本机坐标图和视野操作通过。未接入外部底图 |
| `MAP-SAMPLE-IMPORT` | 有manifest与许可的地点样本导入 | PARTIAL | P2 | — | implemented / missing / not_wired | 服务/CLI存在，公开HTTP未提供；不得把synthetic当真实SG样本；当前无有效桌面业务接线。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `MAP-QUERY` | 独立地点查询与位置详情 | /leads/database | Windows / SG | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[overture_bridge.py](<../../src/verdantrock_leads/lead_collection/overture_bridge.py>)、`GET /v1/map/places` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live/acceptance.json>) | 2026-12-07 |
| `MAP-DISPLAY` | 真实底图及地图服务 | /leads/database | Windows / SG | 依权限或条件启用 / R16 本机地图来源投影 | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | partial_historical_native | [app.py](<../../src/verdantrock_leads/api/app.py>)、[overture_bridge.py](<../../src/verdantrock_leads/lead_collection/overture_bridge.py>)、[sg_overture.py](<../../src/verdantrock_leads/lead_collection/sg_overture.py>)、`GET /v1/map/places`、`GET /v1/leads/{id}/places` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |
| `MAP-SAMPLE-IMPORT` | 有manifest与许可的地点样本导入 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [map_sample.py](<../../src/verdantrock_leads/lead_collection/map_sample.py>) | — | 2026-12-07（盘点） |

</details>

#### 数据源

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-ACRA` | ACRA目录发现、metadata/schema诊断 | PARTIAL | P2 | — | implemented / partial / partial | D5仅接可归属已有运行/配置诊断（SOURCE-DIAGNOSTICS）；在线发现、schema请求仍未接，不自动联网。 D11新观察尚缺capture-to-sealed Provider桥；不修改OfflineAcraTransport门禁，新请求/许可/生产待单独批准。 D12新接收能力另列SOURCE-ACRA-RECEPTION；不提升本项旧采集/真实新入库/生产状态。 新加坡 B 分片正式手动试点已提交零行回执，本次覆盖完整性未知。 ACRA 多行业及双侧精确组合经隔离调度验证，本轮暂无新增真实事务。 R9 已实际发出单分片九字段宽投影并验证按原账本计量。规模化完整性与全分片业务范围分别验收。 宽投影隔离验证修复目标侧语义与非目标侧筛查耦合，完整扫描计数守恒，历史精确试点回归修复。真实事务保持 4/27。 B 分片宽投影候选事务已接入原生集中审阅及隔离候选库，隔离环境验证正常、零候选和版本漂移；真实批次单列。 B 候选真实执行完整接收文件后遇到主 SSIC 类型错误，结算四次且无候选提交；v3 在文档化宽投影中隔离符合条件的行。 B 宽投影候选 v3 真实复测收到 HTTP 200 后读取超时，保留 1 条 UNKNOWN、无候选提交。仅后续宽投影文件读取空闲阈值调整为 45 秒，按隔离验证登记。 B 宽投影完成五次真实请求和前后版本核验，提交 574 条隔离候选并重启读回。源完整性未知。 27 个分片已登记，授权队列与已通过真实候选事务分开计量。A、C、D 原失败及账本保留。 |
| `ACRA-FILTERED` | ACRA有界过滤下载与版本校验 | PARTIAL | P2 | — | implemented / missing / not_wired | 独立授权、字段投影、大小上限及来源版本必须保留；当前无有效桌面业务接线。 |
| `ACRA-BATCH` | ACRA分批规划、执行与请求账本 | PARTIAL | P2 | R21 实机只读核对原队列、26 个签发子项的权利修订及 8 个回执。4,195 条隔离候选已对账，11 个待领取，8 个历史异常保留。 | implemented / wired / wired | 完成原队列其余分片及合法补采。下次额度窗口为北京时间 2026-12-08 08:00，下一分片 Q。数据覆盖仍为 UNKNOWN。 |
| `ACRA-VERSION` | ACRA固定版本绑定与变更复核 | PARTIAL | P2 | — | implemented / missing / not_wired | 版本绑定和执行前recheck没有有效桌面入口；当前无有效桌面业务接线。 |
| `SOURCE-OSM` | OSM在线搜索、端点与ODbL分库 | PARTIAL | P2 | — | implemented / missing / not_wired | D5接已存信息；在线搜索/端点测试仍未开放，ODbL不构成全字段HTTP许可。 D9：27条真实MY历史DTO适配，ODbL分区和HTTP/商业派生门禁保持；真实Worker未准入，非SG第二来源。 D10：封闭OSM许可包分支已实现；仅pending准备与历史查询有原生证据，真实源正向待批。原功能状态不提升。 2026-10-23首次获准真实尝试：35秒总体超时，发送/数量未知，无可用包及入库；本次授权已消耗，保持原有原生证据范围，不提升真实业务状态。 D11已消耗故障状态由独立TRIAL功能接线，本项采集UI及PBF桥/SG合法包仍未完成。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |
| `SOURCE-OSM-LOCAL` | 本地OSM抽取导入与备份 | PARTIAL | P2 | — | implemented / missing / not_wired | 不开放任意文件路径；无公共业务导入API；当前无有效桌面业务接线。 |
| `SOURCE-OVERTURE` | Overture文件适配与受控抽样 | PARTIAL | P2 | 同一实际资产全部 10 个行组已提交。获准地图投影可读回 5 个地点。 | implemented / partial / partial | 其他资产与许可证据仍需独立准入。 |
| `OVERTURE-ADMISSION` | Overture发行目录、STAC、metadata准入 | PARTIAL | P2 | — | implemented / missing / not_wired | 已验证原 Owner 范围内两处地点隔离提交和对账保护。后续读取须继续匹配资产、强 ETag、页脚、权限和已提交回执。 |
| `SOURCE-GOOGLE` | Google Places字段掩码、预算与外链 | PARTIAL | P2 | — | implemented / missing / not_wired | D5可归属历史费用只读见SOURCE-USAGE；无国家归属PlaceID不全局输出，不储存内容、不联网。 D9：IDs-only准备及字段硬上限检查完成；无新请求/凭据/正式额度或实时价格，实际采集未接线。 D11仅比较本地2026-10-09费用估计；未取得当前条款/报价、SG/key/保存权准入，不开放调用。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |
| `SOURCE-CATALOG` | 企业供应商能力、评分与连接预检 | PARTIAL | P2 | — | implemented / partial / partial | BCA 扩展首批实际新增 17 家，行业依据和数据时效仍需分层核实。 【r28】r27 数据源管理及首个来源诊断，未逐一检查全部来源 |
| `SOURCE-RELIABILITY` | 端点故障诊断与恢复建议 | UNKNOWN | P2 | — | implemented / missing / not_wired | 来源稳定性尚缺当前有界真实运行样本。保留原静态和历史证据口径。 |
| `SOURCE-USAGE` | Provider请求/费用账本及预算预览 | PARTIAL | P2 | — | implemented / partial / partial | 已有可归属尝试费用只读接通；原生OSM账本读取、ACRA未知及researcher 403已验。官方剩余额度/全局消费统计、ACRA protocol费用整合未接，未知不填零；与Worker镜像不相加。 长期要求：来源/员工/父子任务用量与真实费用口径明确，额度未知不展示无限可用。 D26.3 合成请求区分预留、交接、确认、未知、释放和费用，旧来源镜像不重复扣减，真实费用和生产验收仍未取得。 D26.4 合成发送意图、交接和原结果分开计量，真实历史归属未知；不将历史未知当零。 D26.5 治理分项与旧记录分别展示，合成估算不作真实费用。 D26.5.1 合成 Usage 1 的预留、发送意图、交接、未知事件在 Windows 可读，重开后可回读；不产生真实发送或费用。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.2：原Key恢复/回执绑定/受租约检查点补全已完成后端合成验收；本轮无Windows新原生证据、无真实来源或生产授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 【r28】r27 展开今日、累计和估算费用。r28 账本筛选隔离验证 |
| `SOURCE-COMMERCIAL` | 获合同授权的真实商业名录客户端 | PARTIAL | P3 | — | partial / mock / not_wired | 供应商目录、DTO、RightsGrant与offline示例已有；没有已授权商业客户端；购买API不等于长期存储/联系人/CRM使用许可。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |
| `SOURCE-CN` | 中国地图与登记来源能力核实 | BLOCKED | P3 | — | missing / missing / blocked | 高德/百度等仍是未来研究与合同准入，不属于已接通适配器；不得自动启用或产生费用。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |
| `SOURCE-DIAGNOSTICS` | 运行来源能力、许可阻断与Worker预算诊断 | IMPLEMENTED | P2 | — | implemented / wired / wired | 四来源配置与可归属历史已接；实时健康、来源版本/有效期、完整质量档案未知。新分页未取得多页原生证据，不将静态限额视为官方额度。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 D9：真实MY地图DTO适配通过；无当前业务/HTTP/Worker准入，数量和字段不通过此API泄露。准备提案can_execute=false，费用口径非实时账单。 D11明确ACRA live Worker桥尚缺，SG离线资产URL/hash未确定；提案不可执行，来源价格/版本非实时核验。 D12新接收能力另列SOURCE-ACRA-RECEPTION；不提升本项旧采集/真实新入库/生产状态。 长期要求：日常运行显示来源准入、凭据到期及可执行阻断，不因适配器存在宣称已获许可。 【r28】r27 打开能力、运行、历史使用及质量口径，刷新质量样本 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-ACRA` | ACRA目录发现、metadata/schema诊断 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [adapter.py](<../../src/verdantrock_leads/b2b_sources/acra/adapter.py>)、[acra_automation_admission.yaml](<../../config/acra_automation_admission.yaml>)、[automation_admission.py](<../../src/verdantrock_leads/b2b_sources/acra/automation_admission.py>)、[identity_query.py](<../../src/verdantrock_leads/b2b_sources/acra/identity_query.py>)、[dev_acra_identity.py](<../../scripts/dev_acra_identity.py>)、[response_diagnostics.py](<../../src/verdantrock_leads/response_diagnostics.py>)、[wide_projection.py](<../../src/verdantrock_leads/b2b_sources/acra/wide_projection.py>)、[dev_acra_wide_review.py](<../../scripts/dev_acra_wide_review.py>)、[acra_wide_reconciliation.py](<../../src/verdantrock_leads/worker/acra_wide_reconciliation.py>) | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07（盘点） |
| `ACRA-FILTERED` | ACRA有界过滤下载与版本校验 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [filtered_transport.py](<../../src/verdantrock_leads/b2b_sources/acra/filtered_transport.py>)、[acra_retry.py](<../../src/verdantrock_leads/worker/acra_retry.py>) | [验收报告](<../acceptance/oss/OSS-01.5.2.9_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_029/verification.json>) | 2026-12-07（盘点） |
| `ACRA-BATCH` | ACRA分批规划、执行与请求账本 | /leads/tasks | Windows / SG | 依权限或条件启用 / R20 统一客户端、原宿主、批次和后台许可 | DEV_LOCAL 主窗口经一次真实 Owner 常设审阅；逐数据集权利、唯一 Worker、预算和明确调度开关。 | partial_historical_native | [batch_executor.py](<../../src/verdantrock_leads/b2b_sources/acra/batch_executor.py>)、[collection_plan.py](<../../src/verdantrock_leads/b2b_sources/acra/collection_plan.py>)、[acra_collection.py](<../../src/verdantrock_leads/worker/acra_collection.py>)、[acra_candidates.py](<../../src/verdantrock_leads/api/acra_candidates.py>)、[collection_live.py](<../../src/verdantrock_leads/worker/collection_live.py>)、[dev_acra_collection.py](<../../scripts/dev_acra_collection.py>)、[acra_automation_admission.yaml](<../../config/acra_automation_admission.yaml>)、[acraAutomation.ts](<../../desktop/src/api/acraAutomation.ts>)、[dev_acra_automation.py](<../../scripts/dev_acra_automation.py>)、[automation_admission.py](<../../src/verdantrock_leads/b2b_sources/acra/automation_admission.py>)、[acra_automation_schedule.py](<../../src/verdantrock_leads/worker/acra_automation_schedule.py>)、[acra_reconciliation.py](<../../src/verdantrock_leads/worker/acra_reconciliation.py>)、[acra_standing.py](<../../src/verdantrock_leads/worker/acra_standing.py>)、[acra_wide_campaign.py](<../../src/verdantrock_leads/worker/acra_wide_campaign.py>)、[acra_wide_background.py](<../../src/verdantrock_leads/worker/acra_wide_background.py>)、`GET /v1/acra-batches/catalog`、`GET /v1/acra-batches/preview`、`GET /v1/acra-batches/status`、`GET /v1/acra-batches/wide` | [验收报告](<../acceptance/oss/OSS-01.5.6-LIVE-R21_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r21/acceptance.json>) | 2026-12-07 |
| `ACRA-VERSION` | ACRA固定版本绑定与变更复核 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [version_binding.py](<../../src/verdantrock_leads/b2b_sources/acra/version_binding.py>) | — | 2026-12-07（盘点） |
| `SOURCE-OSM` | OSM在线搜索、端点与ODbL分库 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [osm.py](<../../src/verdantrock_leads/multi_source/osm.py>)、[retained_places.py](<../../src/verdantrock_leads/lead_collection/retained_places.py>) | [验收报告](<../acceptance/d-series/D11_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `SOURCE-OSM-LOCAL` | 本地OSM抽取导入与备份 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [osm_local.py](<../../src/verdantrock_leads/multi_source/osm_local.py>) | — | 2026-12-07（盘点） |
| `SOURCE-OVERTURE` | Overture文件适配与受控抽样 | /leads/sources | Windows / SG | 依权限或条件启用 / R17 实际提交及地图投影 | 现有 Owner、适用 CDLA 范围及签名预算；仅写入本机获准地点投影。 | partial_historical_native | [trial.py](<../../src/verdantrock_leads/multi_source/overture_controlled/trial.py>)、[retained_places.py](<../../src/verdantrock_leads/lead_collection/retained_places.py>)、[sg_overture.py](<../../src/verdantrock_leads/lead_collection/sg_overture.py>)、[response_diagnostics.py](<../../src/verdantrock_leads/response_diagnostics.py>)、[dev_sg_overture_review.py](<../../scripts/dev_sg_overture_review.py>)、[overture_range.py](<../../src/verdantrock_leads/worker/overture_range.py>) | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |
| `OVERTURE-ADMISSION` | Overture发行目录、STAC、metadata准入 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [metadata.py](<../../src/verdantrock_leads/multi_source/overture_controlled/metadata.py>) | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07（盘点） |
| `SOURCE-GOOGLE` | Google Places字段掩码、预算与外链 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [google_places.py](<../../src/verdantrock_leads/multi_source/google_places.py>)、[collection_readiness.py](<../../src/verdantrock_leads/lead_collection/collection_readiness.py>) | [验收报告](<../acceptance/d-series/D11_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `SOURCE-CATALOG` | 企业供应商能力、评分与连接预检 | /leads/sources | Windows / SG | 依权限或条件启用 / DEV_LOCAL CR10B 采集与正式准入 | BCA 常设产品修订和本批去向由原 Owner 分别签发。CRM、外传及导出未开放。 | partial_historical_native | [catalog.py](<../../src/verdantrock_leads/b2b_sources/catalog.py>)、[sg_bca.py](<../../src/verdantrock_leads/lead_collection/sg_bca.py>)、[sg_bca.py](<../../src/verdantrock_leads/worker/sg_bca.py>)、[dev_sg_bca_review.py](<../../scripts/dev_sg_bca_review.py>)、[bca_history.py](<../../src/verdantrock_leads/lead_collection/bca_history.py>)、[sg_bca_bulk.py](<../../src/verdantrock_leads/worker/sg_bca_bulk.py>)、[sg_bca_bulk.py](<../../src/verdantrock_leads/lead_collection/sg_bca_bulk.py>)、[dev_sg_contact_access.py](<../../scripts/dev_sg_contact_access.py>)、[sg_bca_leads.py](<../../src/verdantrock_leads/lead_collection/sg_bca_leads.py>)、[sg_bca_leads.py](<../../src/verdantrock_leads/worker/sg_bca_leads.py>)、[dev_sg_bca_leads.py](<../../scripts/dev_sg_bca_leads.py>)、[dev_sg_multisource.py](<../../scripts/dev_sg_multisource.py>)、[sg_multisource.py](<../../src/verdantrock_leads/lead_collection/sg_multisource.py>) | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/lead-collection/evidence/sg_lead_scale_01/summary.json>) | 2026-12-07 |
| `SOURCE-RELIABILITY` | 端点故障诊断与恢复建议 | /leads/sources；/leads/logs | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [reliability.py](<../../src/verdantrock_leads/multi_source/reliability.py>) | [验收报告](<../acceptance/d-series/D1_5_ACCEPTANCE.md>) | 2026-12-07 |
| `SOURCE-USAGE` | Provider请求/费用账本及预算预览 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | source-usage要求budget及国家范围；只读country可归属provider_usage，不输出跨国/无归属总量，不推断Sales或正式消费授权。 | partial_historical_native | [usage.py](<../../src/verdantrock_leads/multi_source/usage.py>)、[source_routes.py](<../../src/verdantrock_leads/api/source_routes.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、`GET /v1/experience/source-usage`、`GET /v1/worker/desktop-budget` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../d26/evidence/d26_6_3_3/test-summary.json>) | 2026-12-07（盘点） |
| `SOURCE-COMMERCIAL` | 获合同授权的真实商业名录客户端 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [adapter.py](<../../src/verdantrock_leads/b2b_sources/adapter.py>)、[catalog.py](<../../src/verdantrock_leads/b2b_sources/catalog.py>) | — | 2026-12-07（盘点） |
| `SOURCE-CN` | 中国地图与登记来源能力核实 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |
| `SOURCE-DIAGNOSTICS` | 运行来源能力、许可阻断与Worker预算诊断 | /leads/sources；/settings/module/leads | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | providers要求read，source-runs要求tasks_read；每次检查国家范围，固定只读表及四Provider；无生产授权。 | partial_historical_native | [experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[source_routes.py](<../../src/verdantrock_leads/api/source_routes.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、[retained_places.py](<../../src/verdantrock_leads/lead_collection/retained_places.py>)、[collection_readiness.py](<../../src/verdantrock_leads/lead_collection/collection_readiness.py>)、`GET /v1/experience/providers`、`GET /v1/experience/source-runs`、`GET /v1/experience/retained-sources` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d9/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 采集规划

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `PLAN-CATALOG` | 国家/行政区/行业/关键词目录编辑 | PARTIAL | P2 | — | implemented / missing / not_wired | 七类M3.1草稿已接，ROUTER-PLAN只引用/预览，旧catalog编辑不是运行配置权威，不重复建库。 旧catalog编辑不等于M3配置发布；两套存储不可混淆；当前无有效桌面业务接线。 D6：旧global配置写入/执行CLI已安全拒绝；只读与预览保留。M3新编译不证明旧geo/rule/tile全部语义迁移或对应UI全部接齐。 |
| `PLAN-GEOGRAPHY` | 行政区、边界下载与绑定 | PARTIAL | P2 | — | implemented / missing / not_wired | ROUTER-PLAN只列可信运行地区，不开放任意边界下载/文件导入。 真实下载独立授权，无桌面通用文件操作；当前无有效桌面业务接线。 D6：旧global配置写入/执行CLI已安全拒绝；只读与预览保留。M3新编译不证明旧geo/rule/tile全部语义迁移或对应UI全部接齐。 |
| `PLAN-RULES` | 规则生成、复制、依赖、启停及删除 | PARTIAL | P2 | — | implemented / missing / not_wired | M3 typed search_rule与旧规则服务不同；D1.5引用不编译/应用草稿关键字或排除词。 旧规则服务与M3 typed search_rule不是同一执行协议；当前无有效桌面业务接线。 D6：旧global配置写入/执行CLI已安全拒绝；只读与预览保留。M3新编译不证明旧geo/rule/tile全部语义迁移或对应UI全部接齐。 |
| `PLAN-EXECUTE` | 搜索任务规划、preview与历史依赖 | PARTIAL | P2 | — | partial / partial / partial | D7固定SG两来源已在测试分区持久化；business_ingested=false。真实来源、旧规则全量迁移仍未完成。 D8增量：历史真实ACRA受控重放2条原生查询/来源及原回执通过；不证明新联网或生产授权。 长期要求：多国家/来源编译为受原契约约束的子执行，共享父任务预算与净新增目标；当前单来源执行不等于新编排已完成。 |
| `PLAN-STATS` | 区域统计与扫描覆盖 | PARTIAL | P2 | — | implemented / missing / not_wired | 无完整统计HTTP入口；不能用当前页数量代总量；当前无有效桌面业务接线。 |
| `SCAN-TILES` | 分块扫描、断点与覆盖率 | PARTIAL | P2 | — | implemented / missing / not_wired | legacy扫描能力未接M3桌面命令；当前无有效桌面业务接线。 D6：旧global配置写入/执行CLI已安全拒绝；只读与预览保留。M3新编译不证明旧geo/rule/tile全部语义迁移或对应UI全部接齐。 |
| `ROUTER-PLAN` | 国家地区用途路由与统一规划 | IMPLEMENTED | P2 | — | implemented / wired / wired | DI-032真实saved配置编译已接；不发布/执行；旧area语义比较false，任意新地域及完整持久入库仍未完成。 长期要求：获准来源优先级及多国家范围按现有Router编译，不增平行规划/执行数据库。 |
| `LEGACY-COLLECT` | 原Python采集入口与标准化入库 | PARTIAL | P2 | — | implemented / missing / not_wired | legacy collect支持本地流程，不等于当前M3 Worker来源执行已接；禁止自动运行真实来源 D6：旧global配置写入/执行CLI已安全拒绝；只读与预览保留。M3新编译不证明旧geo/rule/tile全部语义迁移或对应UI全部接齐。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `PLAN-CATALOG` | 国家/行政区/行业/关键词目录编辑 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [catalog.py](<../../src/verdantrock_leads/search_planning/catalog.py>) | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `PLAN-GEOGRAPHY` | 行政区、边界下载与绑定 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [geography.py](<../../src/verdantrock_leads/search_planning/geography.py>) | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `PLAN-RULES` | 规则生成、复制、依赖、启停及删除 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [rules.py](<../../src/verdantrock_leads/search_planning/rules.py>) | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `PLAN-EXECUTE` | 搜索任务规划、preview与历史依赖 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | partial_historical_native | [compilation.py](<../../src/verdantrock_leads/management/compilation.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、[compiled_provider.py](<../../src/verdantrock_leads/worker/compiled_provider.py>)、[runtime.py](<../../src/verdantrock_leads/worker/runtime.py>)、`POST /v1/experience/compile`、`POST /v1/publications`、`POST /v1/publications/{id}/handoff`、`POST /v1/worker/plans/{id}/trigger`、`GET /v1/experience/compile-runs/{identity}` | [验收报告](<../acceptance/d-series/D8_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d8/e2e.json>) | 2026-12-07（盘点） |
| `PLAN-STATS` | 区域统计与扫描覆盖 | /leads/overview | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [statistics.py](<../../src/verdantrock_leads/search_planning/statistics.py>) | — | 2026-12-07（盘点） |
| `SCAN-TILES` | 分块扫描、断点与覆盖率 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [scanning.py](<../../src/verdantrock_leads/scanning.py>) | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `ROUTER-PLAN` | 国家地区用途路由与统一规划 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | read+国家；引用草稿另需administration；只读原router.plan不发网络/授权/任务，草稿不替换生效配置。 | partial_historical_native | [router.py](<../../src/verdantrock_leads/lead_collection/router.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[compilation.py](<../../src/verdantrock_leads/management/compilation.py>)、[planning_routes.py](<../../src/verdantrock_leads/api/planning_routes.py>)、[formal_lead_routes.py](<../../src/verdantrock_leads/api/formal_lead_routes.py>)、`POST /v1/experience/preview`、`GET /v1/experience/providers`、`POST /v1/experience/compile`、`GET /v1/formal-leads/{enterprise_id}/admission` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d6/e2e.json>) | 2026-12-07（盘点） |
| `LEGACY-COLLECT` | 原Python采集入口与标准化入库 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [runner.py](<../../src/verdantrock_leads/runner.py>)、[storage.py](<../../src/verdantrock_leads/storage.py>) | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>) | 2026-12-07（盘点） |

</details>

#### 线索质量

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `ACRA-PROMOTE` | ACRA登记晋升、交接与历史复核 | PARTIAL | P2 | — | implemented / missing / not_wired | 旧CLI复核/晋升不等于A登记维度API；不能自动改变历史资格；当前无有效桌面业务接线。 本轮新增独立CSV协议，详见SOURCE-ACRA-CSV；D14具体失败仍未证实。fields[].type非业务描述兼容已修复；旧D15处理绑定因当前代码变化应拒绝，不更新历史批准。真实封存/提交仍0。 |
| `SOURCE-COMPARE` | 多来源重叠率与质量对照 | PARTIAL | P2 | — | implemented / missing / not_wired | OSM/Google对比需要独立比较许可；模板配额卡不是质量报告；当前无有效桌面业务接线。 |
| `QUALITY-DEDUPE` | 名称/身份标准化及可追踪去重 | PARTIAL | P2 | — | implemented / partial / partial | 仅已存结果子集接线；14项针对性测试含明确合成的许可正向样本。历史7候选阻断，正向原生未验证；不运行分类器、合并、完整来源质量报告或Sales审批。 【r28】r28 同一身份补全、第二轮无重复，未实测跨源冲突裁决 |
| `QUALITY-CLASSIFY` | 行业/角色规则分类、评分与样本评估 | PARTIAL | P2 | — | implemented / partial / partial | 仅已存结果子集接线；14项针对性测试含明确合成的许可正向样本。历史7候选阻断，正向原生未验证；不运行分类器、合并、完整来源质量报告或Sales审批。 |
| `QUALITY-REPORT` | 来源质量报告、许可与可售字段检查 | PARTIAL | P2 | — | implemented / partial / partial | 仅已存结果子集接线；14项针对性测试含明确合成的许可正向样本。历史7候选阻断，正向原生未验证；不运行分类器、合并、完整来源质量报告或Sales审批。 |
| `LEGACY-REVIEW` | 旧线索复核CSV导入导出 | PARTIAL | P2 | — | implemented / missing / not_wired | 不把旧apply_action/CSV导入当A公开API；无桌面直接导入权限；当前无有效桌面业务接线。 |
| `QUALITY-PROFILE` | 完整ProviderQualityProfile与多维优先级 | PARTIAL | P2 | — | partial / wired / wired | DI-053本地许可样本档案已接；全量覆盖/真值可靠性/官方余额/实时健康仍未知，不能用留存样本或历史成本推断。 |
| `QUALITY-READ` | 许可约束的已存质量/补全结果查询 | IMPLEMENTED | P2 | — | implemented / wired / wired | 7条ACRA仍因独立企业许可不足真实null/blocked。新正向分类、去重、净化补全及字段目的许可有合成后端测试；缺有许可真实样本的正向原生证据。登记/关系复核另用原API，不开放字段写。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ACRA-PROMOTE` | ACRA登记晋升、交接与历史复核 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [service.py](<../../src/verdantrock_leads/b2b_sources/acra/service.py>) | [验收报告](<../acceptance/lead-collection/ACRA_CSV_ACCEPTANCE.md>) | 2026-12-07（盘点） |
| `SOURCE-COMPARE` | 多来源重叠率与质量对照 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [evaluation.py](<../../src/verdantrock_leads/multi_source/evaluation.py>) | — | 2026-12-07（盘点） |
| `QUALITY-DEDUPE` | 名称/身份标准化及可追踪去重 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 公开读取先复用M3 read/国家/HTTP目的字段许可及独立企业权利；内部CLI不经此入口执行。 | backend_tests_only | [dedupe.py](<../../src/verdantrock_leads/dedupe.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、`GET /v1/experience/quality/{id}` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d5/verification.json>) | 2026-12-07（盘点） |
| `QUALITY-CLASSIFY` | 行业/角色规则分类、评分与样本评估 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 公开读取先复用M3 read/国家/HTTP目的字段许可及独立企业权利；内部CLI不经此入口执行。 | backend_tests_only | [classifier.py](<../../src/verdantrock_leads/classifier.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、`GET /v1/experience/quality/{id}` | [验收报告](<../acceptance/d-series/D5_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d5/verification.json>) | 2026-12-07（盘点） |
| `QUALITY-REPORT` | 来源质量报告、许可与可售字段检查 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 公开读取先复用M3 read/国家/HTTP目的字段许可及独立企业权利；内部CLI不经此入口执行。 | backend_tests_only | [quality.py](<../../src/verdantrock_leads/quality.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、`GET /v1/experience/quality/{id}` | [验收报告](<../acceptance/d-series/D5_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d5/verification.json>) | 2026-12-07（盘点） |
| `LEGACY-REVIEW` | 旧线索复核CSV导入导出 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [review.py](<../../src/verdantrock_leads/review.py>) | — | 2026-12-07（盘点） |
| `QUALITY-PROFILE` | 完整ProviderQualityProfile与多维优先级 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | partial_historical_native | [quality_profiles.py](<../../src/verdantrock_leads/api/quality_profiles.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、`GET /v1/experience/quality-profiles` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d6/e2e.json>) | 2026-12-07（盘点） |
| `QUALITY-READ` | 许可约束的已存质量/补全结果查询 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | read+国家范围；字段/独立企业许可及预算权限由原服务执行；仅隔离开发身份，无生产授权。 | partial_historical_native | [experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[source_diagnostics.py](<../../src/verdantrock_leads/api/source_diagnostics.py>)、`GET /v1/experience/quality/{id}` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d5/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 信息补全

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `ENRICH-DISCOVER` | 候选官网发现、添加与身份验证 | BLOCKED | P2 | — | implemented / missing / not_wired | 已只读核对正式线索和独立目录身份。样本站点的自动访问和字段留存依据仍未核实。 |
| `ENRICH-PERMIT` | 网站访问许可与受控补全运行 | BLOCKED | P2 | 现有第三方留存治理沿用。真实访问与字段留存许可仍待独立核实。 | implemented / local_only / not_wired | 新增正式主体的隔离官网库尚未接通物理到期清理，原生签发保持关闭。 |
| `ENRICH-EXTRACT` | 行业证据与联系方式提取 | BLOCKED | P2 | 正常宿主提供第三方官网证据到期与撤权清理。自有官网已取证，第三方站点和原生字段复核待证。 | implemented / blocked / not_wired | 第三方站点实际适用权利、许可任务、原生复核和到期实际验收待完成。 |
| `ENRICH-FIELD-REVIEW` | 字段证据提议、复核与撤销 | IMPLEMENTED | P2 | — | implemented / wired / wired | D7补强业务字段入口拒绝测试命名空间来源ID碰撞；D6原生字段证据沿用，本轮碰撞用例为后端验证。 已支持获准范围内的企业稳定 ID 及有限网站字段，真实第三方官网 Worker 尚待接线。 官网字段继续待复核。隔离测试验证来源指纹、现有权利及未知请求保护，未计入真实补全。 【r28】BCA 隔离补全并核对业务电话，未修改真实字段授权 |
| `ENRICH-SALES-ROWS` | 独立销售可用字段投影与质量报告 | PARTIAL | P2 | — | implemented / missing / not_wired | 不能因为官网/联系人存在自动通过Sales；需完整独立资格；当前无有效桌面业务接线。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ENRICH-DISCOVER` | 候选官网发现、添加与身份验证 | /leads/database | Windows / SG | 依权限或条件启用 / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [service.py](<../../src/verdantrock_leads/enrichment/service.py>) | — | 2026-12-07 |
| `ENRICH-PERMIT` | 网站访问许可与受控补全运行 | /leads/database | Windows / SG | 依权限或条件启用 / R17 只读正式主体核对可用 | 原 Owner 白名单、机器人协议、限额及本机隔离字段指纹；不得写业务库。 | local_only | [service.py](<../../src/verdantrock_leads/enrichment/service.py>)、[dev_website.py](<../../src/verdantrock_leads/worker/dev_website.py>)、[dev_local_website_pilot.py](<../../scripts/dev_local_website_pilot.py>)、[website_retention.py](<../../src/verdantrock_leads/enrichment/website_retention.py>) | [验收报告](<../acceptance/oss/OSS-01.5.6-LIVE-R20_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r20/acceptance.json>) | 2026-12-07 |
| `ENRICH-EXTRACT` | 行业证据与联系方式提取 | /leads/database | Windows / SG | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [contacts.py](<../../src/verdantrock_leads/enrichment/contacts.py>)、[offline_html.py](<../../src/verdantrock_leads/enrichment/offline_html.py>)、[http.py](<../../src/verdantrock_leads/enrichment/http.py>)、[service.py](<../../src/verdantrock_leads/enrichment/service.py>)、[website_provider.py](<../../src/verdantrock_leads/worker/website_provider.py>)、[dev_website.py](<../../src/verdantrock_leads/worker/dev_website.py>)、[dev_local_website_pilot.py](<../../scripts/dev_local_website_pilot.py>)、[sg_website.py](<../../src/verdantrock_leads/worker/sg_website.py>) | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |
| `ENRICH-FIELD-REVIEW` | 字段证据提议、复核与撤销 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | partial_historical_native | [review_api.py](<../../src/verdantrock_leads/enrichment/review_api.py>)、[field_routes.py](<../../src/verdantrock_leads/api/field_routes.py>)、[evidence.py](<../../src/verdantrock_leads/enrichment/evidence.py>)、[dev_website.py](<../../src/verdantrock_leads/worker/dev_website.py>)、[dev_local_website_pilot.py](<../../scripts/dev_local_website_pilot.py>)、[WebsiteEnrichmentPanel.tsx](<../../desktop/src/api/WebsiteEnrichmentPanel.tsx>)、[dev_sg_website_review.py](<../../scripts/dev_sg_website_review.py>)、`GET /v1/experience/fields/{id}`、`GET /v1/experience/fields/{id}/operations/{operation_id}`、`POST /v1/experience/fields/{id}/proposals`、`POST /v1/experience/fields/{id}/{evidence_id}/decisions`、`POST /v1/experience/fields/{id}/actions/{action_id}/undo` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07（盘点） |
| `ENRICH-SALES-ROWS` | 独立销售可用字段投影与质量报告 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [service.py](<../../src/verdantrock_leads/enrichment/service.py>) | — | 2026-12-07（盘点） |

</details>

#### 线索采集

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `ACRA-C-ISOLATED-REVIEW` | ACRA C 隔离候选接收与独立复核 | IMPLEMENTED | P1 | 原签名的单国隔离候选与回执已在 Windows 读回。 | implemented / wired / wired | OSS-01.5.2.17 的首次回执保留次要 SSIC 拒绝。复测复用有效 RightsGrant，真实入库 3 条并确认 1 条原生 Owner 复核，重开后读回。覆盖限本次 ACRA C 定向执行及所验复核。 登记名称、获准产品提示与行业侧在分页前筛选。R11 真实候选筛选首段和尾页接口读回。 【r28】r25 登记审核历史、无理由禁用可见，写入未验 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ACRA-C-ISOLATED-REVIEW` | 不可变候选回执、冷启动对账、复核和到期治理 | /leads/database | Windows / SG | UNKNOWN / UNKNOWN | 真实 Owner 复核，当前不可变数据权利修订与设备绑定校验；请求预留、执行授权和 Windows 会话各自独立。 | partial_historical_native | [isolated_candidates.py](<../../src/verdantrock_leads/b2b_sources/acra/isolated_candidates.py>)、[acra_candidates.py](<../../src/verdantrock_leads/api/acra_candidates.py>)、[observed_acra.py](<../../src/verdantrock_leads/worker/observed_acra.py>)、[dev_acra_c_review.py](<../../scripts/dev_acra_c_review.py>)、[content_screening.py](<../../src/verdantrock_leads/b2b_sources/acra/content_screening.py>)、[rights_revisions.py](<../../src/verdantrock_leads/b2b_sources/acra/rights_revisions.py>)、[acra_quota.py](<../../src/verdantrock_leads/worker/acra_quota.py>)、[dev_acra_c_rights.py](<../../scripts/dev_acra_c_rights.py>)、[observed_stores.py](<../../src/verdantrock_leads/b2b_sources/acra/observed_stores.py>)、[observed_live.py](<../../src/verdantrock_leads/worker/observed_live.py>)、`GET /v1/acra-candidates`、`GET /v1/acra-candidates/{id}`、`GET /v1/acra-candidates/{id}/review/{operation}`、`POST /v1/acra-candidates/retention/cleanup`、`POST /v1/acra-candidates/{id}/review` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |

</details>

#### 采集任务

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `COLLECT-MANUAL-TARGET` | 多国家一键采集与净新增有效目标 | PARTIAL | P1 | R20 回归保留隔离多来源及原账本。真实联合执行需同一计划的各来源新授权。 | partial / wired / wired | D18已验证配置引用/原Worker多国家离线创建、回执、范围拒绝、状态与重启。当前只有fixture可执行；真实Provider优先级执行/净新增停止策略、真实重复/质量指标未验收，synthetic永不计真实净新增。 D24：DEV_LOCAL实际手动及受控自动均通过，真实净新增保持0。真实采集、生产权限及D25故障复验不在本轮。 D25 原生切换独立总开关和读取原对账状态，后台保留回执。关闭时手动入口保持可用；手动独立和漏时隙由定向测试验证。 D26.5 全局自动开关与手动入口各自独立，沿用原命令及回执。 【r28】r28 隔离一键 1 新增、1 补全，重复 2 已有；真实预览识别留存 |
| `COLLECT-JOINT-SCHEDULE` | 多来源联合定时采集 | PLANNED | P1 | — | missing / missing / not_wired | 先合并各来源的有限期执行、停启和跨日恢复，再验收联合实跑。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `COLLECT-MANUAL-TARGET` | 普通获授权员工选择国家/父子地区、行业/关键词/排除词、许可来源/优先级、去重质量、净新增目标及本次请求/费用上限，后台生成独立任务并复用原Worker执行。 | /leads/tasks；日志/配置/来源/设置打开同一面板 | Windows / SG | UNKNOWN / UNKNOWN | BCA 使用本机有效常设范围与原生正式去向权限。其余来源沿用已有隔离授权。 | partial_historical_native | [autonomy.py](<../../src/verdantrock_leads/worker/autonomy.py>)、[autonomy_contracts.py](<../../src/verdantrock_leads/worker/autonomy_contracts.py>)、[collection_control_routes.py](<../../src/verdantrock_leads/api/collection_control_routes.py>)、[dev_sg_bca_oneclick.py](<../../scripts/dev_sg_bca_oneclick.py>)、[dev_sg_bca_leads.py](<../../scripts/dev_sg_bca_leads.py>)、[dev_safe_start.py](<../../scripts/dev_safe_start.py>)、[dev_sg_bca_scale.py](<../../scripts/dev_sg_bca_scale.py>)、[sg_bca_scale.py](<../../src/verdantrock_leads/lead_collection/sg_bca_scale.py>)、`GET /v1/collection-control/catalog`、`GET /v1/collection-control/tasks`、`GET /v1/collection-control/tasks/{id}`、`POST /v1/collection-control/tasks`、`POST /v1/collection-control/tasks/{id}/actions/{action}`、`GET /v1/collection-control/operations/{key}` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/lead-collection/evidence/sg_lead_scale_01/summary.json>) | 2026-12-07 |
| `COLLECT-JOINT-SCHEDULE` | 在同一宿主按多时段驱动具备权利的多个来源，保留每来源预算、故障和重启回执。 | — | Windows / SG | 当前停用 / UNKNOWN | 原 Owner、有效来源及用途授权。保持生产与开发边界。 | not_verified | — | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>) | 2026-12-07 |

</details>

#### 采集执行

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `WORKER-TEST-INGRESS` | 离线测试批次持久化与原回执 | IMPLEMENTED | P1 | — | implemented / wired / wired | 真实Provider DTO及业务候选入库、跨来源法人证据未完成；异常提交恢复有后端证据，未把它标成全矩阵原生测试。 |
| `WORKER-RETAINED-INGRESS` | 历史真实ACRA受控重放与业务候选入库 | IMPLEMENTED | P1 | — | implemented / wired / wired | 仅证明2条历史真实资料离线重放，7条适配经测试；无新来源采集、新版本正向或生产入库验收。Overture旧权利映射未完成。 D9：同一D8引擎在唯一新D9工作区真实历史ACRA两候选事务、原回执/重启通过，地图Worker未获准入，非新采集。 D12新接收能力另列SOURCE-ACRA-RECEPTION；不提升本项旧采集/真实新入库/生产状态。 D16新投影协议复用原入库；synthetic Worker及原回执恢复已测，当前审批撤权与目标提交串行验证完成。真实新来源/生产权限未提升，未重测无关retained业务。 长期要求：净新增只计真实允许且成功提交的有效候选；重复/旧记录/更新/未知/synthetic不计目标完成，不扩Sales或CRM资格。 D17本轮只读预检与D16代码/原申请绑定一致；原宿主拒绝owner_approval_required。无新owner/network批准、窗口/意图/GET/真实投影/封存/Worker或Windows新数据证据，原业务/生产状态不升级。 |
| `OVERTURE-FINITE-CAMPAIGN` | Overture 有限期行组批量运行 | PARTIAL | P1 | R19 正常宿主读回原 10 个行组回执。 | implemented / partial / partial | 原有限期计划已在 203 次请求内完成，跨日执行和合法零命中回执可核验。仍待整机恢复及地图与企业跨来源关系实测。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `WORKER-TEST-INGRESS` | 固定合成OSM/Overture写入现有隔离数据库专用测试表；不代表真实来源业务入库。 | /leads/logs | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 宿主显式创建测试schema及限期测试RightsGrant；经现有审批/Worker权威；OSM字段不出ODbL分区，几何读取关闭；CRM/CSV/B2B denied。 | partial_historical_native | [test_ingress.py](<../../src/verdantrock_leads/lead_collection/test_ingress.py>)、[compiled_provider.py](<../../src/verdantrock_leads/worker/compiled_provider.py>)、[service.py](<../../src/verdantrock_leads/worker/service.py>)、`POST /v1/worker/plans/{id}/trigger`、`GET /v1/experience/compile-runs/{identity}`、`GET /v1/leads`、`GET /v1/leads/{id}` | [验收报告](<../acceptance/d-series/D7_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d7/e2e.json>) | 2026-12-07（盘点） |
| `WORKER-RETAINED-INGRESS` | 原始真实DTO/原RightsGrant经当前ceiling复核，既有审批Worker提交原M1隔离业务候选库；不是synthetic_test或新采集。 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅新空隔离工作区、真实保留资料与原grant双校验、RBAC/SG/独立审批/零外部请求；名称以外字段受限；Sales pending。 D16专用host-only投影seal要求新的独立当前业务审批、If-Match、当前字段权利/角色/代码/配置、保留期；真实GET和Worker另需独立批准，未安装新批准。 | partial_historical_native | [retained_acra.py](<../../src/verdantrock_leads/lead_collection/retained_acra.py>)、[business_ingress.py](<../../src/verdantrock_leads/lead_collection/business_ingress.py>)、[retained_provider.py](<../../src/verdantrock_leads/worker/retained_provider.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`GET /v1/experience/retained-source`、`POST /v1/publications`、`POST /v1/worker/plans/{id}/trigger`、`GET /v1/experience/compile-runs/{identity}`、`GET /v1/leads`、`GET /v1/leads/{id}` | [验收报告](<../acceptance/global-leads/GLOBAL-LEADS-ACCELERATION-05_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d16/integrity.json>) | 2026-12-07（盘点） |
| `OVERTURE-FINITE-CAMPAIGN` | 同一资产按有限期授权处理剩余行组，复用 Worker 和 UTC 账本，支持等待额度、撤销及未知请求隔离。 | /settings/leads | Windows / SG | 依权限或条件启用 / R17 持久回执，原计划已结束 | 原 Owner 集中原生批准。授权绑定资产、页脚、行组、额度、目的及到期。原 UNKNOWN 不重放。 | partial_historical_native | [dev_sg_overture_batch.py](<../../scripts/dev_sg_overture_batch.py>)、[overture_batch.py](<../../src/verdantrock_leads/worker/overture_batch.py>)、[overture_range.py](<../../src/verdantrock_leads/worker/overture_range.py>) | [验收报告](<../acceptance/oss/OSS-01.5.6-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live/acceptance.json>) | 2026-12-07 |

</details>

#### 真实来源接入

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-SG-OSM-TRIAL` | 新加坡OSM首次真实试运行持久回执 | IMPLEMENTED | P1 | — | implemented / wired / wired | D11故障回执UI、刷新与EXE/API重启已实测；未知网络阶段不能恢复，新SG样本/真实Worker事务仍未通过。 |
| `WORKER-OSM-PACKAGE` | 受许可OSM包与既有Worker的ODbL事务 | PARTIAL | P1 | 原 Owner 的真实 PBF 已接收并形成隔离回执。地图投影可读回 3 个地点。 | implemented / partial / partial | 原 Owner 批量接收真实 PBF 投影，新增 2 条 ODbL 场所，独立库累计 2 份接收回执。联合 Worker 的 OSM 执行仍待验收。DEV-AUTHORIZATION-SIMPLIFICATION-01-IMPLEMENT 已验证 BBBike 常设委派和缓存复读，见 docs/HANDOVER.md。不代表正式准入或已验证联系方式。 |
| `SOURCE-SG-OSM-CAPTURE` | 负责人一次性新加坡OSM有界捕获 | BLOCKED | P1 | 现行 PBF 可用。旧单次端点的故障记录作为时期证据保留。 | implemented / blocked / blocked | 旧单次端点链的历史超时继续保留。当前新加坡实际 OSM 场所来自已获准 PBF 受控接收路径，见 WORKER-OSM-PACKAGE。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-SG-OSM-TRIAL` | 读取固定历史提案与已消耗超时记录；1次/35秒/未知响应/无包无Worker入库，不提供重试。 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | SG+tasks_read，401/403/篡改缺失503；固定原生枚举。D10授权已消耗，状态读取不授予执行/新许可。 | historical_native | [osm_package.py](<../../src/verdantrock_leads/lead_collection/osm_package.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[trial_status.py](<../../src/verdantrock_leads/lead_collection/trial_status.py>)、`GET /v1/experience/osm-trial` | [验收报告](<../acceptance/d-series/D11_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d11/e2e.json>) | 2026-12-07（盘点） |
| `WORKER-OSM-PACKAGE` | 哈希/字段/国家/版本绑定的独立ODbL批次提交、原回执、审计与不可变许可历史；合成目标与业务目标隔离。 | /leads/tasks | Windows / SG | UNKNOWN / UNKNOWN | 固定本地包和新隔离ODbL目标；RBAC/双人审批/If-Match/幂等/预算/未知回执；当前无真实源grant与输入，不开放Sales/CRM。 | backend_tests_only | [osm_ingress.py](<../../src/verdantrock_leads/lead_collection/osm_ingress.py>)、[osm_package_provider.py](<../../src/verdantrock_leads/worker/osm_package_provider.py>)、[dev_standing.py](<../../src/verdantrock_leads/worker/dev_standing.py>)、[osm_coverage.py](<../../src/verdantrock_leads/lead_collection/osm_coverage.py>)、[sg_pbf_contacts.py](<../../src/verdantrock_leads/worker/sg_pbf_contacts.py>)、[dev_sg_contact_access.py](<../../scripts/dev_sg_contact_access.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、[osm_pbf.py](<../../src/verdantrock_leads/lead_collection/osm_pbf.py>)、`POST /v1/publications`、`GET /v1/experience/compile-runs/{identity}`、`GET /v1/leads` | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |
| `SOURCE-SG-OSM-CAPTURE` | 固定端点/查询、持久消费fence、硬35秒进程截止、字段投影；仅负责人明确单次授权。 D11增加仅固定阶段与时间的未来诊断，不补造过去日志。 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本次一次性授权已消耗，拒绝再发；仅隔离ODbL。无正式身份/Sales/CRM/导出/生产权限。 | backend_tests_only | [d10_trial_once.py](<../../scripts/d10_trial_once.py>) | [验收报告](<../acceptance/d-series/D11_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d11/targeted-final.txt>) | 2026-12-07 |

</details>

#### 真实来源接收

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-ACRA-RECEPTION` | ACRA封存观察接收与原Worker衔接 | IMPLEMENTED | P1 | — | implemented / wired / wired | D16专用投影seal/独立当前审批/原事务回执/Worker及查询接口已通过synthetic技术验证，新增拒绝审计、代码/配置漂移与撤权串行保护。原capture_authority不变。尚无新真实投影或业务seal/commit，未取得D16原生新数据证据；原D12/D13native断言仅保留原历史synthetic范围。D14-PENDING-PROJECTION-SEAL父项待外部批准，技术子项已实现。 D17本轮只读预检与D16代码/原申请绑定一致；原宿主拒绝owner_approval_required。无新owner/network批准、窗口/意图/GET/真实投影/封存/Worker或Windows新数据证据，原业务/生产状态不升级。 本轮新增独立CSV协议，详见SOURCE-ACRA-CSV；D14具体失败仍未证实。fields[].type非业务描述兼容已修复；旧D15处理绑定因当前代码变化应拒绝，不更新历史批准。真实封存/提交仍0。 |
| `SOURCE-ACRA-CSV` | 官方ACRA CSV流式接收与独立来源证据 | IMPLEMENTED | P1 | — | implemented / wired / wired | D20：指定新real_official_csv回执revision0、45802100字节及已登记SHA匹配；原Key完成回执和审计43核验，实际3条有效来源观察通过现有规则。投影内重复/冲突0，但2个UEN已在正式历史7条内，仅1个未见于本轮历史范围，不能称3家净新增。离线独立审核草稿绑定当前subject/双摘要/代码/配置及真实明细；服务器申请/批准0、seal0、Worker业务提交0。现有隔离目标空且尚无BusinessIngress元数据，原D18仍离线Registry，真实批准后才受控装配。D20没有新的原生业务读回，D19历史只读范围保留；生产未授权。 D21保留旧Subject和D20草稿，转Single Owner制度提议待确认。新CSV工厂只做synthetic原元数据/authority装配和重开，真实源拒绝。真实目标未初始化，新治理尚无实际身份/决定及UI，不能记为技术全就绪或真实闭环通过。 D22：确认制度后实现真实Owner登记/政策/分动作决定和原Worker闭合扩展，保留旧Subject/草稿及synthetic分类；实际身份/政策/批准尚未执行，真实seal/commit/原生新增回读仍0。 D24：DEV_LOCAL许可与工作区能力分离，真实接收关闭。真实采集、生产权限及D25故障复验不在本轮。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-ACRA-RECEPTION` | 分别验证Filtered六回执和Datastore单响应，复用原管理seal/Provider/Worker/M1事务；测试隔离与真实新获取/业务准入分开。 | /leads/sources；/leads/tasks；/leads/database；/leads/logs | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 可信宿主管理员/SG封存；原RBAC、字段grant、独立批准/有效期/审计。Filtered精确六回执，Datastore精确单GET回执且真实字段/筛选待响应；固定只读状态接口，不提供Renderer原始响应/URL/文件上传。生产未批准。 D15使用新申请/新窗口/独立联网许可；execution_host.next_trial沿用tasks_read+SG只读门禁，未新增UI执行能力。 D16专用host-only投影seal要求新的独立当前业务审批、If-Match、当前字段权利/角色/代码/配置、保留期；真实GET和Worker另需独立批准，未安装新批准。 | partial_historical_native | [acra_reception.py](<../../src/verdantrock_leads/lead_collection/acra_reception.py>)、[received_acra_provider.py](<../../src/verdantrock_leads/worker/received_acra_provider.py>)、[business_ingress.py](<../../src/verdantrock_leads/lead_collection/business_ingress.py>)、[experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[acra_datastore.py](<../../src/verdantrock_leads/lead_collection/acra_datastore.py>)、[acra_datastore_schema.py](<../../src/verdantrock_leads/lead_collection/acra_datastore_schema.py>)、[d15_acra_once.py](<../../scripts/d15_acra_once.py>)、[acra_projection.py](<../../src/verdantrock_leads/lead_collection/acra_projection.py>)、`GET /v1/experience/acra-reception`、`GET /v1/experience/compile-runs/{identity}`、`GET /v1/leads`、`GET /v1/leads/{id}`、`POST /v1/publications`、`POST /v1/worker/plans/{id}/trigger` | [验收报告](<../acceptance/oss/OSS-01.5.2.9_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_029/verification.json>) | 2026-12-07（盘点） |
| `SOURCE-ACRA-CSV` | 用户主动选文件→可信宿主实际名称/大小/SHA与登记资产比对→独立确认新ID→固定本机流式真实分类待审；独立批准封存后复用原Provider/Worker/BusinessIngress。 | /leads/sources → 真实多来源准备 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅隔离admin/SG、本机原生文件选择、128MiB/1M行/64KiB逻辑行/30秒上传及120秒解析。仅六个登记身份输入，业务字段company_name。pending不等于seal/Worker；现行RightsGrant、独立审核、revision、代码/配置/双摘要/保留期/事务审计重验。普通UI不签发真实权利。 D19真实接收仅精确已登记资产real_official_csv，来源/版本/下载时间固定；旧synthetic只读不晋升。Confirm首await前去重；摘要不符/当前身份与权利变动拒绝。 D20完整行值审核材料仅保存在同一隔离工作区并沿用pending保留期限；仓库证据仅摘要/统计。第二fixture admin存在不等于真实独立审核，不由代理切换身份代批。 | partial_historical_native | [acra_csv.py](<../../src/verdantrock_leads/lead_collection/acra_csv.py>)、[csv_acra_provider.py](<../../src/verdantrock_leads/worker/csv_acra_provider.py>)、[acra_csv_routes.py](<../../src/verdantrock_leads/api/acra_csv_routes.py>)、[business_ingress.py](<../../src/verdantrock_leads/lead_collection/business_ingress.py>)、[csv_composition.py](<../../src/verdantrock_leads/worker/csv_composition.py>)、[owner_business.py](<../../src/verdantrock_leads/management/owner_business.py>)、[owner_csv.py](<../../src/verdantrock_leads/lead_collection/owner_csv.py>)、[owner_csv_provider.py](<../../src/verdantrock_leads/worker/owner_csv_provider.py>)、`GET /v1/experience/acra-csv/catalog`、`GET /v1/experience/acra-csv/imports`、`GET /v1/experience/acra-csv/imports/{id}`、`GET /v1/experience/acra-csv/operations/{key}`、`POST /v1/experience/acra-csv/receive`、`POST /v1/owner/control` | [验收报告](<../acceptance/global-leads/GLOBAL-LEADS-ACCELERATION-05_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d24/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 真实来源获取

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-ACRA-DATASTORE-CAPTURE` | ACRA Datastore单次执行宿主与待审结果 | PARTIAL | P1 | — | implemented / partial / partial | D14单GET实际HTTP200/2527bytes/7records但schema失败、具体条件未知。D15离线兼容及诊断修复；D16只读核验原D15申请/URL/捕获代码SHA不变。本轮0新GET，未登记owner/network批准、窗口或意图，can_execute=false。D16专用seal技术不授予捕获或Worker权限；没有新原生验证。 长期要求不改变D16精确单GET试运行、独立Windows联网及处理门禁，不将未来日常模式追溯用于当前申请。 D17本轮只读预检与D16代码/原申请绑定一致；原宿主拒绝owner_approval_required。无新owner/network批准、窗口/意图/GET/真实投影/封存/Worker或Windows新数据证据，原业务/生产状态不升级。 本轮新增独立CSV协议，详见SOURCE-ACRA-CSV；D14具体失败仍未证实。fields[].type非业务描述兼容已修复；旧D15处理绑定因当前代码变化应拒绝，不更新历史批准。真实封存/提交仍0。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 P 精确核验已实际提交一条隔离登记观察，前置响应指纹、脱敏结构及账本已验证。规模化批次与业务去向独立验收。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SOURCE-ACRA-DATASTORE-CAPTURE` | 固定原申请、独立owner/network证据、一次消费/真实进程截止、最小许可字段待审投影；原业务seal仍阻断。 | /leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本次负责人精确批准与独立Windows运行时许可已登记；唯一GET已消耗。不可复用窗口或重试。业务封存/Worker/CRM/Sales/生产未获批准。普通UI仅显示原持久回执，无执行事件/HTTP/Shell能力。 D15使用新申请/新窗口/独立联网许可；execution_host.next_trial沿用tasks_read+SG只读门禁，未新增UI执行能力。 D16专用host-only投影seal要求新的独立当前业务审批、If-Match、当前字段权利/角色/代码/配置、保留期；真实GET和Worker另需独立批准，未安装新批准。 | backend_tests_only | [acra_capture_host.py](<../../src/verdantrock_leads/lead_collection/acra_capture_host.py>)、[d14_acra_once.py](<../../scripts/d14_acra_once.py>)、[acra_datastore_schema.py](<../../src/verdantrock_leads/lead_collection/acra_datastore_schema.py>)、[d15_acra_once.py](<../../scripts/d15_acra_once.py>)、[identity_query.py](<../../src/verdantrock_leads/b2b_sources/acra/identity_query.py>)、[dev_acra_identity.py](<../../scripts/dev_acra_identity.py>)、[acra_identity_lookup.py](<../../src/verdantrock_leads/worker/acra_identity_lookup.py>)、[response_diagnostics.py](<../../src/verdantrock_leads/response_diagnostics.py>)、`GET /v1/experience/acra-reception` | [验收报告](<../acceptance/lead-collection/ACRA_CSV_ACCEPTANCE.md>)、[证据](<../oss/evidence/oss_01_5_05_live/response-and-scale.json>) | 2026-12-07（盘点） |

</details>

#### lead-collection

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `LEAD-FUSION` | 地图、登记及官网融合 | PARTIAL | P1 | R20 已对原真实线索当前证据范围追加双评分快照，原 1696 条保留。 | partial / partial / partial | 自动追加限当前有效正式线索。第三方商业证据、候选自动重算及真实新增准入待验。 |
| `LEAD-FORMAL-ADMISSION` | 正式销售线索准入 | PARTIAL | P1 | R20 当前真实批次预检为零新增。原正式及 CRM 关系已重开读回。 | partial / partial / partial | 一个原真实准入继续有效，新规则批次须 Owner 确认，已通过隔离接线测试。真实合资格新增样本、无人值守规则与合法字段导出待验。 |
| `LEAD-FOLLOWUP` | 正式线索结构化跟进 | IMPLEMENTED | P1 | R17 已部署并读取原生表单，写入及非空分页基于隔离样本。 | implemented / wired / wired | 原生表单已取得真实读取。隔离应用验证了跟进写入、非空分页及操作回执；真实原生写入与导出待验。 【r28】r28 隔离跟进记录保存、刷新后回读、条件检索通过，日期和历史分页未跑 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `LEAD-FUSION` | 当前许可范围内复用稳定企业身份、经营场所、证据及双评分。 | /leads/map | Windows / SG | 依权限或条件启用 / R20 正常开发宿主及原业务数据 | 原 Owner 及适用字段、来源、目的和存储边界；业务写入另行核验。 | partial_historical_native | [fusion_routes.py](<../../src/verdantrock_leads/api/fusion_routes.py>)、[fusion.py](<../../src/verdantrock_leads/enrichment/fusion.py>)、[fusion_authority.py](<../../src/verdantrock_leads/enrichment/fusion_authority.py>)、[fusion.py](<../../src/verdantrock_leads/lead_collection/fusion.py>)、[fusion_scoring.py](<../../src/verdantrock_leads/lead_collection/fusion_scoring.py>)、[scoring_settings.py](<../../src/verdantrock_leads/lead_collection/scoring_settings.py>)、[WebsiteEnrichmentPanel.tsx](<../../desktop/src/api/WebsiteEnrichmentPanel.tsx>)、[website_retention.py](<../../src/verdantrock_leads/enrichment/website_retention.py>)、`GET /v1/lead-fusion`、`GET /v1/lead-fusion/{id}`、`GET /v1/lead-fusion/scoring`、`GET /v1/lead-fusion/scoring/operations/{id}`、`POST /v1/lead-fusion/scoring`、`GET /v1/lead-fusion/relationships/{candidate_id}/{place_id}`、`GET /v1/lead-fusion/relationships/{candidate_id}/{place_id}/operations/{id}`、`POST /v1/lead-fusion/relationships/{candidate_id}/{place_id}`、`GET /v1/lead-fusion/scoring/recompute/{id}`、`GET /v1/lead-fusion/{id}/score-history`、`POST /v1/lead-fusion/scoring/recompute` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r20/acceptance.json>) | 2026-12-07 |
| `LEAD-FORMAL-ADMISSION` | 分别检查正式线索和客户库去向，采用同企业身份及可重查的准入回执。 | /leads/database?scope=formal | Windows / SG | 依权限或条件启用 / R16 读回正式线索，已验收原样本的人工准入 | 原 Owner 及适用字段、来源、目的和存储边界；业务写入另行核验。 | partial_historical_native | [formal_lead_routes.py](<../../src/verdantrock_leads/api/formal_lead_routes.py>)、[formal_leads.py](<../../src/verdantrock_leads/lead_collection/formal_leads.py>)、[dev_formal_lead_rights.py](<../../scripts/dev_formal_lead_rights.py>)、[sg_bca_leads.py](<../../src/verdantrock_leads/lead_collection/sg_bca_leads.py>)、[dev_sg_bca_leads.py](<../../scripts/dev_sg_bca_leads.py>)、[dev_safe_start.py](<../../scripts/dev_safe_start.py>)、[dev_sg_multisource.py](<../../scripts/dev_sg_multisource.py>)、[sg_multisource.py](<../../src/verdantrock_leads/lead_collection/sg_multisource.py>)、`GET /v1/formal-leads`、`GET /v1/formal-leads/{id}`、`GET /v1/formal-leads/{enterprise_id}/admission`、`GET /v1/formal-leads/operations/{operation_id}`、`POST /v1/formal-leads/{enterprise_id}/admit`、`GET /v1/formal-leads/destinations`、`GET /v1/formal-leads/batch-admission`、`GET /v1/formal-leads/batch-admission/operations/{operation_id}`、`POST /v1/formal-leads/batch-admission` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/lead-collection/evidence/sg_lead_scale_01/summary.json>) | 2026-12-07 |
| `LEAD-FOLLOWUP` | 独立跟进历史、阶段、优先级、结果、日期和操作回执。 | /leads/database?scope=formal | Windows / SG | 依权限或条件启用 / R17 已部署。跟进写入仅隔离验收。 | 原 Owner、有效来源及用途授权。保持生产与开发边界。 | partial_historical_native | [formal_lead_routes.py](<../../src/verdantrock_leads/api/formal_lead_routes.py>)、[formal_leads.py](<../../src/verdantrock_leads/lead_collection/formal_leads.py>)、`GET /v1/formal-leads/followup-operations/{operation_id}`、`GET /v1/formal-leads/{id}/followups`、`POST /v1/formal-leads/{id}/followups` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |

</details>

### 客户管理

#### 客户管理

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `CRM-CUSTOMER` | 客户主档、联系人、负责人及可靠标识去重 | PARTIAL | P2 | — | implemented / wired / wired | 已验收隔离客户主档。批量导入分配、主要联系标记和产品需求未完整接线。 |
| `CRM-FOLLOW` | 追加客户跟进、待办批次与附件缺口 | PARTIAL | P2 | — | partial / partial / partial | SG-LEAD-MULTISOURCE-CLOSURE-01 接通 DEV_LOCAL_NORMAL 的 Owner 客户跟进写入入口，沿用 CRM 客户可访问性、来源权限、跟进归属、幂等及审计。真实 Windows 客户跟进闭环待验。附件未接线；全量待办、跟进修改/删除未实现（追加新记录留痕）。共享员工选择不授予分配他人权限。通用分页回退使用固定步长，大字节行短页可能重叠，未取得大规模原生分页证据（DI-039）。 |
| `CRM-OPPS` | 商机创建编辑、阶段推进与关闭理由 | PARTIAL | P2 | — | implemented / wired / wired | 已验收隔离商机创建及关闭。报价明细、样品试验、附件及外部同步尚缺。 |
| `CRM-ANALYSIS` | 真实客户/跟进/商机统计与时间分析缺口 | PARTIAL | P2 | — | partial / partial / partial | 自定义时间范围、本月新增、全量待办、趋势、产品需求及实际收入未接线；未推算汇率、转化率或未查询国家为零。 |
| `CRM-EXPORT` | CRM受控CSV生成、历史与原生保存 | PARTIAL | P2 | — | implemented / partial / partial | 生成与重查已有原生证据；本轮CRM原生保存对话框/实际目标文件的独立验证未完成，不能声称原生保存通过。E-teams/企业微信同步未接线。 D4已实际生成/读取下载审计并出现保存对话框，但Computer Use新应用授权请求超时，CSV保存/取消及本机hash内容仍未取得完整证据；DI-037未关闭。 |
| `CRM-LEAD-LINK` | 来源准入预览、双向客户关联与解除 | PARTIAL | P2 | R20 应用冷重启读回原正式线索和 CRM 客户详情。 | implemented / wired / wired | 原真实 CRM 转换继续保留。隔离验证已覆盖解除及按同一可信内部企业键恢复关联，UEN 未获准复制时同名客户不视为匹配。真实业务授权与样本待补。 |
| `CRM-HISTORY` | 客户、商机及导出的版本历史与审计 | IMPLEMENTED | P2 | — | implemented / wired / wired | 客户历史已有独立原生检查；商机/导出历史API与UI接线经过源码核对及后端测试，未获得每个独立历史页原生断言；默认首批50条，未接历史分页UI。 原生export_created_real只证明生成并重查列表，不代表曾打开独立导出历史页。 |
| `CRM-RECEIPT` | CRM幂等写入、版本冲突与未知回执锁定 | IMPLEMENTED | P2 | — | implemented / wired / wired | D2/D3原生证据只覆盖原实现；D4跨WebView/退出窗口持久恢复与迁移冲突仅针对性测试，尚未取得本轮原生证据。本机CSV保存状态是独立原生内存回执，保存完整性仍见CRM-EXPORT限制；不以CRM业务回执推导本机文件已保存。 D4新增durable localStorage标记迁移/跨窗口存储/冲突与失败阻断共用针对性测试通过；没有把系统logout原生恢复证据移作本域所有动作的跨native进程证明。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `CRM-CUSTOMER` | 独立手动主档读写、名称/注册标识检索、分类/状态/负责人筛选；联系人ID由服务端分配。负责人变更在一个事务内调整子记录，不能用姓名证明主体相同。 | /customers/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/schema`、`GET /v1/crm/employees`、`GET /v1/crm/customers`、`POST /v1/crm/customers`、`GET /v1/crm/customers/{id}`、`PUT /v1/crm/customers/{id}` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d2/integrity.json>) | 2026-12-07 |
| `CRM-FOLLOW` | 追加式跟进内容、方式、时间、继承负责人及下一步计划；当前批次的待跟进/日历仅本地视图，不代表全量待办。 | /customers/follow | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | partial_historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/followups`、`POST /v1/crm/followups`、`GET /v1/crm/customers`、`GET /v1/crm/employees` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d2/integrity.json>) | 2026-12-07（盘点） |
| `CRM-OPPS` | 客户关联商机、继承负责人、Decimal金额/独立币种、六阶段、成交或流失关闭理由；结束阶段不能回开，版本冲突不能覆盖。 | /customers/opps | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/opportunities`、`POST /v1/crm/opportunities`、`GET /v1/crm/opportunities/{id}`、`PUT /v1/crm/opportunities/{id}`、`GET /v1/crm/customers`、`GET /v1/crm/employees` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d2/integrity.json>) | 2026-12-07 |
| `CRM-ANALYSIS` | 服务端国家/归属权限下的计数、分类及负责人分布、阶段及独立币种预计金额；未接指标保持未知。 | /customers/overview；/customers/analysis | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | partial_historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/stats`、`GET /v1/crm/customers`、`GET /v1/crm/followups` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d2/e2e.json>) | 2026-12-07（盘点） |
| `CRM-EXPORT` | 按国家/归属/业务类型生成真实CSV；限量与字节预算、公式注入防护、请求员工专属回执及下载审计；原生新文件保存复用受控边界。 | /customers/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | partial_historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/exports`、`POST /v1/crm/exports`、`GET /v1/crm/exports/{id}`、`GET /v1/crm/exports/{id}/history`、`GET /v1/crm/exports/{id}/download` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d4/verification.json>) | 2026-12-07（盘点） |
| `CRM-LEAD-LINK` | 线索表/详情添加客户，服务端重核许可和Sales资格、重复候选及显式确认；客户详情显示多来源关联/当前资格和原线索入口。解除只改变关系，保留双方记录、来源与审计。 明确矛盾的可靠注册标识或绕过另一可靠匹配选择其他客户，confirmed也不能放行（identity_conflict409）。 | /leads/database；/customers/database | Windows / SG | 依权限或条件启用 / R17 正常模式接通范围化解除 | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | partial_historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、`GET /v1/crm/lead-links`、`POST /v1/crm/lead-links/preview`、`POST /v1/crm/lead-links`、`POST /v1/crm/lead-links/{id}/unlink` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r20/acceptance.json>) | 2026-12-07 |
| `CRM-HISTORY` | 各资源权限下读取真实revision/action/actor/at；不以Toast代替已持久化的业务回执。 | /customers/database；/customers/opps；CRM导出面板 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | partial_historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/customers/{id}/history`、`GET /v1/crm/opportunities/{id}/history`、`GET /v1/crm/exports/{id}/history` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d2/e2e.json>) | 2026-12-07（盘点） |
| `CRM-RECEIPT` | 员工维度pending只存操作元数据；固定原生操作枚举、原operation_id查询。未知结果禁止重发/换号；PUT/unlink使用If-Match，写入/审计/回执原子事务。；D4将actor范围pending迁移为localStorage持久化，检测旧sessionStorage冲突并失败关闭。 | CRM五页与线索客户关联面板 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端复用员工身份：admin/sales写，readonly只读；国家范围、销售本人归属、启用员工目录；CRM仅development隔离根装配，来源许可与Sales资格独立重核。 | partial_historical_native | [service.py](<../../src/verdantrock_crm/service.py>)、[repository.py](<../../src/verdantrock_crm/repository.py>)、[models.py](<../../src/verdantrock_crm/models.py>)、[crm_routes.py](<../../src/verdantrock_leads/api/crm_routes.py>)、`GET /v1/crm/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D2_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d2/integrity.json>) | 2026-12-07（盘点） |

</details>

### 材料研发

#### 材料研发

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `MATERIAL-PRODUCT` | 产品、项目、版本及阶段 | IMPLEMENTED | P2 | — | implemented / wired / wired | 产品/项目核心已接；产品编辑/项目创建原生验证，项目编辑各分支未独立取证。评论/通知没有真实实现，不从演示推断成功。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-EXPERIMENT` | 试验记录、模板、计算与判定 | PARTIAL | P2 | — | partial / partial / partial | 创建模板/配方/试验原生验证；各类编辑、比较拒绝有后端证据但并非全部独立原生实测。自动计算、单位换算和科学判定未实现。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-EXPERIMENT-EXPORT` | 试验PDF与批量导出 | BLOCKED | P2 | — | missing / blocked / blocked | 试验PDF、批量报告导出无正式服务，真实工作区按钮明确未接线；原模板演示单独保留，无模拟业务成功。 |
| `MATERIAL-FILES` | 文件上传、下载、预览与全文搜索 | PARTIAL | P2 | — | partial / partial / partial | PDF原生上传/保存/取消/独立hash通过；PDF/Office仅元数据预览，PNG/JPEG≤1MiB有界图片预览已实现但未独立原生取证。全文搜索、旧DOC/XLS、复杂解析延期。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-FILE-MANAGE` | 文件版本、复制、移动、改名、删除与新目录 | PARTIAL | P2 | — | partial / partial / partial | 文件夹创建、文件改名/新版本/历史保存原生通过；文件夹编辑/目录移动各分支未独立原生取证。复制/归档/删除/回滚禁用，跨范围移动拒绝，原用户文件不覆盖。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-PLAN` | 研发计划、依赖、排期与提醒 | PARTIAL | P2 | — | partial / partial / partial | 带任务的计划创建及四种视图原生通过；各进度/任务编辑、月周切换未逐个独立原生验证。依赖自动排程、拖拽和通知未接线。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-RESULTS` | 研发成果、版本与审核回滚 | PARTIAL | P2 | — | partial / partial / partial | 创建与试验/文件关联原生通过；成果编辑/比较拒绝和附件版本不漂移有后端测试，未逐个独立原生验证。审核/正式发布/回滚/打包导出未接线。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-SUMMARY` | 研发指标、项目进度与动态 | PARTIAL | P2 | — | partial / partial / partial | 实际统计与9类查询一致；未实现时间趋势、预测、正式业务绩效、待审批提醒或完整审计动态流。未知不填演示数字。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 |
| `MATERIAL-RECEIPT` | 研发写入回执、去重与审计恢复 | IMPLEMENTED | P2 | — | implemented / wired / wired | D2/D3原生证据只覆盖原实现；D4跨WebView/退出窗口持久恢复与迁移冲突仅针对性测试，尚未取得本轮原生证据。完整进程崩溃/断电恢复和开发身份到期后原库继续入口未全覆盖；不扩大为生产可用。 D4新增durable localStorage标记迁移/跨窗口存储/冲突与失败阻断共用针对性测试通过；没有把系统logout原生恢复证据移作本域所有动作的跨native进程证明。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `MATERIAL-PRODUCT` | 产品/项目新增编辑、负责人、阶段/状态/版本及审计 | /material/products | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/products`、`POST /v1/material/products`、`GET /v1/material/products/{id}`、`PUT /v1/material/products/{id}`、`DELETE /v1/material/products/{id}`、`GET /v1/material/products/{id}/history`、`GET /v1/material/projects`、`POST /v1/material/projects`、`GET /v1/material/projects/{id}`、`PUT /v1/material/projects/{id}`、`DELETE /v1/material/projects/{id}`、`GET /v1/material/projects/{id}/history` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-EXPERIMENT` | 试验批次、指标模板、配方与原材料、方法条件及不可变证据快照 | /material/experiments | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/templates`、`POST /v1/material/templates`、`GET /v1/material/templates/{id}`、`PUT /v1/material/templates/{id}`、`DELETE /v1/material/templates/{id}`、`GET /v1/material/templates/{id}/history`、`GET /v1/material/formulas`、`POST /v1/material/formulas`、`GET /v1/material/formulas/{id}`、`PUT /v1/material/formulas/{id}`、`DELETE /v1/material/formulas/{id}`、`GET /v1/material/formulas/{id}/history`、`GET /v1/material/trials`、`POST /v1/material/trials`、`GET /v1/material/trials/{id}`、`PUT /v1/material/trials/{id}`、`DELETE /v1/material/trials/{id}`、`GET /v1/material/trials/{id}/history` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-EXPERIMENT-EXPORT` | 试验PDF与批量导出 | /material/experiments | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |
| `MATERIAL-FILES` | 受控资料上传、下载、元数据及有界预览 | /material/files | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/files`、`POST /v1/material/files`、`GET /v1/material/files/{id}`、`PUT /v1/material/files/{id}`、`DELETE /v1/material/files/{id}`、`GET /v1/material/files/{id}/history`、`POST /v1/material/files/{id}/versions`、`GET /v1/material/files/{id}/download` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-FILE-MANAGE` | 分类文件夹、改名/同范围目录变更、不可变版本与历史 | /material/files | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/folders`、`POST /v1/material/folders`、`GET /v1/material/folders/{id}`、`PUT /v1/material/folders/{id}`、`DELETE /v1/material/folders/{id}`、`GET /v1/material/folders/{id}/history`、`GET /v1/material/files`、`POST /v1/material/files`、`GET /v1/material/files/{id}`、`PUT /v1/material/files/{id}`、`DELETE /v1/material/files/{id}`、`GET /v1/material/files/{id}/history`、`POST /v1/material/files/{id}/versions`、`GET /v1/material/files/{id}/download` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-PLAN` | 项目计划、任务负责人/日期/里程碑/进度状态及多视图 | /material/plan | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/plans`、`POST /v1/material/plans`、`GET /v1/material/plans/{id}`、`PUT /v1/material/plans/{id}`、`DELETE /v1/material/plans/{id}`、`GET /v1/material/plans/{id}/history` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-RESULTS` | 成果关联试验/文件、不可变快照、版本历史及受控兼容性比较 | /material/results | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/results`、`POST /v1/material/results`、`GET /v1/material/results/{id}`、`PUT /v1/material/results/{id}`、`DELETE /v1/material/results/{id}`、`GET /v1/material/results/{id}/history` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-SUMMARY` | 真实研发对象数量、项目/计划状态、文件字节及记录入口 | /material/overview | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅独立隔离研发库；现有management验证员工UUID/当前会话。admin/researcher共享研发读写，readonly读/下载，sales拒绝；负责人有效，幂等/If-Match/审计与来源业务边界保留。无按项目保密ACL或生产身份。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/stats`、`GET /v1/material/projects`、`GET /v1/material/trials`、`GET /v1/material/results` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |
| `MATERIAL-RECEIPT` | 跨研发记录的原回执查询、未知结果锁、幂等并发及历史审计；不重发不确定写入；D4将actor范围pending迁移为localStorage持久化，检测旧sessionStorage冲突并失败关闭。 | /material/* | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 原回执按当前员工/操作ID隔离；服务端重新核验角色，原生拒绝重复投递。无法确认本机保存时保持锁定，不重新下载；不含生产授权。 | partial_historical_native | [models.py](<../../src/verdantrock_material/models.py>)、[repository.py](<../../src/verdantrock_material/repository.py>)、[service.py](<../../src/verdantrock_material/service.py>)、[material_routes.py](<../../src/verdantrock_leads/api/material_routes.py>)、`GET /v1/material/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D3_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d3/e2e.json>) | 2026-12-07（盘点） |

</details>

### 系统设置

#### 配置管理

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `CONFIG-COUNTRY` | 国家 | COMPLETED | P1 | 现有证据覆盖配置草稿。发布和真实任务使用范围单独验收。 | implemented / wired / wired | 仅采集配置页接线，来源/系统设置页仍未接线；保存不发布或修改Worker。引用目录上限1000项，超出关闭相关写入；跨大样本分页未原生验证。 D5新副本已有SG草稿编辑回读已实测，重复新增SG被409拒绝。 长期要求：一键多国家参数须由后台按员工/来源授权验证；当前单国家配置不等于多国家任务已接通。 D18按后台启用目录/员工范围选择单或多国家，实际国家/父子关系服务端重验。 |
| `CONFIG-REGION` | 多层地区 | COMPLETED | P1 | 现有证据覆盖配置草稿。发布和真实任务使用范围单独验收。 | implemented / wired / wired | 仅采集配置页接线，来源/系统设置页仍未接线；保存不发布或修改Worker。引用目录上限1000项，超出关闭相关写入；跨大样本分页未原生验证。 地区仅已保存草稿而非官方目录；切国清空旧引用，稳定key由业务命名，UUID由服务器生成。 长期要求：国家切换、父子地区/城市与已有配置由后台验证，不用演示地区充权威目录。 D18跨国家父子地区配置引用、禁用/失效重验；示例层级不是权威行政目录。 |
| `CONFIG-INDUSTRY` | 行业优先级 | COMPLETED | P1 | 现有证据覆盖配置草稿。发布和真实任务使用范围单独验收。 | implemented / wired / wired | 仅采集配置页接线，来源/系统设置页仍未接线；保存不发布或修改Worker。引用目录上限1000项，超出关闭相关写入；跨大样本分页未原生验证。 长期要求：行业与任务目标/规则编译保持同一权威；新日常执行尚未验收。 D18选择现有行业及优先级，不在前端另算业务质量或资格。 |
| `CONFIG-KEYWORD` | 多语言关键词与排除词 | COMPLETED | P1 | 现有证据覆盖配置草稿。发布和真实任务使用范围单独验收。 | implemented / wired / wired | 仅采集配置页接线，来源/系统设置页仍未接线；保存不发布或修改Worker。引用目录上限1000项，超出关闭相关写入；跨大样本分页未原生验证。 长期要求：自动/手动共享真实多语言关键词及排除词配置，任务适配仍待集中实施。 D18引用现有多语言关键词和排除词配置；真实Provider关键词执行未开放。 |
| `CONFIG-SEARCH_RULE` | 组合搜索规则 | COMPLETED | P1 | 现有证据覆盖配置草稿。发布和真实任务使用范围单独验收。 | implemented / wired / wired | 仅采集配置页接线，来源/系统设置页仍未接线；保存不发布或修改Worker。引用目录上限1000项，超出关闭相关写入；跨大样本分页未原生验证。 长期要求：去重/质量条件及规则与已发布执行绑定，不在UI另算准入。 D18复用现有配置和预算约束；去重/质量不接受客户端放宽规则。真实来源编译入库不由离线控制证明。 |
| `CONFIG-PROVIDER` | Provider用途与优先级 | COMPLETED | P1 | 现有证据覆盖配置草稿。发布和真实任务使用范围单独验收。 | implemented / wired / wired | 仅采集配置页接线，来源/系统设置页仍未接线；保存不发布或修改Worker。引用目录上限1000项，超出关闭相关写入；跨大样本分页未原生验证。 D5来源卡深链与本批provider精确定位已原生验证，不是全量查找或执行授权。 长期要求：来源优先级只在已授权范围编译；新增来源/凭据/用途仍须管理员管理，配置保存不执行。 D18目录中真实Provider明确blocked，仅fixture离线可执行，优先序参数不代表多来源真实执行已验收。 |
| `CONFIG-EXECUTION_POLICY` | 时区调度、频率与预算策略 | IMPLEMENTED | P1 | — | implemented / wired / wired | 旧模块页证据保留，D4新增设置页只读投影尚未取得本轮原生证据。保存配置不发布/激活/启动Worker；新设置入口只读当前执行策略批次。 长期要求：每日频率/具体多时段/时区、每次目标、每日请求/费用、自动暂停需完整编排；自动关闭不影响合法手动，草稿保存不启用。 D18引用原配置策略预算，任务时刻仍在原Worker权威；不存在设置页第二套执行开关。真实策略发布和生产授权不升级。 【r28】隔离每日计划草稿，未发布 |
| `CONFIG-BATCH` | 配置批量创建 | PARTIAL | P2 | — | implemented / wired / wired | 原生隔离批量创建已有证据。批量修改和启停入口未接线。 |
| `CONFIG-REVISION` | 版本历史与激活状态 | PARTIAL | P2 | — | implemented / wired / wired | 可读取版本元信息。历史全值回滚及发布激活尚未交付。 |
| `CONFIG-DELETE` | 删除配置 | BLOCKED | P2 | — | missing / blocked / blocked | M3 Typed API没有DELETE；不调用旧CLI旁路，不伪成功。 |
| `CONFIG-RECEIPT` | 配置保存回执与不确定结果查询 | IMPLEMENTED | P1 | — | implemented / wired / wired | 查无回执仍锁定，人工对账终态未接入；整进程崩溃组合未穷尽。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `CONFIG-COUNTRY` | 国家 | /leads/config | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | Windows 隔离采集设置的国家草稿保存与读回 | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e-readback.json>) | 2026-12-07 |
| `CONFIG-REGION` | 多层地区 | /leads/config | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | Windows 隔离采集设置的地区草稿保存与读回 | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e-readback.json>) | 2026-12-07 |
| `CONFIG-INDUSTRY` | 行业优先级 | /leads/config | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | Windows 隔离采集设置的行业优先级草稿保存与读回 | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e-readback.json>) | 2026-12-07 |
| `CONFIG-KEYWORD` | 多语言关键词与排除词 | /leads/config | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | Windows 隔离采集设置的多语言关键词及排除词草稿保存与读回 | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e-readback.json>) | 2026-12-07 |
| `CONFIG-SEARCH_RULE` | 组合搜索规则 | /leads/config | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | Windows 隔离采集设置的组合搜索规则草稿保存与读回 | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e-readback.json>) | 2026-12-07 |
| `CONFIG-PROVIDER` | Provider用途与优先级 | /leads/config | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | Windows 隔离采集设置的来源用途和优先级草稿保存与读回 | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e-readback.json>) | 2026-12-07 |
| `CONFIG-EXECUTION_POLICY` | 时区调度、频率与预算策略 | /leads/config；/settings/module/leads | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | partial_historical_native | [contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configuration-schema`、`GET /v1/configurations`、`GET /v1/configurations/{id}`、`POST /v1/configurations`、`PUT /v1/configurations/{id}` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4c1/integrity.json>) | 2026-12-07（盘点） |
| `CONFIG-BATCH` | 配置批量创建 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、`POST /v1/configurations/batch` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e.json>) | 2026-12-07 |
| `CONFIG-REVISION` | 版本历史与激活状态 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/configurations/{id}/history`、`GET /v1/configurations/{id}/activation` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e.json>) | 2026-12-07 |
| `CONFIG-DELETE` | 删除配置 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |
| `CONFIG-RECEIPT` | 沿用commands和原操作key恢复超时/renderer中断的配置保存；未知结果锁定，不重发 | /leads/config | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`GET /v1/configurations/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D1_4C1_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c1/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 系统设置

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `SETTINGS-GLOBAL` | 全局自动采集、全停/保护/同步策略 | PARTIAL | P3 | — | partial / partial / partial | 只读权威概览已接线；全局调度、全停、自动同步、重试/保留策略仍缺独立写契约。草稿不等于发布/激活或Worker已采用；不能相加未知来源额度。D4本轮原生设置入口未验证。 【r28】系统设置、线索参数与预算联动通过，未修改 Windows 启动 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SETTINGS-GLOBAL` | 全局自动采集、全停/保护/同步策略 | /settings/module/leads | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 计划/预算沿原任务权限；来源read+国家范围，执行策略仅admin。当前首个授权国家/当前有界批次，无第二套设置库。 | not_verified | [experience_routes.py](<../../src/verdantrock_leads/api/experience_routes.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、[service.py](<../../src/verdantrock_leads/worker/service.py>)、`GET /v1/worker/plans`、`GET /v1/experience/providers`、`GET /v1/configurations` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>) | 2026-12-07（盘点） |

</details>

#### 通知审计

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `NOTIFY-INBOX` | 通知查询与已读 | PARTIAL | P2 | — | implemented / wired / wired | 消息接入与全量通知操作的当前运行证据尚未齐备。仅保留已验证范围。 |
| `AUDIT-GLOBAL` | 管理员统一审计查询 | IMPLEMENTED | P2 | — | implemented / wired / wired | 管理域审计API读取及账户页真实审计已取证；不是CRM/研发/Worker全部账本的统一全集，各模块独立历史仍保留。审计筛选/大分页未独立原生取证。 |
| `NOTIFY-PREFS` | 通知偏好、频率与推送渠道 | BLOCKED | P3 | — | missing / blocked / not_wired | ProfileWrite无通知偏好字段；邮件/企业微信/OS通知、频率、提示音和投递策略无契约，未接线且未启动投递。 长期要求：异常通知/自动暂停策略复用现有服务，未具备契约的通知项不得伪装保存；外部邮件/企业微信仍未开放。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `NOTIFY-INBOX` | 通知查询与已读 | /settings/notifications；/workbench | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | GET按当前employee_id过滤；标记前服务端owned再次校验，If-Match/幂等/当前actor回执。只读记录，不授予外部投递。 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`GET /v1/notifications`、`POST /v1/notifications/{id}/read`、`GET /v1/me/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D4_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d4/e2e.json>) | 2026-12-07 |
| `AUDIT-GLOBAL` | 管理员统一审计查询 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端admin专属GET /audit；以当前/me实际角色显隐；其他角色403不回退Mock。 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/audit` | [验收报告](<../acceptance/d-series/D4_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d4/e2e-core.json>) | 2026-12-07（盘点） |
| `NOTIFY-PREFS` | 通知偏好、频率与推送渠道 | /settings/notifications | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 不把前端默认值或企业强制标签作为服务器策略；无通知偏好写权限。 | not_verified | — | — | 2026-12-07（盘点） |

</details>

### 桌面客户端

#### 本地外壳

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `RELEASE` | 正式安装、签名、自动更新与macOS实机 | BLOCKED | P3 | — | missing / missing / not_applicable | 签名、发布批准、自动更新及 macOS 实机证据均未齐备。 |
| `SHELL-NAV` | 五主导航、22路由、Tabs/Modal/Drawer本地交互 | IMPLEMENTED | P2 | — | not_applicable / local_only / not_applicable | 布局/本地交互有效不等于该模块业务接线；共享组件及动态模板见控件附表 |
| `SHELL-APPEARANCE` | 主题、密度、字号、缩放与减少动效 | IMPLEMENTED | P2 | — | not_applicable / local_only / not_applicable | localStorage全窗口偏好，不等于员工UUID隔离或后端profile同步；部分预留字段需后续独立核验 |
| `SHELL-CONNECTION` | 健康/版本、断连/重连、超时/权限反馈 | IMPLEMENTED | P1 | — | implemented / wired / wired | D4增加系统/工作区固定错误解释与system接线状态文案；历史断线/权限证据不代替D4新错误分支原生验收。 D4已实测原库恢复与过期/撤销后的新合法fixture会话；不更改原角色/国家/来源授权，HMR及生产身份不据此通过。 |
| `SHELL-ERROR` | 启动/渲染错误恢复 | IMPLEMENTED | P2 | — | not_applicable / local_only / not_applicable | — |
| `DESKTOP-LOGIN-STARTUP` | Windows 登录启动与整机恢复 | BLOCKED | P1 | R20 已区分低完整性启动链与普通用户注册表权限。普通用户安装及整机恢复待实测。 | implemented / partial / not_applicable | 当前宿主低完整性，Windows 拒绝写入当前用户 Run 项。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `RELEASE` | 正式安装、签名、自动更新与macOS实机 | 现有22页保持 | Windows、macOS / UNKNOWN | 当前停用 / 正式发行待批准 | Deferred / Pending Owner Approval；需明确发行批准，当前无发行授权。 | not_verified | — | — | 2026-12-07 |
| `SHELL-NAV` | 五主导航、22路由、Tabs/Modal/Drawer本地交互 | 全部22页 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地展示，无业务权限授予 | local_only | — | [验收报告](<../acceptance/d-series/D1_1_D1_2_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/ui-sidebar/e2e.json>) | 2026-12-07（盘点） |
| `SHELL-APPEARANCE` | 主题、密度、字号、缩放与减少动效 | /settings/appearance | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地设置，无服务端身份 | local_only | — | [证据](<../../desktop/evidence/ui-sidebar/e2e.json>) | 2026-12-07（盘点） |
| `SHELL-CONNECTION` | 健康/版本、断连/重连、超时/权限反馈 | 全局连接条 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [app.py](<../../src/verdantrock_leads/api/app.py>)、`GET /v1/health`、`GET /v1/session` | [证据](<../../desktop/evidence/d4/e2e-core.json>) | 2026-12-07（盘点） |
| `SHELL-ERROR` | 启动/渲染错误恢复 | 全局 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 固定窗口内导航，无通用执行 | not_verified | — | — | 2026-12-07（盘点） |
| `DESKTOP-LOGIN-STARTUP` | 普通用户登录恢复统一宿主及原队列，支持受控启用和关闭。 | — | Windows / SG | 当前停用 / R20 保留原登录启动控制，低完整性预检拒绝 | 原 Owner、有效来源及用途授权。保持生产与开发边界。 | not_verified | [dev_windows_login_startup.py](<../../scripts/dev_windows_login_startup.py>)、[windows_dev.py](<../../scripts/windows_dev.py>) | [验收报告](<../acceptance/oss/OSS-01.5.6-LIVE-R20_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r20/acceptance.json>) | 2026-12-07 |

</details>

#### 隔离开发工作区

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `WORKSPACE-DEVELOPMENT` | 持久化工作区创建、历史接纳、命名与所属服务管理 | PARTIAL | P1 | — | implemented / partial / partial | 纯固定本机IPC，按现有目录wired须有HTTP的语义记partial/apis空，不伪挂HTTP或改gate。创建/接纳/命名/真实新窗口连接/恢复旧资料/所属停止已原生验证；无management旧目录、未知schema、跨机/备份/断电磁盘满、第二审批fixture与HMR完整原生仍未覆盖。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 D19增加阶段诊断和60/90/25秒有界预算，所有所属子进程清理及stop_incomplete真实反馈，孤儿归属阻断。原工作区恢复及最终EXE只读重启通过；历史超时精确卡点仍未知，不影响保留原证据。 D20只读核验实际D19 EXE hash、原manager nonce及同目录API/management/Worker绑定；D5为静态窗口标题，不是当前工作区名。未迁移，也未进行新的原生业务验收。 D24：日常启动器在原工作区重开，API run 保留。真实采集、生产权限及D25故障复验不在本轮。 D25 原日常启动器和工作区关闭后重开，保留所属 supervisor；组件退出仅由该 supervisor 有界恢复。电脑停机通过固定时钟验证。 D26.5 日常启动器验证重建开发产物与现有 DEV_LOCAL。 D26.5.1 经日常启动器显式参数启动独立合成验收窗口，并完成关闭重开；原日常进程和工作区保持。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 OWNER-DEV-BOOTSTRAP：实际DEV_LOCAL唯一Owner登记及旧EXE关窗重开复用已验证；更新后原生自动进入需重新打包。D22恢复状态保持原范围。 OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE：新 Debug EXE 已通过候选冷启动、关窗重开、显式注销和恢复；日常启动器已按专用路径与摘要打开工作台。D22 的恢复状态沿用原范围。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `WORKSPACE-DEVELOPMENT` | 本机开发宿主固定api_workspace IPC：list/create/adopt/rename/open/status/stop/receipt；历史库校验、合法fixture续用、独立服务归属、Worker暂停策略与原操作回执。 | 全局管理工作区Modal；无API身份启动时可用 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | debug开发宿主固定ROOT/role/exe；renderer无路径/角色/端口/凭证输入。仅验证过的目录、版本、数据库归属与所属进程；新fixture会话不复活旧token或重授被停用角色。 | partial_historical_native | [d4_workspaces.py](<../../scripts/d4_workspaces.py>)、[windows_dev.py](<../../scripts/windows_dev.py>)、[workspaces.rs](<../../desktop/src-tauri/src/workspaces.rs>)、[d24_environment.py](<../../scripts/d24_environment.py>)、[dev_local_owner.py](<../../scripts/dev_local_owner.py>) | [验收报告](<../acceptance/oss/OSS-01.5.2.5_ACRA_FILTERED_DOWNLOAD_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/platform/evidence/owner_native_package/native-launch-verification.json>) | 2026-12-07（盘点） |

</details>

### 后端与公共基础能力

#### Worker

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `WORKER-PLANS` | 计划列表及配置详情 | IMPLEMENTED | P2 | R19 两个离线来源按多个时段运行并跨 UTC 日生成独立时段。真实联合定时待验。 | implemented / wired / wired | 旧模块页证据保留，D4新增设置页只读投影尚未取得本轮原生证据。仅隔离已有计划/运行；不宣称真实Provider调度已获授权 D5补真实分页/过滤入口；原历史证据保留，新正向多页/全部游标分支未取得原生证据。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：自动采集开关、日频/时间与真实来源运行状态需统一接线；已有隔离计划历史不能证明日常生产调度。 D18以原计划/运行关联多国家任务，自动开关、多时隙、下次时间与原日志可见，旧API保留；真实来源常设调度未开放。 D25 原计划按 IANA 时区、DST 和固定时钟补跑。DEV_LOCAL 单计划最多补最近一个一小时内的时隙；并发去重后端通过。 D26.4 合成自动计划沿用原时隙和队列，和手动任务共享授权与预算。 D26.5 原计划编辑、启停及历史保留，按工作区权限允许。 |
| `WORKER-HISTORY` | 执行历史与运行详情 | IMPLEMENTED | P2 | 真实 ACRA 与 Overture 源执行、提交回执和等待额度已可查询。 | implemented / wired / wired | 原运行状态与目标测试提交分别展示，可从原执行ID查询持久回执；不能把target commit当作Worker完成或生产业务成功。 D10：封闭OSM许可包分支已实现；仅pending准备与历史查询有原生证据，真实源正向待批。原功能状态不提升。 D12新接收能力另列SOURCE-ACRA-RECEPTION；不提升本项旧采集/真实新入库/生产状态。 长期要求：父任务/子运行及已保存结果可追溯，采集目标不视为完成数；此新增聚合未验收。 D18原子运行/日志链接及重启回读；累计处理与唯一离线记录单列，真实净新增始终0。 D24：重新打开后原生读取同一任务与六条子运行。真实采集、生产权限及D25故障复验不在本轮。 D25 原生重开读回原任务、运行和状态；配置修订保留，真实来源和正式发布未执行。 D26.5 原运行日志与历史详情入口接同一 Usage ID。 【r28】r26 共 101 次执行，100+1 翻页返回，单击打开执行 |
| `WORKER-LOGS` | 有界运行日志 | IMPLEMENTED | P2 | — | implemented / wired / wired | 仅隔离已有计划/运行；不宣称真实Provider调度已获授权 D5补真实分页/过滤入口；原历史证据保留，新正向多页/全部游标分支未取得原生证据。 长期要求：实时进度需标更新时间、在途与断连状态，现有手动刷新/历史读取不能证明实时业务推送。 D18任务统一面板4秒轮询，带更新时间/断连写锁，原运行日志/结果链接；不是实时push或真实Provider健康证明。 D26.5 运行日志详情可读取原运行 Usage 与执行证据。 【r28】r26 有界日志页往返。末页空翻已修，r28 接口回归通过，最新窗口待复验 |
| `WORKER-BUDGET` | 配额、预算和阻断原因 | IMPLEMENTED | P2 | R21 在原宿主读回 ACRA 的 UTC 日账本 26/30。下一分片最多预留 6 次，余 4 次时等待额度。 | implemented / wired / wired | 仅隔离已有计划/运行；不宣称真实Provider调度已获授权 长期要求：自动/手动/多来源共享每日及授权总额度和费用限制；隔离账本不等于真实Provider计费与配额。 D18同一Worker UsageLedger事务内共享任务/员工委托/每日上限，含未知预留；真实费用未联调，本轮0实际外部请求。 D26.3 原查询增加合成维度和 operation/Usage ID 读回；专项验证同账户跨国、跨来源、并发及失败回滚。新维度无桌面接线，旧预算界面保持。 D26.4 发送交接复验原预留；手动自动和多 Worker 共用同一 provider_usage，真实预算上线待历史归属。 D26.5 新增固定原账本查询和预算维度；DEV_LOCAL 原生回读旧账本，D26.3 现代分项在隔离后端测试。 D26.5.1 Windows 原生读取公司预算及同一 Usage 1，刷新和关闭重开后仍为 UNKNOWN 并保留占用；其他维度不提升验收状态。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.2：原Key恢复/回执绑定/受租约检查点补全已完成后端合成验收；本轮无Windows新原生证据、无真实来源或生产授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 【r28】r28 隔离预算维度、范围键、刷新通过。真实旧账本不提供剩余额度 |
| `WORKER-CHECKPOINT` | 检查点、租约心跳与对账状态 | IMPLEMENTED | P2 | R21 只读核对原 Worker Authority、零活动租约、零在途 ACRA 执行及 4 份原 Owner 终结凭证。真实跨日续接待额度窗口。 | implemented / wired / wired | D7持久intent/原回执恢复的异常分支有后端测试；原生证明重启读取，不声称所有崩溃点原生全测。 长期要求：运行暂停/停止/关闭窗口及Worker重启复用检查点和原回执，未知事务不盲目派发。 D18原生同run检查点暂停/继续；后端unknown、并发、停止收尾验证；不重放未知请求。 D25 Worker 两次真实退出，用原 ID 恢复并分别完成三个步骤；已提交检查点未重复处理。 D26.4 合成重启保留原运行与 Usage ID；未决发送不释放、不重发。 D26.5 显示原执行引用、Usage ID 及待对账。Windows 读取原旧预留，现代 UNKNOWN 走合成后端验证。 D26.5.1 Windows 原生回读同一 Run 与 Usage/Operation 证据；在途控制和检查点续跑未获同一运行的原生证据。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.2：原Key恢复/回执绑定/受租约检查点补全已完成后端合成验收；本轮无Windows新原生证据、无真实来源或生产授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 【r28】r26 真实历史页签读取 heartbeat_at 和 checkpoint，展开待对账原执行 |
| `WORKER-CREATE` | 新建任务 | IMPLEMENTED | P1 | — | implemented / wired / wired |  D5以真实可信地区和schema保存新暂停offline_fixture计划，零联网参数；不是Provider任务执行。 长期一键多国家/净新增目标独立任务缺口见COLLECT-MANUAL-TARGET；不把离线新建计划当真实员工一键采集。 D18一键任务按可信配置派生原子计划/运行，旧新建离线计划入口保留；不会将真实源选择偷偷替换fixture。 |
| `WORKER-UPDATE` | 修改任务及时间设置 | IMPLEMENTED | P1 | — | implemented / wired / wired |  长期要求：目标/预算/国家/来源变更须现有权限、版本与授权范围验证，不能更新计划绕过执行审批。 D18闲置时刻变更同步更新spec/hash/派生synthetic授权；有在途/排队/暂停/未知运行时改变时刻409，只切自动不改在途定义。 D26.5.1 原生日常启动器的独立验收窗口已编辑合成计划，收到持久回执并核对修订。 |
| `WORKER-ENABLE` | 启用计划 | PARTIAL | P1 | — | implemented / wired / wired | 已有单项启用。批量启用与适用真实多来源运行仍需交付。 |
| `WORKER-PAUSE` | 暂停计划 | PARTIAL | P1 | — | implemented / wired / wired | 已支持计划级单项暂停。批量暂停与适用真实运行尚待交付。 |
| `WORKER-TRIGGER` | 手动触发已有计划 | IMPLEMENTED | P1 | — | implemented / wired / wired | 无真实Provider；暂停/许可/预算/未知请求门禁保留。 长期需求澄清：现有触发已有计划不等于醒目一键多国家采集及净新增目标；后者另记COLLECT-MANUAL-TARGET。 D18原生关闭自动后仍可手动开始；沿原Worker/同一预算及回执，不绕过D17研究或真实来源批准。 D26.4 合成手动任务使用同一围栏与账本，自动开关不影响手动。 |
| `WORKER-CANCEL` | 停止已有运行 | IMPLEMENTED | P1 | — | implemented / wired / wired | 仅等待检查点正向原生验收；在途取消约束沿用Worker。 长期要求：复用cancel验证停止后禁止新请求，在途/事务/未知结果真实收尾；现有检查点证据不泛化为全部真实在途场景。 D18任务级停止取消原子运行，实际状态与请求状态分离；unknown保持对账，不显示假完成。 D24：两个未完成运行取消并保留，父任务停止。真实采集、生产权限及D25故障复验不在本轮。 D25 在途停止和未知保持对账由定向测试覆盖；沿用历史原生操作证据。 D26.5.1 原生停止上层合成任务并在重开后回读；同一在途子运行停止未获本轮原生证据。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 【r28】r28 在安全检查点停止 BCA，未对在途请求执行取消 |
| `WORKER-RESUME` | 安全恢复及人工对账 | IMPLEMENTED | P1 | — | implemented / wired / wired | unknown外部请求unsafe_resume原生拒绝；不提供强行解锁。 长期需求澄清：当前只支持符合条件的blocked/interrupted安全恢复，非普通运行暂停后继续；不得强制解锁未知请求。 D18普通暂停后继续为独立控制；旧等待/异常安全恢复规则保留，unknown不允许强制恢复。 D25 在原工作区验证 Worker 独立恢复；过期授权与配置冲突由定向测试拒绝，未知未重发。 【r28】r28 同进程恢复 BCA，未知请求不重发 |
| `WORKER-AUTHORITY` | 执行授权安装、绑定、撤销及来源政策 | IMPLEMENTED | P0 | 原 Owner 实际签发可验证的 ACRA 批次和 Overture 有限期授权，执行据此领取。 | implemented / wired / wired | 仅synthetic隔离授权；生产未开放。 D5已安装m2_fixture授权详情读取实测，安装/撤销未在本轮重测。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：集中常设授权内员工正常执行无需逐次负责人批准；当前synthetic StandingAuthorization及researcher无tasks_write不能冒充正式员工执行。须范围化授权衔接，不能普遍授admin或放宽fixture。 D18新增员工离线委托见COLLECT-STANDING-DELEGATION；旧来源权利审批/Worker绑定不由此放宽，生产依然未授权。 D26.2 只实现独立合成管理授权，未创建 Worker 执行引用或启用预算、真实传输；旧合成和历史实证保留。 D26.3 仅消费预算引用关联 D26.2 合成授权；未创建或启用任何真实 Worker 执行授权。 D26.4 合成发送入口绑定精确授权、Owner 决定、发布、请求哈希及预算；无真实执行引用，未变更 D22 地域和期限。 D26.5 执行引用及当前围栏阻断只读投影，默认 DEV_LOCAL 未装配常设执行。 D26.6.1 只读Backup历史副本STRUCTURE_DRILL通过，原行/ID/旧reserved保留；原Store副本执行仍BLOCKED，未改变既有原生或生产状态。 D26.6.2 P0-07 FAIL：历史bc68711 WorkerService源码tick能改变受治理队列，Usage守卫仍拒绝旧消费写入；迁移事务子范围通过，旧EXE BLOCKED。不得据此进入D26.6.3或升级真实授权。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 D26.6.3.2：原Key恢复/回执绑定/受租约检查点补全已完成后端合成验收；本轮无Windows新原生证据、无真实来源或生产授权。 D26.6.3.3：18个原Key跨库P0节点最终合成集成通过，含17次真实子进程退出；显式补偿保留原If-Match，无业务源码/安全契约变更，不代表原生或真实业务授权。 |
| `WORKER-RUNTIME` | 独立Worker、调度tick、租约与请求核算 | PARTIAL | P0 | 正常宿主已实际持有 ACRA 与 Overture 运行，关窗保留 ACRA，Overture 后续行组沿原调度推进。 | implemented / local_only / not_applicable | 运行时由宿主装配。整机登录和无人值守恢复，以及多来源联合执行仍待真实验收。 |
| `WORKER-HEALTH` | 全局Worker进程存活监控 | IMPLEMENTED | P2 | — | implemented / wired / wired | DI-017进程所有权/新鲜度已接；业务/Provider健康明确not_assessed，不代表全局共享服务存活。 长期要求：区分所属进程、任务业务健康和Provider可用性；后台长期运行与失联恢复待统一验收。 D18沿原所属进程/心跳管理；API/进程/业务/来源健康不混为一谈，正式持续服务器部署仍待定。 D24：进程健康与合成执行可用性分开显示。真实采集、生产权限及D25故障复验不在本轮。 D25 故障注入及重开后原生验证 Worker healthy 与 synthetic_only 分开显示。 【r28】r26 刷新所属进程，无法推断所有 Worker 业务健康 |
| `WORKER-RUN-PAUSE` | 运行中任务暂停与继续 | IMPLEMENTED | P1 | R19 多来源父任务暂停、重开、继续均经隔离验证。 | implemented / wired / wired | 原生离线暂停/继续及后端unknown/事务/撤权保护验证；真实HTTP在途正向未执行。状态为pausing/paused/needs_reconciliation分别展示，不能强行继续未知请求。 D24：暂停/继续实际保存同一运行与检查点状态。真实采集、生产权限及D25故障复验不在本轮。 D26.5.1 原生任务暂停与继续均有回执；原子运行届时已完成，在途控制保留未验证。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 【r28】r28 BCA 隔离窗口暂停、继续同一任务通过，未覆盖其他执行器 |
| `WORKER-EMERGENCY-STOP` | 集中紧急停止与受控重新开放 | IMPLEMENTED | P1 | — | implemented / wired / wired | 原生隔离门禁变更与后端逐请求/新派发阻断、版本/审计/受限国家管理员拒绝已验证；不代表真实来源被开放。 D26.4 合成交接前重查紧急停止与权利，已交接请求按原用量对账。 D26.5 来源及全局急停保持独立，沿用原命令和 If-Match。 D26.5.1 原生完成全局及 fixture 来源急停和重新开放；停止期间本地 API 拒绝手动派发，自动时隙及其他来源仅有后端证据。 D26.5.2 独立合成 Windows 原生补验，详见 D26.5.2_ACCEPTANCE_REPORT.md；真实治理、真实 Provider 和生产权限未提升。 D26.6.2-Fix补充：上述P0-07历史源码写入缺陷已通过queue_guard.v1合成修复复测；原FAIL保留、旧EXE仍BLOCKED，本次无新增原生或真实授权。 |
| `COLLECT-STANDING-DELEGATION` | 员工范围化常设离线执行委托 | IMPLEMENTED | P1 | R19 合成任务逐来源复核委托和 Worker 范围。 | implemented / wired / wired | 当前为明确synthetic的离线委托；生产员工/真实来源常设RightsGrant不在此发放。原生签发与拒绝已验证，撤销/过期/并发/预算由后端定向测试，未独立原生逐分支取证。单人开发政策记录真实来源常设授权设计，未变更执行权限。 D24：短期零额度fixture委托实际可执行，真实来源遭拒。真实采集、生产权限及D25故障复验不在本轮。 OWNER-DEV-BOOTSTRAP：日常入口自然到期后续发SG/MY零网络fixture委托，不覆盖撤销或历史任务绑定；Owner通过现有API创建和控制合成任务的隔离回归通过。 关窗前后派发校验已加权威窗口/后台检查；真实多来源联合执行及登录恢复仍待验收。 已验证窗口关闭或授权变化时，刚持久化的子任务保留在队列，后续沿用原执行 ID。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `WORKER-PLANS` | 计划列表及配置详情 | /leads/tasks；/leads/logs；/settings/module/leads | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、`GET /v1/worker/plans`、`GET /v1/worker/plans/{id}` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live/acceptance.json>) | 2026-12-07 |
| `WORKER-HISTORY` | 执行历史与运行详情 | /leads/tasks；/leads/logs | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、`GET /v1/worker/history`、`GET /v1/worker/runs/{id}`、`GET /v1/experience/compile-runs/{identity}`、`GET /v1/worker/runs/{id}/execution-evidence` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |
| `WORKER-LOGS` | 有界运行日志 | /leads/tasks；/leads/logs | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | partial_historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、`GET /v1/worker/logs`、`GET /v1/worker/runs/{id}/execution-evidence` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4a/e2e.json>) | 2026-12-07（盘点） |
| `WORKER-BUDGET` | 配额、预算和阻断原因 | /leads/tasks；/leads/logs | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[usage_governance.py](<../../src/verdantrock_leads/worker/usage_governance.py>)、[usage_policy.py](<../../src/verdantrock_leads/worker/usage_policy.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、[website_provider.py](<../../src/verdantrock_leads/worker/website_provider.py>)、[dev_website.py](<../../src/verdantrock_leads/worker/dev_website.py>)、[dev_local_website_pilot.py](<../../scripts/dev_local_website_pilot.py>)、[acra_retry.py](<../../src/verdantrock_leads/worker/acra_retry.py>)、`GET /v1/worker/budget`、`GET /v1/worker/desktop-budget` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r21/acceptance.json>) | 2026-12-07 |
| `WORKER-CHECKPOINT` | 检查点、租约心跳与对账状态 | /leads/tasks；/leads/logs | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、[website_provider.py](<../../src/verdantrock_leads/worker/website_provider.py>)、`GET /v1/worker/runs/{id}`、`GET /v1/worker/runs/{id}/execution-evidence` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live_r21/acceptance.json>) | 2026-12-07 |
| `WORKER-CREATE` | 新建任务 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、`POST /v1/worker/plans` | [验收报告](<../acceptance/d-series/D18_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d5/e2e.json>) | 2026-12-07（盘点） |
| `WORKER-UPDATE` | 修改任务及时间设置 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、`PUT /v1/worker/plans/{id}` | [验收报告](<../acceptance/d-series/D26.5.1_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `WORKER-ENABLE` | 启用计划 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、`POST /v1/worker/plans/{id}/enable` | [验收报告](<../acceptance/d-series/D26.5.1_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07 |
| `WORKER-PAUSE` | 暂停计划 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、`POST /v1/worker/plans/{id}/pause` | [验收报告](<../acceptance/d-series/D26.5.1_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07 |
| `WORKER-TRIGGER` | 手动触发已有计划 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、`POST /v1/worker/plans/{id}/trigger` | [验收报告](<../acceptance/d-series/D26.4_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `WORKER-CANCEL` | 停止已有运行 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、`POST /v1/worker/runs/{id}/cancel` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../d26/evidence/d26_5_2/checks.json>) | 2026-12-07（盘点） |
| `WORKER-RESUME` | 安全恢复及人工对账 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[acra_reconciliation.py](<../../src/verdantrock_leads/worker/acra_reconciliation.py>)、`POST /v1/worker/runs/{id}/resume` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d25/windows-e2e.json>) | 2026-12-07（盘点） |
| `WORKER-AUTHORITY` | 执行授权安装、绑定、撤销及来源政策 | /leads/sources | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | partial_historical_native | [service.py](<../../src/verdantrock_leads/worker/service.py>)、[authorization_bridge.py](<../../src/verdantrock_leads/worker/authorization_bridge.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、[dev_website.py](<../../src/verdantrock_leads/worker/dev_website.py>)、[dev_local_website_pilot.py](<../../scripts/dev_local_website_pilot.py>)、[acraAutomation.ts](<../../desktop/src/api/acraAutomation.ts>)、[AcraAutomationSettings.tsx](<../../desktop/src/pages/settings/AcraAutomationSettings.tsx>)、[dev_acra_automation.py](<../../scripts/dev_acra_automation.py>)、[acra_standing.py](<../../src/verdantrock_leads/worker/acra_standing.py>)、`GET /v1/authorizations`、`GET /v1/publications/{id}`、`GET /v1/worker/authorizations/{id}`、`GET /v1/worker/runs/{id}/execution-evidence` | [验收报告](<../acceptance/oss/OSS-01.5.4_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_029/verification.json>) | 2026-12-07 |
| `WORKER-RUNTIME` | 独立Worker、调度tick、租约与请求核算 | 无直接业务按钮 | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | backend_tests_only | [runtime.py](<../../src/verdantrock_leads/worker/runtime.py>)、[service.py](<../../src/verdantrock_leads/worker/service.py>)、[provider_accounting.py](<../../src/verdantrock_leads/worker/provider_accounting.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、[website_provider.py](<../../src/verdantrock_leads/worker/website_provider.py>)、[dev_website.py](<../../src/verdantrock_leads/worker/dev_website.py>)、[dev_local_website_pilot.py](<../../scripts/dev_local_website_pilot.py>)、[AcraAutomationSettings.tsx](<../../desktop/src/pages/settings/AcraAutomationSettings.tsx>)、[acra_automation_schedule.py](<../../src/verdantrock_leads/worker/acra_automation_schedule.py>)、[acra_identity_lookup.py](<../../src/verdantrock_leads/worker/acra_identity_lookup.py>)、[response_diagnostics.py](<../../src/verdantrock_leads/response_diagnostics.py>)、[acra_wide_background.py](<../../src/verdantrock_leads/worker/acra_wide_background.py>)、[dev_sg_website_review.py](<../../scripts/dev_sg_website_review.py>)、[sg_bca.py](<../../src/verdantrock_leads/worker/sg_bca.py>)、[sg_bca_bulk.py](<../../src/verdantrock_leads/worker/sg_bca_bulk.py>)、[sg_bca_leads.py](<../../src/verdantrock_leads/worker/sg_bca_leads.py>)、[dev_sg_bca_leads.py](<../../scripts/dev_sg_bca_leads.py>) | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/lead-collection/evidence/sg_lead_scale_01/summary.json>) | 2026-12-07 |
| `WORKER-HEALTH` | 全局Worker进程存活监控 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | partial_historical_native | [runtime_status.py](<../../src/verdantrock_leads/api/runtime_status.py>)、[process_ownership.py](<../../src/verdantrock_leads/worker/process_ownership.py>)、[d4_workspaces.py](<../../scripts/d4_workspaces.py>)、`GET /v1/worker/process-status` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../../desktop/evidence/d25/windows-e2e.json>) | 2026-12-07（盘点） |
| `WORKER-RUN-PAUSE` | 复用原运行、检查点和账本，在安全边界暂停新派发，合法继续沿原身份执行；独立于计划调度暂停及异常安全恢复。 | /leads/tasks | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅D18隔离fixture离线执行；现有员工UUID/RBAC及当前国家、配置、离线委托有效期/撤销、共享预算、If-Match、幂等和审计逐次验证；来源真实权利/生产/CRM/Sales/E-teams不开放，D17 GET独立待批。 | historical_native | [autonomy.py](<../../src/verdantrock_leads/worker/autonomy.py>)、[autonomy_contracts.py](<../../src/verdantrock_leads/worker/autonomy_contracts.py>)、[collection_control_routes.py](<../../src/verdantrock_leads/api/collection_control_routes.py>)、[service.py](<../../src/verdantrock_leads/worker/service.py>)、[runtime.py](<../../src/verdantrock_leads/worker/runtime.py>)、[website_provider.py](<../../src/verdantrock_leads/worker/website_provider.py>)、`GET /v1/collection-control/tasks/{id}`、`POST /v1/collection-control/tasks/{id}/actions/{action}`、`GET /v1/collection-control/operations/{key}` | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live/acceptance.json>) | 2026-12-07 |
| `WORKER-EMERGENCY-STOP` | 管理员公司/来源级紧急门禁，阻止自动与手动新请求，保留在途收尾及未知回执；重新开放需当前合法权限、审计和重新校验。 | /leads/tasks；/leads/sources；/settings/module/leads | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅D18隔离fixture离线执行；现有员工UUID/RBAC及当前国家、配置、离线委托有效期/撤销、共享预算、If-Match、幂等和审计逐次验证；来源真实权利/生产/CRM/Sales/E-teams不开放，D17 GET独立待批。 管理员必须覆盖当前受影响全部国家，范围受限管理员拒绝全局操作。 | historical_native | [autonomy.py](<../../src/verdantrock_leads/worker/autonomy.py>)、[autonomy_contracts.py](<../../src/verdantrock_leads/worker/autonomy_contracts.py>)、[collection_control_routes.py](<../../src/verdantrock_leads/api/collection_control_routes.py>)、[service.py](<../../src/verdantrock_leads/worker/service.py>)、[execution_fence.py](<../../src/verdantrock_leads/worker/execution_fence.py>)、`GET /v1/collection-control/catalog`、`POST /v1/collection-control/emergency`、`GET /v1/collection-control/operations/{key}` | [验收报告](<../acceptance/d-series/D26.6.2_FIX_ACCEPTANCE_REPORT.md>)、[证据](<../d26/evidence/d26_5_2/checks.json>) | 2026-12-07（盘点） |
| `COLLECT-STANDING-DELEGATION` | 管理员为既有员工配置国家/fixture来源、有效期和共享额度；员工范围内自动/手动执行，逐次校验当前身份/撤销，不能转换旧研究批准或生产授权。 | /leads/tasks；来源/配置/设置打开同一面板 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅D18隔离fixture离线执行；现有员工UUID/RBAC及当前国家、配置、离线委托有效期/撤销、共享预算、If-Match、幂等和审计逐次验证；来源真实权利/生产/CRM/Sales/E-teams不开放，D17 GET独立待批。 | partial_historical_native | [autonomy.py](<../../src/verdantrock_leads/worker/autonomy.py>)、[autonomy_contracts.py](<../../src/verdantrock_leads/worker/autonomy_contracts.py>)、[collection_control_routes.py](<../../src/verdantrock_leads/api/collection_control_routes.py>)、[d24_environment.py](<../../scripts/d24_environment.py>)、`GET /v1/collection-control/catalog`、`POST /v1/collection-control/grants`、`POST /v1/collection-control/grants/{id}/revoke`、`GET /v1/collection-control/operations/{key}` | [验收报告](<../acceptance/oss/OSS-01.5.6-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../acceptance/oss/evidence/oss_01_5_06_live/acceptance.json>) | 2026-12-07 |

</details>

#### 任务与审批

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `CONTROL-RECEIPT` | 任务/审批/发布的投递去重与原回执 | IMPLEMENTED | P1 | — | implemented / wired / wired | 超时及重复IPC原生通过；renderer reload/根撤销部分提交由针对性前后端测试覆盖，当前缺独立原生故障分支证据。 D1.5新增关系同actor/key回执；不确定结果先查回执。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `CONTROL-RECEIPT` | 只管理投递；区分明确拒绝、已提交本地意图、根撤销部分状态和真正未知；禁止盲重发 | /leads/tasks；/leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离短时管理员工身份；服务端admin/RBAC、国家写入范围、稳定自然键、If-Match与幂等。草稿不授予来源使用权或运行授权。 | partial_historical_native | [control_routes.py](<../../src/verdantrock_leads/api/control_routes.py>)、[management.py](<../../src/verdantrock_leads/worker/management.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`GET /v1/control-schema`、`GET /v1/control-operations/{operation_id}`、`GET /v1/worker/operations/{operation_id}`、`GET /v1/experience/relationship-operations/{operation_id}` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d6/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 主数据

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `MASTER-ENTITY` | 法人/集团/分支/多工厂与可撤销主数据合并 | PARTIAL | P3 | — | partial / missing / not_wired | 登记/地点、UEN和关系服务已有；完整集团/法人/工厂主数据体系、共址不同公司/多工厂治理未完成，不把旧Company视为已解析主档。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `MASTER-ENTITY` | 法人/集团/分支/多工厂与可撤销主数据合并 | /leads/database；/customers/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [models.py](<../../src/verdantrock_leads/models.py>)、[relationships.py](<../../src/verdantrock_leads/lead_collection/relationships.py>) | — | 2026-12-07（盘点） |

</details>

#### 外部集成

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `ETEAMS-SYNC` | E-teams泛微同步 | PARTIAL | P3 | — | partial / partial / partial | 只有真实只读阻断预览；连接/schema/目的许可未具备，payload=null/transmitted=false/request_saved=false，无真实发送或幂等投递回执。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ETEAMS-SYNC` | E-teams泛微同步 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | partial_historical_native | [eteams_routes.py](<../../src/verdantrock_leads/api/eteams_routes.py>)、`POST /v1/experience/eteams-preview` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d6/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 后续模块

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `MARKET-ANALYSIS` | 市场分析/营销业务模块 | PLANNED | P3 | — | missing / missing / not_wired | 架构预留不是已批准详细需求或已开发服务；不以线索Mock统计冒充市场模块。 |
| `WORKFLOW` | 公司审核步骤库与业务工作流 | BLOCKED | P3 | — | missing / missing / blocked | 仅架构演进要求；无真实业务流程服务/UI，不允许任意用户脚本或自动开发邮件。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `MARKET-ANALYSIS` | 市场分析/营销业务模块 | 无现有独立页面 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |
| `WORKFLOW` | 公司审核步骤库与业务工作流 | 无现有独立页面 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |

</details>

### 数据治理与系统安全

#### 数据管理

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `DATA-BACKUP` | 隔离管理库初始化、备份与恢复演练 | PARTIAL | P2 | — | implemented / missing / not_wired | 无任意数据库替换/通用文件路径UI；正式恢复未经批准禁止；当前无有效桌面业务接线。 |
| `DATA-RETENTION` | 统一保留期、删除与跨库数据生命周期 | PLANNED | P3 | — | missing / missing / not_wired | 现有保护/来源保留政策不是统一员工数据删除业务API；架构演进项，未批准执行生产删除 【r28】r26 在期 BCA 17 页 229 条，核对未决 4 个。未执行破坏性清理 |
| `LEGACY-EXPORT` | 原Python结果查询和受许可CSV导出 | PARTIAL | P1 | — | implemented / missing / not_wired | 旧results/export不是桌面管理导出闭环；不允许以旧CSV绕过Review/Sales新门禁 |
| `LEGACY-LOGS` | 原Python任务运行诊断 | PARTIAL | P2 | — | implemented / missing / not_wired | 当前桌面只读M2运行日志，未接旧TaskRun诊断；不能混成一条任务状态 |
| `DATA-EVOLUTION` | 共享存储演进、最小缓存与跨模块数据接口 | PLANNED | P3 | — | missing / missing / not_applicable | PostgreSQL迁移/独立模块接口与事件演进尚未实施；并非当前Windows开发前置；物理部署仍Undecided，不授权迁移或部署。 |
| `EXPORT-CLEANUP` | 孤立临时导出文件受限清理 | PLANNED | P2 | — | missing / missing / not_applicable | 现有导出会删除正常临时文件；Windows崩溃遗留文件没有后台清扫机制，不能通过清理授权/账本替代。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `DATA-BACKUP` | 隔离管理库初始化、备份与恢复演练 | /settings/module/leads | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [lifecycle.py](<../../src/verdantrock_leads/management/lifecycle.py>) | — | 2026-12-07（盘点） |
| `DATA-RETENTION` | 统一保留期、删除与跨库数据生命周期 | 无完整页面 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | [验收报告](<../acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>) | 2026-12-07（盘点） |
| `LEGACY-EXPORT` | 原Python结果查询和受许可CSV导出 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [cli.py](<../../src/verdantrock_leads/cli.py>)、[quality.py](<../../src/verdantrock_leads/quality.py>) | — | 2026-12-07（盘点） |
| `LEGACY-LOGS` | 原Python任务运行诊断 | /leads/logs | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 本地受控CLI/业务服务；不保证统一经过M3 RBAC。按各入口许可、隔离写开关和授权约束；接桌面前必须加服务端身份/国家范围与审计。 | not_verified | [cli.py](<../../src/verdantrock_leads/cli.py>) | — | 2026-12-07（盘点） |
| `DATA-EVOLUTION` | 共享存储演进、最小缓存与跨模块数据接口 | 系统设置未来维护入口 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |
| `EXPORT-CLEANUP` | 孤立临时导出文件受限清理 | 无员工业务页面 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |

</details>

#### 身份与权限

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `IDENTITY-PROFILE` | 个人资料读写 | IMPLEMENTED | P2 | — | implemented / wired / wired | 显示名称真实保存、版本拒绝、超时原回执及关闭重开读回已实测；语言/主题/时区仅服务端资料，不代表本机外观或计划已改变，尚无逐字段原生编辑证据。无生产身份授权。 |
| `IDENTITY-EMPLOYEES` | 员工列表、创建、启停与角色国家范围 | PARTIAL | P2 | — | implemented / partial / partial | 管理员员工只读目录已接线并随账户页基本巡检；尚无独立员工行逐项原生断言，未据审计读取标志升级。员工新增/启停/角色国家范围修改和生产身份管理保持未接线/未授权。 |
| `IDENTITY-SESSIONS` | 本人及员工会话撤销 | PARTIAL | P2 | — | implemented / partial / partial | 本人退出、撤销本人全部会话、注销未知结果跨重启经新合法登录查询原回执已原生验证；未复活旧token。设备列表/到期时间及代撤销其他员工会话尚无完整UI入口。 |
| `IDENTITY-AUDIT` | 员工变更审计 | PARTIAL | P2 | — | implemented / missing / not_wired | 账户页管理域审计已接线并独立取证于AUDIT-GLOBAL；员工专属history/筛选入口及变更审计未独立原生验证，不混为同一验收。 |
| `IDENTITY-DEVELOPMENT` | 受控隔离开发身份与API会话 | IMPLEMENTED | P0 | — | implemented / wired / wired | B模式装配隔离管理库及短时fixture员工UUID会话；Mock登录不授予API身份，非生产SSO。 D4已实测原库恢复与过期/撤销后的新合法fixture会话；不更改原角色/国家/来源授权，HMR及生产身份不据此通过。 |
| `IDENTITY-LOGIN` | 管理身份挑战与回调 | BLOCKED | P0 | — | implemented / mock / blocked | 后端适配器能力存在；当前无正式员工身份配置；任意密码不允许作为真实身份 |
| `IDENTITY-OIDC` | OIDC身份适配 | BLOCKED | P0 | — | implemented / blocked / blocked | 隔离协议适配非正式已配置IdP；不得新建密码体系 |
| `IDENTITY-WECOM` | 正式企业微信SSO | BLOCKED | P0 | — | partial / blocked / blocked | M3协议和安全边界已有，正式凭证/组织/回调/Windows业务登录未验收；本轮不接入 |
| `IDENTITY-PASSWORD` | 模板密码、双重验证与邀请邮件 | BLOCKED | P0 | — | missing / blocked / blocked | 服务端无密码/MFA/邀请邮件契约，删除假成功及虚构员工资料；企业SSO另行审批，演示进入不授予API身份。 |
| `IDENTITY-DEPARTMENTS` | 部门组织与部门数据分配 | PLANNED | P3 | — | missing / missing / not_wired | 角色/国家范围不是部门CRUD与部门权限全流程 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `IDENTITY-PROFILE` | 个人资料读写 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 当前认证员工本人；服务端重新校验enabled/role/countries。宿主system_writes门禁；If-Match、operation_id、actor/action/target回执校验。无身份/角色/国家/密码写入。 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`GET /v1/me`、`PUT /v1/me/profile`、`GET /v1/me/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D4_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d4/e2e.json>) | 2026-12-07（盘点） |
| `IDENTITY-EMPLOYEES` | 员工列表、创建、启停与角色国家范围 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | GET /employees仅服务端admin；前端以当前/me角色呈现目录，不允许renderer选择角色或员工管理写入。 | not_verified | [service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/employees`、`POST /v1/employees`、`GET /v1/employees/{id}`、`PUT /v1/employees/{id}`、`GET /v1/roles` | — | 2026-12-07（盘点） |
| `IDENTITY-SESSIONS` | 本人及员工会话撤销 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 仅本人logout/本人全部会话撤销接线；宿主system_writes+服务器当前有效身份+If-Match。撤销后的旧token不能查回执，须新合法会话恢复；不复活旧会话。 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、`POST /v1/me/sessions/revoke`、`POST /v1/employees/{id}/sessions/revoke`、`POST /v1/auth/logout`、`GET /v1/me/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D4_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d4/e2e-core.json>) | 2026-12-07（盘点） |
| `IDENTITY-AUDIT` | 员工变更审计 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | not_verified | [service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/employees/{id}/history` | — | 2026-12-07（盘点） |
| `IDENTITY-DEVELOPMENT` | 受控隔离开发身份与API会话 | 全局连接提示 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | historical_native | [auth.py](<../../src/verdantrock_leads/api/auth.py>)、[app.py](<../../src/verdantrock_leads/api/app.py>)、[d1_3_desktop.py](<../../scripts/d1_3_desktop.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、`GET /v1/session` | [证据](<../../desktop/evidence/d4/e2e-core.json>) | 2026-12-07（盘点） |
| `IDENTITY-LOGIN` | 管理身份挑战与回调 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | not_verified | [service.py](<../../src/verdantrock_leads/management/service.py>)、[identity.py](<../../src/verdantrock_leads/management/identity.py>)、`POST /v1/auth/login`、`POST /v1/auth/callback` | — | 2026-12-07（盘点） |
| `IDENTITY-OIDC` | OIDC身份适配 | 全局登录 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | not_verified | [oidc.py](<../../src/verdantrock_leads/management/oidc.py>)、`POST /v1/auth/oidc/start`、`POST /v1/auth/oidc/callback` | — | 2026-12-07（盘点） |
| `IDENTITY-WECOM` | 正式企业微信SSO | 全局登录 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 服务端 RBAC、国家范围、来源 RightsGrant；当前仅隔离开发授权 | not_verified | [wecom.py](<../../src/verdantrock_leads/management/wecom.py>)、[wecom_gateway.py](<../../src/verdantrock_leads/management/wecom_gateway.py>)、`POST /v1/auth/wecom/start`、`POST /v1/auth/wecom/callback`、`GET /v1/auth/wecom/callback` | — | 2026-12-07（盘点） |
| `IDENTITY-PASSWORD` | 模板密码、双重验证与邀请邮件 | /settings/account；登录 | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |
| `IDENTITY-DEPARTMENTS` | 部门组织与部门数据分配 | /settings/account | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 业务服务及正式员工权限未实现；Mock固定角色不授予实际业务权限。 | not_verified | — | — | 2026-12-07（盘点） |

</details>

#### 合规导出

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `EXPORT-REVIEW` | Review合规CSV申请 | COMPLETED | P1 | — | implemented / wired / wired | Windows本轮7条ACRA隔离Review闭环通过；不等于正式身份/来源/生产授权。 |
| `EXPORT-SALES` | Sales独立资格/字段/使用权门禁 | PARTIAL | P0 | — | implemented / wired / wired | 已验证销售许可不足时拒绝。合资格正式销售数据的正向实际导出待交付。 |
| `EXPORT-HISTORY` | 导出列表、状态、失败及审计 | IMPLEMENTED | P1 | — | implemented / wired / wired | 作业有分页；审计/尝试明确仅本批。无跨100条历史原生样本，不宣称全集。 |
| `EXPORT-RECEIPT` | 导出不确定操作回执 | IMPLEMENTED | P1 | — | implemented / wired / wired | 提交后超时、并发、renderer重载已测；整原生进程中断的本地文件结果仍须人工对账，查无回执不自动重发。 |
| `EXPORT-DOWNLOAD` | 有效期内重新校验许可并下载 | IMPLEMENTED | P1 | — | implemented / wired / wired | 当前许可/有效期/内容摘要复验有后端回归；实际原生成功证据限本轮ACRA Review数据。 |
| `EXPORT-SAVE` | 用户主动选择路径的受控本机保存 | IMPLEMENTED | P1 | — | implemented / wired / wired | 原生默认Documents保存/取消通过；自定义目录/中文名/磁盘满/写盘进程崩溃未完整实机验证。可能留下新建部分文件，无成功提示/无覆盖/未知结果不重试；macOS未验。 |
| `EXPORT-FILTERS` | 地区、来源与复核条件的真实范围 | IMPLEMENTED | P1 | — | implemented / wired / wired | 名称1条、地区不匹配0条、精确复核状态实测；正向地区/多国无样本。桥只开放ACRA，不承诺Overture/全部字段筛选。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `EXPORT-REVIEW` | Review合规CSV申请 | /leads/database | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | Windows 隔离 ACRA Review CSV 合规申请与生成 | [service.py](<../../src/verdantrock_leads/management/service.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`POST /v1/exports`、`GET /v1/exports/capabilities` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/e2e.json>) | 2026-12-07 |
| `EXPORT-SALES` | Sales独立资格/字段/使用权门禁 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`POST /v1/exports` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/e2e.json>) | 2026-12-07 |
| `EXPORT-HISTORY` | 导出列表、状态、失败及审计 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`GET /v1/exports`、`GET /v1/exports/{id}`、`GET /v1/exports/history`、`GET /v1/exports/{id}/history` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/integrity.json>) | 2026-12-07（盘点） |
| `EXPORT-RECEIPT` | 导出不确定操作回执 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`GET /v1/exports/operations/{operation_id}` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/e2e-delivery.json>) | 2026-12-07（盘点） |
| `EXPORT-DOWNLOAD` | 有效期内重新校验许可并下载 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[service.py](<../../src/verdantrock_leads/lead_collection/service.py>)、[management_routes.py](<../../src/verdantrock_leads/api/management_routes.py>)、`GET /v1/exports/{id}/download` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/integrity.json>) | 2026-12-07（盘点） |
| `EXPORT-SAVE` | 用户主动选择路径的受控本机保存 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[exports.rs](<../../desktop/src-tauri/src/exports.rs>)、`GET /v1/exports/{id}/download` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/e2e.json>) | 2026-12-07（盘点） |
| `EXPORT-FILTERS` | 地区、来源与复核条件的真实范围 | /leads/database | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 隔离管理员工会话；服务器RBAC/本人所有权/国家范围/当前RightsGrant/字段许可；Review与Sales独立判断 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[contracts.py](<../../src/verdantrock_leads/management/contracts.py>)、`POST /v1/exports` | [验收报告](<../acceptance/d-series/D1_4B_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4b/e2e-delivery.json>) | 2026-12-07（盘点） |

</details>

#### 授权与发布

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `AUTH-REQUEST` | 创建及查看授权申请 | IMPLEMENTED | P2 | — | implemented / wired / wired |  长期要求：管理员集中申请来源/员工/范围授权；正常员工范围内运行无需每次新申请；新来源/扩范围仍需相应授权。 |
| `AUTH-DECIDE` | 批准、拒绝、撤销与历史 | IMPLEMENTED | P0 | — | implemented / wired / wired | 批准/撤销有原生证据；reject及根撤销元数据修复独立原生证据待补，底层故障测试通过。 长期要求：来源权利审批与员工常设执行授权独立校验，隔离双人审批不表示生产权限。 |
| `AUTH-DRAFT` | 发布草稿、差异及历史 | IMPLEMENTED | P2 | — | implemented / wired / wired | 管理员真实引用选择已测；researcher手工引用已实现未独立原生取证。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：日常执行引用同一授权/发布体系，不另建常设授权数据源或回填旧批准。 |
| `AUTH-VALIDATE` | 发布前依赖/授权验证 | IMPLEMENTED | P2 | — | implemented / wired / wired | 单次时段、现有可信地域和SG ACRA固定能力；多时段/新地域不足时拒绝。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：发布前及逐请求范围/权利/预算有效性继续校验，常设授权不替代RightsGrant。 |
| `AUTH-DECISION` | 发布批准与拒绝 | IMPLEMENTED | P2 | — | implemented / wired / wired | approve已实测；reject、差异及历史Tab各分支尚缺独立原生成功证据。 长期要求：管理员审批范围变更/撤权按现有审计，不能将产品要求当新的业务审批。 |
| `AUTH-PUBLISH` | 发布、对账和Worker交接 | IMPLEMENTED | P0 | — | implemented / wired / wired | publish/handoff/revoke有原生证据；reconcile正向故障收尾仅后端测试，真实生产发布和授权未开放。 D6复用现有入口/权威；受影响范围与未验证动作见统一报告，不提升生产授权。 长期要求：已保存、批准、发布、交接与实际生效分别呈现；保存不启动采集。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `AUTH-REQUEST` | 创建及查看授权申请 | /leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`POST /v1/authorization-requests`、`GET /v1/authorization-requests`、`GET /v1/authorization-requests/{id}` | [验收报告](<../acceptance/d-series/D1_4C_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `AUTH-DECIDE` | 批准、拒绝、撤销与历史 | /leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`POST /v1/authorization-requests/{id}/decision`、`GET /v1/authorization-requests/{id}/history` | [验收报告](<../acceptance/d-series/D1_4C_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `AUTH-DRAFT` | 发布草稿、差异及历史 | /leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`POST /v1/publications`、`GET /v1/publications/{id}`、`GET /v1/publications/{id}/diff`、`GET /v1/publications/{id}/history`、`GET /v1/publications` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `AUTH-VALIDATE` | 发布前依赖/授权验证 | /leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`POST /v1/publications/{id}/validate` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `AUTH-DECISION` | 发布批准与拒绝 | /leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`POST /v1/publications/{id}/decision` | [验收报告](<../acceptance/d-series/D1_4C_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |
| `AUTH-PUBLISH` | 发布、对账和Worker交接 | /leads/config；/leads/sources | UNKNOWN / UNKNOWN | UNKNOWN / UNKNOWN | 现有服务端RBAC、国家范围、来源许可、If-Match与幂等；来源动作仅精确Offline ACRA隔离演练 | partial_historical_native | [service.py](<../../src/verdantrock_leads/management/service.py>)、[publication.py](<../../src/verdantrock_leads/management/publication.py>)、`POST /v1/publications/{id}/publish`、`POST /v1/publications/{id}/reconcile`、`POST /v1/publications/{id}/handoff` | [验收报告](<../acceptance/d-series/D6_ACCEPTANCE.md>)、[证据](<../../desktop/evidence/d1_4c/e2e.json>) | 2026-12-07（盘点） |

</details>

#### 治理与权限

| 功能 ID | 功能 | 产品状态 | 优先级 | 最新核实 | 后端 / 界面 / API 接线 | 待办或限制 |
| --- | --- | --- | --- | --- | --- | --- |
| `GOVERNANCE-SINGLE-OWNER` | 单一负责人版本化治理与Windows本机身份 | PARTIAL | P1 | 正常窗口已实际复用同一 Owner，真实来源签发和既有关系原生审阅已获证据。 | implemented / wired / wired | 保留现行 Owner 原生正向证据。历史 D22 首次注册、正式生产及其他平台独立验证。 |

<details>
<summary>查看范围、权限、源码及证据</summary>

| 功能 ID | 需求范围 | 页面 | 平台 / 国家 | 启用与部署 | 权限 | 验收范围 | 源码与 API | 验收依据 | 最近更新或盘点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `GOVERNANCE-SINGLE-OWNER` | 复用原M3员工/会话/审计，原生SID验证、政策激活、分动作决定/撤销及不确定回执恢复；真实Owner和业务批准须本人执行。 | 系统设置 / 账号管理 | Windows / UNKNOWN | UNKNOWN / UNKNOWN | 真实本机Owner、当前Windows验证、DPAPI固定宿主签名；分别验证政策/当前Subject/决定/权限/来源权利/期限/撤权/紧急停止。无fixture代批，无生产权限，无自动真实采集。 | partial_historical_native | [single_owner.py](<../../src/verdantrock_leads/management/single_owner.py>)、[csv_composition.py](<../../src/verdantrock_leads/worker/csv_composition.py>)、[owner_routes.py](<../../src/verdantrock_leads/api/owner_routes.py>)、[owner_csv.py](<../../src/verdantrock_leads/lead_collection/owner_csv.py>)、[owner_business.py](<../../src/verdantrock_leads/management/owner_business.py>)、[owner_runtime.py](<../../src/verdantrock_leads/management/owner_runtime.py>)、[owner_csv_provider.py](<../../src/verdantrock_leads/worker/owner_csv_provider.py>)、[standing.py](<../../src/verdantrock_leads/management/standing.py>)、[standing_contracts.py](<../../src/verdantrock_leads/management/standing_contracts.py>)、[service.py](<../../src/verdantrock_leads/management/service.py>)、[desktop_governance_routes.py](<../../src/verdantrock_leads/api/desktop_governance_routes.py>)、[standing_catalog.py](<../../src/verdantrock_leads/management/standing_catalog.py>)、`POST /v1/owner/control`、`GET /v1/owner/desktop-status` | [验收报告](<../acceptance/oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>)、[证据](<../oss/evidence/oss_01_5_05_live/live-business-continuation.json>) | 2026-12-07 |

</details>

## 归档与参考功能 ID

| 功能 ID | 登记名称 | 排除依据 |
| --- | --- | --- |
| `SHELL-LEGACY` | 未渲染旧Demo组件与Mock数据定义 | 仅为未渲染旧模板及 Mock 定义的保留基准。现行导航和实际业务入口独立计入。 |
| `COVERAGE-GOVERNANCE` | 契约、需求、内部支持模块与同步门禁 | 内部功能登记与审计工具，保留追溯记录，归入工程交付而非产品功能完成率。 |
