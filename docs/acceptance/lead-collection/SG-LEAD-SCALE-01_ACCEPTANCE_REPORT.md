# SG-LEAD-SCALE-01 新加坡规模化线索采集

2026-12-13。真实界面发起、外部采集、正式入库和重复执行 PASS。正式库从 51 家增至 68 家，净增 17 家四字段完整企业。100 家努力目标未达到。按负责人确认，普通施工、打桩、混凝土修复和地基工程不作为独立客户群。

## 真实结果

| 来源 | 返回行 | 登记在期 | 符合画像的在期记录 | 去重后本次正式入库 |
| --- | ---: | ---: | ---: | ---: |
| SY01B 商品混凝土供应 | 14 | 11 | 11 | 11 |
| CR10A 自动化预制 | 7 | 4 | 4 | 1 |
| SB(PC) 预制结构构件制作 | 0 | 0 | 0 | 0 |
| SY01C 其他基础建材供应 | 96 | 60 | 7 | 5 |
| 合计 | 117 | 75 | 22 | 17 |

四类分别完成一次查询。117 行均有通过格式和号码计划检查的登记电话，按企业去重 110 家。42 行登记已过期或日期缺失，53 行产品依据不足。22 条在期目标记录去重后 20 家四字段齐备，其中 3 家已有正式记录。净增 17 家包括 14 家新发现企业和 3 家已有候选补全。17 家在期，合计 14 个不同的业务号码。SY01C 新入库 5 家，名称中 4 家含 CEMENT、1 家含 CONCRETE PRODUCTS。SB(PC) 在本数据集返回空页，不能据此认定全国没有此类企业。无电话拨测和生产设备实证，未开通 CRM、导出或触达。

SY01C 须有基础建材供应登记及公司名称给出的具体产品线索，同时排除普通工程、设备、运输等。该分类仅支持潜在供应业务判断，不能独立证实实际粉磨、管桩生产或具体产能。数据来自 [BCA Listing of Registered Contractors](https://data.gov.sg/datasets/d_dcda79be4aded5f9e769b8e23ff69b47/view)，目录更新于 2026-01-12，访问于 2026-12-13，适用 [Singapore Open Data Licence](https://data.gov.sg/open-data-licence)。参考 [BCA 供应登记分类](https://www1.bca.gov.sg/docs/default-source/docs-corp-procurement/Registration_SY.pdf)、[施工相关工作类别](https://www.bca.gov.sg/eBACS/BCA_DIRECTORY/Filter/FilterWorkHeadType?contractorType=registered-contractors&tradeType=construction-related)及[预制结构构件制作定义](https://sso.agc.gov.sg/act/bca1989)。

## 权限、预算和执行

按 [Datastore Search 说明](https://guide.data.gov.sg/developer-guide/dataset-apis/search-and-filter-within-dataset) 与 [官方调用频率](https://guide.data.gov.sg/developer-guide/api-overview/api-rate-limits)，无密钥每 10 秒最多 4 次。新范围取每次间隔至少 3 秒、每页最多 100 行、每批最多 1,000 行、BCA 每 UTC 日最多 200 次。统一账本限额包括同源预留和未决。到期清理、单页发送围栏、加密读回、签发和正式写入独立校验。原 CR10B 50 家留存不重采、不延长。所有同意均由原 Owner 原生签发。

首个界面任务在授权阶段返回 handler_failed，无签发记录、未发请求。单独完成产品审阅后，在 r22 原生界面重新点击。任务 `364a3896-0754-45d7-b478-ed1eeab4c4aa` 使用账本 544–547，四次 HTTP 200，费用 0，未新增未决。正式入库操作 `8ea44fd9-214a-5309-a614-7ecd7d59f76f` 已提交，17 家逐条核对四字段，原 51 家身份摘要未变。重复点击 `ccdfed76-711b-4e91-92d9-bef0624cc079` 复读 117 条，已有 20 家，新增、补全和请求均为 0。见[脱敏回执](evidence/sg_lead_scale_01/summary.json)。

扩展产品最迟北京时间 2027-03-12 22:42:51 到期。本批投影最迟 2027-01-12 19:15:28 到期，登记失效或权限撤销时停止作为有效补证。已保留历史身份和审计。复用当前周期的原始执行键，未决请求不得重发。仅在本机 DEV_LOCAL 使用，未生产发布。

## 技术验证

最终 r24 的工作台汇总 API 返回正式线索 68、已转化 1，未报部分结果。分页读取 67 家待开发、1 家已转化。最后一次工作台窗口刷新时已被最小化，未确认该卡片渲染。业务操作证据来自上面的 r22 真实界面两次执行及 r24 同一正式库的回执复核。全仓覆盖检查保留 19 项前序差异，本次控件均已登记。

Python 113 项、Rust 62 项、Node 12 项通过。隔离环境验证 1,000 条分页边界、101 条跨批真实服务写入、137 条中断恢复及重放，未计入业务数量。最终 r24 已通过隔离安全启动及两次原生点击，见[首次结果](evidence/sg_lead_scale_01/isolated/click-1.png)与[重复结果](evidence/sg_lead_scale_01/isolated/click-2.png)。界面修订分开显示正常模式任务和隔离控制，并调整工作台计数上限及读取时限。全仓覆盖登记存在历史未同步变更，不据本次测试宣称全仓通过。
