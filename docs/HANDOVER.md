# 开发交接

更新于 2026-12-27（北京时间）。本文件记录最新可恢复检查点。接管时先查当前任务，涉及功能范围时再定位[总台账](coverage/FEATURE_REGISTER.md)对应条目。历史实施、长期规划和正式验收分别查阅 [项目总基线](../VERDANTROCK_PROJECT_MASTER_PLAN.md)、[项目规则](../AGENTS.md) 和 [正式验收索引](acceptance/INDEX.md)。

## 当前任务

**2026-12-27 · [LEAD-REFRESH-01.2](acceptance/lead-collection/LEAD-REFRESH-01.1_ACCEPTANCE_REPORT.md) 已启用 r86，r85 回退。** 本轮同时启用 `f791bf9` 的上一轮预约和数据集防重修复。已在正常工作区核实线索自动维护与请求明细。正常宿主更换时通过既有入口恢复已过期的本人会话，未变更身份、授权、业务库或维护计划。受管包只保留 r86、r85。[核查证据](acceptance/lead-collection/evidence/lead_refresh_011/transport.json)。

- **业务仍有未决**。原账本 1016、1017、1018 保持 reserved。通过原账本序号取所属运行号，再查同来源同运行号的收件、拒收、正式准入命令及逐户引用。无独立终态证明时不核销、不重发，不拿 989、990 或旧地方公示续期。不可移用其他来源的结案流程。云浮 915、919 未动。本次没有新增真实请求或写回，不参与 CRM-04。
- **下一次核查**。12-28 09:00 按现行计划进行本机检查。若出现可信原始证据，先核对归属和相应权限。马来西亚 306 家、山罗省 3 家和 26 家分别在 2027-01-12、01-13、01-17 09:00 进入首个计划检查时隙，其中 S38、S42 另缺独立生产依据。湛江 78 家下次临期检查时隙为 01-23 09:00。待核对项不会因时间推进而放行。到期仍无新观察时按各自有效依据处理。恢复原写回结果只读取已提交事务，不重放请求。物理关机跨日和新的真实更新结果仍待自然周期核验。

## 之前的检查点

**2026-12-27 · [LEAD-REFRESH-01.1-LIVE](acceptance/lead-collection/LEAD-REFRESH-01.1_ACCEPTANCE_REPORT.md) 复验未通过业务收尾。** 已核实原 r80 预约及山罗省重试在 12:37 至 12:38 补跑。执行记录与请求账本按原键关联，CIDB 1016、1017，山罗省 1018 均为 reserved，无新指纹、无正式回执、无写回。不要重复预约、换键补发或核销预留。云浮 915、919 另案保留。湛江 78 家确认有效，马来西亚 306、山罗省 27 + 2 仍待核对。S38、S42 还需独立生产证据。

- 若取得原始回执，先逐笔核对原执行键、收件指纹和准入事务。最近例行检查为 12-28 09:00，待核对状态不因额度刷新而消失。按当前期限于 2027-01-12、01-13、01-17 09:00 核对三批风险，01-23 09:00 复查湛江。外部恢复、真实新观察、自然临期与物理关机跨日仍缺证据。
- 预约限制、山罗省同数据集停止与未决提示已修复，已做 Windows 隔离验证和原账本只读比对。正常窗口继续运行 r85，保留 r84，未切包或重启调度。下次正常更新时核对待核对笔数、预约禁用和原执行记录。下方 r80 预约为历史安排，本次未进入 CRM-04。

**2026-12-27 · r85 页面切换、标准图层与批量管理**。本机正常版 r85，回退 r84，[核查摘要](acceptance/platform/desktop/evidence/ui_r85/result.json)。页面按工作区会话和权限隔离，在当前窗口内保留；切走后暂停主要轮询及新图块请求，显式刷新只重建当前页。企业客户按 CRM 有效关系与获准档案判定。删除只在隔离库验收，正常工作区未改客户。回收站保留原身份和关联，恢复时重新核权。旧版界面不能识别 r85 回收站，回退前先核对业务状态，保留当前数据库及备份。

**2026-12-27 · r84 默认在线与公共地点路线**。本机入口 r84，回退 r83。按本人签发的工作区权限使用 OpenFreeMap，取消 r83 手动试用的次数和时长限制，在线底图只随前台视野加载。GeoNames 全球城市包已经按单次回执索引，不能重取。Photon 和 Valhalla 公共服务仅供本人逐次确认的公开样本，具体结果见[核查摘要](acceptance/lead-collection/evidence/map_r84/result.json)。未确认的检索不得后台重发，保留原回执。当前权限可由原 Single Owner 经 `dev_map_online_review.py --revoke` 原生审阅撤销。临时切离线可用图层面板。

**2026-12-27 · r83 企业地图**。正常版 r83，回退 r82，沿用原工作区。四国地点与本机路线、公开参考地名、图层、标记和全球底图试用见[使用说明](product/LEAD_COLLECTION_DAILY_OPERATIONS.md)和[验证摘要](acceptance/lead-collection/evidence/map_r83/result.json)。已核查 6 笔 OpenFreeMap 试用验证回执，按原签发精确时间到期，禁止重新运行预检、换键重发或自动续期。桌面默认离线，试用仅在本人手动打开后浏览。离线索引沿用对应来源摘要，`map-book-v1.dpapi` 为本机本人主动保存的标记和图层，切勿作为企业事实、缓存清理对象或共享文件。小区、入口和道路通行性按个案核实。未提供用户住址，验收仅使用公共地标及隔离样本。

**2026-12-27 · 客户档案和企业地图 r82**。本机 `dev/customer-management` 从 `f9842f7` 更新，回退 r81。[验证摘要](acceptance/crm/evidence/directory_r82/result.json)。客户档案默认显示全部授权国家，新建时选择实际国家。工作区 `crm-assignees-v1.dpapi` 只保存负责人名称和稳定标识，绑定原账号，保留原文件，禁止重建标识、上传姓名或将业务分配视作账号授权。未改真实客户归属。地图修复 180° 经线两侧错误连线，原始日期线数据未重新下载。

**2026-12-27 · 企业地图与读取性能 r81**。本机 `dev/customer-management` 已从 `63a46c2` 更新桌面，回退 r80，保持原工作区和维护计划。[验证摘要](acceptance/lead-collection/evidence/display_r81/result.json)。省界补充通过一次原生签发和一笔用量回执完成，复读使用已有本机地图和摘要，勿重发。下次检查以正常工作区原账本和回执为准。12 月 27 日维护中的马来西亚和越南未决记录保持原操作键，未在本轮重试。

**2026-12-26 · [LEAD-REFRESH-01.1 阶段收尾](acceptance/lead-collection/LEAD-REFRESH-01.1_ACCEPTANCE_REPORT.md)**。本机 `dev/customer-management` 从 `d675a0d` 更新至 r80，r79 回退。继续使用统一 Windows 入口。本人已批准的来源、上限和可用日期不变。未启动 CRM-04。

- 北京时间 2026-12-27 09:00 后先查“采集任务 → 定时采集 → 维护记录”，再看配置和运行日志。马来西亚 306 家已预约一次核验，最多 2 次请求。山罗省 29 家按原计划有限重试，持续 500 时最多探测 3 个数据集。湛江无新预约。后台停止时等下一次正常启动补查。先核对原执行状态，禁止重复预约或重发未决请求。
- CIDB 正式成功须有两版对应响应、唯一企业的准入回执和重开回读。不能将已预约或历史匹配计作成功。若前后证据冲突则逐项转核。山罗省 27 家待线上来源恢复，2 家另需核实独立生产依据。原材料最早风险日期见验收正文。不得清空云浮 915、919 及其他未决项。
- 进入下一阶段前检查当期遗留问题清单及复验条件。程序缺陷当期修复，外部问题保留证据、影响、备选方案和下一次验证安排。

## 阶段问题收尾

