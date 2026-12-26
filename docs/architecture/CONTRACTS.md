# Router、Provider、配置与运行契约

核心架构原则状态：Accepted；正式批准日期：2026-10-14；依据 [Architecture Baseline v1.0](ARCHITECTURE_BASELINE.md)。稳定应用接口、统一Provider能力契约、许可/授权/预算安全边界和版本管理原则已接受。以下方法签名、路径、配置字段及具体实现是设计参考，不是已部署/最终冻结的运行API；补齐实施详规须契约验证，重大契约或安全模型变更须架构影响评估。具体部署、质量权重、常设参数/调度启用仍Undecided。旧CLI与现有适配器必须保持兼容。

### LEAD-REFRESH-01 临期维护

仅在 Windows 正常工作区装配本人认证的 `GET /v1/lead-refresh` 与 `POST /v1/lead-refresh`。后者接收带修订号及幂等操作键的设置、全部或指定来源立即检查、单次预约和取消预约。仅可指定 my、vn 或 cn 既有范围。预约不预扣网络额度，执行时重新核对权限和原账本。检查记录、维护结果、实际收件与准入回执各自独立，未取得结果不得计为成功。页面不提供任意 URL、主体、来源权限或时间输入。原生授权绑定当次已有准入身份和来源修订。调度使用现有后台、来源路由、Worker、用量账本、加密投影与准入回执。冷启动先核对原执行状态，不重发结果不明的请求。详见[临期维护](DATA_GOVERNANCE.md#已有线索的临期维护)。

### CRM-03.1-LIVE 企业档案读取约定

[企业长期档案与客户标记](DATA_GOVERNANCE.md#企业长期档案与客户标记)适用于本机已核准的企业事实。Provider、Worker、UsageLedger 继续管理外部执行和原始材料。正式档案使用独立存储、稳定企业键及原证据时间。临时响应清理或采集周期结束不级联删除正式档案。列表、地图与客户详情共用同一企业身份，各用途只读取准许的字段。“资料待核实”表示新鲜度。主体明确时复用已有确认和回执，不要求重复用途审批。个人、付费和受限字段以及营销、外发、导出仍按实际权利核实。

## 1. Country Source Router 与 Multi-Provider Planning

输入：country_code、region_ref、industry_ref、purposes、语言、允许来源、部署约束、业务权限、RightsGrant、单次或Standing Execution Authorization、Provider Quality Profile和资源预算。purposes可包含多个职责：map_discovery、registry_identity、industrial_facility、contact_enrichment、live_map_view。部署位置/服务器OS/服务商为Undecided时只做逻辑规划；某来源必须确定地域才能准入时，将任务标为blocked_deployment_decision，不能猜部署地。

输出：MultiProviderPlan，包含多个固定ProviderTask、provider/product/dataset、职责、依赖/先后、选择/拒绝原因、质量档案及优先级规则引用、字段投影、实体粒度、许可去向、分任务及总费用/请求/Poll/字节/行/并发上限、授权匹配结果、未完成范围和配置/规则版本。RoutePlan可作为旧单来源兼容视图。Router只能生成计划，不自行下载、不签发授权、不通过备用来源扩大范围。

处理顺序：

1. 校验国家/地区/行业引用和地区边界版本；不凭名称猜坐标。
2. 过滤未安装、disabled、结构未验证、国家不支持、用途不支持的Provider。
3. 依据具体产品合同检查字段、商用内部用途、CRM/导出/衍生分析、留存及传输地域。
4. 判断坐标系、实体粒度、版本发现方式及过滤能力兼容；注册数据无坐标也可用于身份核实。
5. 在通过准入的候选中按国家/地区/行业/用途优先级与真实质量证据选择多个来源职责，生成固定、有界的任务图；先计算全计划最坏请求和费用，不能只检查每个来源。
6. 匹配已有单次或有效常设授权，持久化本次计划及授权引用，再派生独立执行实例；常设授权范围内的每日运行无需逐次人工确认。未被覆盖的任务停在needs_authorization。执行器每次HTTP前仍检查账本、许可、授权和版本。

拒绝原因采用稳定代码，如 provider_disabled、rights_unknown、country_unsupported、schema_unverified、crs_unsupported、budget_exhausted；保留unknown，不生成猜测根因。禁用Provider不会因为Router排名而自动启用。多来源分工与失败fallback是不同动作。fallback只有在单次/常设授权显式列出备选来源、允许触发条件、字段/用途和累计额度时才可自动规划并执行；否则只产生建议等待新审批。来源权限变化、结构安全问题或共享预算问题不自动fallback。

| 国家/用途 | 路由研究优先级 | 当前可执行状态 |
|---|---|---|
| MY 地图/设施发现 | Overture地点发现与OSM设施标签可分别规划；Google仅允许受控地图/ID用途 | 仅已验证地区及既有授权范围，不能自动全国执行 |
| SG 法人登记 | ACRA Filtered Download、逐分片结构验证 | A/C Primary23951历史真实通过；其他组合不可默认通过 |
| CN 地图发现 | 高德、百度官方API和商务授权评估 | **研究项，未接入，默认disabled**；无CRM内容许可时不能持久化 |
| CN 企业身份 | 官方登记核实渠道、依法授权的企业数据服务 | 暂无已核实自动化批量访问/CRM授权；不抓取公示页面或绕过验证码 |
| 其他国家 | CountryProfile中的官方登记、工业目录、授权服务及开放地图 | 不知道覆盖/许可则needs_review，不自动切到Google |

中国研究依据：[高德Web服务说明](https://developer.amap.com/api/webservice/summary)提供HTTP地理服务；[高德服务协议](https://developer.amap.com/pages/terms/)对内容再利用、存储和数据库用途设有约束；[百度合规手册](https://lbsyun.baidu.com/docs/pcsa?title=compliance%2Fopenguide)也限制未授权获取和保存数据。调用能力和长期CRM权利须分别验证。内部员工使用不豁免这些要求。企业数据服务仅凭合同明确的产品、字段和用途准入，不假定公开查询页面等于开放API。首轮文档调研未能成功读取官方公示入口，不能从该历史结果确认批量接口能力；本次修订未重新联网研究。

### 1.1 多来源任务与层级优先级

同一国家、地区和行业可同时有地图发现、企业登记身份、工业设施和联系方式任务；各来源承担一种或多种获准职责，所有任务记录独立来源、版本、授权和输出去向。多个地图来源也可互补，但不得把地图要素/登记主体的计数直接相加当唯一企业数。核实/补充依赖已合法取得的主体或候选ID，不从禁止保存的Google字段生成永久匹配输入。

来源优先级按purpose/provider/product管理：国家默认 → 地区覆盖 → 行业覆盖 → 地区与行业联合覆盖；最具体匹配覆盖较粗规则，地区层级取最具体获准节点。行业级规则仅覆盖其行业，地区级规则仅覆盖其地区；同等具体且冲突的规则拒绝规划，不能静默按文件顺序选择。每个命中记录priority_rule_id、revision和override原因。缺少联合规则时行业规则可覆盖地区默认，但只能在其国家/用途的准入集合内生效。

先做许可/授权/能力硬过滤，再应用优先级和质量；高分来源不能越权。每个执行实例冻结计划/配置/质量档案版本。质量更新或重新排序只可影响后续尚未锁定、且仍在常设授权批准策略内的计划；新增来源、字段、用途、筛选范围或更宽资源条件需要新审批。

默认顺序执行，max_parallel_tasks明确有限；批准有限并发时还受来源速率、任务依赖及统一原子预算限制。多个来源都有各自HTTP/文件/记录上限，批次仍有总上限；某来源安全异常可停止关联任务，共享权限/预算异常停止全批次。某来源partial/waiting不能被其他来源completed掩盖成全区完整。

### 1.2 Provider Quality Profile

质量档案按provider_id、product_id、country、region、industry、purpose、entity_grain、source_version建立。包含profile_revision、assessed_at、样本范围/抽样方法、实际执行/样本集引用、sample_size、有效标签数、允许的指标、评价方法/权重版本、RightsGrant/政策版本及限制。只使用具备适当权利的真实样本；fixture/模拟结果独立标识，不能计入真实来源得分。

| 维度 | 评价口径 | 未知与许可限制 |
|---|---|---|
| 覆盖 | 已读取范围/分块/发布日期与完整性；有独立完整标签时另评样本召回 | 搜索排序/截断或无完整标签只报告有限覆盖，不能声称国家/全区召回率 |
| 身份与生产核实 | 用独立真值分别评价企业身份准确率、生产商识别准确率、法人与实际设施／运营主体关联准确率 | 按登记主体及场所分开计数，分别登记未知及冲突 |
| 增量价值 | 冻结现有基线版本，报告同范围内可合法关联的净新增主体／设施及去重后的净新增合格企业，另报目标客户匹配率 | 缺少跨源匹配权时保留 `not_evaluated`，标识不计为合格企业 |
| 字段完整度 | 按获权且预期可取的范围，逐字段报告主营业务、产品、生产设施和设备证据等可追溯有效值比例。单列合法企业联系渠道有效率 | 分开报告未知、未请求、无权获取和确证不存在。联系格式有效不证明渠道人企归属或可用 |
| 重复与匹配错误 | 分别计算同源与跨源重复率、错误身份匹配率，注明比较实体粒度及独立裁决的分母 | 未授权跨源匹配不执行，集团、法人、多厂址及共址分开裁决 |
| 数据新鲜度 | 来源更新时间/观察时间、发布周期和样本年龄分布 | 仅提取时间不能证明源内容新；缺更新日期保持unknown |
| 费用 | 实际请求/资源、保守预留、计费版本、每合法可用观察成本及单条合格线索综合成本 | 区分估算与账单。采购为零仍计本机、维护及复核成本。无有效分母时保留 `not_evaluated` |
| 使用权限 | 字段、用途、存储/CRM/导出/衍生分析、留存、地域、合同有效期 | 属硬门槛，不是可用高质量/低费用抵消的扣分项 |

保持维度向量与证据，不默认生成跨国家/用途通用总分。若未来用配置权重计算排序分，只在可比较且准入通过的档案间使用，显示未知维度、方法和样本置信限制；行业匹配置信度/客户商业价值仍是其他指标。小样本不外推全国，多源重复或关联需要真实独立证据；没有合法实体匹配权利就显示not_evaluated。上述指标归入现有 Profile 的评估方法和证据引用，保持原双评分及接口。 [证据及计量口径](DATA_GOVERNANCE.md#41-多来源质量评价的证据与使用权限)

档案持久化只保留允许的统计、方法及样本证据引用，不把受限企业原文/衍生标签放入Profile。Profile过期或适用范围变化时触发重新评价；暂缺可靠Profile可保留已许可来源的有界评价计划，但不能自动标成高优先级已验证来源或绕过授权。

### 1.3 联系方式离线解析

`extract_contacts` 沿用原有电话、邮箱列表和每类五项上限。`parse_offline_html` 的 `contact_parses` 在内存中保留最多 256 项解析明细，包括提取原值、标准化值、分机、状态、原因和来源定位（URL、页面 ID、内容摘要、提取方法、位置）。原始字节以获权页面为准。解析明细不自动写入日志、企业事实或 CRM。未获准的个人联系方式不能借此进入业务字段。

- 电话使用固定版本 `phonenumbers==9.0.45` 在本机解析。仅在明确的 SG 上下文中为本地号码补充 `+65`，显式国际号码沿用自身国家代码。保留原值，主号规范为 E.164，分机单独保留，包括前导零。
- `length_possible` 表示长度是否可能，`plan_valid` 表示是否符合该版本号码规划，`number_type_hint` 表示号码类型。缺少国家上下文、无法解析时不推断号码类型。`reachable` 单独记录。固话不自动等于企业总机，移动号码不自动等于私人电话。字段归属按第 1.4 节判断。
- SG 继续限制在原有八位号码范围，规划无效的号码不进入候选。MY 既有格式候选保留兼容行为，长度可能但规划无效时标记 `plan_valid=False` 和 `invalid_numbering_plan`，不得视为已核实。
- 邮箱使用 Python 标准库和 `idna` 处理裸地址与国际化域名。解析结果保留本地部分大小写，旧业务候选列表沿用小写形式。通用前缀和同域检查只筛选候选。邮箱含人名不自动判为私人信息，通用前缀也不能单独证明归属。DNS 与投递验证均未执行。

### 1.4 企业字段归属

**SG-LEAD-ATTRIBUTION-RULE-01** 自 2026-12-12 生效。复用现有企业匹配、`EvidenceManager` 和 `FieldEvidence`。来源已把字段明确登记到公司时，直接按该公司归类，单一来源即可。归属待核实仅限三种情况，包括来源明确标注为私人信息、无法确定所属企业、不同来源对归属有明确冲突。不得要求逐条人工确认、查找官网或重复取证。

归属、格式、可达性和使用权分别判断。明确登记的联系邮箱可归于公司，但不自动标为通用邮箱。地图上仅有名称相似或坐标邻近时，不推断运营主体。明确归于公司的注册地址仍为注册地址。归属结论不触发自动合并、授权、正式准入或 CRM 写入。

[归属规则、证据与授权边界](DATA_GOVERNANCE.md#21-企业信息默认归属)

### 1.5 新加坡 OSM 区域 PBF 联系方式试验

SG-OSM-PBF-CONTACT-01 仅适用于已签署的单次 Geofabrik 区域交付。官方 MD5 和固定版本 PBF 各一次，文件上限 260,000,000 字节。复用原 Owner、Worker 和 UsageLedger。收到完整文件后校验 MD5、SHA-256、大小和版本，使用既有 SG 边界及行业筛选，仅保留新加坡对象的标识、名称、运营主体、地址、分类、电话和邮箱等必要证据。原件与投影仅允许在中国本机隔离保留最多七天，禁止导出、正式线索、CRM 及触达。原 BBBike 投影和历史授权不变。

2026-12-12 真实执行仅成功取得官方 MD5 校验文件。PBF 请求 532 收到 HTTP 200 后发生本机权限错误，未取得完整文件，保留 UNKNOWN 待对账。禁止重复发送或按零字节核销。区域裁剪和联系方式保留仅有合成验证，真实新增可联系企业数未知。

2026-12-12 后续复核。原请求 532 经 Owner 确认保守终结为 `closed_unresolved`，保留原预留和 `UNKNOWN`，未核销或重发。另行签署 BBBike 新加坡单国单次授权，沿用 64 MiB、50 个对象上限及本机临时缓存。仅专项投影增加 `phone`、`contact:phone`、`email`、`contact:email` 和必要地址、归属证据。原 BBBike 包权限不变。隔离结果最多留存 7 天，禁止外传、正式入库、CRM 及触达。

官方校验文件及 PBF 各读取一次（533、534）。2026-12-05 版文件 39,112,694 字节，完整性校验通过。当前新加坡边界及目标行业筛选得到 3 个不同对象和 3 个标准化名称，1 个有地址，均无电话或邮箱。确认关联 ACRA 0 家，新增可联系企业与四字段完整线索均为 0。名称数不能替代已核实法人数量。

## 2. Provider Adapter 统一规范

采用ProviderManifest + 类型化查询范围 + 受控执行上下文 + ResultEnvelope；保留地图/登记/联系方式的不同语义。禁止强行把ACRA登记记录变成带虚假坐标的PlaceRecord。

| 契约 | 必要内容 |
|---|---|
| ProviderManifest | provider_id、product_id、adapter_api_version、实现版本、国家、身份粒度、能力、受信端点、坐标系、字段、分页/过滤/投影/版本能力、许可策略引用、成本模型、启用状态 |
| QueryScope（判别联合类型） | map_bbox、map_text、registry_filter、industrial_filter、contact_lookup；只有该能力的合法参数，拒绝extra字段 |
| ExecutionContext | execution/job/authorization ID、standing_authorization_ref（如适用）、occurrence_key、plan_hash、业务范围hash、锁定版本hash、budget_gateway、credential_handle、cancel token、clock、安全receipt writer；密钥不进入序列化DTO |
| SourceObservation | provider/product/dataset、稳定来源标识、版本、时间、identity_kind、CRS/几何精度、许可字段事实；未知为空，synthetic明确隔离 |
| ResultEnvelope | 流式合规观察/短时受限内容句柄、SafeReceipt、计数、数据粒度、覆盖状态、截断/下一页、错误诊断、可继续阶段 |
| SafeReceipt | 操作类别、HTTP状态、安全错误码、请求/字节/行、预留成本、版本、是否分页；没有原始正文、密钥、签发URL或禁止字段 |

概念接口（文档示意，类型定义由未来实施任务生成）：

~~~python
class ProviderAdapter(Protocol):
    def manifest(self) -> ProviderManifest: ...
    def validate_scope(self, scope: QueryScope) -> ScopeValidation: ...
    def discover_version(self, scope: QueryScope,
                         context: ExecutionContext) -> VersionSnapshot: ...
    def execute(self, scope: LockedScope,
                context: ExecutionContext) -> ResultEnvelope: ...
    def resume(self, checkpoint: Checkpoint,
               context: ExecutionContext) -> ResultEnvelope: ...
~~~

Manifest声明不支持resume的Provider必须返回capability_unsupported；不能重新execute冒充恢复。discover_version可能联网，必须授权并计费/计数；validate_scope只离线。所有函数接受统一取消和资源限制；同步旧代码由Worker包装，不在API事件循环中直接运行。

适配层只负责协议、字段映射、来源证据和有界资源，不写CRM、不决定生产确认、不直接开公司主库。结果交许可网关后才允许持久化。受限内容句柄不可由通用model_dump写入日志、事件或数据库；仅授权即时展示通道使用。Provider插件先采用受信代码注册表或固定entry point，版本锁定并审核；不能由员工上传任意Python插件、YAML模块路径或来源响应代码。

现有兼容桥：LegacyOvertureBridge包装iter_places；MapSourceBridge包装SourceAdapter.search；ACRARegistryBridge包装现有FilteredDownload及批次；EnterpriseBridge保留EnterpriseDTO和RightsGrant。桥接实现不得改变已验证请求结构、历史ID或授权标记。

## 3. 国家、地区、行业和来源配置模型

| 模型 | 字段及校验要求 |
|---|---|
| CountryProfile | ISO2/ISO3、稳定ID、语言、启用/研究状态、route_policy_ref、地区/行业体系引用、允许部署地域 |
| RegionProfile | stable_id、country/parent、行政级别/城市语义、多语言别名、可信边界ID/版本/来源/许可、bbox、geometry_ref、CRS、有效期 |
| IndustryProfile | stable_id、内部分组/P优先级、国家适用性、多语言同义词/排除词、业务角色、外部taxonomy/SSIC体系及版本映射、证据权重、审核状态 |
| ProviderProduct | provider/product、实现引用、能力、国家、字段/查询模式、许可策略、credential_ref、rate/cost profile、enabled/verified状态 |
| DatasetProfile | provider/product/dataset/shard、官方目录证据、当前版本/更新时间、列映射和类型unknown、schema_hash、验证状态；逐数据集验证 |
| RoutePolicy | country/region/industry/purpose的层级优先级、多来源职责/依赖、Quality Profile引用、覆盖关系、最多任务/有限并发、fallback授权策略；可输出多个任务 |
| ProviderQualityProfile | 真实样本集/方法/大小/版本、覆盖/增量/完整度/新鲜度/费用/权限及unknown维度、指标方法版本、适用范围和复评时间 |
| StandingExecutionAuthorization | 批准业务范围、来源/产品/数据集/字段/用途、频率/时区/期限、单次/周期/总调用与费用、Poll/文件/行/并发、版本发现/补跑/fallback策略、审批/暂停/撤销及不可变revision |
| SearchRule | 业务条件、主次行业/单EQ、字段、资源上限、优先级、规则版本、授权要求；未来与常设授权绑定，当前规划频率不等于已有定时服务 |
| RightsPolicy | 合同引用、字段/用途/去向、身份粒度、地域、留存/到期、署名、审核人/时间；未知禁止对应动作 |

行业映射保留官方体系名、代码、版本、定义和置信度，不能把全球内部类别等同某一国登记行业。企业自填业务描述与官方分类定义分开。登记编号和行业代码以字符串保存，保留前导零；服务端过滤的数据类型由该数据集实际协议决定，不能从元数据unknown猜成数字。主/次行业多个命中保留关联，不生成多个主体。地区边界的许可不能被企业字段许可替代。

示例：未来CN研究配置仅指定候选来源，不能作为下载授权：

~~~yaml
schema_version: 1
country_code: CN
purpose: map_discovery
status: research_only
providers:
  - provider_id: amap
    product_id: poi_search
    enabled: false
    rights_status: unknown
  - provider_id: baidu_maps
    product_id: place_search
    enabled: false
    rights_status: unknown
execution_policy:
  require_explicit_authorization: true
  automatic_fallback: false
~~~

开发阶段YAML仍是配置源，经Pydantic校验、引用检查和稳定ID生成。共享后台阶段配置由管理员通过服务修改，保留immutable revision/hash/审批，YAML作为受控导入导出，不允许员工各自文件覆盖共享配置。业务任务记录配置快照；密钥使用公司Secret Store/服务环境变量，桌面只保存登录凭据。

## 4. API 版本与客户端契约

路径建议 /api/v1；按资源分组 /entities、/facilities、/accounts、/reviews、/jobs、/provider-plans、/authorizations。普通查询分页使用稳定排序游标，范围/版本变化使游标失效；限制批量和导出行数。返回许可允许字段；受限数据不能进入通用详情API。

统一错误：code、safe_message、request_id、retryable、allowed_field_paths；白名单安全诊断，未知就是unknown。禁止原始异常文本和DTO回显。提交/复核/分配使用Idempotency-Key +请求体hash；同key不同内容返回409。修改使用revision/ETag、If-Match防止覆盖。

命令返回业务状态和operation_id；长任务创建返回202和job_id。API显式区分授权、排队、执行和确认结果，不把202当企业已入库。权限从服务端会话及资源范围判定，忽略客户端传入actor/role。API层检查一次，Worker执行与导出再次检查当前权限和许可。常设执行通过其有效批准及Worker服务身份授权，不需要员工保持会话在线；批准人权限被撤销的处置按公司治理规则暂停相关授权并留审计，不能通过伪造actor维持执行。

v1内只加可选字段，未知枚举兼容策略通过契约测试；删除/改变语义新major版本，提供明确兼容窗口、客户端最低版本和迁移说明。Provider协议版本、配置版本、SSIC版本、DB migration、事件版本分别管理，不能用一个应用版本替代所有兼容性检查。

## 5. 后台任务、版本授权与预算

TaskDefinition是稳定计划；TaskExecution是某次获准运行；Attempt/HttpCall是实际调用尝试；Checkpoint保存阶段、受信下载任务身份、已处理行/来源版本、租约/回执。不得通过随机换job ID重新消费已耗授权。

建议状态：planned → needs_authorization → discovering → locked → queued → running → completed。分支包括 waiting、partial、failed、cancel_requested/cancelled、budget_exhausted、version_changed、blocked_rights；真实空结果是 completed+records0，网络失败是data_available=false。partial不自动代表同范围完成，waiting不是再次Initiate理由。

业务范围hash包含固定dataset/地区/字段/过滤/用途/规则/资源上限；首次版本发现也计入同一授权预算。必要元数据验证后只绑定一次版本快照并产生execution scope hash；锁定后再次漂移停止。授权记录、快照和执行视图分别保存，旧授权不可改写。公司权限审批与来源合法使用是两个关卡，联网授权不增加保存权利。

每次metadata、initiate、poll、文件下载、详情及失败尝试均经持久化原子预留。公司总额度、provider/月/日、批次、单任务、poll、字节和记录上限同时检查；Provider凭据可共享时其额度也必须共享。金额保存整数microusd及SKU/价格核对日期，实际账单与估算区分。免费API仍统计请求和资源。未获HTTP响应的尝试保守消耗额度，不自动归还、不自动重试。

任务成功预留后Worker领取租约并定期心跳；超时租约通过fencing token防止旧Worker再写入。任务恢复必须先确认远端操作状态；只有收到明确允许重试的错误、幂等协议和有效剩余额度才允许新的attempt。单次诊断/付费请求默认零重试，不能因消息至少一次投递造成重复收费。取消在安全检查点结束；已发请求无法靠UI取消撤销，已提交合法数据保留。

持久化队列初期可用PostgreSQL任务表，领取采用锁与租约；SKIP LOCKED适用于队列表而非普通业务一致性查询。[PostgreSQL官方说明](https://www.postgresql.org/docs/current/sql-select.html)。不初始部署Redis/RabbitMQ。出现多Worker队列吞吐或复杂路由需求再加broker，DB仍保存执行状态。测试/本地单写入模式可实现同端口的SQLite队列，不能宣称有同等并发能力。

### 5.1 单次授权与Standing Execution Authorization

单次授权继续用于诊断/试点，按原一次性范围、额度和执行标记消费。Standing Execution Authorization是未来正式运行阶段的常设批准，不是重复使用历史单次grant；只有具备execution.authorize权限的管理员可创建/批准。Worker以受限服务身份执行，无需每次任务或每HTTP人工确认，但必须已有覆盖该动作的有效授权。

SG-CONTACT-ACCESS-01 的两项单次授权遵守以下边界。

- OSM 原执行仅发送 `email` 并收到 HTTP 502 后，Owner 可单独签署 `sg_osm_contact_only_01`，仅执行原计划未发送的 `contact:email` 一次，最多 10 条、64 KiB、零费用。原执行必须已结束且无待对账请求，原投影、地域和来源不变。两次合计仍受原有 2 次、20 条、128 KiB 上限约束。原授权不续期，已发送的查询不得重发。
- Overture 的 `sg_contacts_footer_once` 仅用于固定资产的结构检查。对账按原请求时刻核验原授权及逐段回执，历史核验不恢复执行权。连接重置且传输量无法确认时，保留 `UNKNOWN`、原预留和 `needs_reconciliation`，不按零字节结算或续读。

| 常设授权内容 | 明确约束 |
|---|---|
| 身份与审计 | standing_authorization_id、immutable revision/hash、approval_operation_id、批准人/时间、执行服务身份；续期/变更另建修订，保留原文与所有历史执行引用 |
| 业务范围 | 固定国家/地区ID、行业及体系/规则版本、Provider/product、获准Dataset/分片清单、用途、字段投影、过滤条件、去向、允许地域；新增清单成员须审批 |
| 计划时序 | schedule_rule、schedule_timezone、valid_from/valid_until、每周期最大运行数、最大并发；支持明确每日采集，未填期限/频率拒绝批准 |
| 调用与资源 | 每运行、每Provider、日/月等批准窗口及整个授权的有限HTTP/费用上限；Poll、文件字节、行/任务与批次上限；与公司预算同时限制 |
| 版本及权限 | RightsGrant/政策和route_policy revision、字段结构及版本发现策略；只允许每次运行首次发现当前兼容版本并绑定，锁定后漂移停止 |
| 恢复/替代 | 重试、补跑、fallback及waiting恢复的明确边界；默认零失败重试、不补跑、不fallback，不凭未用额度自行继续 |

授权以公司逻辑权威控制面时间判断，窗口按批准时区转换UTC并固定周期起止；修改时区不能重置额度。计划时隙用稳定schedule_id + scope_revision + UTC scheduled_at生成occurrence_key，在持久化队列中唯一。每时隙派生独立execution_id、execution grant/snapshot和调用回执；TaskDefinition和版本化稳定job ID仍由业务范围规则生成，不能靠新时隙更换稳定job ID绕过已有完成/失败保护。版本未变且同范围已有完整成功结果时按已批准增量策略记录skip_unchanged，不重复下载；旧失败/waiting任务保留状态，恢复走明确恢复策略。重新投递/重启不能再领取同一时隙额度。公司/月/Provider总账跨常设授权和单次授权共享，不能多签一份grant绕过根预算。

进入时隙时确认授权active、范围、权限和资源，生成本次固定业务plan hash；首次metadata计入本运行及常设累计额度，验证后产生一次性锁定snapshot/scope hash。每次运行允许的首次发现不等于已锁定任务可自动跨版本：下载前再查变更即停止受影响执行，保留此前结果，不重新绑定或重新Initiate。版本发现策略仍须兼容原单次协议，不修改旧Hash、授权或任务状态。

常设批准生命周期：draft → approved → active，分支paused/revoked/expired/exhausted。执行引用不可变批准修订，暂停/撤销通过追加审计状态事件生效；每HTTP前读取当前有效状态。超出业务范围、来源权限/合同条件变化、资源超限、授权过期/撤销必须停止新请求或重新审批。来源权限变化先进入blocked_rights，完成独立RightsGrant复核及新/重新批准的执行授权后才能继续；不因为变化更宽松而自动恢复。费用SKU/字段/价格变化超出批准成本条件也停止审批。

已经在途的HTTP不能撤回，不追加分页/重试；合法结果仍经数据许可准入与安全回执处理，历史数据/人工状态保留。授权到期前排队但到期后未发起的任务不能执行；waiting恢复需要当前有效且覆盖恢复操作的批准，原远端下载身份和已耗额度保留，不改新ID重发。发生许可风险时隔离结果，不以常设授权为入库豁免。

管理员可以一次批准有期限的每日规则，周期内Worker自动派生执行，无逐请求确认。授权用尽/过期不自动续期，失败不自动消费下一时隙来重试；漏跑默认跳过，获准补跑必须单独计量且仍在期限和额度内。本次文档修订没有创建任何真实授权、配置定时器或执行请求。

### 5.2 开发常设策略与缓存

DEV_LOCAL_STANDING_V1 只绑定已登记的 Windows DEV_LOCAL、原 Single Owner、SG 及本机 Worker Authority。90 天有效，费用为零，自动计划默认关闭。首批新增 BBBike 新加坡文件，授权类别为企业名称与运营主体、地址、行业与产品标签、电话、邮箱、位置及来源证据。每 UTC 日 BBBike 最多 6 次，OSM 共享 8 次，含已预留和 UNKNOWN。全局真实并发 2，同源 1。每次一个独立委派，180 秒，官方校验和 PBF 各 1 次，无重试，64 MiB。缓存优先，统计与最多 50 条隔离投影分离。其他产品不继承该授权。

入口为 `scripts/dev_sg_contact_access.py`。`dev-review --execute` 首次签发或到期后显式续签，有效期内复用。`dev-revoke --execute` 由本人撤权。`dev-fetch --execute` 命中合法缓存时不发请求。`dev-status` 查状态。`dev-analyze --execute` 仅用缓存，可重复传入 `--keyword`。所有真实下载要求正常启动。分析不依赖下载票据和登录会话，缺失原件不自动下载。`source-cache` 位于当前本机受控数据目录，不纳入 Git。

A 沿用严格筛选。B 为 A 加宽泛工业标签。C 为 A 加获权名称、产品与行业信号，独立于 B。每轮一次遍历同时计算三组，按对象类型及 ID 去重。名称数、可解析且归属无冲突的名称增量均非已核实法人或净新增客户。未解析几何单列。诊断样本不写正式库。

## 6. 事件与跨模块一致性

领域动作提交时同事务写outbox；可靠转发，消费者inbox按event_id去重，明确“至少一次 + 幂等”，不宣称跨进程exactly once。事件至少含event_id、event_type、schema_version、occurred_at UTC、aggregate_id/revision、actor_ref、correlation/causation ID、policy_ref和允许的payload。

示例事件：master.observation_accepted.v1、master.identity_linked.v1、review.decision_recorded.v1、crm.account_assigned.v1、jobs.execution_completed.v1。默认只传资源ID与安全状态；消费者需从授权服务读取明细。许可必须覆盖事件、派生指标、备份及云传输，不把Google原文塞进outbox。

多个DB之间用接入operation_id、提交回执、幂等补偿和reconciliation处理：企业暂存成功而任务统计未写入时，可补记回执，不能重发下载。丢失回执状态标为needs_reconciliation，不自动视为失败重采。拆出微服务后保持同一契约，禁止双写且无补偿。共享预算预留不可离线最终一致；控制面失联时Worker停止新HTTP，避免不同部署各自花同一份额度。

## 7. DEV_LOCAL ACRA C 权利修订及来源限流

管理命令日志记录 `acra_rights_approved` 和 `acra_rights_revoked`。相同操作键返回原回执。隔离库路径、候选 Authority、Worker Authority、九字段、来源证据、筛查策略、地域及留存政策进入修订摘要。读取按记录关联的当前修订验证，撤销、过期、修订不匹配或绑定错误均拒绝内容访问。RightsGrant 允许后续匹配任务引用；每项执行仍需自己的授权、请求预算及 Worker 租约。

双阶段 ACRA C 试点使用唯一 Worker UsageLedger。Metadata、Initiate、Poll 和文件 GET 共用本地保守滚动窗口，每 10 秒最多 2 次、每 60 秒最多 5 次，任意两次请求发起间隔至少 13 秒。发送前同时核验预留时隙和实际时钟。试点内部以 UTC 统计同源 6 次预留上限，每执行最多 5 API、1 文件、2 Poll，零费用、零自动重试。UTC 上限由公司制定；供应商账户限制和跨端点计数另行核验。旧计划预算不能结转。本地配额预检和权利批准均不签发执行授权。[OSS-01.5.2.16 验收](../acceptance/oss/OSS-01.5.2.16_ACCEPTANCE_REPORT.md)
