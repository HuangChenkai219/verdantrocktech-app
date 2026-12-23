# SG-BCA-BULK-LEAD-02 验收

2026-12-13，DEV_LOCAL_NORMAL。50 家加密留存，40 家净新增并正式入库。采购费用 0 元。

## 业务与实测

[脱敏汇总和原执行键](evidence/sg_bca_bulk_lead_02/summary.json)保留入库前对照和提交回执。按 [Datastore Search 文档](https://guide.data.gov.sg/developer-guide/dataset-apis/search-and-filter-within-dataset) 使用 CR10B 精确筛选、九列投影和稳定行号排序。数据来自 [BCA Listing of Registered Contractors](https://data.gov.sg/datasets/d_dcda79be4aded5f9e769b8e23ff69b47/view)，目录更新于 2026-01-12，访问于 2026-12-13，适用 [Singapore Open Data Licence](https://data.gov.sg/open-data-licence)。

| 指标 | 验收值 |
| --- | --- |
| 真实请求 | 539–543，每页 10 行，HTTP 200，账本均为 ok，无未决 |
| 去重 | 50 行，50 个不同 UEN，50 家加密留存。独立进程复读新增请求和新增留存均为 0 |
| 电话 | 50/50，100%。通过号码格式及号码计划检查，未验证可达性 |
| 四字段 | 公司名称、BCA 登记地址、CR10B 预制混凝土生产登记类别及公开电话均具备，50 家。登记在期 27 家 |
| 初始基线 | 正式库 1 个企业键，ACRA 候选 4,296 个企业键，获权地图名称 8 个。匹配正式库 0 家、候选 10 家，未决名称冲突 0 |
| 净新增 | 40 家，均有电话和四字段。其中 21 家登记在期。其余 19 家只认定历史业务类型，不证明现行资质、实际开工或设备 |
| 正式入库 | 首次预览 50 家无去向权限。原 Owner 单独签发本批净新增企业和字段范围，FormalLeadService 原子提交 40 家，正式库共 41 家 |
| 读回 | 原操作 a077f72a-e12c-5a2e-9ff8-1335fa2d9ecc。新进程逐条读取 40 家 prospect，40 家四字段可读，CRM 可用 0。新版应用工厂读回 40 家 prospect、1 家 converted。旧宿主仍显示 41 家 needs_recheck，待正常重开。未强制关闭窗口 |

统计按采集时的正式库和获权候选池计算。入库后复读时，正式库已包含本批，不能再把这 40 家算作新增。官方行业登记可作为基本业务类型，四字段无需生产、设备或官网补证。数据集的登记到期日只用于分层。

## 运行与授权

在原工作区以原 Windows Owner 身份运行。以下为复查入口，不会重发外部请求。

```powershell
./.venv/Scripts/python.exe -I -X utf8 scripts/dev_sg_contact_access.py bca-leads-status
```

同一脚本提供 `bca-leads-review`、`bca-leads-fetch`、`bca-leads-admit` 和 `bca-leads-revoke`，实际动作需 `--execute`。采集与准入独立，按原修订和周期查票据。原生审阅不授予 CRM、外传、营销或导出权。正式库仅存身份与回执，按批次从获权候选重新加载字段。

产品常设修订不超过北京时间 2027-03-12 22:42:51。每 30 天一个手动周期，UTC 每日最多 5 次，每批最多 50 行。只保存本机 DPAPI 加密投影。当前投影及正式字段最迟于 2027-01-12 10:53:49 到期。到期或撤权阻止继续读取。维护循环随新版正常宿主启用。隔离测试验证到期清理，未对真实在期数据执行清理或撤权。没有开放自动运行和生产发布。

## 验证

定向验证覆盖分页上限、越权、加密防篡改、预算、到期、去重、入库幂等性、CRM 隔离及旧路径。扩展回归初次因沙箱临时路径过长造成 34 项环境初始化错误。改用工作区新建的短路径临时目录后，含新增的正式入库测试共 198 项通过。全仓覆盖生成和复核仍有 19 项历史在途差异，未批量接收无关修改。

本轮使用的测试范围如下。复测应选用新的短路径临时目录。

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m pytest -q tests/test_sg_bca_leads.py --tb=short tests/test_sg_bca.py tests/test_sg_bca_bulk.py tests/test_sg_bca_worker.py tests/test_sg_bca_native_review.py tests/test_dev_standing.py tests/test_formal_leads.py tests/test_sg_zero_cost_source_01.py tests/test_sg_zero_cost_source_02.py tests/test_feature_coverage.py tests/test_owner_dev_bootstrap.py tests/test_acra_c_candidate_receipts.py --basetemp=.pytest-tmp/bca-unique-run
```
