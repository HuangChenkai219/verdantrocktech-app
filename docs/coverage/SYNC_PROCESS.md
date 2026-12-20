# 全功能覆盖审计与持续同步机制

2026-10-18。适用于每个 D1.4 子任务及后续 CRM、材料研发、工作台、系统设置模块。

## 唯一维护源与阅读入口

`features.json` 是唯一人工维护目录；功能按稳定ID关联需求、Python服务、API、UI入口、权限、证据及归属任务。`controls`逐项保存AST定义的绑定、状态与审核签名；`apis`、`cli`、`sources`、`requirements`分别绑定业务功能。`user_requirements`保存本对话新增的明确要求摘要，不能捏造历史需求。

以下文件均由目录和实时扫描生成，不另维护一套状态：

- [FEATURE_REGISTER.md](FEATURE_REGISTER.md) 面向负责人，归组全部稳定功能 ID，生成统计、验收范围、重大阻塞及下一步。
- `FEATURE_MATRIX.md` / `.csv`：按业务能力阅读；CSV含全部19项字段。
- `CONTROL_MATRIX.csv`：原模板及桌面逐控件证据，含事件、禁用属性、上下文、独立控件状态和关联功能完整字段。通过功能ID关联复合/动态控件的多个业务动作；不将一段map定义误计为每个运行实例都已测试。
- `API_MAP.md`、`CLI_MAP.md`、`SOURCE_MAP.json`：接口、命令、模块/公开符号、需求文档的追踪依据。
- `BACKEND_UI_GAPS.md`、`UI_UNWIRED.md`、`REQUIREMENT_GAPS.md`、`PRIORITIES.md`：三向缺口和归属视图。
- `inventory.json`、`check-result.json`：最新渲染时的静态快照和自动检查结果；这些不是业务成功回执。

原 `docs/desktop` 的2026-10-17模板审计为历史基准；D1.3/A验收原文与证据保留。当前状态以本目录的源码核对为准。

## 状态语义

| 维度 | 可用状态及边界 |
|---|---|
| 后端 | implemented / partial / in_progress / missing / not_applicable；业务实现不等于当前启动器已装配 |
| UI | wired / partial / mock / local_only / missing / blocked / legacy；容器、本地排序和外观不授予业务权限 |
| API接线 | wired / partial / not_wired / blocked / not_applicable；必须从事件一路追踪原生枚举到公开服务 |
| 权限/许可 | 按功能文字说明真实边界；旧CLI不保证经过M3 RBAC；Mock固定admin不是实际角色 |
| 生产授权 | not_authorized / blocked / not_applicable；本机制不接受自动升级authorized |
| E2E | historical_native / partial_historical_native / backend_tests_only / local_only / not_verified；独立于接线状态 |

历史原生证据使用JSON路径和值核验，文件存在不够。矩阵能写“已接线、该动作未取得独立原生证据”；审计时的reject/defer缺证已在D1.4-B单独补证，不能借此推导其他动作通过。地点数量已接不等于地点详情和地图已完成。Review与Sales必须独立判断；生产身份、销售资格和来源许可不从验收状态推导。

## 产品状态与统计

产品状态由覆盖字段和人工核对的适用验收范围派生。功能条目可补充 `product` 元数据，用于记录部署、启用、平台、国家、明确阻塞及最近核对日期。当前范围不明时显示 UNKNOWN。产品元数据继续保存在唯一登记源。

- `COMPLETED` 要求适用功能完整实现，且条目的 `product.acceptance` 指向原生验收报告及既有证据断言。已有历史原生标签无法单独证明通过。Windows 隔离验收仅用于其明确的场景，不推导业务生产、真实来源或 macOS。
- `IMPLEMENTED` 表示已有完整实现，实际验收仍待取得或核对。覆盖层显示后端、界面及接线原始状态。
- `PARTIAL` 表示能力或接线仍有缺口。各层已有实现但仅覆盖部分需求时，通过 `product.remaining_scope` 写明剩余范围。明确受权限、依赖或运行条件阻塞时派生 `BLOCKED`。
- `PLANNED` 表示登记需求尚无有效实现。证据不足或旧状态无法确认时使用 `UNKNOWN`。