- 每个开发阶段结束前先处理本阶段发现的问题，再进入下一阶段。凡能通过现有代码、配置、测试、工具或已有授权解决的，原则上当期修复并复验。优先保护数据正确性、业务连续性和已有功能安全。
- 分开记录程序缺陷和外部阻塞。验收以实际业务结果为准，不以测试数量代替成效，也不因无关历史问题无限扩大范围。
- 对确实无法当期完成的事项，在现有交接与验收记录中写清影响范围、具体原因、已尝试及尚可尝试的办法、剩余风险、下一步、复验时间或触发条件。接管时先查已到期的事项，按原操作键复核真实结果。

## 上一版本卡片检查点

**2026-12-26 · 企业与客户卡片 r79**。统一 Windows 入口，r78 回退。只在企业详情或地图场所卡片中提供客户标记。列表保留关联状态、地图与收藏。客户基本资料、生产基地、联系人、产品需求、跟进与来源关联使用分区卡片，沿用现有权限和回执。见[日常操作](product/LEAD_COLLECTION_DAILY_OPERATIONS.md#企业卡片与客户档案)。本轮仅调整桌面交互，正常库不做转客试写。后台维护仍按下方 LEAD-REFRESH-01 安排。

## 上一阶段维护检查点

**2026-12-26 · [LEAD-REFRESH-01](acceptance/lead-collection/LEAD-REFRESH-01_ACCEPTANCE_REPORT.md)**。本机 `dev/customer-management`，r78 代码检查点 `53f95b4`，r77 回退。本人已集中确认 413 家的三个维护来源。打开“采集任务 → 定时采集 → 线索自动维护”。已启用，每天北京时间 09:00 检查，提前 3 天。关闭前台可留驻，完整重启已核验无额外请求。

- 截至验收，CIDB 两版 HTTP 200，手动在线匹配 306 家，未改原期限。湛江 3 份原件 HTTP 200，正常版实际更新 78 家，最早新期限为北京时间 2027-01-25 18:49。不能再套用原 01-19 的湛江展示日期。山罗省 19 个不同页面 HTTP 500，29 家原期限保留。2026-12-27 09:00 预计有限重试，先核对真实回执，不能重复发起。未决云浮 915、919 维持预留。
- 955 家、542 家独立档案、388 家道路级以上定位和另外 6 条历史或暂缓准入不变。本轮开始前已有 2 家新加坡客户和 2 条有效关联，CRM 库摘要不变。勿重跑迁移、重复签发或用旧恢复包覆盖后续事实。原 CRM-03.1-LIVE 证据按其当时状态理解。

## 上一版本交接

**2026-12-26 · [CRM-03.1-LIVE 正式启用](acceptance/crm/CRM-03.1-LIVE_ACCEPTANCE_REPORT.md)**。分支 `dev/customer-management`，切换前 `81d6fed`，r77 运行检查点 `cd14cf3`。正常入口为 `desktop/scripts/launch-windows-dev.cmd`，回退 r76。真实加密副本已落盘演练，原生确认后另建 `company-records.sqlite3`，实迁 542 家。桌面及 API 冷重启后 955 家逐一对应，地图 388 家道路级及以上，原 SG 客户、有效关联、6 条历史或暂缓准入均保留。未新增真实客户，不要重复运行迁移命令。

**接管重点**

- 负责人本次正式确认[企业档案长期规则](architecture/DATA_GOVERNANCE.md#企业长期档案与客户标记)，取代上一阶段只记验收事实的暂缓决定。已核准的企业基本事实长期加密保存，缓存和档案分离，90 天仅提示更新。本人按意愿标记客户，无须逐家重复审批。外部限制、私人信息及外发仍另行核权。
- 413 家当前仍可见，暂未纳入。北京时间 2027-01-14 马来西亚 306 家最早临期，01-16 山罗省 3 家，01-19 另 26 家和湛江 78 家。先核产品条款和独立资料。原 SG 临时材料自 01-12 起到期，长期档案已独立。未决任务保留原键与预留，不重发。
- 原 Windows 用户的本机 Owner 备份区保留迁移前主包、SG 暂缓补包和迁移后 r77 快照。恢复前先隔离比对，保留新档案和新增业务。正式使用验证止于只读预览，真实标记、跟进与解除由本人选择。未启动 CRM-04。

## 历史检查点

**2026-12-26 · [CRM-03.1 验收事实](acceptance/crm/CRM-03.1_ACCEPTANCE_REPORT.md)**。基线 `dev/customer-management@6614de5`。正常 r76、回退 r75，未运行正式迁移。已核对 955 家、道路级及以上 388 家及历史 SG 客户。两份本机加密恢复包已验证，6 个数据库、连接配置及工作区指针摘要不变。原后台仍可能自 2027-01-12 起清理到期材料。

四地只读预检 542 家，广东 317、新加坡 70、马来西亚 46、越南 109。另 413 家的用途未纳入。Windows 原生隔离第 0、30、90、365 天通过。负责人指定仅记录验收事实。未签发新权限、修改长期规则、正式切换或执行真实标记。

**2026-12-25 · [CRM-03 四地转客](acceptance/crm/CRM-03_ACCEPTANCE_REPORT.md)** 基线 `dev/customer-management@501e54a`，候选包只在临时工作区运行。正常指针及 r76、r75 保持原状。重开与授权变化验证均使用合成企业。当前真实 955 家已逐地区核对，目录内已转 0 家，保留目录外 1 家原 SG 客户及活动关联。四地独立客户权限继续有效。

**待办理**。广东 78 家湛江资料最早在 2027-01-19 进入期限，六城 267 家在 01-20、50 家在 01-22。不得延长或复制受限资料。新加坡 70 家 BCA 最小方案仅经本人审阅，213 条资料字段审阅在 01-12 进入期限。未签发去向授权。后续先核对来源、用途、版本和本人主动选择，再做真实验证。无自动转换或 CRM-04。

**2026-12-24 · [CRM-02-LIVE](acceptance/crm/CRM-02-LIVE_ACCEPTANCE_REPORT.md)** 已启用 r76，正常入口为 `desktop/scripts/launch-windows-dev.cmd`，仅留 r75 作为直接回退。激活前本地检查点 `b38963a`，未推送。重开核对 DEV_LOCAL_NORMAL、本机 API、原库、四地表单与原 SG 客户及关联。共享地域仍为 SG，补充权限仅用于本人独立客户管理。若绑定失效，须由原负责人在正常窗口通过 `scripts/dev_crm_access.py --approve` 复核，禁止改表或放宽共享地域。

本轮未写入正常客户库。待本人首次提供或录入真实资料再核对保存回执、重开读回及真实跟进、拜访和提醒。原未决请求按原键处理。没有发起外部调用、批量转客或 CRM-03。其余按历史时点保留。

**2026-12-24 · [CRM-02 客户管理首个日常版本](acceptance/crm/CRM-02_ACCEPTANCE_REPORT.md)**。开发分支 `dev/customer-management`，继承 r75 工作树。中国大陆、新加坡、马来西亚、越南均已在 Windows 原生隔离工作区验证独立建档。一个法人一份客户主档，基地分别管理联系人、产品需求、沟通、拜访及下一步计划。工作台、客户详情与跟进页共用全量授权待办。改期、完成和取消保留原历史，完成与下一次跟进一并保存。双基地演练在重启后只剩甲厂一次微信回访。另验 37 条待办分两页无重漏。

隔离验收时仅在临时工作区实测，未改正式启动指针。原管理员仅有 SG 权限，CN、MY、VN 真实建档需原 Single Owner 确认受控地域变更及版本切换。CRM 写入开关、员工地域、来源用途各自生效。没有新增真实采集、真实转客或业务写入。不开启 CRM-03。此前封存的未决请求和执行键保持原处理方式。全仓覆盖差异按原台账保留。

**2026-12-23 · Windows r75**。已按负责人要求打开新版，安全启动、正常窗口与本机 CRM 统计读取通过。未变更真实地域和业务授权，未开始 CRM-02。已清理过期候选 r33 及 r47–r73，当前保留 r75 和 r74。以后每次更新自动清理，见[构建保留规则](../desktop/README.md#windows-日常入口与构建保留)。下方按各阶段时点保留。

**2026-12-23 · [CRM-01 客户档案与权限基础](acceptance/crm/CRM-01_ACCEPTANCE_REPORT.md)**。已批准本阶段开发与隔离验收。合成回归验证来源到期后按字段隐藏、独立跟进及商机仍可读，正常宿主权限与地区、回跳和预览已分层验证。五页沿用线索采集界面，后续全软件统一以此为基准。未更新 r74 正常包、Owner 授权或真实数据。全仓覆盖登记仍有历史差异，详见验收记录。CRM-02 未启动。

**2026-12-23 · [CRM-00 客户管理核查与规划](acceptance/crm/plans/CRM-00.md)**。已确认结束线索采集第一阶段，采集与企业地图转日常维护，客户管理进入完善阶段。`dev/customer-management` 已从集成 r74 的 `main` 建立，起点 `acc6394`。后续客户管理统一在该分支开发，`dev/lead-collection` 保留维护，WorkBuddy 的 `dev/research-development` 继续独立。

**首版范围已确认。** 首版由负责人本人使用，优先开发中国大陆客户。决定持续跟进且资料有独立使用依据或已获相应用途许可时，即可建立潜在客户档案。一个法人一份客户主档，下设多个生产基地。首版覆盖客户档案、联系人、产品需求、跟进、拜访和提醒。

后续日常版另行批准。原 Owner 的 CRM 仅有 SG 地域，CN 地域与独立建档未开放，保留原 SG 客户读回。维护侧先核对新加坡 BCA 去向和字段审阅（2027-01-12）、湛江（01-19）以及六城（01-20、01-22）的材料期限，日期均为 UTC。原记录不改期，不自动续权、转客或重发请求。下方为历史检查点。

2026-12-23 · [CN-LEAD-03 广东六城](acceptance/lead-collection/CN-LEAD-03_ACCEPTANCE_REPORT.md)。Windows 正常工作区 r74 已启用，保留 r73。六城净增 62 家、补全本轮原有企业 53 家，现有 317 家。两次实际写入的回执及零写入复跑分别见[汇总](acceptance/lead-collection/evidence/cn_lead_03/results.json)。全球 955 家，广东 395 家。全库道路级及以上 388 家，其中广东 115 家。两次复跑都未请求外部资料或写入正式记录。

六城第一阶段建议收尾，进入有人复核的日常维护。优先在 2027-01-20（UTC）前核对临期材料，禁止重置历史观察日期。协会 2115、深圳查询和其他受限入口未恢复，不重试受阻请求。云浮 915、919 保持原预留。下一阶段可开始客户管理设计与开发，不自动转客，不扩省，不恢复越南采集。以下按时间保留旧检查点。

2026-12-23 · [LEAD-MAP-05 企业拜访导航](acceptance/lead-collection/LEAD-MAP-05_ACCEPTANCE_REPORT.md)。Windows r72 国内双码与海外 Google Maps 已按真实目的地回读。珠海酒店到企业、手动选点和新加坡企业到企业均实测算路成功。Google Maps 手机扫码由用户实测通过，国内两码待手机实扫。r73 已启动并保留 r72 回退。用户允许后真实定位仍超时，仅仿真成功。超时后同页改搜酒店、双码解码、路线和清空输入已在 r73 复验，停留在企业地图。继续暂停补点、扩量和 CRM。

2026-12-23 · [采集配置与运行日志](product/LEAD_COLLECTION_DAILY_OPERATIONS.md)。r71 已由统一入口启动并在 Windows 正常窗口核对四国线描，保留 r70 回退版本。沿用 r70 页面与后台，重新核对记录数量及采集参数一致。任务、配置、来源、日志变化需同轮同步至页面并回读，见项目规则。r70 正常工作区实测 4 国 12 组 28 个来源、101 项已登记计划、103 条变更与 9 条通用配置。日志显示 112 条业务执行及 10 条隔离演练、966 条请求、1,917 条过程事件。各项按当前可见范围独立统计。只读核验历史记录，未修改正常库采集参数或定时状态。隔离测试覆盖保存、冲突和重启回读。保留 r69 回退版本。

2026-12-23 · [LEAD-MAP-04](acceptance/lead-collection/LEAD-MAP-04_ACCEPTANCE_REPORT.md)。r69 已由统一入口启动并完成原生窗口实测，工作台与地图回读 893 家，364 家达到道路级及以上，较 r68 净增 51 家。广州全程底图空白已修复。真实企业只验证选点、纠正、取消和回读，保存、重启和同址去重通过独立合成库原生实测。保留 r68 回退版本和独立加密缓存。建议转入日常增量维护，保留原权限、历史未决请求、暂停扩量与 CRM 的边界。以下为历史检查点。

2026-12-22 · **[LEAD-MAP-03 已完成桌面验收](acceptance/lead-collection/LEAD-MAP-03_ACCEPTANCE_REPORT.md)**。正常入口已切至 r68，保留 r67。可靠道路、门牌、明确关联建筑或已核实场所满足定位标准。313 / 893 家达标，较 r67 净增 41，另有 93 家只有粗略位置，487 家无点位。已安装广东、马新、越南本机路网和别名索引，正常启动按需加载。不可把道路附近视作实际入口。手机扫码及实地行驶未验证。沿用已有地图、二维码和历史请求边界，不启用外部自动定位，不重发天地图未决请求。继续暂停扩量与客户管理开发。以下为历史检查点。

2026-12-22 · **LEAD-MAP-02 优先于客户管理。** 正常入口 r67，保留 r63 基线。893 家中 378 家有位置，477 家仅能按区域查看，38 家区域待核实。没有独立核实的车辆入口或生产基地。使用正式详情或标记的「地图与导航」，普通海外门牌按含单元号的地址预览路线。不要回退到按共享楼宇坐标推定公司的方式。Geoapify 3 条试验均未达到可采信门牌标准，天地图广东站 1 条回执不明，保留原预留，不重发。丰图仍缺 AK。三家测试授权与单家跳转分开，执行前按原策略、使用权和期限检查。年度第三方服务目标 500 元以内，未购买。暂停扩量、CRM 及零散离线名录收集。[阶段证据](acceptance/lead-collection/LEAD-MAP-02_ACCEPTANCE_REPORT.md)

2026-12-21 r59 · 采集总览沿用工作台统计栏和既有采集目录。正常版增加只读汇总 `/v1/experience/lead-overview`，与工作台共用正式线索可见范围，按首次正式入库日期显示 7 天和 30 天新增趋势。地址分组遵循原有地区授权，任务及来源链接仅打开页面。保留 r58 作为回退版本。

2026-12-21 r58 · 采集页面已统一到日常采集、定时采集和已有计划，来源详情可进入关联任务。后续任务和数据源按 [AGENTS.md](../AGENTS.md#采集页面新增与维护) 与 [采集目录](../desktop/src/api/collection-catalog.ts) 维护。中文省市筛选为地址显示归组，保留原文。工作台与三模块总览共用统计栏，r57 为回退版本。此次变更未扩大采集权限。

2026-12-21 r57 · [CN-LEAD-02 广东六城](acceptance/lead-collection/CN-LEAD-02_ACCEPTANCE_REPORT.md)。正常工作区直连 2 页成功，公开索引另有 49 个来源网址。六城新增 255 家，本轮补全 1 家，已含在新增数内。原湛江 78 家未改，中国可见 333 家，全库 893 家。末次写入任务 `a2b027a6-5eaa-48ce-a0b0-64c1aea9fb47`，复跑 0 请求、0 写入。云浮 915、919 仍为 reserved。省协会 2115 证书校验未通过，行业目录与深圳住建直连 403。先核对原回执及资料有效期，未经重新核实不重发。暂停其他地区扩量，未写 CRM，不自动扩省。

[CN-LEAD-01](acceptance/lead-collection/CN-LEAD-01_ACCEPTANCE_REPORT.md) · 2026-12-20 r49。中国大陆线索采集优先，暂停 VN-LEAD-EXPANSION-07。中国首批湛江 77 家四字段正式线索，复跑无新增、无写入、无请求。云浮 915 原预留不能重发。保留越南 r46 和其他国家成果与进度。中国采集和必要收尾后再完善客户管理。

[VN-LEAD-PROVINCIAL-06](acceptance/lead-collection/VN-LEAD-PROVINCIAL-06_ACCEPTANCE_REPORT.md) · 2026-12-20 r46。越南 141 个身份，138 家可见，3 家暂缓。山罗省在线 27、依赖本地样本 2、同奈公告 1，共新增 30 家。复跑零请求、零写入。山罗省生产名录旧地址 404，待核原 4、5 页。补查时桌面曾短暂断连，重连后按原回执核对，勿重复发起。黄页进度及 792 预留未动。

[VN-LEAD-YELLOWPAGES-05](acceptance/lead-collection/VN-LEAD-YELLOWPAGES-05_ACCEPTANCE_REPORT.md) · 2026-12-18 r45。越南 111 个身份、108 家可见。黄页三分类首页均 403，保留 846–848，未验证线上分页。已获权本地样本净增 11 家，复跑零写入。

[VN-LEAD-DIRECTORY-03](acceptance/lead-collection/VN-LEAD-DIRECTORY-03_ACCEPTANCE_REPORT.md) · 2026-12-17 r44。越南可见 97 家。工贸部 14 类 59 页已核对，原 30 个缺页对应账本 816–845。末次复用 59 页，0 请求、0 写入。第 792 笔仍保留原预留。

[VN-LEAD-COVERAGE-02](acceptance/lead-collection/VN-LEAD-COVERAGE-02_ACCEPTANCE_REPORT.md) · r42 越南正式 54 家，新增 23 家，14 家补电话。原任务 217a4bd7-5aeb-421a-83f9-9a3638649ecd 已完成，复跑零写入。第 792 笔尚未确认，不换键重发。SG、MY 原记录与历史未决不动。

[GLOBAL-LEAD-COVERAGE-03](acceptance/lead-collection/GLOBAL-LEAD-COVERAGE-03_ACCEPTANCE_REPORT.md) · 2026-12-16 r40。SG 70、MY 352 家可见。原 723 产品详情与本轮 737、738 两个官网请求待核，保持原账本和执行键，不重发。手动刷新受来源许可和证据期限约束。

[MY-LEAD-COVERAGE-02](acceptance/lead-collection/MY-LEAD-COVERAGE-02_ACCEPTANCE_REPORT.md) · 2026-12-16 r39 已实测。MY 存储 339 家、六类可见 338 家。SG 存储 68 家、可见 66 家。MyHIJAU 第 723 笔未确认，原执行键 3114cc42-651e-4878-aa1e-2ae3dac9e54f，保留预留和回执，不换键重发。已接收详情已在本机重读，无重复企业。其他原有未决 4 笔未动。

[MY-LEAD-CIDB-01](acceptance/lead-collection/MY-LEAD-CIDB-01_ACCEPTANCE_REPORT.md) · 2026-12-16。r38 在 r37 的 MY 21 家基础上新增 21 家，实际 42 家，SG 68 家身份集不变。CIDB 账本 706–711，入库回执 554d7b41-5a01-41e6-9755-196739c65add，重复执行无写入。在线认证查询连接受限，新增企业证书将于 12 月 17–30 日陆续到期。

[MY-LEAD-MYHIJAU-02](acceptance/lead-collection/MY-LEAD-MYHIJAU-02_ACCEPTANCE_REPORT.md) · 2026-12-15。马来西亚正式 10 家，重跑已有 10 家。回执 1eb72144-4c06-4273-9e9e-dfd45ea1fb5f，使用 566–596。SG 原有 68 家及未决原键保留。当前数据库从 BusinessLeads 进入，构建前运行路由回归，MY 未开放定时及 CRM。

[SG-LEAD-FINAL-ACCEPTANCE-01](acceptance/lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md) · 2026-12-14 PARTIAL。r28 已启动，正式 68 家身份集不变，67 家四字段，另 1 家历史准入，3 家双证。临时库首轮新增 1、补全 1，重跑 2 家已有，外部请求 0。真实每日计划关闭，未决 4 笔保留原键。复核与关联列表已从 404 恢复为部分可读。按正文继续工作台超时、原生调度、长列表及维护验收。

[SG-LEAD-MULTISOURCE-CLOSURE-02](acceptance/lead-collection/SG-LEAD-MULTISOURCE-CLOSURE-02_ACCEPTANCE_REPORT.md) · 正式库 68 家不变，3 家已追加 CR10A 并回读。562–564 已保留 62 行。565 桩类 UNKNOWN，原执行 e21dfdf0-a6e5-5a3b-93c1-1e5904149f0a，禁止换键重发。8 家 ACRA 仍缺可靠联系方式。运行中旧宿主未重启。

[SG-LEAD-SCALE-01](acceptance/lead-collection/SG-LEAD-SCALE-01_ACCEPTANCE_REPORT.md) · 2026-12-13。正式库 68 家，保留原 51，净增 17。544–547 已结算，正式操作 `8ea44fd9-214a-5309-a614-7ecd7d59f76f` 已提交。重复点击复用 117 条，无新请求。r24 已启动。扩展投影最迟 2027-01-12 19:15:28 到期，原 CR10B 期限不变。只按明确生产或供应画像计入，排除普通施工。保留历史待对账，不重发。

r21 实机一键采集操作 `f3459c36-b2fc-4470-b6fe-451743d72c59` 已完成。读取 50，已有 50，未发新请求，点击前后正式身份及 539–543 号留存摘要一致。详见 [SG-LEAD-ONECLICK-01 后续验证](acceptance/lead-collection/SG-LEAD-ONECLICK-01_ACCEPTANCE_REPORT.md)。

2026-12-13 · r21 正常窗口已原位接回新版后台，BCA 任务接口恢复，旧版后台复用增加构建摘要及接口检查。原 Owner 另签 10 家候选补全入库，原操作 `2321aa0e-5f9b-5b3a-8347-e50bccf759c6` 已提交。与前批 40 家无重叠，50 家 BCA 四字段均已读回，正式库共 51 家（50 家待开发、1 家已转化）。BCA 字段最迟北京时间 2027-01-12 10:53:49 到期。没有新增外部请求或 CRM 写入。账本仍截至 543，历史 1、521、529 三个待对账执行保留原状，不得换键重发。

[SG-LEAD-ONECLICK-01](acceptance/lead-collection/SG-LEAD-ONECLICK-01_ACCEPTANCE_REPORT.md) · 2026-12-13。DEV_LOCAL 已指向 r21，保留 r20。隔离 Tauri 首次新增 1、补全 1，第二次均为 0。真实 10 家候选均可补地址与电话，本轮真实写入及新增外部请求为 0。旧窗口正常重开后使用新版，正式入库仍须核对批次审阅。

[SG-BCA-BULK-LEAD-02](acceptance/lead-collection/SG-BCA-BULK-LEAD-02_ACCEPTANCE_REPORT.md) · 2026-12-13。539–543 均已结算，50 家加密留存，10 家匹配候选池，40 家正式提交。原操作 `a077f72a-e12c-5a2e-9ff8-1335fa2d9ecc`，禁止重发。新版宿主装配读回 40 家 prospect、1 家 converted，旧进程须正常重开。字段最迟 2027-01-12 10:53:49 到期，正式身份与回执保留，CRM 未扩权。验收统计用入库前基线，后续状态对比已含本批的正式库。

[SG-BCA-BULK-CONTACT-01](acceptance/lead-collection/SG-BCA-BULK-CONTACT-01_ACCEPTANCE_REPORT.md) · 2026-12-13。BCA CR10B 两次单独签发均已结算，537 投影拒绝，538 成功，响应指纹相同。原执行 d075fa19-d40f-5b85-bd99-fa3a632e50b8 只读复查，无需重发。10 家均有登记电话，6 家目录到期日未过且资料齐备，唯一正式线索待复核，净新增未知，未确认实际生产或新增正式线索。仅保留汇总及审计，未获持续采集或明细留存权。

DEV-AUTHORIZATION-SIMPLIFICATION-01-IMPLEMENT · 2026-12-12。原 Owner 已一次签发 DEV_LOCAL_STANDING_V1，至 2027-03-12 22:42:51（北京时间）。BBBike 535、536 成功，39,112,694 字节。Worker 未调用交互会话校验，未注销真实 Owner。原件和获权投影最迟 2027-01-11 22:46:24 到期，撤权或来源更早限制优先。下载子票据结束后同文件离线复读成功。A 严格 3 个对象、B 宽工业 785 个、C 综合 8 个，加关键词后 C 为 9 个。B 有联系方式的名称 15 个，A 和 C 均为 0。66 项几何未解析，非全国覆盖率。未核实净新增法人，不计为正式线索。529、532、534 历史摘要不变。BCA、Overture、Overpass、Geofabrik 及官网专项尚未迁移。

入口见 [开发常设策略与缓存](architecture/CONTRACTS.md#52-开发常设策略与缓存)。分支 dev/lead-collection，起点 158076c，工作区未提交。旧审批保持原状。

**SG-LEAD-CANDIDATE-ENRICH-01 · 本机单候选核验 PASS，真实补全 BLOCKED。** 原 Owner 会话已恢复，`adf5cb36` 在前序诊断中一次零外部请求补证预览通过。本轮通过只读接口核对 ACRA 主体、名称和本机证据，可信字段维持 1/4。OSM 已复核关系及另一条名称提示均无地址。Overture 地图权限当前有效，本候选无可见关联。缺带类型地址、实际业务和公开业务联系方式，目标下无官网权利审阅记录。外部请求 0，正式准入、CRM 和人工复核 NOT RUN。下一步需该企业获权原文或适用的精确页面及字段授权。 [单候选验收](acceptance/lead-collection/SG-LEAD-CANDIDATE-ENRICH-01_ACCEPTANCE_REPORT.md)

**SG-LEAD-MULTISOURCE-CLOSURE-01 · 负责人已暂停 Goal，阶段验收 PARTIAL。** 暂停时的源码、隔离测试、存量盘点及真实阻塞已归档。未签发真实用途决定。 [阶段验收报告](acceptance/lead-collection/SG-LEAD-MULTISOURCE-CLOSURE-01_ACCEPTANCE_REPORT.md)

**SG-LEAD-MULTISOURCE-CLOSURE-01 · 存量只读盘点完成，真实业务闭环 NOT RUN。** 2026-12-12 00:57（北京时间），ACRA 原八个快照仍在期 4,195 家。当前获准读取的 4,200 条观察按登记身份去重为 4,199 家。535 家的登记名称具备正式线索及 CRM 字段去向权，3 家通过身份复核，两项同时满足为 1 家。名称可补齐／待复核／UNKNOWN 为 1／4,198／0。带类型地址为 0／1／4,198，待复核项仅有 OSM 名称匹配建议。实际业务类型和公开业务联系方式均为 0／0／4,199。3 个 OSM 地点可见，唯一现行关联未带地址。当前 Owner 会话不可用，Overture 和已审官网资料继续按原访问门槛。三类登记候选共 67 家。10 家已尝试现有只读补证预览，均返回 `owner_session_required`。RMC 和预制构件的地区规划可单独生成零请求参考，现有地区无粉磨规划范围。当前可证四项齐备及其中 CRM 可用均为 0/4,199。没有外部请求及业务写入。

官网带类型地址的离线适配已验证。地址须来自获权、现行、属于该企业的地点证据。零请求补证现有逐字段 Windows Owner 用途复核入口，关联证据版本、观察时间、地址类型、用权依据及有效期。复核可批准适用用途、撤销和只读重查回执。当前 DEV_LOCAL_NORMAL 新增单条和批量准入沿用四项门槛，历史线索按入库规则读取。身份及名称用途已核准的登记候选可通过原隔离库处理经审阅的第三方官网证据。官网原文可以没有 UEN，仍须与现有独立身份锚点一致。当前 Owner 会话不可用，十条本机补证预览仍为 BLOCKED。恢复任务时优先重跑 `adf5cb36`。无既有身份锚点的主体、隔离库日常证据复核入口、真实准入及 CRM、Windows 实机重启均待完成。

**SG-RMC-EVIDENCE-02 · 只读核对已结束。** Top-Mix Jurong Port 缺精确站点、运营主体和当前生产证明，来源本机留存及关联权限 BLOCKED，EvidenceManager 和真实质量试点均未运行。前序验收见 [SG-SAC-RMC-EVIDENCE-01](acceptance/lead-collection/SG-SAC-RMC-EVIDENCE-01_ACCEPTANCE_REPORT.md)，下一步仍需获权文件和覆盖相应用途的依据。

**SG-ACRA-QUALITY-PILOT-01 · 准备审计完成，真实试点 No-Go／NOT RUN。** 既有 ACRA 八片有 4,195 个在期隔离候选键，32 条定向结构抽查通过。原 36 单元没有获权独立真值，入样 0/36。BCA BLOCKED，GeBIZ NOT RUN。下一步优先核对获权 RMC 当期站点与运营主体/UEN，再由 Single Owner 冻结真值。 [验收报告](acceptance/lead-collection/SG-ACRA-QUALITY-PILOT-01_ACCEPTANCE_REPORT.md)

**SG-ZERO-COST-SOURCE-01-RECEIPT-01 · 本机投影结构复核 PASS。** 负责人确认两份获权实物和静态交付凭证均未到位。现行 BCA BLOCKED、GeBIZ NOT RUN。ACRA 8 个分片 32 条、OSM 2 个原包 3 条、Overture 10 个行组回执对应 5 条存量地点已在原许可下通过结构核验。未重下原始数据，未改历史样本、正式线索或 CRM。 [现场复核](acceptance/lead-collection/SG-ZERO-COST-SOURCE-01_PREPARATION_REPORT.md#七负责人确认与既有投影结构复核)

**SG-ZERO-COST-SOURCE-01-RECEIPT-01 · 负责人有限接收审批已登记，真实文件 BLOCKED。** BCA 仅获准接收官方独立四列，当前目录为十二列。MOF GeBIZ 年度目录七列已核对，仍缺零 API 官方静态交付及精确产品 RightsGrant 绑定。没有接收新文件。ACRA 八个分片、OSM 两项分库包和 Overture 十个行组通过历史权利与版本只读核验。36 单元真实试点、文件结构和清理实测为 NOT RUN。离线回归复测 106 项通过。 [正式报告](acceptance/lead-collection/SG-ZERO-COST-SOURCE-01_PREPARATION_REPORT.md#六首批文件有限接收与实际权限核验) · [机器证据](acceptance/lead-collection/evidence/sg_zero_cost_source_01/receipt_01_results.json)

**SG-ZERO-COST-SOURCE-01 · APPROVAL_READY，真实试点与单人证据审查 NOT RUN。** 负责人确认公司始终只有一位真实 Single Owner。原 36 单元及标准保留，改为先独立取证并冻结真值、后对照系统结果。第二位人工审核人 `NOT_APPLICABLE`，真实质量仍 `BLOCKED`。BCA 和 GeBIZ 候选、各来源接收和关联权、预算、留存及 CRM、正式线索、跨境门禁继续沿用；真实执行待原权限批准。前轮 106 项离线回归作为原证据保留，本轮只修订治理。 [准备报告](acceptance/lead-collection/SG-ZERO-COST-SOURCE-01_PREPARATION_REPORT.md) · [单人审核修订验收](acceptance/lead-collection/SG-ZERO-COST-SOURCE-01-SINGLE-OWNER_ACCEPTANCE_REPORT.md)

**GIT-PARALLEL-DEV-MIGRATION · Git 迁移与隔离 PASS。** 原目录现在位于 `dev/lead-collection`。WorkBuddy 在 `D:/Thoma/Codex files/GitWorktrees/verdantrock-tech-app/research-development` 使用 `dev/research-development`，初始工作树干净。两侧及 main 都在 `8c975e08563566ea1cca2be83e52034feecbec00`。原 13 项改动和 353 个未跟踪文件经逐路径验证保留。GitHub Desktop 已实际识别两个工作区。两分支均未发布，正式业务及 RD-00 未启动。 [迁移验收](acceptance/platform/GIT-PARALLEL-DEV-MIGRATION_ACCEPTANCE_REPORT.md)

**GIT-PARALLEL-DEV-PREPARATION · 准备 PASS，迁移待批准。** 已验证本机恢复点、忽略 116 个桌面缓存，并在既有 Obsidian 文档归档 Codex 负责线索、WorkBuddy 负责实验研发的双工作树决策。当前仍在原目录，最终核验本地和远端 `main@8c975e0` 一致，推荐该提交作为研发起点。远端在本轮期间自行快进，本任务未推送。Git 分支和 Worktree 尚未创建，原业务环境未运行或改动。 [正式验收](acceptance/platform/GIT-PARALLEL-DEV-PREPARATION_ACCEPTANCE_REPORT.md)

**LEAD-ENTITY-ATTRIBUTION-01 · 离线实现及合成回归 PASS。** 现有网页补全已按明确主体归属角色、产品、联系方式及可定位证据，第三方和含糊声明不提交为发布企业事实。106 项定向回归通过，1 项连接正式 OSM 库的 CLI 用例排除。Obsidian 规则及检查点已同步。原生运行和真实业务质量 NOT RUN，BA Contracts 仍沿用原权利阻塞。三份正式库及上一阶段 BA 对照证据摘要一致。下个真实验证阶段须具备匹配该用途的获权输入。 [正式验收](acceptance/lead-collection/LEAD-ENTITY-ATTRIBUTION-01_ACCEPTANCE_REPORT.md)

**LEAD-INTELLIGENCE-RESEARCH-02 · PARTIAL。** 源码和合成回归确认同页多主体归属是优先缺口。60 项严格隔离复测通过。BA Contracts 已获负责人有条件批准。站方本机留存及离线分析权未确认，三项指标 NOT RUN。GLiNER-relex 是唯一对照候选，41 项依赖及 Windows 3.14.5 本机导入、配置分派和 CPU 运算已隔离通过。实际固定权重也已通过 BF16/autocast CPU 合成推理。BA 对照仍未运行。Goal 规则已同步现有 AGENTS 与 Obsidian。 [正式验收](acceptance/lead-collection/LEAD-INTELLIGENCE-RESEARCH-02_ACCEPTANCE_REPORT.md)

**LEAD-INTELLIGENCE-STRATEGY-01 · 长期治理。** 以可证实的企业信息完整度和合格线索衡量业务结果。开源研究优先发现企业、补全业务、识别设施，再比较研发与维护收益。Zero-Cost-First、既有证据和执行权限继续适用。下一阶段先审获权真实样本与实际缺口。来源启用、采集和真实质量验证 NOT RUN。 [正式验收](acceptance/lead-collection/LEAD-INTELLIGENCE-STRATEGY-01_ACCEPTANCE_REPORT.md)

**SG-ZERO-COST-SOURCE-02 · 现有能力审计与合成验证 PASS。** 复用 ACRA、OSM、Overture、企业身份、证据和权限。BCA 历史四列和 GeBIZ 七列的 16 项新增合成测试、127 项定向回归复测通过。静态 BCA 权利及收件、GeBIZ 专用复核和两个产品的到期撤回待独立验证。真实数据、接线及合格线索质量 NOT RUN。 [正式验收](acceptance/lead-collection/SG-ZERO-COST-SOURCE-02_ACCEPTANCE_REPORT.md)

**LEAD-ZERO-COST-STRATEGY-01 · Zero-Cost-First 生效。** 优先免费获权资料、成熟开源和本机处理，只有实测重大覆盖或质量缺口才提交付费补充。真实 SG-ZERO-COST-SOURCE-01 只完成设计，首选获权 ACRA 保留投影、BCA 历史及正确的 GeBIZ 年度文件；厂址、运营、设备另证，执行待批。OSS-P0-03 补测原 Locator 上限内 10,000 行，较宽窗口 DuckDB 热中位数较 Arrow 降 72.5%，稀疏窗口则增加 85.5%，默认保持 Arrow。前序原始验收及业务路径未改。 [治理与试验设计](acceptance/lead-collection/LEAD-ZERO-COST-STRATEGY-01_ACCEPTANCE_REPORT.md) · [DuckDB 边界实测](acceptance/oss/OSS-P0-03-ZCF-01_ACCEPTANCE_REPORT.md)

**SG-SAC-RMC-EVIDENCE-01 · PARTIAL，真实站点核验 NOT RUN。** SAC 认可机构，获认可的签发机构核证具体站点与产品范围。已核 CAST 和 SOCOTEC 的公开目录结构，SG 当期完整证书、实际运营与 UEN 样本及本机商用权仍缺。CAST 网站默认限个人非商业，后续只优先评估单一签发方书面直供，最多 20 站点、1 文件，先审 SG 现场状态与两侧关联权。没有来源启用、采购、正式线索或 CRM 变更。 [正式报告及机器证据](acceptance/lead-collection/SG-SAC-RMC-EVIDENCE-01_ACCEPTANCE_REPORT.md)

**LEAD-SOURCE-STRATEGY-01 · PARTIAL，真实质量对照 NOT RUN。** 完成 14 个配置国与 3 个研究国、55 个来源产品、公开价和逐用途权利的审计。新加坡的重点是获权 SAC RMC 认证生产证据，首个商业对照建议 Kompass EasyBusiness；随后用 SSM/CIDB 补齐马来西亚预制工厂身份。企查查等中国来源仍需书面本地存储、CRM 和跨境审查。没有新合同、真实采集、试用、来源启用或业务变更。共用登记保留前序未提交变更。 [正式验收与机器矩阵](acceptance/lead-collection/LEAD-SOURCE-STRATEGY-01_ACCEPTANCE_REPORT.md)

**LEAD-QUALITY-GOVERNANCE-01 · 线索质量优先原则已生效。** 相关开发先读根目录 [项目级原则](../AGENTS.md#线索质量优先的技术治理原则)，再按 [质量与计数口径](architecture/DATA_GOVERNANCE.md#41-多来源质量评价的证据与使用权限)、[开源与商业候选选型](acceptance/oss/OSS_OPEN_SOURCE_REUSE_POLICY.md#1-使用场景与优先级)及[技术演进目标](acceptance/platform/architecture/EVOLUTION_PLAN.md#全球线索采集的长期演进目标)执行。成熟开源与商业服务按授权真实样本对照，以实际质量和单条合格线索综合成本决策。优先安排有实质质量优势且满足准入条件的候选。本次为治理更新，后续实际采购、开通及真实采集仍按既有授权。下方各 OSS 阶段结论按其原证据保留。 [正式验收](acceptance/lead-collection/LEAD-QUALITY-GOVERNANCE-01_ACCEPTANCE_REPORT.md)

**OSS-P0-03 · PARTIAL。** DuckDB 2.0.1 仅通过显式入口试验现有 Overture 区域 Locator。原 8,000 行文件返回 250 条，记录摘要一致，热运行中位数缩短 23.9%。白名单和回退已验证。10 万及 50 万防回归对照保持一致，但 50 万超出原区域 Locator 合同，整合采用门槛未验。继续使用默认 PyArrow，保留历史工作树及业务控制。 [阶段验收](acceptance/oss/OSS-P0-03_ACCEPTANCE_REPORT.md)

**OSS-P0-02 · PARTIAL。** 两个目标版本和完整运行闭包均已取得，三个 Windows CPython 3.14.5 隔离 venv 均离线安装通过。DuckDB 2.0.1 的 10 万/50 万行及 bbox 同输出，本地文件限制通过，仅建议单独安排下一阶段整合评估。Trafilatura 2.4.0 合成宏 F1 0.944、Recall 1.000；实际 libxml2 2.11.9 命中 OSV-2021-777（HIGH），整合准入 BLOCKED，真实 HTML 质量 NOT RUN。56 项既有回归通过，临时环境已撤除，受保护文件摘要及回退后原 HTML 输出一致。运行现场与原业务授权沿用历史检查点，本轮未验证正式宿主。共用登记保留 P0-01 既有工作区改动。 [阶段验收](acceptance/oss/OSS-P0-02_ACCEPTANCE_REPORT.md)

**OSS-P0-01 · PARTIAL。** Windows CPython 3.14.5 已完成离线对照。DuckDB 1.5.6 与 PyArrow 23.0.1 的 CSV/Parquet 批量筛选、JOIN、去重及历史 bbox 合成对照一致。Trafilatura 2.4.0 和 DuckDB 2.0.1 均缺本地离线包，目标版本验证 BLOCKED；网页只取得现有解析基线。56 项针对性旧路径回归通过，两个临时环境已撤除，保留原 Windows DEV_LOCAL、业务代码、运行环境和历史数据。进入源码整合前需补齐固定离线包与真实代表性权利样本。本轮起始本地 `main@4604c45`，只提交新增验收/证据与隔离脚本。 [阶段验收](acceptance/oss/OSS-P0-01_ACCEPTANCE_REPORT.md)

**LEAD-ACCELERATION-01 · 开源选型补充完成。** 保留 Windows DEV_LOCAL 和现有后台，优先归入本仓的精确源码复用；公司 Fork、自托管、受控外部服务顺序见现行规范。首批离线验证 Trafilatura 正文和 DuckDB 本地文件原型，继续复用 PyArrow、pyosmium 与 RapidFuzz；域名、电话和概率关联按缺口验证。SG 业务顺序仍为获准 BCA、GeBIZ、认证和官网补证、现有 ACRA UEN 复核及 CRM 准入。整套迁云不在当前任务范围，原共享部署成本比较仅供独立评估。当前仅更新文档，未接入依赖、下载业务数据或启动来源；真实用途、范围和留存仍须有权审批。补充评估起始本地 `main@de28ba0`。 [正式报告](acceptance/lead-collection/LEAD-ACCELERATION-01_ACCEPTANCE_REPORT.md) · [长期开源复用原则](acceptance/oss/OSS_OPEN_SOURCE_REUSE_POLICY.md)

**原 OSS-01.5.6-LIVE-R21 的最后现场状态为 BLOCKED（等额度）。** 以下运行检查点沿用 R21/R20 的截至时间，当前宿主、额度、租约及是否产生新回执须在接手时只读核实。本轮评估未运行宿主、发起 ACRA 请求或领取原队列。原计划的下一额度窗口为北京时间 2026-12-08 08:00，下一分片为 Q。 [R21 正式验收](acceptance/oss/OSS-01.5.6-LIVE-R21_ACCEPTANCE_REPORT.md) · [R20](acceptance/oss/OSS-01.5.6-LIVE-R20_ACCEPTANCE_REPORT.md) · [R19](acceptance/oss/OSS-01.5.6-LIVE_ACCEPTANCE_REPORT.md)

## 工作区和运行检查点

| 项目 | 已核验状态 |
| --- | --- |
| 项目与身份 | `D:\Thoma\Codex files\verdantrock-tech-app`，GitHub `HuangChenkai219/verdantrock-tech-app`，继续使用原有 Windows 主窗口、Owner、Worker Authority 和账本。 |
| 已验证 Git 基线 | R21 接手时通过实际 Git 和 GitHub 独立确认本地、远端 `main` 均为 `dce1399`。`0ebc066` 为 R20 接手基线。原有未跟踪文件保留。现行检查点见 `git log -1 -- docs/HANDOVER.md`。 |
| Windows | R20 正常开发版以统一启动器换版及冷重启，R19 与 R18 的回退摘要均已核对。原 Owner、Scheduler、账本和后台权利读回。当前低完整性启动链在注册表写入前阻断，可信普通用户安装、登录启动及整机恢复待验。 |
| 地图实际状态 | 同一 Overture 有限期批次自动跨 UTC 日完成全部 10 个行组。12 月 7 日 UTC 完成 173、174、175 三组，87 次全部结算，费用为零。累计 203/203，地图服务现有 5 个获准 Overture 地点及 3 个 OSM 地点。保留早期 UNKNOWN。市场覆盖和新增地点跨源关联独立核验。 |
| ACRA 实际状态 | R21 实查原后台许可、Owner 与 Worker Authority 绑定、26 个签发子项的当前权利修订及原 27 分片队列。B、E、J、K、M、N、O、P 的 8 个候选回执对应 4,195 条隔离候选及唯一 UEN。11 个待领取，8 个原异常另列。4 次历史 UNKNOWN 已终结并可读，当时在途请求和有效租约均为 0。原批次授权截至北京时间 2027-01-05 02:12。 |
| 最新额度及下一步 | R21 实查 2026-12-07 UTC 占用 26/30，含 25 次成功结算和 1 次 UNKNOWN。余 4 次，Q 需预留最多 6 次，队列等待北京时间 12 月 8 日 08:00。到窗后由原宿主按有效权利和预算继续。按原执行顺序核对新回执，保留历史异常和 UNKNOWN。来源覆盖完整性继续为 UNKNOWN。 |
| 本轮验证 | R21 无新增外部请求及候选写入。实机只读证据与隔离验收均纳入正式报告。R20 的正式线索、CRM 及评分读回等成果见其历史报告。 |
| 业务阻塞 | 原 P 权利及 Owner 业务去向审阅已核对。真实 OSM 场所和登记证据形成 1 条正式线索，负责人完成 1 次 CRM 转换。原回执与重启后的本机 API 均确认同一企业、一个客户及一条有效关联。应用内真实官网采集待独立来源与字段权。结项继续 BLOCKED。[当前脱敏证据](oss/evidence/oss_01_5_05_live/live-business-continuation.json) |
| 自有官网 | 原主窗口分别批准首次技术验证和一次复测。首次 3 次已结算，证据处理失败。修复后复测 3 次已结算且费用为零，提交 10 条字段指纹并由独立进程读回。无页面原文、联系方式或业务库写入。第三方目标企业和整机重启验收待做。 |
| BCA | 采用另一个有独立目录依据且本机权利有效的目标。原 Owner 确认单次查询后，返回并保存 2 条相同企业的历史登记观察，独立进程按回执读回。费用为零，零新增待对账，未写线索或 CRM。实际记录通过四字段校验，描述符标识未通过独立验证。资料覆盖截至 2026-01-12，现行资质待独立核实。旧目标零记录证据保留。 |
| 第三方官网 | 专用库接入到期、撤权、字段与派生副本清理。宿主实际就绪。第三方站点尚无已核实的自动访问及字段留存权，真实请求与新增业务证据为 0。优先核对获准目录及可授权企业样本。 |
| 融合评分 | 正常宿主每次取有限页当前有效正式线索，按现有权利追加评分，不覆盖旧行。原正式线索当前证据范围已追加 1 条快照，规则匹配。多轮及应用冷重启后仍为 1 条自动审计，原 1,696 条保留。 |
| 正式线索跟进 | R16 实际服务读回原线索、搜索和阶段筛选结果、优先级排序及带 ETag 的空跟进历史。已在原生线索页面展开跟进，核对阶段、优先级、结果、下次日期及空历史。隔离回归覆盖版本检查与幂等；真实跟进写入、非空分页和获权导出待验。 |

## 历史检查点：R10 至 R13

- `dabfce5` 已正常快进到 GitHub。最新变更状态以接管时 `git status --short` 与最新正式报告为准。集中交付规则已纳入 AGENTS.md。
- R10 已通过原统一入口的安全启动和正常启动验证，部署指纹见 [Windows 配置](../config/windows_dev.json)。R9 回退包完整。R10 工作台读回原 5 条候选、1 条正式线索及 1 个客户。B 分片候选事务在隔离环境通过候选、零命中和版本漂移验证。新原生入口复用同一 Owner 和账本，已打开集中审阅，合并 B 新增十九项主次行业权利与一次定向执行。候选仍受原当前权利及留存时限约束，原 CSV 无持久副本。UTC 2026-12-05 弹窗打开后的账本为 0/30，当时无未完结外部事务或候选写入决策。
- Overture 禁用列页脚统计有单独脱敏拒绝分类，历史真实根因仍为 UNKNOWN。历史自动计划在本地日期发生变化时按实际 UTC 时刻去重。正式线索分页仅复核本页，搜索筛选前批量读取来源。未给永久自动采集、后台或登录启动新增授权。
- 2026-12-06 北京时间，负责人确认 R10 的 B 分片审阅。20 项目标行业侧权利已生效。原执行已结算 4 次、费用为零，完整下载 2,407,981 字节，因 `primary_ssic_code` 的四字符非标准形状停止，未形成后置 Metadata 或候选回执。本机无持久 CSV 副本，原始值及成因未知。解析器 v3 在通过其余结构和内容检查后隔离符合条件的畸形行业代码行，原精确查询校验继续执行。下一次定向执行需一次新原生确认，沿用已生效的行业权利。最新只读快照为 2026-12-05 UTC 已用 4/30，无未完成外部请求。
- 同日 v3 真实复测已获单次原生确认，控制请求 3 次成功。文件 HTTP 200，传至 983,040/2,407,981 字节后读取超时，原执行 `needs_reconciliation`，保留 1 个 `UNKNOWN`，无完整指纹、后置 Metadata 和候选回执。2026-12-05 UTC 最新占用 8/30，费用为零。原账本已通过定向对账只读预检，待 Owner 确认关闭。在守住 360 秒响应体和 540 秒整次执行上限的前提下，后续宽投影文件请求的读取空闲阈值调整为 45 秒，由新决策绑定。原执行不得重发。
- 原 Owner 已原生确认定向对账。已读回 `closed_unresolved` 和对应对账决策，原四次请求及其中一条 `UNKNOWN` 均保留，对账阶段新请求为零。之后原 Owner 批准采用 45 秒读取空闲阈值的单次执行，五次请求均成功结算，费用为零。前后 Metadata 一致。扫描 21,133 行，隔离 2,513 行，写入 574 条 B 分片隔离候选并读回完整候选回执。执行 `partial`，全分片数据完整性 `UNKNOWN`，原 CSV 未留。最新快照为 2026-12-05 UTC 已用 13/30，无在途外部执行。ACRA 已验证行业事务的分片仍为 4/27，B 此次新增宽投影真实提交证据。

- R10 正常关闭后从统一入口重开。按批次经本机 API 分 20 页读回 574 条候选，UEN 均不同。融合读取已修正权利检查的查询次数以及最近观察上限对原正式线索的影响。原生工作台刷新后显示 579 条登记候选、1 条正式线索及 1 个客户。自动采集、后台运行和 Windows 登录启动仍未启用。

## 跨 UTC 日恢复

2026-12-06 UTC 切换后，核对到新额度 0/30、同一队列有 23 个分片待执行。复用现有正常模式启动器恢复，不新增权限和后台配置。候选查询的只读临时排序留在内存，尾页读回通过。原 B 不重采，A、C、D 原拒绝结论和账本继续保留。

E 已真实扫描 19,049 行并提交 534 条隔离候选，Worker 来源证明与候选回执一致。本机工作台已读回 1,113 条候选。F 因内容筛查拒绝，G、H 扫描后在候选提交前报告 `authorization_scope`，无候选回执。隔离环境已复现并修复候选写入期间 SQLite 读锁引起的授权复核失败，R11 经统一入口重启加载修复。原 Owner 已在 R11 确认 I 的定向对账。I 已进入 `closed_unresolved`，保留 4 次原请求及其中 1 次 `UNKNOWN`，对账新增请求为零。原队列随后领取 J。接管时重核队列、当日账本及运行进程。

J 已完成 5 次零费用请求，扫描 12,659 行并提交 583 条隔离候选，已核验候选回执和 Worker 来源证明。工作台读取 1,696 条登记候选、1 条正式线索及 1 条已转换线索。R12 已核对 27 个分片，B/E/J 有候选回执，A/C/D/F 待结构或内容审核，G/H 在候选提交前失败，I 定向关闭并保留 UNKNOWN，K 至 Z 及 Others 共 17 个分片未领取。原队列等待北京时间 12 月 7 日 08:00 重置额度，下一分片为 K。G/H/I 可在权利和额度有效时由原 Owner 审阅独立补采，原执行及账本保留。接管时核对真实状态。

R12 当时按同一权利快照读回 1,698 个可见融合项目，已核对第 1,001 项及分页继续标志。BCA 四字段查询当时仅完成隔离契约，官网和 Overture 地点采集的后续真实结果见顶部当前状态表。销售线索准入需独立商业证据及合法业务去向。

R13 初始部署接通企业详情定向读取和官网原生状态、单次审阅、执行与回执查询。该部署初检早于自有官网和 BCA 的真实执行。原初检、后续回执及 Overture 历史限制分别列入正式验收报告，当前状态以顶部证据为准。

## 接管顺序

只接续本轮相关工作。按 [项目规则](../AGENTS.md) 核对实际工作树和未完成事项，涉及在途执行才核对对应租约、账本、授权和保留期。以下是历史专项检查点，不能作为今日执行授权或通用必做步骤。

Overture 有限期批次每个行组重新核验同一资产、强 ETag、页脚 SHA-256、权利修订及持久回执。当前队列已签发，正常场景按原授权自动接续。遇到 UNKNOWN 时保留原账本并停止领取新组。排查时先查实际回执和队列，不再用单次入口重复启动同一行组。原文件分段不留存。

根 README 产品介绍和维护规则已推送 `e4dd87b`。目前以 R13 主窗口和顶部核验时间为准。关窗续跑仅限 Owner 明确启用的原有效队列，终止或权利到期后自动失效。P 精确核验单列，产品筛选按实际获准行业命中。

1. 对照 [现行规则](../AGENTS.md) 与上述正式验收。确认上一会话已退出写入阶段，再核对 Git、本机进程、Worker 租约、来源权利、数据保留期、批次和待对账请求。沿用未结束事务的原执行 ID。
2. 在统一窗口核对现有 OSM 及 Overture 场所投影和企业关联入口。现有记录缺独立证明时保持待复核。
3. 保留 B 的历史零行回执与宽投影 574 条候选回执，后续复用现有结果。按统一的分片准入审查新增行范围、候选写入、授权和请求预算，再在已获准范围内推进下一批。九字段宽投影的源覆盖完整性继续保持未知。多行业组合已接入统一窗口。
4. 复用已复核的 P 候选和已验收的正式线索、CRM 关系及 OSM 观察。官网须独立确认来源权、留存及 Worker 范围。Overture 历史 UNKNOWN 保留。Windows 登录启动在 Owner 明确启用后实测。
5. 继续在原任务报告补充实际结果，更新本检查点并核对待提交内容。凭据、Owner Session、签名 URL、数据库、真实原文和敏感审计留在受控目录。账号缺插件时优先使用项目已有工具。
