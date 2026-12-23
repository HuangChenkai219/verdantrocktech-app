# 前后端均未完成的已知需求

从唯一功能目录生成；局部实现不等于完成。建议交互位置沿用现有组件，不在本轮补做功能。

| ID / 功能 | 已有 / 缺少 | 入口或建议交互 | 优先级 / 任务 |
| --- | --- | --- | --- |
| MAP-DISPLAY 真实底图及地图服务 | 统一客户端重启后读回 3 个真实 OSM 场所。保留已有道路展示和署名。完整道路及真实企业关联仍未验收。 【r28】r26 本机坐标图和视野操作通过。未接入外部底图 | /leads/database 来源地点/线索地点Tab→许可坐标SVG点选 | P2 / D6统一整合 / 遗留按台账 / SG-LEAD-FINAL-ACCEPTANCE-01 |
| REVIEW-SALES 销售资格独立审批 | 历史候选不自动升级销售；登记review不能替代Sales资格及使用权；无桌面正式销售准入流程 | /leads/database 现有批量确认禁用；销售资格未接入 | P0 / 销售准入独立任务 |
| CONFIG-DELETE 删除配置 | M3 Typed API没有DELETE；不调用旧CLI旁路，不伪成功。 | /leads/config 真实配置Table删除按钮禁用；旧删除Modal仅未渲染legacy | P2 / 后续最小契约评审；本轮关闭 |
| IDENTITY-WECOM 正式企业微信SSO | M3协议和安全边界已有，正式凭证/组织/回调/Windows业务登录未验收；本轮不接入 | 全局登录 现有登录页未来受控入口 | P0 / 正式SSO独立批准 |
| IDENTITY-PASSWORD 模板密码、双重验证与邀请邮件 | 服务端无密码/MFA/邀请邮件契约，删除假成功及虚构员工资料；企业SSO另行审批，演示进入不授予API身份。 | /settings/account；登录 账户页密码/MFA/邀请等不支持能力禁用并解释；本机演示进入页不构成认证 | P0 / 重复或不采用；SSO阶段评审 |
| IDENTITY-DEPARTMENTS 部门组织与部门数据分配 | 角色/国家范围不是部门CRUD与部门权限全流程 | /settings/account 建议组织设置表单 | P3 / 组织管理后续评审 |
| NOTIFY-PREFS 通知偏好、频率与推送渠道 | ProfileWrite无通知偏好字段；邮件/企业微信/OS通知、频率、提示音和投递策略无契约，未接线且未启动投递。 长期要求：异常通知/自动暂停策略复用现有服务，未具备契约的通知项不得伪装保存；外部邮件/企业微信仍未开放。 | /settings/notifications 原通知项保留明确未知/未接线禁用状态，不模拟自动保存或强制企业策略 | P3 / 通知模块；后续：自主采集与长期运行（真实来源稳定后集中实施，尚未启动） |
| HOME-SUMMARY 真实跨模块KPI、待办与动态 | 实际候选7/客户1及研发统计读取、独立CRM403不影响研发、窗口布局已原生验证；待办/活动仅有界批次，研发两卡逐值/所有深链点击未独立取证。全量、多国、趋势、全局心跳未知；未跨模块合计。 R9 工作台与采集总览已原生读取真实汇总、账本及转换计数。未装配的跨候选明细、研发和通知维持独立状态。 【r28】r27 刷新见登记 4296、正式 68，r28 初次工作台出现超时，模块未定位 | /workbench；/leads/overview 保留品牌/业务入口/四指标卡/待办/动态；独立并行读取当前授权国家线索/CRM及权限内研发/本人通知 | P3 / D4 Windows隔离核心交付；范围限制见D4统一报告，生产/Release未授权 / SG-LEAD-FINAL-ACCEPTANCE-01 |
| PLAN-EXECUTE 搜索任务规划、preview与历史依赖 | D7固定SG两来源已在测试分区持久化；business_ingested=false。真实来源、旧规则全量迁移仍未完成。 D8增量：历史真实ACRA受控重放2条原生查询/来源及原回执通过；不证明新联网或生产授权。 长期要求：多国家/来源编译为受原契约约束的子执行，共享父任务预算与净新增目标；当前单来源执行不等于新编排已完成。 | /leads/tasks 既有授权申请/双人审批/配置发布/Worker交接/手动触发→日志→编译执行结果 | P2 / D7 / preserve historical evidence；后续：自主采集与长期运行（真实来源稳定后集中实施，尚未启动） |
| CRM-FOLLOW 追加客户跟进、待办批次与附件缺口 | SG-LEAD-MULTISOURCE-CLOSURE-01 接通 DEV_LOCAL_NORMAL 的 Owner 客户跟进写入入口，沿用 CRM 客户可访问性、来源权限、跟进归属、幂等及审计。真实 Windows 客户跟进闭环待验。附件未接线；全量待办、跟进修改/删除未实现（追加新记录留痕）。共享员工选择不授予分配他人权限。通用分页回退使用固定步长，大字节行短页可能重叠，未取得大规模原生分页证据（DI-039）。 | /customers/follow 跟进页 → 新增跟进Drawer → 保存跟进；刷新/客户筛选/当前批次日历 | P2 / D2 CRM隔离开发 |
| CRM-ANALYSIS 真实客户/跟进/商机统计与时间分析缺口 | 自定义时间范围、本月新增、全量待办、趋势、产品需求及实际收入未接线；未推算汇率、转化率或未查询国家为零。 | /customers/overview；/customers/analysis 客户总览/客户分析 → 国家切换、刷新；服务端统计与标注的当前批次分布 | P2 / D2 CRM隔离开发 |
| MATERIAL-EXPERIMENT 试验记录、模板、计算与判定 | 创建模板/配方/试验原生验证；各类编辑、比较拒绝有后端证据但并非全部独立原生实测。自动计算、单位换算和科学判定未实现。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 | /material/experiments 新建/编辑Drawer/公式计算/单位换算/判定 | P2 / D3材料研发隔离开发 |
| MATERIAL-EXPERIMENT-EXPORT 试验PDF与批量导出 | 试验PDF、批量报告导出无正式服务，真实工作区按钮明确未接线；原模板演示单独保留，无模拟业务成功。 | /material/experiments PDF/批量导出按钮 | P2 / D3后续研发报告，未授权自动启动 |
| MATERIAL-FILES 文件上传、下载、预览与全文搜索 | PDF原生上传/保存/取消/独立hash通过；PDF/Office仅元数据预览，PNG/JPEG≤1MiB有界图片预览已实现但未独立原生取证。全文搜索、旧DOC/XLS、复杂解析延期。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 | /material/files 目录/列表/网格/预览/搜索/右键菜单 | P2 / D3材料研发隔离开发 |
| MATERIAL-FILE-MANAGE 文件版本、复制、移动、改名、删除与新目录 | 文件夹创建、文件改名/新版本/历史保存原生通过；文件夹编辑/目录移动各分支未独立原生取证。复制/归档/删除/回滚禁用，跨范围移动拒绝，原用户文件不覆盖。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 | /material/files 右键/版本Drawer/移动改名删除Modal | P2 / D3材料研发隔离开发 |
| MATERIAL-PLAN 研发计划、依赖、排期与提醒 | 带任务的计划创建及四种视图原生通过；各进度/任务编辑、月周切换未逐个独立原生验证。依赖自动排程、拖拽和通知未接线。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 | /material/plan 看板/甘特/日历/新建Drawer/拖动/保存 | P2 / D3材料研发隔离开发 |
| MATERIAL-RESULTS 研发成果、版本与审核回滚 | 创建与试验/文件关联原生通过；成果编辑/比较拒绝和附件版本不漂移有后端测试，未逐个独立原生验证。审核/正式发布/回滚/打包导出未接线。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 | /material/results 成果详情/审核Modal/比较/回滚/导出 | P2 / D3材料研发隔离开发 |
| MATERIAL-SUMMARY 研发指标、项目进度与动态 | 实际统计与9类查询一致；未实现时间趋势、预测、正式业务绩效、待审批提醒或完整审计动态流。未知不填演示数字。 D2 DI-036至DI-042及D3 DI-043至DI-049保留，原库续期/恢复未完善。 | /material/overview Mock指标、项目卡/待办跳转 | P2 / D3材料研发隔离开发 |
| ETEAMS-SYNC E-teams泛微同步 | 只有真实只读阻断预览；连接/schema/目的许可未具备，payload=null/transmitted=false/request_saved=false，无真实发送或幂等投递回执。 | /leads/database 线索详情底部→E-teams字段映射与准入预览 | P3 / D6统一整合 / 遗留按台账 |
| SETTINGS-GLOBAL 全局自动采集、全停/保护/同步策略 | 只读权威概览已接线；全局调度、全停、自动同步、重试/保留策略仍缺独立写契约。草稿不等于发布/激活或Worker已采用；不能相加未知来源额度。D4本轮原生设置入口未验证。 【r28】系统设置、线索参数与预算联动通过，未修改 Windows 启动 | /settings/module/leads 只读实际Worker计划/来源预算/管理员执行策略草稿；链接既有任务/来源/配置，未接线全局自动采集/同步/全停明确禁用 | P3 / D4-C 权威只读设置；全局写能力延期 / SG-LEAD-FINAL-ACCEPTANCE-01 |
| DATA-RETENTION 统一保留期、删除与跨库数据生命周期 | 现有保护/来源保留政策不是统一员工数据删除业务API；架构演进项，未批准执行生产删除 【r28】r26 在期 BCA 17 页 229 条，核对未决 4 个。未执行破坏性清理 | 无完整页面 建议管理员数据管理Drawer | P3 / 数据治理后续评审 / SG-LEAD-FINAL-ACCEPTANCE-01 |
| RELEASE 正式安装、签名、自动更新与macOS实机 | Deferred / Pending Owner Approval；当前只Windows本地开发；macOS未经实测 | 现有22页保持 无需新增业务按钮 | P3 / Release（Deferred / Pending Owner Approval） |
| MASTER-ENTITY 法人/集团/分支/多工厂与可撤销主数据合并 | 登记/地点、UEN和关系服务已有；完整集团/法人/工厂主数据体系、共址不同公司/多工厂治理未完成，不把旧Company视为已解析主档。 | /leads/database；/customers/database 建议现有详情Drawer显示实体类型和来源关系 | P3 / 主数据治理独立模块 |
| SOURCE-COMMERCIAL 获合同授权的真实商业名录客户端 | 供应商目录、DTO、RightsGrant与offline示例已有；没有已授权商业客户端；购买API不等于长期存储/联系人/CRM使用许可。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 | /leads/sources 建议供应商Drawer → 合同用途与能力 | P3 / 商业来源单独准入 |
| SOURCE-CN 中国地图与登记来源能力核实 | 高德/百度等仍是未来研究与合同准入，不属于已接通适配器；不得自动启用或产生费用。 D26.5 已整理候选准入资料及零额度禁用项，真实权限尚未批准。 | /leads/sources 未来复用来源卡与准入Drawer | P3 / 中国来源独立批准 |
| MARKET-ANALYSIS 市场分析/营销业务模块 | 架构预留不是已批准详细需求或已开发服务；不以线索Mock统计冒充市场模块。 | 无现有独立页面 需要独立业务目标后复用导航/组件 | P3 / 独立需求定义与批准 |
| WORKFLOW 公司审核步骤库与业务工作流 | 仅架构演进要求；无真实业务流程服务/UI，不允许任意用户脚本或自动开发邮件。 | 无现有独立页面 未来独立模块，沿用Table/Drawer和Worker接口 | P3 / 独立需求定义与批准 |
| DATA-EVOLUTION 共享存储演进、最小缓存与跨模块数据接口 | PostgreSQL迁移/独立模块接口与事件演进尚未实施；并非当前Windows开发前置；物理部署仍Undecided，不授权迁移或部署。 | 系统设置未来维护入口 架构能力无需为每个内部函数加按钮 | P3 / 架构演进按需独立批准 |
| EXPORT-CLEANUP 孤立临时导出文件受限清理 | 现有导出会删除正常临时文件；Windows崩溃遗留文件没有后台清扫机制，不能通过清理授权/账本替代。 | 无员工业务页面 受控管理员维护/开发运维，无通用文件权限 | P2 / 开发运维加固；正式发行前评估 |
| LEAD-FUSION 地图、登记及官网融合 | 已真实保存 1696 家获准企业评分及历史，桌面新版已构建。自动准入、跟进、获准导出及原生新版操作待验。 【r28】r26 地图优先、范围筛选、单点详情及刷新成功。未修改评分或关系 | /leads/map /leads/map | P1 / OSS-01.5.5 / SG-LEAD-FINAL-ACCEPTANCE-01 |
| LEAD-FORMAL-ADMISSION 正式销售线索准入 | 已验收一个真实主体的人工准入与原 CRM 关联。SG-LEAD-MULTISOURCE-CLOSURE-01 已暂停，阶段验收 PARTIAL。隔离验证四项门槛、历史回执、零请求补证及逐字段原生用途复核。准入前官网可依赖已独立核实且获准使用的登记主体。十条真实补证预览受当前 Owner 会话限制。缺少既有身份锚点的主体、Windows 界面实测和首批真实线索仍待完成。跟进另见 LEAD-FOLLOWUP。 【r28】r28 隔离两家正式回读。正式库 68 家，67 家四字段，3 家双证 | /leads/database?scope=formal /leads/database?scope=formal | P1 / OSS-01.5.5 / SG-LEAD-FINAL-ACCEPTANCE-01 |
| COLLECT-JOINT-SCHEDULE 多来源联合定时采集 | 先合并各来源的有限期执行、停启和跨日恢复，再验收联合实跑。 |   | P1 / OSS-01.5.5-LIVE / SG-LEAD-FINAL-ACCEPTANCE-01 |