分母按稳定 ID 去重，分组标题不计入。仅证明旧模板、工程治理工具或父级范围的参考记录须说明排除依据并保留原 ID。范围调整保留来源及后续替代关系。未完成计数为分母减已完成数，数据源覆盖率和测试数量另计。

## 每次功能变化的操作

- 日常修复按影响选择验证。没有功能、受管签名、接口、接线或验收状态变化时，不逐次更新登记、生成矩阵或重跑全套原生测试。
- 变更业务能力、API、控件、CLI 或来源时，定位受影响 ID，核对真实调用链、权限及证据。必要时用 `./.venv/Scripts/python.exe -B scripts/feature_coverage.py --inventory` 更新扫描快照。此命令会写入 `inventory.json`，只读任务不运行。
- 只在 `features.json` 更新已核实的映射、签名和状态。禁止批量接受签名或以 Mock、HTTP 200、通知替代原生业务证据。写入结果不确定时查原回执。
- 正式功能交付或阶段检查点集中运行 `./scripts/check-feature-coverage.ps1 -Render`，再运行不带参数的同一脚本检查派生结果。首轮失败和受影响复验分别记录。该门禁不代表生产准入。

PowerShell脚本受系统策略限制时直接执行：

```powershell
./.venv/Scripts/python.exe -m pytest tests/test_feature_coverage.py -q --basetemp=.pytest-tmp/coverage-gate
./.venv/Scripts/python.exe scripts/feature_coverage.py --render
./.venv/Scripts/python.exe scripts/feature_coverage.py
```

需要现有 `.venv`、Node和 `desktop/node_modules/typescript`；不安装新依赖。默认检查不修改文件、不打开数据库、不运行API/Worker、不访问外网；`--render`只写审计派生文件。`--inventory`只更新快照，不更新任何审核绑定。

## 自动检查及其限制

TypeScript AST提取原生输入、按钮、链接、事件控件、共享Table/Modal/Drawer/Tabs和菜单对象。签名覆盖定义与处理表达式，源码指纹另覆盖整个TS/TSX、CSS资源、Rust桥/权限、Python、配置、开发脚本与工程入口。OpenAPI实时装配时不启动服务或应用lifespan，不注入身份；DTO变化也触发复核（当前采用全components指纹，可能保守地影响多条API）。Python AST索引公开符号并展开字面量循环中的CLI定义，不能解析的动态表达式会显式列出。

2026-10-18 D1.4-B补强：额外扫描desktop/scripts的Python/PowerShell/MJS、Rust build.rs、desktop/tests的test.mjs及D1.4/覆盖门禁测试，防止启动器/原生测试修改漏审。新增项逐文件关联已有功能ID，未改变证据、签名或状态门禁标准。

2026-10-18 D1.4-C1补强：原生permissions目录的TOML及Cargo.lock/package-lock.json也纳入变更面。动态schema表单按静态定义记录，并在源码映射/功能入口注明七类运行上下文；不能将一个通用输入控件算作七次独立验收。旧未渲染DemoConfigPage明确legacy，真实入口为ConnectedConfigPage。

扫描器对词法范围内可解析的const对象属性展开提取disabled/aria-label/事件元信息，无法解析的展开显式列为spread-unresolved；不执行配置代码。根scripts的MJS也纳入自身变更面，补动态字段名/锁定状态反例测试。

未知/删除/变化控件、API、CLI、源码或需求文档、失效映射、伪需求引用、矛盾状态、无业务API却声明wired、Mock借用原生证据、证据JSON路径不符、派生文档漂移均使检查退出非零。静态路由检查核对当前桌面与原模板的五导航/22页定义；源码变化仍须做受影响的原生回归，路由清单不证明运行成功。

已知缺口是正常未完成状态，不让整个检查永远失败。**检查通过只说明覆盖记录和审查门禁成立，不能得出“软件全功能已完成”。** 不自动判断业务语义、所有动态实例、隐藏键盘分支、设计保真、真实来源质量或生产授权。人工仍须审查功能映射和证据相关性；源码指纹不能证明某个字段被实际展示。新型动态注册机制需扩展扫描器并加反例测试，不能静默排除。

