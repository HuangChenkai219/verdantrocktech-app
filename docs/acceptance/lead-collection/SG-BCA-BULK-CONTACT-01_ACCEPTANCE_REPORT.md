# SG-BCA-BULK-CONTACT-01 阶段验收

2026-12-13，北京时间。CR10B 首批真实采集及字段解析 PASS。净新增精确值 UNKNOWN，实际生产和联系方式可达性 NOT RUN。未写入正式线索或 CRM。

## 现场结果

| 指标 | 结果 | 口径 |
| --- | ---: | --- |
| 本次样本 | 10 行，10 家 | 同一首页，优先按 UEN 去重，缺失时使用规范名称。未验证全国覆盖率 |
| 登记业务电话 | 10/10（100%） | 企业名下至少一个号码通过现有电话解析及号码计划检查。没有致电 |
| 目录到期日未过且有业务电话 | 6 家 | 按 2026-12-13 过滤。其余 4 家未计入在期候选 |
| 在期目录资料齐备 | 6 家 | 企业名、BCA 目录地址、登记类别、业务电话。目录地址不代表厂址 |
| 净新增可联系候选 | 未知 | 本机唯一正式线索为 `needs_recheck`，无法匹配。只相对这一条记录，6 家中有 5–6 家可能新增。未比对全候选池 |
| 四字段完整线索 | 本次确认 0 家 | CR10B 登记类别无法独立证明实际生产，真实符合数未知 |
| 采购、业务写入 | 0 元、0 条 | 未导出、触达或保留企业原文 |

## 请求与权限

原 Owner 通过绑定主窗口分别签发 DEV_LOCAL_STANDING_V1 的 BCA 单次补充范围。每次最多 10 行、256 KiB、30 分钟，不重试、不分页。校验上级修订、Owner、Worker、来源、用途、投影和时间。旧单 UEN 四列授权与 BBBike 原策略不变。仅批准本机内存分析和可用正式企业 ID 比对，保留汇总及审计。没有建立可复用的电话明细库。

根据 [Datastore Search 文档](https://guide.data.gov.sg/developer-guide/dataset-apis/search-and-filter-within-dataset) 使用 `filters={"workhead":"CR10B"}`，只投影 `company_name,uen_no,workhead,expiry_date,building_no,street_name,unit_no,building_name,tel_no`。按公司登记默认归属，手机号不单独降级，明确私人或归属不明的号码不计入。依据 [BCA 登记类别](https://bca.gov.sg/eBACS/BCA_DIRECTORY/Filter/GetCRSCompaniesByGrade?grade=All&title=Precast+Concrete+Production&workhead=CR10B) 解释行业。数据来自 [BCA Listing of Registered Contractors](https://data.gov.sg/datasets/d_dcda79be4aded5f9e769b8e23ff69b47/view)，目录更新于 2026-01-12，访问于 2026-12-13，适用 [Singapore Open Data Licence](https://data.gov.sg/open-data-licence)。

[脱敏回执摘要](evidence/sg_bca_bulk_contact_01/summary.json)记录了两次实际调用。537 首次返回 HTTP 200，解析器将 JSON 字符串形式的筛选回显拒绝为 `bca_response_scope`。原件未保存。另行签发后，538 识别该形式并逐行核对 CR10B，账本 `ok`。两次各 3,110 字节，SHA-256 完全相同，仅计一个样本。Worker `partial` 表示达到首页上限，未断言遍历完成。无未决请求。复读原回执新增请求 0。

## 验证与复查

原生操作使用 `scripts/dev_sg_contact_access.py` 的 `bca-review` 和 `bca-fetch`。执行模式需显式 `--execute`。仅在原工作区运行以下只读命令复查，已有票据不自动重发。

```powershell
./.venv/Scripts/python.exe -I -X utf8 scripts/dev_sg_contact_access.py bca-fetch
```

隔离测试先观察到缺失模块、首次回显兼容性和回执防混用等失败，修复后以下定向测试共 112 项通过。测试覆盖越界投影、重复行、电话格式、未知基线、撤权、任务隔离、账本、超时及历史路径。

```powershell
./.venv/Scripts/python.exe -X utf8 -m pytest -q tests/test_sg_bca_bulk.py tests/test_sg_bca.py tests/test_sg_bca_worker.py tests/test_sg_bca_native_review.py tests/test_dev_standing.py --tb=short tests/test_sg_zero_cost_source_01.py tests/test_sg_zero_cost_source_02.py tests/test_feature_coverage.py
```

全仓覆盖登记首检发现未审阅的受管文件。仅同步本次影响范围，保留其他在途工作签名和原验收结论。全仓覆盖门禁未通过。