本次 `--integrity` 额外比对 `protection-baseline.json` 中审计开始时的209份业务源码、正式三库，以及既有原模板74文件/26截图基准。它用于证明**本轮只读审计未改变业务**，不是未来允许改业务后的固定前置条件。未来功能开发仍须各自生成正式库/原模板前后快照，不能为了通过检查覆写历史保护基线；本机日常门禁不带该参数。

只覆盖当前可访问项目文档和本对话显式需求；无法恢复未保存的全部历史聊天，不能宣称不存在任何未知需求遗漏。架构参考契约、草案和未来演进必须标为计划/部分实现，不能当成已完成或新的执行授权。

## D1.4-C起的连续开发策略

按负责人2026-10-18决定：相关子阶段连续开发，只做必要编译、针对性测试及安全检查；不逐按钮重复22页面和完整原生E2E。大阶段完成后集中一次Windows验收、覆盖矩阵与一套统一报告。确有代码/环境变化或失败再做受影响复验；已通过且未受影响的历史证据可注明复用，不改写原证据。安全拒绝、幂等、并发、跨库部分提交和未知结果锁定不得省略。

2026-10-18 D1.5：针对性测试扫描由test_d14*.py扩展为test_d1*.py，纳入新阶段测试，无排除或放宽规则。新增原生分支证据绑定具体check，纯只读投影不提升相邻legacy写能力；质量正向数据不足保留partial，来源quota未知不由Worker账本推算。原生尾部复验必须校验同EXE SHA并显式引用主流程，不覆盖失败历史或重放已提交写入。

2026-10-19 D2：扫描针对性测试扩展为test_d*.py，纳入后续阶段而不放宽原门禁；src/独立CRM包自动纳入源码/符号追踪。CRM源转客户正向fixture测试与原生准入拒绝分别记录，不能借拒绝路径或completed总标志认定成功转换。CRM导出生成/服务器内容/原生本机保存分离；文件独立核对失败必须保留未验证状态。

2026-10-19 D3：独立研发包、受控文件桥、Typed API及测试保持既有扫描规则。307个原研发桌面演示控件按原模板同文件名/行/owner/tag/label/事件/属性核对后迁入明确demo路径，原Mock/本地状态不升级；127个新真实工作区控件逐项按实际事件和动态表单上下文分类。统一原生证据区分当前/历史文件版本、取消、独立目标字节/hash与服务器业务回执，PDF保存不能代替D2 CSV或全部格式证据。既有119项API操作结构与D2快照一致；因新增研发DTO引起全components签名变化，仅更新已核对签名，不提升旧授权/验收。不得借本轮新增功能清空D2遗留或自动放开生产。


2026-10-21 D6：统一配置/字段/地图/质量/所属进程接线仍逐功能分开状态。固定离线Provider夹具JSON/Parquet/CSV加入既有源码指纹范围（扩大检查，不自动接受hash）；来源协议自身也校验固定digest。API全components变签先按历史OpenAPI逐operation比较，新增/变化契约另行审阅，不据全局DTO变签升级历史业务状态。D6结果synthetic与ingested=false、E-teams preview与实际发送、进程存活与业务健康必须分别登记。重启续测仅原key查询或读取已提交ID，不重放已通过写入；失败attempt证据保留。

2026-10-21 D7：测试持久化必须同时记录storage_scope=synthetic_test、business_ingested=false；Worker完成、目标提交与真实业务候选分别验收。来源ID相同不能跨测试/业务命名空间解析企业或字段许可。Provider扫描/内部去重与存储重放计数分开；字段许可须在搜索/排序/总量之前投影。D7固定来源enum之外不开放任意入库接口。真实来源仍未验证，旧父问题不由测试子项关闭。

2026-10-25 D18：原Worker迁移env/versions及受影响M2 Worker回归测试纳入源码指纹范围，新增反例验证迁移漂移必须复核；不降低任何门禁。共同DTO增加引起197项旧API全components签名变化，逐operation对象比较保持一致，DailySchedule/RunResource变化单列审阅。新49控件按实际表单/事件/固定Rust枚举/API/回执上下文分类；原生主流程与最终EXE受影响补验分开引用，不能将synthetic处理或常设离线委托升级为真实来源/生产授权。
