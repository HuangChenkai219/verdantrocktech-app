# 正式验收报告统一索引

权威维护源为 [catalog.json](catalog.json)。先核对原报告，再更新目录源并生成本表；不得从测试数量推断总体通过。分类目录保存唯一正文；旧逻辑路径及原始摘要由获批准的文档迁移记录核验，不改变历史验收或生产授权状态。

同一任务的历史／最终报告在同一行分别列出；实施、测试、安全和 SBOM 不额外计作验收任务。未编号报告保留原标题身份，不补造历史编号。

| 任务编号 | 业务类别 | 验收结论 | 报告路径 | 归档状态 |
| --- | --- | --- | --- | --- |
| OSS-01.0 | oss | 审计完成；非集成验收 | [OSS-01.0_ACCEPTANCE_REPORT.md](<oss/OSS-01.0_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| OSS-01.1 | oss | 专项审计完成；非集成验收 | [OSS-01.1_ACCEPTANCE_REPORT.md](<oss/OSS-01.1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| OSS-01.2 | oss | 部分通过 | [OSS-01.2_ACCEPTANCE_REPORT.md](<oss/OSS-01.2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| OSS-01.2-R1 | oss | 部分通过；安全 FAIL、原生供应链 BLOCKED | [OSS-01.2-R1_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D1.1 | d-series | 基准确认通过；视觉差异仍待负责人审阅 | [D1_1_D1_2_ACCEPTANCE_REPORT.md](<d-series/D1_1_D1_2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D1.2 | d-series | 通过（Windows 最小外壳）；非跨平台或生产验收 | [D1_1_D1_2_ACCEPTANCE_REPORT.md](<d-series/D1_1_D1_2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D1.3 | d-series | 通过（Windows 隔离只读） | [D1_3_ACCEPTANCE.md](<d-series/D1_3_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D1.4-A | d-series | 通过（Windows 隔离复核） | [D1_4A_ACCEPTANCE.md](<d-series/D1_4A_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D1.4-B | d-series | 通过（有界 Review 导出） | [D1_4B_ACCEPTANCE.md](<d-series/D1_4B_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D1.4-C | d-series | 通过（C2／C3 隔离主链） | [D1_4C_ACCEPTANCE.md](<d-series/D1_4C_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D1.4-C1 | d-series | 通过（Windows 配置草稿） | [D1_4C1_ACCEPTANCE.md](<d-series/D1_4C1_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D1.5 | d-series | Windows 业务补齐通过；扩展项仍缺失 | [D1_5_ACCEPTANCE.md](<d-series/D1_5_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D10 | d-series | READY_PENDING_EXTERNAL_APPROVAL | [D10_ACCEPTANCE.md](<d-series/D10_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D11 | d-series | 本地修复通过；新真实来源／入库未通过 | [D11_ACCEPTANCE.md](<d-series/D11_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D12 | d-series | 合成闭环通过；真实链路待协议及 Owner 批准 | [D12_ACCEPTANCE.md](<d-series/D12_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D13 | d-series | 部分通过 | [D13_ACCEPTANCE.md](<d-series/D13_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D14 | d-series | 历史执行前MD快照：准备完成，真实执行未授权（非新增验收）<br>未通过（HTTP 200 后 Schema 校验停止） | [D14_ACCEPTANCE.before-execution.md](<d-series/D14_ACCEPTANCE.before-execution.md>)<br>[D14_ACCEPTANCE.md](<d-series/D14_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D15 | d-series | 离线修复完成；真实修复效果待验证 | [D15_ACCEPTANCE.md](<d-series/D15_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D16 | d-series | 离线合成技术验收；真实获取／入库未验收 | [D16_ACCEPTANCE.md](<d-series/D16_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D17 | d-series | 准备完成；真实闭环未通过（未授权） | [D17_ACCEPTANCE.md](<d-series/D17_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D18 | d-series | 离线自主控制交付；真实执行未授权 | [D18_ACCEPTANCE.md](<d-series/D18_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D19 | d-series | 有限技术通过；真实闭环未通过 | [D19_ACCEPTANCE.md](<d-series/D19_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D2 | d-series | 历史identity修复前MD快照：部分通过（不替代最终D2报告）<br>部分通过（客户管理隔离） | [report-before-identity-fix.md](<d-series/report-before-identity-fix.md>)<br>[D2_ACCEPTANCE.md](<d-series/D2_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D20 | d-series | 真实待审接收通过；正式入库未通过 | [D20_ACCEPTANCE.md](<d-series/D20_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D21 | d-series | 合成契约定向通过；真实制度未激活 | [D21_ACCEPTANCE.md](<d-series/D21_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D22 | d-series | 技术接线已实现；真实 Owner／政策未生效 | [D22_ACCEPTANCE.md](<d-series/D22_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D22-Fix | d-series | 定向修复完成；真实身份登记未完成 | [D22_FIX_ACCEPTANCE.md](<d-series/D22_FIX_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D23 | d-series | 现存审计／诊断（不替代独立验收） | [D23_AUDIT.md](<d-series/D23_AUDIT.md>) | 独立验收 MISSING_SOURCE；现存材料保留，见报告路径 |
| D24 | d-series | 通过（DEV_LOCAL 离线合成闭环） | [D24_ACCEPTANCE.md](<d-series/D24_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D25 | d-series | 通过（DEV_LOCAL 隔离） | [D25_ACCEPTANCE.md](<d-series/D25_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D26.1 | d-series | 现存审计／诊断（不替代独立验收） | [D26_BASELINE_AUDIT.md](<d-series/D26_BASELINE_AUDIT.md>) | 独立验收 MISSING_SOURCE；现存材料保留，见报告路径 |
| D26.2 | d-series | 通过（合成管理） | [D26.2_ACCEPTANCE_REPORT.md](<d-series/D26.2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.3 | d-series | 通过（合成统一预算） | [D26.3_ACCEPTANCE_REPORT.md](<d-series/D26.3_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.4 | d-series | 通过（合成集成） | [D26.4_ACCEPTANCE_REPORT.md](<d-series/D26.4_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.5 | d-series | 部分通过（原始完整范围未全部原生验证）<br>部分通过（原始完整范围未全部原生验证） | [D26.5_ACCEPTANCE_REPORT.md](<d-series/D26.5_ACCEPTANCE_REPORT.md>)<br>[D26.5_FINAL_ACCEPTANCE_REPORT.md](<d-series/D26.5_FINAL_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.5.1 | d-series | 部分通过 | [D26.5.1_ACCEPTANCE_REPORT.md](<d-series/D26.5.1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.5.2 | d-series | 通过（独立合成原生补验） | [D26.5.2_ACCEPTANCE_REPORT.md](<d-series/D26.5.2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.5.3 | d-series | 现存审计／诊断（不替代独立验收） | [D26.5.3_UNIFIED_AUDIT_REPORT.md](<d-series/D26.5.3_UNIFIED_AUDIT_REPORT.md>) | 独立验收 MISSING_SOURCE；现存材料保留，见报告路径 |
| D26.6.0 | d-series | 准备阶段通过；不代表启动下一阶段 | [D26.6.0_PREIMPLEMENTATION_REVIEW.md](<d-series/D26.6.0_PREIMPLEMENTATION_REVIEW.md>) | 唯一正文；旧路径已批准迁移 |
| D26.6.1 | d-series | STRUCTURE_DRILL／历史回查通过；原 Store 入口 BLOCKED | [D26.6.1_ACCEPTANCE_REPORT.md](<d-series/D26.6.1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.6.2 | d-series | 历史 FAIL（P0-07）<br>重新技术验收通过；旧 EXE BLOCKED | [D26.6.2_ACCEPTANCE_REPORT.md](<d-series/D26.6.2_ACCEPTANCE_REPORT.md>)<br>[D26.6.2_FINAL_ACCEPTANCE_REPORT.md](<d-series/D26.6.2_FINAL_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.6.2-Fix | d-series | 源码／合成技术通过；旧 EXE BLOCKED | [D26.6.2_FIX_ACCEPTANCE_REPORT.md](<d-series/D26.6.2_FIX_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.6.3.1 | d-series | 审计与设计通过；非故障注入验收 | [D26.6.3.1_CROSS_STORE_AUDIT_REPORT.md](<d-series/D26.6.3.1_CROSS_STORE_AUDIT_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.6.3.2 | d-series | 通过（离线合成恢复） | [D26.6.3.2_FINAL_ACCEPTANCE_REPORT.md](<d-series/D26.6.3.2_FINAL_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D26.6.3.3 | d-series | 通过（适用 P0 离线合成集成） | [D26.6.3.3_FINAL_ACCEPTANCE_REPORT.md](<d-series/D26.6.3.3_FINAL_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| D3 | d-series | 通过（材料研发隔离主链） | [D3_ACCEPTANCE.md](<d-series/D3_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D4 | d-series | 有限通过 | [D4_ACCEPTANCE.md](<d-series/D4_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D5 | d-series | 有限通过 | [D5_ACCEPTANCE.md](<d-series/D5_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D6 | d-series | 有限通过 | [D6_ACCEPTANCE.md](<d-series/D6_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D7 | d-series | 有限通过 | [D7_ACCEPTANCE.md](<d-series/D7_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D8 | d-series | 有限通过 | [D8_ACCEPTANCE.md](<d-series/D8_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| D9 | d-series | 有限通过 | [D9_ACCEPTANCE.md](<d-series/D9_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| M1 | lead-collection | 通过（离线工程） | [M1_ACCEPTANCE_REPORT.md](<lead-collection/M1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M1.1 | lead-collection | 离线准备通过；真实来源未准入 | [M1_1_ACCEPTANCE_REPORT.md](<lead-collection/M1_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M1.3 | lead-collection | 通过（隔离范围） | [M1_3_ACCEPTANCE_REPORT.md](<lead-collection/M1_3_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M1.3.1 | lead-collection | 隔离路径已实现；真实执行阻断 | [M1_3_1_ACCEPTANCE_REPORT.md](<lead-collection/M1_3_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M1.3.2 | lead-collection | 通过（离线准备）；真实执行 WAIT<br>通过（离线准备）；真实执行 WAIT | [M1_3_2_ACCEPTANCE_REPORT.md](<lead-collection/M1_3_2_ACCEPTANCE_REPORT.md>)<br>[M1_3_2_SUPPLEMENTAL_ACCEPTANCE_REPORT.md](<lead-collection/M1_3_2_SUPPLEMENTAL_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M1.3.2.1 | lead-collection | 准备完成；真实运行 WAIT | [M1_3_2_1_ACCEPTANCE_REPORT.md](<lead-collection/M1_3_2_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK1 | lead-collection | 已完成；未声明总体通过结论 | [ACCEPTANCE_REPORT.md](<lead-collection/ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK2 | lead-collection | 覆盖读取已完成；候选未人工核实 | [TASK2_ACCEPTANCE_REPORT.md](<lead-collection/TASK2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK3 | lead-collection | 离线与部分来源通过；Google 未真实调用 | [TASK3_ACCEPTANCE_REPORT.md](<lead-collection/TASK3_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK3.1 | lead-collection | 未通过（HTTP 400） | [TASK3_1_ACCEPTANCE_REPORT.md](<lead-collection/TASK3_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK3.2 | lead-collection | 通过（更新凭据后 IDs-only 连通性） | [TASK3_2_ACCEPTANCE_REPORT.md](<lead-collection/TASK3_2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK3.3 | lead-collection | 通过（限定 Pro 真实请求）；非销售准入 | [TASK3_3_ACCEPTANCE_REPORT.md](<lead-collection/TASK3_3_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK4 | lead-collection | 离线引擎通过；销售资料未达标 | [TASK4_ACCEPTANCE_REPORT.md](<lead-collection/TASK4_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5 | lead-collection | 离线规划完成；新增地区真实获取未通过 | [TASK5_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.1 | lead-collection | 离线验收完成；新来源联网未验收 | [TASK5_1_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2 | lead-collection | Metadata 通过；企业筛选未通过（409） | [TASK5_2_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.1 | lead-collection | 现存审计／诊断（不替代独立验收） | [TASK5_2_1_DIAGNOSTIC_REPORT.md](<lead-collection/TASK5_2_1_DIAGNOSTIC_REPORT.md>) | 独立验收 MISSING_SOURCE；现存材料保留，见报告路径 |
| TASK5.2.10 | lead-collection | 离线检查通过；真实恢复未执行 | [TASK5_2_10_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_10_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.11 | lead-collection | 追加 Metadata 阶段通过；非企业采集验收 | [TASK5_2_11_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_11_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.12 | lead-collection | Metadata 归档及三任务准备完成；真实执行待后续<br>限定批次通过；C 仅前20条，完整结果未完成 | [TASK5_2_12_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_12_ACCEPTANCE_REPORT.md>)<br>[TASK5_2_12_FINAL_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_12_FINAL_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.2 | lead-collection | 未通过（HTTP 409） | [TASK5_2_2_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.4 | lead-collection | 通过（限定真实接入与待审暂存） | [TASK5_2_4_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_4_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.5 | lead-collection | 离线能力完成；新分片真实采集未验收 | [TASK5_2_5_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_5_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.6 | lead-collection | 限定技术／官方数据获取通过；销售资格未确认 | [TASK5_2_6_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_6_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.7 | lead-collection | 离线能力完成；新试点待授权 | [TASK5_2_7_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_7_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.8 | lead-collection | 未通过（三任务采集因版本变化停止） | [TASK5_2_8_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_8_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| TASK5.2.9 | lead-collection | 离线技术通过；三任务真实采集未通过 | [TASK5_2_9_ACCEPTANCE_REPORT.md](<lead-collection/TASK5_2_9_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| 未编号（ACRA-CSV） | lead-collection | 技术集成通过；最终原生及真实入库仍受阻 | [ACRA_CSV_ACCEPTANCE.md](<lead-collection/ACRA_CSV_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| DOC-ARCHIVE-01 | platform | 唯一正文迁移通过；历史资料完备性部分通过（4项源待定位） | [DOC-ARCHIVE-01_ACCEPTANCE_REPORT.md](<platform/DOC-ARCHIVE-01_ACCEPTANCE_REPORT.md>) | 新原件（唯一） |
| M2 | platform | 通过（隔离核心） | [M2_ACCEPTANCE_REPORT.md](<platform/M2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M2.1 | platform | 通过（安全隔离接线） | [M2_1_ACCEPTANCE_REPORT.md](<platform/M2_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M3 | platform | 通过（统一 API 隔离范围） | [M3_ACCEPTANCE_REPORT.md](<platform/M3_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M3.1 | platform | 通过（隔离开发） | [M3_1_ACCEPTANCE_REPORT.md](<platform/M3_1_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M3.2 | platform | 通过（批准范围内隔离集成） | [M3_2_ACCEPTANCE_REPORT.md](<platform/M3_2_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| M3.3 | platform | 通过（隔离安全）；正式 SSO 未验收 | [M3_3_SECURITY_ACCEPTANCE.md](<platform/M3_3_SECURITY_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| M3.3.1 | platform | 隔离准备通过；真实 HTTPS／身份未通过 | [M3_3_1_SECURITY_ACCEPTANCE.md](<platform/M3_3_1_SECURITY_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| M4-Lite | platform | READY_FOR_DESKTOP_SHELL；非生产验收 | [M4_LITE_ACCEPTANCE_REPORT.md](<platform/M4_LITE_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| 未编号（Windows开发环境） | platform | DEV_LOCAL 启动／重开通过；真实 Owner 待验收 | [WINDOWS_DEVELOPMENT_ACCEPTANCE.md](<platform/WINDOWS_DEVELOPMENT_ACCEPTANCE.md>) | 唯一正文；旧路径已批准迁移 |
| 未编号（功能覆盖审计） | platform | 通过（目录审计机制）；非软件全功能完成 | [AUDIT_REPORT.md](<platform/AUDIT_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| 未编号（架构批准） | platform | 六项 ADR 已 Accepted；仅架构文档批准 | [ARCHITECTURE_ACCEPTANCE_REPORT.md](<platform/ARCHITECTURE_ACCEPTANCE_REPORT.md>) | 唯一正文；旧路径已批准迁移 |
| OSS-01.2-R2 | oss | 部分通过；修复版离线兼容和目标CVE通过，原生/许可/生产替换BLOCKED | [OSS-01.2-R2_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R2_ACCEPTANCE_REPORT.md>) | 新任务唯一正文；未提交Git；非生产准入 |
| OSS-01.2-R3-00 | oss | PASS（基线与缺口冻结）；三类供应链问题仍BLOCKED，R3-01～04 NOT RUN | [OSS-01.2-R3-00_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-00_ACCEPTANCE_REPORT.md>) | 新任务唯一正文；仅R3-00，不代表R3全阶段通过 |
| OSS-01.2-R3-01 | oss | 部分通过；构建来源审计完成，P-03严格证明BLOCKED；非生产准入<br>部分通过；构建来源审计完成，P-03严格证明BLOCKED；非生产准入<br>部分通过；构建来源审计完成，P-03严格证明BLOCKED；非生产准入 | [OSS-01.2-R3-01_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-01_ACCEPTANCE_REPORT.md>)<br>[OSS-01.2-R3_BUILD_PROVENANCE_REPORT.md](<oss/OSS-01.2-R3_BUILD_PROVENANCE_REPORT.md>)<br>[OSS-01.2-R3_BUILD_REPRODUCIBILITY_REPORT.md](<oss/OSS-01.2-R3_BUILD_REPRODUCIBILITY_REPORT.md>) | 唯一正文；R3-01专属交付，历史报告不改 |
| OSS-01.2-R3-02 | oss | CONDITIONAL：静态审计完成；完整原生闭包与生产替换BLOCKED | [OSS-01.2-R3-02_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-02_ACCEPTANCE_REPORT.md>) | 唯一正文；只读原生审计，保留R2及R3-01历史结论 |
| OSS-01.2-R3-03 | oss | CONDITIONAL：许可审计完成；商业分发BLOCKED；9字体PASS不代表整包通过 | [OSS-01.2-R3-03_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-03_ACCEPTANCE_REPORT.md>) | 唯一正文；历史/资产/生产不改；最终矩阵采用-final投影 |
| OSS-01.2-R3-04 | oss | PASS（仅总体规划交付）；01～04均NOT RUN，商业分发仍BLOCKED | [OSS-01.2-R3-04_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-04_ACCEPTANCE_REPORT.md>) | 规划待负责人审阅；未执行整改，不覆盖历史结论 |
| OSS-01.2-R3-04-01 | oss | CONDITIONAL：511项有界调查完成；4项条件路径，507 UNKNOWN；商业分发仍BLOCKED | [OSS-01.2-R3-04-01_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-04-01_ACCEPTANCE_REPORT.md>) | 唯一正文；原9PASS/51CONDITIONAL保留，无新增PASS，未执行提案 |
| OSS-STRATEGY-01 | oss | CONDITIONAL：策略与规划已完成；旧迁移总校验存在既存FAIL，未实施集成 | [OSS-STRATEGY-01_ACCEPTANCE_REPORT.md](<oss/OSS-STRATEGY-01_ACCEPTANCE_REPORT.md>) | 唯一正文；保留全部历史结论；后续任务待单独批准 |
| OSS-01.2-R3-04-02 | oss | CONDITIONAL：最小离线原型完成，32个唯一检查通过；Reader直接替代不成立，生产未接管 | [OSS-01.2-R3-04-02_ACCEPTANCE_REPORT.md](<oss/OSS-01.2-R3-04-02_ACCEPTANCE_REPORT.md>) | 唯一正文；保留首错和测量纠正；未启动03/04 |
| LEAD-REAL-INGRESS-AUDIT-01 | lead-collection | PASS audit delivery; real continuous production closed loop BLOCKED / NOT VERIFIED | [LEAD-REAL-INGRESS-AUDIT-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-REAL-INGRESS-AUDIT-01_ACCEPTANCE_REPORT.md>) | Single original; read-only audit, no business acceptance or source activation |
| LRI-01 | lead-collection | PASS - isolated takeover boundary; real Provider and production ingress NOT VERIFIED | [LRI-01_ACCEPTANCE_REPORT.md](<lead-collection/LRI-01_ACCEPTANCE_REPORT.md>) | Single original; no production authorization |
| LRI-02 | lead-collection | BLOCKED - preparation scope selected; current real Owner and signed source/target execution approval absent<br>BLOCKED - preparation scope selected; current real Owner and signed source/target execution approval absent | [LRI-02_ACCEPTANCE_REPORT.md](<lead-collection/LRI-02_ACCEPTANCE_REPORT.md>)<br>[LRI-02_OWNER_AUTHORIZATION_REPORT.md](<lead-collection/LRI-02_OWNER_AUTHORIZATION_REPORT.md>) | Single original; preparation only; no network, seal, ingestion or production approval |
| D22-01 | d-series | BLOCKED - native EXE pin mismatch; trusted runtime and GUI startup not deployed | [D22-01_ACCEPTANCE_REPORT.md](<d-series/D22-01_ACCEPTANCE_REPORT.md>) | Single original; binding/runtime proposal only; no rebinding, original database writes or production authorization |
| D22-02 | d-series | BLOCKED - no exact original EXE hash match; inaccessible directories and archive limitations retained | [D22-02_EXE_RECOVERY_ACCEPTANCE_REPORT.md](<d-series/D22-02_EXE_RECOVERY_ACCEPTANCE_REPORT.md>) | Single original; read-only recovery search; no deployment, rebinding or launch |
| D22-03 | d-series | CONDITIONAL - preparation delivered; exact final Release EXE and implementation approval BLOCKED | [D22-03_ACCEPTANCE_REPORT.md](<d-series/D22-03_ACCEPTANCE_REPORT.md>) | Single original; planning only; no rebind, deployment, label changes or startup writes |
| D22-RELEASE-CANDIDATE | d-series | BLOCKED - Low toolchain preflight; build NOT RUN; no Release EXE or actual SHA256 | [D22_RELEASE_CANDIDATE_BUILD_REPORT.md](<d-series/D22_RELEASE_CANDIDATE_BUILD_REPORT.md>) | Single user-named report; no build, MIC change, deployment or rebind |
| D22-BUILD-UNBLOCK | d-series | CONDITIONAL - human Medium RID8192 PASS; native toolchain preparation pending; Release build NOT RUN | [D22-BUILD-UNBLOCK_ACCEPTANCE_REPORT.md](<d-series/D22-BUILD-UNBLOCK_ACCEPTANCE_REPORT.md>) | Planning and user evidence only; no tool execution, installation, labels, rebind or startup |
| M0 | platform | PARTIAL - documentation integration completed; D22-05 original evidence missing; archive classification gate unresolved | [M0_PROJECT_BASELINE_INTEGRATION_REPORT.md](<platform/M0_PROJECT_BASELINE_INTEGRATION_REPORT.md>) | 唯一正文；负责人指定报告名；无业务执行授权 |
| D22-05 | d-series | CONDITIONAL - retrospective archive of original E2 review; no rerun, startup, deployment or rebind | [D22-05_ACCEPTANCE_REPORT.md](<d-series/D22-05_ACCEPTANCE_REPORT.md>) | 唯一正式正文；基于原对话执行数据追溯补档，不是重新验收或实施授权 |
| M0-D22-05-SYNC | platform | PARTIAL - D22-05 archive integrated; original CONDITIONAL unchanged; M0 classification and requirement registration gaps retained | [M0-D22-05-SYNC_ACCEPTANCE_REPORT.md](<platform/M0-D22-05-SYNC_ACCEPTANCE_REPORT.md>) | 唯一正式正文；文档同步，不重新执行D22-05；M0历史结论保留 |
| M0-BASELINE-GOVERNANCE | platform | CONDITIONAL - governance checks passed; pre-existing historical source protection fingerprint drift retained | [M0-BASELINE-GOVERNANCE_ACCEPTANCE_REPORT.md](<platform/M0-BASELINE-GOVERNANCE_ACCEPTANCE_REPORT.md>) | 唯一正式正文，文档治理验收 |
| M0-HISTORICAL-SOURCE-INTEGRITY-RECONCILIATION | platform | CONDITIONAL - all 78 deviations predate governance; some original versions and authorship unresolved | [M0-HISTORICAL-SOURCE-INTEGRITY_ACCEPTANCE_REPORT.md](<platform/M0-HISTORICAL-SOURCE-INTEGRITY_ACCEPTANCE_REPORT.md>) | 独立只读对账，历史结论保留 |
| OWNER-RESTORE-PREFLIGHT | platform | CONDITIONAL - read-only preflight complete; Release route recommended; restoration BLOCKED | [OWNER-RESTORE-PREFLIGHT_ACCEPTANCE_REPORT.md](<platform/OWNER-RESTORE-PREFLIGHT_ACCEPTANCE_REPORT.md>) | 只读预检，无实施授权 |
| OWNER-DEV-BOOTSTRAP | platform | CONDITIONAL - DEV_LOCAL Owner persisted and native relaunch verified; updated desktop bundle BLOCKED | [OWNER-DEV-BOOTSTRAP_ACCEPTANCE_REPORT.md](<platform/OWNER-DEV-BOOTSTRAP_ACCEPTANCE_REPORT.md>) | 隔离开发验收，D22 和真实来源授权保持历史范围 |
| OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE | platform | PASS - DEV_LOCAL packaged Debug EXE built, verified and pinned | [OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE_ACCEPTANCE_REPORT.md](<platform/OWNER-DEV-BOOTSTRAP-NATIVE-PACKAGE_ACCEPTANCE_REPORT.md>) | 本地开发产物验收，保留旧共享 EXE 和 D22 |
| OSS-01.3-ENTITY-MATCHING | oss | CONDITIONAL - advisory matching implemented and tested with synthetic DEV_LOCAL fixtures; real accuracy not evaluated | [OSS-01.3-ENTITY-MATCHING-ACCEPTANCE_REPORT.md](<oss/OSS-01.3-ENTITY-MATCHING-ACCEPTANCE_REPORT.md>) | 单一正式正文，保留现有身份和复核权威 |
| OSS-01.4-HTML-PARSER | oss | CONDITIONAL - synthetic offline HTML parser validated; authorized real sample validation blocked | [OSS-01.4-HTML-PARSER-ACCEPTANCE_REPORT.md](<oss/OSS-01.4-HTML-PARSER-ACCEPTANCE_REPORT.md>) | 唯一正文，原解析入口保留 |
| OSS-01.5.1 | oss | CONDITIONAL | [OSS-01.5-01_OFFICIAL_REGISTRY_SOURCE_AUDIT.md](<oss/OSS-01.5-01_OFFICIAL_REGISTRY_SOURCE_AUDIT.md>) | 原正文与证据保留，真实数据源运行仍为 NOT RUN |
| OSS-01.5.1-DOCUMENT-REGISTRATION-REPAIR | oss | PASS - 文档治理登记和全局覆盖门禁修复 | [OSS-01.5.1-DOCUMENT-REGISTRATION-REPAIR_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.1-DOCUMENT-REGISTRATION-REPAIR_ACCEPTANCE_REPORT.md>) | 补齐报告登记及覆盖追溯 |
| GLOBAL-LEADS-ACCELERATION-02 | global-leads | CONDITIONAL - synthetic HTML enrichment integration passed; live website and production validation blocked | [GLOBAL-LEADS-ACCELERATION-02_ACCEPTANCE_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-02_ACCEPTANCE_REPORT.md>) | 正式正文；合成集成和生产验证分列 |
| GLOBAL-LEADS-ACCELERATION-03 | global-leads | CONDITIONAL - isolated Worker to review passed; real website sending blocked | [GLOBAL-LEADS-ACCELERATION-03_ACCEPTANCE_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-03_ACCEPTANCE_REPORT.md>) | 正式正文；合成 Worker 与真实发送证据分列 |
| GLOBAL-LEADS-ACCELERATION-04 | global-leads | CONDITIONAL - owner-authorized live DEV_LOCAL website pilot completed; limited live sample | [GLOBAL-LEADS-ACCELERATION-04_ACCEPTANCE_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-04_ACCEPTANCE_REPORT.md>) | 正式正文；真实网站单次执行与隔离证据 |
| GLOBAL-LEADS-ACCELERATION-05 | global-leads | BLOCKED - original CSV and offline gate verified; native trust and current Owner decisions pending | [GLOBAL-LEADS-ACCELERATION-05_ACCEPTANCE_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-05_ACCEPTANCE_REPORT.md>) | 正式正文；保留真实授权与入库阻塞 |
| GLOBAL-LEADS-ACCELERATION-06 | global-leads | BLOCKED - legacy enrollment disabled in source; trusted delegation and live execution pending | [GLOBAL-LEADS-ACCELERATION-06_ACCEPTANCE_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-06_ACCEPTANCE_REPORT.md>) | 正式正文；D22 旧身份操作停用，可信授权尚未部署 |
| GLOBAL-LEADS-ACCELERATION-07 | global-leads | CONDITIONAL - DEV_LOCAL Owner verified and D22 application entry retired; live DEV_LOCAL restart not run<br>CONDITIONAL - registered original workspaces verified read-only; GUI deferred pending safe backend cold start | [GLOBAL-LEADS-ACCELERATION-07_ACCEPTANCE_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-07_ACCEPTANCE_REPORT.md>)<br>[GLOBAL-LEADS-ACCELERATION-07_CLOSEOUT_REPORT.md](<global-leads/GLOBAL-LEADS-ACCELERATION-07_CLOSEOUT_REPORT.md>) | 正式正文；开发权威收口，不改变历史业务结论 |
| GLOBAL-07-SAFE-START | global-leads | CONDITIONAL - safe loopback API and no-Worker launch verified in isolation; real GUI not run | [GLOBAL-07-SAFE-START-ACCEPTANCE-REPORT.md](<global-leads/GLOBAL-07-SAFE-START-ACCEPTANCE-REPORT.md>) | 正式正文；真实 GUI 待负责人验收 |
| OSS-01.5.2 | oss | BLOCKED - offline C projection and directed Worker verified; live Owner, sending and admission not executed | [OSS-01.5.2_ACRA_C_PILOT_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2_ACRA_C_PILOT_ACCEPTANCE_REPORT.md>) | 正式正文；现有真实来源门禁保持 |
| OSS-01.5.2.1 | oss | BLOCKED - existing DEV_LOCAL desktop and Owner verified; offline approval/version staging complete; no live sending | [OSS-01.5.2.1_AUTHORIZATION_AND_LIVE_ACRA_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.1_AUTHORIZATION_AND_LIVE_ACRA_ACCEPTANCE_REPORT.md>) | 正式正文；真实授权和发送未执行 |
| OSS-01.5.2.2 | oss | CONDITIONAL - isolated authorization and transport verified; real execution confirmation remains disabled | [OSS-01.5.2.2_WORKER_AUTHORIZATION_TRANSPORT_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.2_WORKER_AUTHORIZATION_TRANSPORT_ACCEPTANCE_REPORT.md>) | 正式正文；真实审批和真实网络未执行 |
| OSS-01.5.2.3 | oss | CONDITIONAL - isolated stores and disabled DEV_LOCAL pilot staged; live sending remains disabled | [OSS-01.5.2.3_C_PILOT_READINESS_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.3_C_PILOT_READINESS_ACCEPTANCE_REPORT.md>) | 正式正文；专用试点就绪核验与原生审阅证据 |
| OSS-01.5.2.4 | oss | CONDITIONAL - one metadata GET, official schema locked, no explicit dataset version returned | [OSS-01.5.2.4_ACRA_METADATA_DISCOVERY_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.4_ACRA_METADATA_DISCOVERY_ACCEPTANCE_REPORT.md>) | 正式正文；元数据授权、单次调用和不可变指纹 |
| OSS-01.5.2.5 | oss | BLOCKED - live file received; strict CSV validation stopped candidate admission | [OSS-01.5.2.5_ACRA_FILTERED_DOWNLOAD_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.5_ACRA_FILTERED_DOWNLOAD_ACCEPTANCE_REPORT.md>) | 正式正文；一次真实执行及原样保留的拒绝证据 |
| OSS-01.5.2.6 | oss | PASS - isolated evidence and diagnostics; historical body unavailable, live rerun blocked | [OSS-01.5.2.6_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.6_ACCEPTANCE_REPORT.md>) | 正式正文；离线 CSV 留证、详细拒绝码及真实账本只读对账 |
| OSS-01.5.2.7 | oss | PASS - readiness and offline verification; live execution blocked | [OSS-01.5.2.7_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.7_ACCEPTANCE_REPORT.md>) | 正式正文；到期维护接线、新执行和 Owner 授权预览 |
| OSS-01.5.2.8 | oss | BLOCKED - configuration verified; metadata quota window not open | [OSS-01.5.2.8_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.8_ACCEPTANCE_REPORT.md>) | 正式正文；单次执行与字段留存核验，等待额度时间窗及 Owner 操作 |
| OSS-01.5.2.9 | oss | BLOCKED - official metadata GET and schema verified; dataset version missing | [OSS-01.5.2.9_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.9_ACCEPTANCE_REPORT.md>) | 正式正文；原生 Owner 回执、唯一 GET 原文、Schema 核验和未绑定证据 |
| OSS-01.5.2.10 | oss | RESEARCH_PARTIAL | [OSS-01.5.2.10_ACRA_VERSION_BINDING_RESEARCH_ACCEPTANCE_REPORT.md](<OSS-01.5.2.10_ACRA_VERSION_BINDING_RESEARCH_ACCEPTANCE_REPORT.md>) | 只读架构调查；报告按任务指定路径登记 |
| OSS-01.5.2.11 | oss | PASS - design and document governance only | [OSS-01.5.2.11_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.11_ACCEPTANCE_REPORT.md>) | 架构设计验收；ADR-0007 Proposed，真实执行未授权 |
| OSS-01.5.2.12 | oss | PASS - synthetic implementation only | [OSS-01.5.2.12_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.12_ACCEPTANCE_REPORT.md>) | 方案 C 的 A/B/C 隔离实施、回归和历史保护 |
| OSS-01.5.2.13 | oss | PASS - isolated implementation; live pilot BLOCKED | [OSS-01.5.2.13_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.13_ACCEPTANCE_REPORT.md>) | 隔离候选事务、独立复核、留存治理和只读预检 |
| OSS-01.5.2.14 | oss | CONDITIONAL - DEV_LOCAL/native verified; live rights BLOCKED | [OSS-01.5.2.14_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.14_ACCEPTANCE_REPORT.md>) | 实际 DEV_LOCAL 隔离数据库装配、版本化 EXE 和原生复核验收 |
| OSS-01.5.2.15 | oss | RESEARCH_PARTIAL - official shared/account quota and live rights unresolved | [OSS-01.5.2.15_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.15_ACCEPTANCE_REPORT.md>) | 官方许可、九字段权利、留存提案、源端额度和英文咨询草稿 |
| OSS-01.5.2.16 | oss | CONDITIONAL - local Owner verified; grant pending; live pilot blocked | [OSS-01.5.2.16_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.16_ACCEPTANCE_REPORT.md>) | ACRA C 权利修订、逐值筛查、分层留存与实际预检 |
| PROJECT-CONSOLIDATION-01 | platform | CONDITIONAL | [PROJECT-CONSOLIDATION-01_ACCEPTANCE_REPORT.md](<platform/PROJECT-CONSOLIDATION-01_ACCEPTANCE_REPORT.md>) | 统一 Windows 主窗、文档和版本管理 |
| PROJECT-CONSOLIDATION-01-FINAL | platform | PASS | [PROJECT-CONSOLIDATION-01-FINAL_ACCEPTANCE_REPORT.md](<platform/PROJECT-CONSOLIDATION-01-FINAL_ACCEPTANCE_REPORT.md>) | 已验证的历史清理与远端同步补验 |
| OSS-01.5.2.17 | oss | BLOCKED - real CSV rejected at secondary SSIC<br>PASS - real ACRA C collection, candidate commit and Owner review persisted | [OSS-01.5.2.17_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.17_ACCEPTANCE_REPORT.md>)<br>[OSS-01.5.2.17-RETEST_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.2.17-RETEST_ACCEPTANCE_REPORT.md>) | 真实权利与执行授权、原账本、CSV 停止证据及隔离回归 |
| OSS-01.5.3 | oss | CONDITIONAL - 27 synthetic shards and native desktop passed; expanded live scope blocked | [OSS-01.5.3_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.3_ACCEPTANCE_REPORT.md>) | 分片目录、合成 Worker、跨分片候选、原生构建及保护核验 |
| OSS-01.5.3-LIVE | oss | CONDITIONAL - attended ACRA collection verified within the pilot scope | [OSS-01.5.3-LIVE_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.3-LIVE_ACCEPTANCE_REPORT.md>) | Owner 集中审阅、真实源账本、逐分片 Schema、候选回执及原生验证 |
| OSS-01.5.4 | oss | CONDITIONAL - standing execution, bounded scheduling and source recovery | [OSS-01.5.4_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.4_ACCEPTANCE_REPORT.md>) | Owner 授权、定向对账、唯一账本、自动调度和 Windows 原生核验 |
| OSS-01.5.5 | oss | CONDITIONAL - SG business discovery and rights-gated admission | [OSS-01.5.5_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.5_ACCEPTANCE_REPORT.md>) | 企业地图、来源融合、双评分及正式准入的隔离验证与原生读回 |
| OSS-01.5.5-LIVE | oss | BLOCKED | [OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.5-LIVE_ACCEPTANCE_REPORT.md>) | 新加坡实际状态、合成验证与重大遗留验收矩阵 |
| OSS-01.5.6-LIVE | oss | BLOCKED | [OSS-01.5.6-LIVE_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.6-LIVE_ACCEPTANCE_REPORT.md>) | 新加坡业务闭环、联合采集及 R19 实机验收 |
| OSS-01.5.6-LIVE-R20 | oss | BLOCKED | [OSS-01.5.6-LIVE-R20_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.6-LIVE-R20_ACCEPTANCE_REPORT.md>) | 新加坡正式线索评分持久化、R20 实机及来源权利核验 |
| OSS-01.5.6-LIVE-R21 | oss | BLOCKED | [OSS-01.5.6-LIVE-R21_ACCEPTANCE_REPORT.md](<oss/OSS-01.5.6-LIVE-R21_ACCEPTANCE_REPORT.md>) | ACRA 原授权队列接手、安全对账及定向隔离复测 |
| LEAD-ACCELERATION-01 | lead-collection | PASS（技术路线及开源评估）；真实规模化采集待验 | [LEAD-ACCELERATION-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-ACCELERATION-01_ACCEPTANCE_REPORT.md>) | 唯一正式正文；开源复用顺序、采集候选及原部署参考比较 |
| OSS-P0-01 | oss | PARTIAL（离线合成）；两目标版本实测 BLOCKED | [OSS-P0-01_ACCEPTANCE_REPORT.md](<oss/OSS-P0-01_ACCEPTANCE_REPORT.md>) | 唯一正式正文；原型、逐轮证据与回退核对 |
| OSS-P0-02 | oss | PARTIAL（离线合成）；DuckDB 2.0.1 PASS，Trafilatura 2.4.0 整合准入 BLOCKED | [OSS-P0-02_ACCEPTANCE_REPORT.md](<oss/OSS-P0-02_ACCEPTANCE_REPORT.md>) | 唯一正式正文；目标 wheel、逐轮基准、供应链和回退证据 |
| OSS-P0-03 | oss | PARTIAL（隔离整合）；区域路径 PASS，50 万行整合采用门槛 NOT RUN | [OSS-P0-03_ACCEPTANCE_REPORT.md](<oss/OSS-P0-03_ACCEPTANCE_REPORT.md>) | 唯一正式正文；保留历史、逐轮基准、拒绝与回退证据 |
| LEAD-QUALITY-GOVERNANCE-01 | lead-collection | 文档治理验收 | [LEAD-QUALITY-GOVERNANCE-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-QUALITY-GOVERNANCE-01_ACCEPTANCE_REPORT.md>) | 唯一正式正文，关联现行规范、数据治理口径与必要的项目索引 |
| LEAD-SOURCE-STRATEGY-01 | lead-collection | PARTIAL（研究验收，真实对照 NOT RUN） | [LEAD-SOURCE-STRATEGY-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-SOURCE-STRATEGY-01_ACCEPTANCE_REPORT.md>) | 唯一正式正文，关联国家、产品、价格、许可、成本及未来对照的机器证据 |
| SG-SAC-RMC-EVIDENCE-01 | lead-collection | PARTIAL（公开资料研究）；真实验证 NOT RUN，使用权 BLOCKED | [SG-SAC-RMC-EVIDENCE-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-SAC-RMC-EVIDENCE-01_ACCEPTANCE_REPORT.md>) | 唯一正式正文，附认证链、字段、权利与单批试验机器证据 |
| LEAD-ZERO-COST-STRATEGY-01 | lead-collection | 阶段验收：治理与试验设计 PASS；真实试验 NOT RUN | [LEAD-ZERO-COST-STRATEGY-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-ZERO-COST-STRATEGY-01_ACCEPTANCE_REPORT.md>) | 独立治理验收，关联 SG-ZERO-COST-SOURCE-01 试验预案 |
| OSS-P0-03-ZCF-01 | oss | PARTIAL（10,000 行正确性 PASS，业务采用未启） | [OSS-P0-03-ZCF-01_ACCEPTANCE_REPORT.md](<oss/OSS-P0-03-ZCF-01_ACCEPTANCE_REPORT.md>) | 独立边界补测，原 OSS-P0-03 结论和证据保留 |
| SG-ZERO-COST-SOURCE-02 | lead-collection | PASS（审计与合成验证）；真实整合 NOT RUN | [SG-ZERO-COST-SOURCE-02_ACCEPTANCE_REPORT.md](<lead-collection/SG-ZERO-COST-SOURCE-02_ACCEPTANCE_REPORT.md>) | 独立验收正文与七份审计、合成及回归机器证据 |
| LEAD-INTELLIGENCE-STRATEGY-01 | lead-collection | PASS（长期治理与追溯）；真实质量 NOT RUN | [LEAD-INTELLIGENCE-STRATEGY-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-INTELLIGENCE-STRATEGY-01_ACCEPTANCE_REPORT.md>) | 唯一正式治理报告，现行规范分工及原验收保留 |
| LEAD-INTELLIGENCE-RESEARCH-02 | lead-collection | PARTIAL；BA Contracts 对照 BLOCKED | [LEAD-INTELLIGENCE-RESEARCH-02_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-INTELLIGENCE-RESEARCH-02_ACCEPTANCE_REPORT.md>) | 唯一正式正文及四份 BA 状态证据与一份合成检查 |
| LEAD-ENTITY-ATTRIBUTION-01 | lead-collection | PASS（离线实现及合成回归） | [LEAD-ENTITY-ATTRIBUTION-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-ENTITY-ATTRIBUTION-01_ACCEPTANCE_REPORT.md>) | 唯一正式正文及独立机器证据 |
| GIT-PARALLEL-DEV-PREPARATION | platform | PASS（Git 准备）；正式迁移待批准 | [GIT-PARALLEL-DEV-PREPARATION_ACCEPTANCE_REPORT.md](<platform/GIT-PARALLEL-DEV-PREPARATION_ACCEPTANCE_REPORT.md>) | 唯一正式正文；本机恢复点保持忽略 |
| GIT-PARALLEL-DEV-MIGRATION | platform | PASS（本地 Git 迁移及隔离） | [GIT-PARALLEL-DEV-MIGRATION_ACCEPTANCE_REPORT.md](<platform/GIT-PARALLEL-DEV-MIGRATION_ACCEPTANCE_REPORT.md>) | 唯一正式正文；保留此前准备报告及本机恢复摘要 |
| SG-ZERO-COST-SOURCE-01 | lead-collection | APPROVAL_READY（送审）；BCA BLOCKED，GeBIZ NOT RUN；本机投影核验 PASS；真实试点 NOT RUN<br>PASS（单人审核治理修订）；真实试点 NOT RUN，质量 BLOCKED | [SG-ZERO-COST-SOURCE-01_PREPARATION_REPORT.md](<lead-collection/SG-ZERO-COST-SOURCE-01_PREPARATION_REPORT.md>)<br>[SG-ZERO-COST-SOURCE-01-SINGLE-OWNER_ACCEPTANCE_REPORT.md](<lead-collection/SG-ZERO-COST-SOURCE-01-SINGLE-OWNER_ACCEPTANCE_REPORT.md>) | 原准备报告及本任务的单人审核机制修订验收，关联同一试点和机器证据 |
| SG-ACRA-QUALITY-PILOT-01 | lead-collection | 准备审计完成；真实质量试点 No-Go／NOT RUN | [SG-ACRA-QUALITY-PILOT-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-ACRA-QUALITY-PILOT-01_ACCEPTANCE_REPORT.md>) | 唯一正式审计与独立矩阵；原 36 单元和权限保留 |
| SG-LEAD-MULTISOURCE-CLOSURE-02 | lead-collection | 3 家补证，新增 0，桩类 565 UNKNOWN | [SG-LEAD-MULTISOURCE-CLOSURE-02_ACCEPTANCE_REPORT.md](<lead-collection/SG-LEAD-MULTISOURCE-CLOSURE-02_ACCEPTANCE_REPORT.md>) | 唯一收尾记录 |
| SG-LEAD-SCALE-01 | lead-collection | 采集入库 PASS，正式库净增 17 家，未达到 100 家努力目标 | [SG-LEAD-SCALE-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-LEAD-SCALE-01_ACCEPTANCE_REPORT.md>) | 唯一验收正文与脱敏原执行摘要 |
| SG-LEAD-ONECLICK-01 | lead-collection | 隔离原生双次执行、真实 10 家补全入库及 r21 实机留存复用 PASS | [SG-LEAD-ONECLICK-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-LEAD-ONECLICK-01_ACCEPTANCE_REPORT.md>) | 唯一验收正文及隔离界面证据 |
| SG-BCA-BULK-LEAD-02 | lead-collection | 真实采集及正式入库 PASS，运行中旧宿主待重开 | [SG-BCA-BULK-LEAD-02_ACCEPTANCE_REPORT.md](<lead-collection/SG-BCA-BULK-LEAD-02_ACCEPTANCE_REPORT.md>) | 唯一验收正文及脱敏摘要 |
| SG-BCA-BULK-CONTACT-01 | lead-collection | CR10B 真实采集 PASS，精确净新增 UNKNOWN，实际生产未验证 | [SG-BCA-BULK-CONTACT-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-BCA-BULK-CONTACT-01_ACCEPTANCE_REPORT.md>) | 唯一阶段验收正文，附脱敏汇总 |
| SG-LEAD-MULTISOURCE-CLOSURE-01 | lead-collection | PARTIAL；Goal 已暂停；真实闭环 NOT RUN | [SG-LEAD-MULTISOURCE-CLOSURE-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-LEAD-MULTISOURCE-CLOSURE-01_ACCEPTANCE_REPORT.md>) | 唯一阶段验收正文，保留原数据授权、历史证据及真实验收状态 |
| SG-LEAD-CANDIDATE-ENRICH-01 | lead-collection | 本机核验 PASS；真实补全 BLOCKED | [SG-LEAD-CANDIDATE-ENRICH-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-LEAD-CANDIDATE-ENRICH-01_ACCEPTANCE_REPORT.md>) | 唯一单候选验收，保留前序报告和业务状态 |
| SG-LEAD-FINAL-ACCEPTANCE-01 | lead-collection | PARTIAL | [SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md](<lead-collection/SG-LEAD-FINAL-ACCEPTANCE-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| MY-LEAD-SOURCE-01 | lead-collection | 研究小样本通过，正式入库未启用 | [MY-LEAD-SOURCE-01_ACCEPTANCE_REPORT.md](<lead-collection/MY-LEAD-SOURCE-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CN-LEAD-03 | lead-collection | 六城正式增量与复跑通过，部分来源受限，保留人工辅助 | [CN-LEAD-03_ACCEPTANCE_REPORT.md](<lead-collection/CN-LEAD-03_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CN-LEAD-02 | lead-collection | 六城均有正式增量，直连和索引结果分列 | [CN-LEAD-02_ACCEPTANCE_REPORT.md](<lead-collection/CN-LEAD-02_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CN-LEAD-01 | lead-collection | 湛江新旧版已取得，云浮请求待核 | [CN-LEAD-01_ACCEPTANCE_REPORT.md](<lead-collection/CN-LEAD-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| VN-LEAD-PROVINCIAL-06 | lead-collection | 山罗省多源关联 · 建材生产名录旧链接失效 | [VN-LEAD-PROVINCIAL-06_ACCEPTANCE_REPORT.md](<lead-collection/VN-LEAD-PROVINCIAL-06_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| VN-LEAD-DIRECTORY-03 | lead-collection | 已发现缺页全部完成，重跑通过 | [VN-LEAD-DIRECTORY-03_ACCEPTANCE_REPORT.md](<lead-collection/VN-LEAD-DIRECTORY-03_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| VN-LEAD-COVERAGE-02 | lead-collection | r42 增量入库通过 · 扫描页未覆盖 | [VN-LEAD-COVERAGE-02_ACCEPTANCE_REPORT.md](<lead-collection/VN-LEAD-COVERAGE-02_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| GLOBAL-LEAD-COVERAGE-03 | lead-collection | 两国增量通过 · 部分外站受限 | [GLOBAL-LEAD-COVERAGE-03_ACCEPTANCE_REPORT.md](<lead-collection/GLOBAL-LEAD-COVERAGE-03_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| MY-LEAD-COVERAGE-02 | lead-collection | 真实入库通过 · MyHIJAU 补查部分受限 | [MY-LEAD-COVERAGE-02_ACCEPTANCE_REPORT.md](<lead-collection/MY-LEAD-COVERAGE-02_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| MY-LEAD-CIDB-01 | lead-collection | 名录通过 · 在线查询受限 | [MY-LEAD-CIDB-01_ACCEPTANCE_REPORT.md](<lead-collection/MY-LEAD-CIDB-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-MAP-01 | lead-collection | 部分完成 · 四国地图可用，定位覆盖仍有缺口 | [LEAD-MAP-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-MAP-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-MAP-02 | lead-collection | 部分完成 · 单家导航与区域查看，三家服务验证有条件限制 | [LEAD-MAP-02_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-MAP-02_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-MAP-03 | lead-collection | 通过 · 本机路线与道路级匹配流程，覆盖未满 | [LEAD-MAP-03_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-MAP-03_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-MAP-04 | lead-collection | 通过 · Windows r69 正常地图与隔离库人工纠正实测 | [LEAD-MAP-04_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-MAP-04_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-MAP-05 | lead-collection | 部分通过 · 路线与双码、Google Maps 手机实测通过，电脑定位超时 | [LEAD-MAP-05_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-MAP-05_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| MY-LEAD-MYHIJAU-02 | lead-collection | 通过 · MY 首批手动采集 | [MY-LEAD-MYHIJAU-02_ACCEPTANCE_REPORT.md](<lead-collection/MY-LEAD-MYHIJAU-02_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CRM-01 | crm | 隔离功能通过 · 全仓登记仍有差异 | [CRM-01_ACCEPTANCE_REPORT.md](<crm/CRM-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CRM-02 | crm | Windows 原生隔离业务验收通过 · 真实四地使用待授权 | [CRM-02_ACCEPTANCE_REPORT.md](<crm/CRM-02_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CRM-02-LIVE | crm | Windows 正常工作区启用及只读验收通过 · 首笔真实写入待验证 | [CRM-02-LIVE_ACCEPTANCE_REPORT.md](<crm/CRM-02-LIVE_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CRM-03 | crm | Windows 原生隔离通过 · 正常 r76 只读 · 未真实转客 | [CRM-03_ACCEPTANCE_REPORT.md](<crm/CRM-03_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CRM-03.1 | crm | 本机保护与 Windows 原生隔离验收通过 · 未迁移或切换 | [CRM-03.1_ACCEPTANCE_REPORT.md](<crm/CRM-03.1_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| CRM-03.1-LIVE | crm | Windows r77 正常工作区已启用 · 真实迁移 542 家 · 未新增真实客户 | [CRM-03.1-LIVE_ACCEPTANCE_REPORT.md](<crm/CRM-03.1-LIVE_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-REFRESH-01 | lead-collection | r78 检查 413 家 · 联网匹配 384 家 · 湛江写入 78 家 · 山罗省 500 | [LEAD-REFRESH-01_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-REFRESH-01_ACCEPTANCE_REPORT.md>) | 唯一正文 |
| LEAD-REFRESH-01.1 | lead-collection | 01.1-LIVE 补跑未写回 · 01.2 可靠性修复与 r86 启用通过 · 三笔待核对 · 78 家已更新 | [LEAD-REFRESH-01.1_ACCEPTANCE_REPORT.md](<lead-collection/LEAD-REFRESH-01.1_ACCEPTANCE_REPORT.md>) | 唯一正文 |

## 任务报告与配套资料

此表包括实施、测试、安全、计划、调查、审查和交付资料；不增加独立验收任务或PASS。原有正式结论仍以上表及原文为准。

| 任务/来源 | 类别 | 文档角色 | 归档路径 |
| --- | --- | --- | --- |
| 未编号（DEFERRED_ISSUES_REGISTER） | platform | 任务报告/计划/配套资料（不新增验收通过） | [DEFERRED_ISSUES_REGISTER.md](<platform/DEFERRED_ISSUES_REGISTER.md>) |
| 未编号（DESKTOP_SHELL_READINESS） | platform | 任务报告/计划/配套资料（不新增验收通过） | [DESKTOP_SHELL_READINESS.md](<platform/DESKTOP_SHELL_READINESS.md>) |
| 未编号（DEVELOPMENT_SEQUENCE_AND_NEXT_TASK） | platform | 任务报告/计划/配套资料（不新增验收通过） | [DEVELOPMENT_SEQUENCE_AND_NEXT_TASK.md](<platform/DEVELOPMENT_SEQUENCE_AND_NEXT_TASK.md>) |
| 未编号（LEAD_MVP_DELIVERY_PLAN） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [LEAD_MVP_DELIVERY_PLAN.md](<lead-collection/LEAD_MVP_DELIVERY_PLAN.md>) |
| 未编号（LEAD_MVP_GAP_ANALYSIS） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [LEAD_MVP_GAP_ANALYSIS.md](<lead-collection/LEAD_MVP_GAP_ANALYSIS.md>) |
| M1.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_1_LOCAL_POWERSHELL_GUIDE.md](<lead-collection/M1_1_LOCAL_POWERSHELL_GUIDE.md>) |
| M1.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_1_SOURCE_READINESS_REPORT.md](<lead-collection/M1_1_SOURCE_READINESS_REPORT.md>) |
| M1.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_1_TRIAL_EXECUTION_PLAN.md](<lead-collection/M1_1_TRIAL_EXECUTION_PLAN.md>) |
| M1.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_2_MINIMAL_OUTPUT_PROTOCOL.md](<lead-collection/M1_2_MINIMAL_OUTPUT_PROTOCOL.md>) |
| M1.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_2_NEXT_ACTION.md](<lead-collection/M1_2_NEXT_ACTION.md>) |
| M1.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_2_SOURCE_ADMISSION_REPORT.md](<lead-collection/M1_2_SOURCE_ADMISSION_REPORT.md>) |
| M1.3.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_1_IMPLEMENTATION_REPORT.md](<lead-collection/M1_3_1_IMPLEMENTATION_REPORT.md>) |
| M1.3.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_1_LIVE_READINESS.md](<lead-collection/M1_3_1_LIVE_READINESS.md>) |
| M1.3.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_1_LOCAL_POWERSHELL_GUIDE.md](<lead-collection/M1_3_1_LOCAL_POWERSHELL_GUIDE.md>) |
| M1.3.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_1_TRANSPORT_BUDGET_REPORT.md](<lead-collection/M1_3_1_TRANSPORT_BUDGET_REPORT.md>) |
| M1.3.2.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_1_AUTHORIZATION_DRAFT.md](<lead-collection/M1_3_2_1_AUTHORIZATION_DRAFT.md>) |
| M1.3.2.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_1_IMPLEMENTATION_REPORT.md](<lead-collection/M1_3_2_1_IMPLEMENTATION_REPORT.md>) |
| M1.3.2.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_1_LOCAL_POWERSHELL_GUIDE.md](<lead-collection/M1_3_2_1_LOCAL_POWERSHELL_GUIDE.md>) |
| M1.3.2.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_1_NEXT_DECISION.md](<lead-collection/M1_3_2_1_NEXT_DECISION.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_ASSET_LOCATION_RESOLUTION.md](<lead-collection/M1_3_2_ASSET_LOCATION_RESOLUTION.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_ASSET_SELECTION_REPORT.md](<lead-collection/M1_3_2_ASSET_SELECTION_REPORT.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_AUTHORIZATION_COMPLETION_GUIDE.md](<lead-collection/M1_3_2_AUTHORIZATION_COMPLETION_GUIDE.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_AUTHORIZATION_FINAL_CHECK.md](<lead-collection/M1_3_2_AUTHORIZATION_FINAL_CHECK.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_AUTHORIZATION_PACKAGE.md](<lead-collection/M1_3_2_AUTHORIZATION_PACKAGE.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_AUTHORIZATION_REVIEW.md](<lead-collection/M1_3_2_AUTHORIZATION_REVIEW.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_DISCOVERY_REVIEW.md](<lead-collection/M1_3_2_DISCOVERY_REVIEW.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_GEO_ASSET_LOCATION_DECISION.md](<lead-collection/M1_3_2_GEO_ASSET_LOCATION_DECISION.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_IMPLEMENTATION_REPORT.md](<lead-collection/M1_3_2_IMPLEMENTATION_REPORT.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_LICENSE_REVIEW.md](<lead-collection/M1_3_2_LICENSE_REVIEW.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_LIVE_AUTHORIZATION_HANDOFF.md](<lead-collection/M1_3_2_LIVE_AUTHORIZATION_HANDOFF.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_LOCAL_POWERSHELL_GUIDE.md](<lead-collection/M1_3_2_LOCAL_POWERSHELL_GUIDE.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_METADATA_SAFETY_REPORT.md](<lead-collection/M1_3_2_METADATA_SAFETY_REPORT.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_STAC_STRUCTURE_ANALYSIS.md](<lead-collection/M1_3_2_STAC_STRUCTURE_ANALYSIS.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_SUPPLEMENTAL_AUTHORIZATION_PLAN.md](<lead-collection/M1_3_2_SUPPLEMENTAL_AUTHORIZATION_PLAN.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_SUPPLEMENTAL_EVIDENCE_REVIEW.md](<lead-collection/M1_3_2_SUPPLEMENTAL_EVIDENCE_REVIEW.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_SUPPLEMENTAL_IMPLEMENTATION_REPORT.md](<lead-collection/M1_3_2_SUPPLEMENTAL_IMPLEMENTATION_REPORT.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_SUPPLEMENTAL_POWERSHELL_GUIDE.md](<lead-collection/M1_3_2_SUPPLEMENTAL_POWERSHELL_GUIDE.md>) |
| M1.3.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_2_TECHNICAL_ADMISSION_READINESS.md](<lead-collection/M1_3_2_TECHNICAL_ADMISSION_READINESS.md>) |
| M1.3 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_IMPLEMENTATION_REPORT.md](<lead-collection/M1_3_IMPLEMENTATION_REPORT.md>) |
| M1.3 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_INTEGRATION_REPORT.md](<lead-collection/M1_3_INTEGRATION_REPORT.md>) |
| M1.3 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_LIVE_TRIAL_PLAN.md](<lead-collection/M1_3_LIVE_TRIAL_PLAN.md>) |
| M1.3 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_3_SOURCE_DECISION.md](<lead-collection/M1_3_SOURCE_DECISION.md>) |
| M1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_IMPLEMENTATION_REPORT.md](<lead-collection/M1_IMPLEMENTATION_REPORT.md>) |
| M1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [M1_SG_SOURCE_TRIAL_PLAN.md](<lead-collection/M1_SG_SOURCE_TRIAL_PLAN.md>) |
| M2.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M2_1_IMPLEMENTATION_REPORT.md](<platform/M2_1_IMPLEMENTATION_REPORT.md>) |
| M2.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M2_1_LIVE_READINESS.md](<platform/M2_1_LIVE_READINESS.md>) |
| M2 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M2_IMPLEMENTATION_REPORT.md](<platform/M2_IMPLEMENTATION_REPORT.md>) |
| M2 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M2_M3_INTEGRATION_GUIDE.md](<platform/M2_M3_INTEGRATION_GUIDE.md>) |
| M3.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_1_IMPLEMENTATION_REPORT.md](<platform/M3_1_IMPLEMENTATION_REPORT.md>) |
| M3.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_1_M4_READINESS.md](<platform/M3_1_M4_READINESS.md>) |
| M3.2 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_2_IDENTITY_DECISION.md](<platform/M3_2_IDENTITY_DECISION.md>) |
| M3.2 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_2_IMPLEMENTATION_REPORT.md](<platform/M3_2_IMPLEMENTATION_REPORT.md>) |
| M3.2 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_2_M4_HANDOFF.md](<platform/M3_2_M4_HANDOFF.md>) |
| M3.3.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_1_ENVIRONMENT_READINESS.md](<platform/M3_3_1_ENVIRONMENT_READINESS.md>) |
| M3.3.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_1_LIVE_TRIAL_PLAN.md](<platform/M3_3_1_LIVE_TRIAL_PLAN.md>) |
| M3.3.1 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_1_WECOM_CONFIG_CHECKLIST.md](<platform/M3_3_1_WECOM_CONFIG_CHECKLIST.md>) |
| M3.3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_IMPLEMENTATION_REPORT.md](<platform/M3_3_IMPLEMENTATION_REPORT.md>) |
| M3.3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_LIVE_LOGIN_READINESS.md](<platform/M3_3_LIVE_LOGIN_READINESS.md>) |
| M3.3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_OFFICIAL_PROTOCOL_REPORT.md](<platform/M3_3_OFFICIAL_PROTOCOL_REPORT.md>) |
| M3.3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_3_WECOM_SETUP_GUIDE.md](<platform/M3_3_WECOM_SETUP_GUIDE.md>) |
| M3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_DESKTOP_HANDOFF.md](<platform/M3_DESKTOP_HANDOFF.md>) |
| M3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_IMPLEMENTATION_REPORT.md](<platform/M3_IMPLEMENTATION_REPORT.md>) |
| M3 | platform | 任务报告/计划/配套资料（不新增验收通过） | [M3_SECURITY_REPORT.md](<platform/M3_SECURITY_REPORT.md>) |
| M4-Lite | platform | 任务报告/计划/配套资料（不新增验收通过） | [M4_LITE_ACCEPTANCE_PLAN.md](<platform/M4_LITE_ACCEPTANCE_PLAN.md>) |
| TASK2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK2_DIAGNOSTIC.md](<lead-collection/TASK2_DIAGNOSTIC.md>) |
| TASK2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK2_QUALITY_REPORT.md](<lead-collection/TASK2_QUALITY_REPORT.md>) |
| TASK3 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK3_LICENSE_REVIEW.md](<lead-collection/TASK3_LICENSE_REVIEW.md>) |
| TASK5.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_1_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_1_DATA_QUALITY_REPORT.md>) |
| TASK5.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_1_PROVIDER_COMPARISON.md](<lead-collection/TASK5_1_PROVIDER_COMPARISON.md>) |
| TASK5.2.10 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_10_NETWORK_DIAGNOSTIC_REPORT.md](<lead-collection/TASK5_2_10_NETWORK_DIAGNOSTIC_REPORT.md>) |
| TASK5.2.12 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_12_EXECUTION_PLAN.md](<lead-collection/TASK5_2_12_EXECUTION_PLAN.md>) |
| TASK5.2.12 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_12_FINAL_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_12_FINAL_DATA_QUALITY_REPORT.md>) |
| TASK5.2.12 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_12_LOCAL_POWERSHELL_GUIDE.md](<lead-collection/TASK5_2_12_LOCAL_POWERSHELL_GUIDE.md>) |
| TASK5.2.12 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_12_NEXT_STAGE_RECOMMENDATIONS.md](<lead-collection/TASK5_2_12_NEXT_STAGE_RECOMMENDATIONS.md>) |
| TASK5.2.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_1_DIAGNOSTIC_REPORT.md](<lead-collection/TASK5_2_1_DIAGNOSTIC_REPORT.md>) |
| TASK5.2.3 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_3_DATA_ACCESS_REPORT.md](<lead-collection/TASK5_2_3_DATA_ACCESS_REPORT.md>) |
| TASK5.2.4 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_4_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_4_DATA_QUALITY_REPORT.md>) |
| TASK5.2.5 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_5_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_5_DATA_QUALITY_REPORT.md>) |
| TASK5.2.5 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_5_EXPANSION_PLAN.md](<lead-collection/TASK5_2_5_EXPANSION_PLAN.md>) |
| TASK5.2.6 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_6_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_6_DATA_QUALITY_REPORT.md>) |
| TASK5.2.7 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_7_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_7_DATA_QUALITY_REPORT.md>) |
| TASK5.2.7 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_7_EXPANSION_PLAN.md](<lead-collection/TASK5_2_7_EXPANSION_PLAN.md>) |
| TASK5.2.8 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_8_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_8_DATA_QUALITY_REPORT.md>) |
| TASK5.2.8 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_8_EXECUTION_SUMMARY.md](<lead-collection/TASK5_2_8_EXECUTION_SUMMARY.md>) |
| TASK5.2.9 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_9_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_9_DATA_QUALITY_REPORT.md>) |
| TASK5.2.9 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_9_EXECUTION_SUMMARY.md](<lead-collection/TASK5_2_9_EXECUTION_SUMMARY.md>) |
| TASK5.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_ACRA_DATA_QUALITY_REPORT.md](<lead-collection/TASK5_2_ACRA_DATA_QUALITY_REPORT.md>) |
| TASK5.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_SSIC_MAPPING_REPORT.md](<lead-collection/TASK5_2_SSIC_MAPPING_REPORT.md>) |
| 未编号（2026-10-21-baseline） | platform | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-21-baseline.md](<platform/architecture-history/2026-10-21-baseline.md>) |
| 未编号（validation-report） | platform | 任务报告/计划/配套资料（不新增验收通过） | [validation-report.md](<platform/architecture-history/validation-report.md>) |
| D10.REAL.TRIAL.RESULT | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D10_REAL_TRIAL_RESULT.md](<d-series/D10_REAL_TRIAL_RESULT.md>) |
| D1.3.API.COVERAGE | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_3_API_COVERAGE.md](<d-series/D1_3_API_COVERAGE.md>) |
| D1.3 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_3_IMPLEMENTATION.md](<d-series/D1_3_IMPLEMENTATION.md>) |
| D1.3.READINESS | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_3_READINESS.md](<d-series/D1_3_READINESS.md>) |
| D1.4-A.API.COVERAGE | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4A_API_COVERAGE.md](<d-series/D1_4A_API_COVERAGE.md>) |
| D1.4-A | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4A_IMPLEMENTATION.md](<d-series/D1_4A_IMPLEMENTATION.md>) |
| D1.4-B.API.COVERAGE | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4B_API_COVERAGE.md](<d-series/D1_4B_API_COVERAGE.md>) |
| D1.4-B | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4B_IMPLEMENTATION.md](<d-series/D1_4B_IMPLEMENTATION.md>) |
| D1.4-B.READINESS | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4B_READINESS.md](<d-series/D1_4B_READINESS.md>) |
| D1.4-C1.API.COVERAGE | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4C1_API_COVERAGE.md](<d-series/D1_4C1_API_COVERAGE.md>) |
| D1.4-C1 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4C1_IMPLEMENTATION.md](<d-series/D1_4C1_IMPLEMENTATION.md>) |
| D1.4-C.READINESS | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4C_READINESS.md](<d-series/D1_4C_READINESS.md>) |
| D1.4.READINESS | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_4_READINESS.md](<d-series/D1_4_READINESS.md>) |
| D1.5.OPEN.ISSUES | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D1_5_OPEN_ISSUES.md](<d-series/D1_5_OPEN_ISSUES.md>) |
| D2.OPEN.ISSUES | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D2_OPEN_ISSUES.md](<d-series/D2_OPEN_ISSUES.md>) |
| D3.OPEN.ISSUES | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D3_OPEN_ISSUES.md](<d-series/D3_OPEN_ISSUES.md>) |
| 未编号（IMPLEMENTATION） | d-series | 任务报告/计划/配套资料（不新增验收通过） | [IMPLEMENTATION.md](<d-series/IMPLEMENTATION.md>) |
| 未编号（VISUAL_CHECKS） | d-series | 任务报告/计划/配套资料（不新增验收通过） | [VISUAL_CHECKS.md](<d-series/VISUAL_CHECKS.md>) |
| 未编号（domain-report） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [domain-report.md](<lead-collection/acra_csv/domain-report.md>) |
| D19 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [file-confirm-report.md](<d-series/d19/file-confirm-report.md>) |
| D19 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [review.md](<d-series/d19/review.md>) |
| D21 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [review.md](<d-series/d21/review.md>) |
| TASK5.1 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_1_OPERATIONS.md](<lead-collection/TASK5_1_OPERATIONS.md>) |
| TASK5.2.11 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_11_LOCAL_POWERSHELL_GUIDE.md](<lead-collection/TASK5_2_11_LOCAL_POWERSHELL_GUIDE.md>) |
| TASK5.2 | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [TASK5_2_OPERATIONS.md](<lead-collection/TASK5_2_OPERATIONS.md>) |
| 未编号（PLAN） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<lead-collection/acra_csv/PLAN.md>) |
| 未编号（AUDIT） | platform | 任务报告/计划/配套资料（不新增验收通过） | [AUDIT.md](<platform/architecture/AUDIT.md>) |
| 未编号（EVOLUTION_PLAN） | platform | 任务报告/计划/配套资料（不新增验收通过） | [EVOLUTION_PLAN.md](<platform/architecture/EVOLUTION_PLAN.md>) |
| 未编号（VALIDATION） | platform | 任务报告/计划/配套资料（不新增验收通过） | [VALIDATION.md](<platform/architecture/VALIDATION.md>) |
| 未编号（API_MAP） | platform | 动态派生MD（只由原生成器更新） | [API_MAP.md](<platform/generated/API_MAP.md>) |
| 未编号（BACKEND_UI_GAPS） | platform | 动态派生MD（只由原生成器更新） | [BACKEND_UI_GAPS.md](<platform/generated/BACKEND_UI_GAPS.md>) |
| 未编号（CLI_MAP） | platform | 动态派生MD（只由原生成器更新） | [CLI_MAP.md](<platform/generated/CLI_MAP.md>) |
| 未编号（FEATURE_MATRIX） | platform | 动态派生MD（只由原生成器更新） | [FEATURE_MATRIX.md](<platform/generated/FEATURE_MATRIX.md>) |
| 未编号（PLAN） | platform | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<platform/coverage/PLAN.md>) |
| 未编号（PRIORITIES） | platform | 动态派生MD（只由原生成器更新） | [PRIORITIES.md](<platform/generated/PRIORITIES.md>) |
| 未编号（REQUIREMENTS_INDEX） | platform | 动态派生MD（只由原生成器更新） | [REQUIREMENTS_INDEX.md](<platform/generated/REQUIREMENTS_INDEX.md>) |
| 未编号（REQUIREMENT_GAPS） | platform | 动态派生MD（只由原生成器更新） | [REQUIREMENT_GAPS.md](<platform/generated/REQUIREMENT_GAPS.md>) |
| 未编号（UI_UNWIRED） | platform | 动态派生MD（只由原生成器更新） | [UI_UNWIRED.md](<platform/generated/UI_UNWIRED.md>) |
| D23 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D24_D29_PLAN.md](<d-series/d23/D24_D29_PLAN.md>) |
| D23 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [SOURCES.md](<d-series/d23/SOURCES.md>) |
| D10 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d10/PLAN.md>) |
| D10 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [SOURCE_LICENSE_REVIEW.md](<d-series/d10/SOURCE_LICENSE_REVIEW.md>) |
| D11 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d11/PLAN.md>) |
| D12 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [ACRA_RECEPTION.md](<d-series/d12/ACRA_RECEPTION.md>) |
| D12 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d12/PLAN.md>) |
| D13 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d13/PLAN.md>) |
| D13 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [SOURCE_REVIEW.md](<d-series/d13/SOURCE_REVIEW.md>) |
| D14 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d14/PLAN.md>) |
| D15 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [IMPLEMENTATION_PLAN.md](<d-series/d15/IMPLEMENTATION_PLAN.md>) |
| D16 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d16/PLAN.md>) |
| D18 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d18/PLAN.md>) |
| D19 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d19/PLAN.md>) |
| D21 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [SINGLE_OWNER_GOVERNANCE_PROPOSAL.md](<d-series/d21/SINGLE_OWNER_GOVERNANCE_PROPOSAL.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.2_DATA_MODEL.md](<d-series/d26/D26.2_DATA_MODEL.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.3_LEDGER_SCHEMA.md](<d-series/d26/D26.3_LEDGER_SCHEMA.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.4_EXECUTION_FENCE_ARCHITECTURE.md](<d-series/d26/D26.4_EXECUTION_FENCE_ARCHITECTURE.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.4_LEGACY_USAGE_RECONCILIATION.md](<d-series/d26/D26.4_LEGACY_USAGE_RECONCILIATION.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.5_CARRYOVER_DISPOSITION.md](<d-series/d26/D26.5_CARRYOVER_DISPOSITION.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.6.3.1_FAILURE_POINT_MATRIX.md](<d-series/d26/D26.6.3.1_FAILURE_POINT_MATRIX.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.6.3.1_IMPLEMENTATION_DESIGN.md](<d-series/d26/D26.6.3.1_IMPLEMENTATION_DESIGN.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.6.3.3_FAILURE_RECOVERY_MATRIX.md](<d-series/d26/D26.6.3.3_FAILURE_RECOVERY_MATRIX.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.6_ACCEPTANCE_MATRIX.md](<d-series/d26/D26.6_ACCEPTANCE_MATRIX.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26.6_IMPLEMENTATION_PLAN.md](<d-series/d26/D26.6_IMPLEMENTATION_PLAN.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26_AUTHORIZATION_ARCHITECTURE.md](<d-series/d26/D26_AUTHORIZATION_ARCHITECTURE.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26_IMPLEMENTATION_PLAN.md](<d-series/d26/D26_IMPLEMENTATION_PLAN.md>) |
| D26 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D26_RISK_REGISTER.md](<d-series/d26/D26_RISK_REGISTER.md>) |
| D6 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [D6_PLAN.md](<d-series/d6/D6_PLAN.md>) |
| D7 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d7/PLAN.md>) |
| D8 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d8/PLAN.md>) |
| D9 | d-series | 任务报告/计划/配套资料（不新增验收通过） | [PLAN.md](<d-series/d9/PLAN.md>) |
| 未编号（BUSINESS_FEATURE_GAP_MATRIX） | platform | 任务报告/计划/配套资料（不新增验收通过） | [BUSINESS_FEATURE_GAP_MATRIX.md](<platform/desktop/BUSINESS_FEATURE_GAP_MATRIX.md>) |
| D1.DELIVERY.PLAN | platform | 任务报告/计划/配套资料（不新增验收通过） | [D1_DELIVERY_PLAN.md](<platform/desktop/D1_DELIVERY_PLAN.md>) |
| 未编号（DESKTOP_BACKEND_INTEGRATION） | platform | 任务报告/计划/配套资料（不新增验收通过） | [DESKTOP_BACKEND_INTEGRATION.md](<platform/desktop/DESKTOP_BACKEND_INTEGRATION.md>) |
| 未编号（UI_PARITY_PLAN） | platform | 任务报告/计划/配套资料（不新增验收通过） | [UI_PARITY_PLAN.md](<platform/desktop/UI_PARITY_PLAN.md>) |
| 未编号（WORKBUDDY_ARCHITECTURE_AUDIT） | platform | 任务报告/计划/配套资料（不新增验收通过） | [WORKBUDDY_ARCHITECTURE_AUDIT.md](<platform/desktop/WORKBUDDY_ARCHITECTURE_AUDIT.md>) |
| 未编号（WORKBUDDY_PAGE_INTERACTION_INVENTORY） | platform | 任务报告/计划/配套资料（不新增验收通过） | [WORKBUDDY_PAGE_INTERACTION_INVENTORY.md](<platform/desktop/WORKBUDDY_PAGE_INTERACTION_INVENTORY.md>) |
| 未编号（2026-10-16-m1-3-1-controlled-overture） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-16-m1-3-1-controlled-overture.md](<lead-collection/plans/2026-10-16-m1-3-1-controlled-overture.md>) |
| 未编号（2026-10-16-m1-3-integration） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-16-m1-3-integration.md](<lead-collection/plans/2026-10-16-m1-3-integration.md>) |
| 未编号（task5-search-planning） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [task5-search-planning.md](<lead-collection/plans/task5-search-planning.md>) |
| 未编号（task5_1-provider-reliability） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [task5_1-provider-reliability.md](<lead-collection/plans/task5_1-provider-reliability.md>) |
| 未编号（2026-10-09-multi-source） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-09-multi-source.md](<lead-collection/plans/2026-10-09-multi-source.md>) |
| 未编号（2026-10-10-google-real-validation） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-10-google-real-validation.md](<lead-collection/plans/2026-10-10-google-real-validation.md>) |
| 未编号（2026-10-12-acra-enterprise-integration） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-12-acra-enterprise-integration.md](<lead-collection/plans/2026-10-12-acra-enterprise-integration.md>) |
| 未编号（2026-10-12-company-enrichment） | lead-collection | 任务报告/计划/配套资料（不新增验收通过） | [2026-10-12-company-enrichment.md](<lead-collection/plans/2026-10-12-company-enrichment.md>) |
| OSS-01.2-R2 | oss | implementation | [OSS-01.2-R2_IMPLEMENTATION_REPORT.md](<oss/OSS-01.2-R2_IMPLEMENTATION_REPORT.md>) |
| OSS-01.2-R2 | oss | test | [OSS-01.2-R2_TEST_REPORT.md](<oss/OSS-01.2-R2_TEST_REPORT.md>) |
| OSS-01.2-R2 | oss | security | [OSS-01.2-R2_SECURITY_SUPPLY_CHAIN_REPORT.md](<oss/OSS-01.2-R2_SECURITY_SUPPLY_CHAIN_REPORT.md>) |
| OSS-01.2-R2 | oss | decision | [OSS-01.2-R2_COMPATIBILITY_DECISION.md](<oss/OSS-01.2-R2_COMPATIBILITY_DECISION.md>) |
| OSS-01.2-R2 | oss | sbom | [OSS-01.2-R2_SBOM.cdx.json](<oss/OSS-01.2-R2_SBOM.cdx.json>) |
| OSS-01.2-R3-00 | oss | gap_matrix | [OSS-01.2-R3_GAP_MATRIX.md](<oss/OSS-01.2-R3_GAP_MATRIX.md>) |
| OSS-01.2-R3-04 | oss | implementation_plan | [OSS-01.2-R3-04_IMPLEMENTATION_PLAN.md](<oss/OSS-01.2-R3-04_IMPLEMENTATION_PLAN.md>) |
| OSS-01.2-R3-04-01 | oss | font_rights_audit | [OSS-01.2-R3-04_FONT_RIGHTS_REPORT.md](<oss/OSS-01.2-R3-04_FONT_RIGHTS_REPORT.md>) |
| OSS-STRATEGY-01 | oss | active_reuse_policy | [OSS_OPEN_SOURCE_REUSE_POLICY.md](<oss/OSS_OPEN_SOURCE_REUSE_POLICY.md>) |
| OSS-STRATEGY-01 | oss | active_overall_plan | [OSS-01_IMPLEMENTATION_PLAN.md](<oss/OSS-01_IMPLEMENTATION_PLAN.md>) |
| OSS-STRATEGY-01 | oss | active_forward_replan | [OSS-01.2-R3-04_INTERNAL_USE_REPLAN.md](<oss/OSS-01.2-R3-04_INTERNAL_USE_REPLAN.md>) |
| LEAD-REAL-INGRESS-AUDIT-01 | lead-collection | audit_followup_roadmap | [LEAD-REAL-INGRESS-AUDIT-01_IMPLEMENTATION_ROADMAP.md](<lead-collection/LEAD-REAL-INGRESS-AUDIT-01_IMPLEMENTATION_ROADMAP.md>) |
| D22-03 | d-series | planning / not executed | [D22-03_EXACT_REBIND_PLAN.md](<d-series/D22-03_EXACT_REBIND_PLAN.md>) |
| D22-03 | d-series | planning / not executed | [D22-03_TRUSTED_RUNTIME_PLAN.md](<d-series/D22-03_TRUSTED_RUNTIME_PLAN.md>) |
| D22-03 | d-series | planning / not executed | [D22-03_STARTUP_WRITE_SCOPE.md](<d-series/D22-03_STARTUP_WRITE_SCOPE.md>) |
| D22-BUILD-UNBLOCK | d-series | Medium native build recovery plan; no build acceptance | [D22_MEDIUM_BUILD_RECOVERY_PLAN.md](<d-series/D22_MEDIUM_BUILD_RECOVERY_PLAN.md>) |
| CRM-00 | crm | 客户管理核查、规划与已确认首版范围 | [CRM-00.md](<crm/plans/CRM-00.md>) |

## 清单与维护

- [完整新旧路径／摘要映射](platform/evidence/doc_archive_01/path-mapping.csv)（每个文件一行，含配套报告及 SBOM）。
- [复制阶段历史记录](platform/evidence/doc_archive_01/archive-ledger.json)（是迁移前观察，不表示旧物理路径仍然存在）。
- [已批准唯一正文迁移](platform/evidence/doc_archive_01/relocation-ledger.json)及[当前保护核验](platform/evidence/doc_archive_01/relocation-integrity.json)（原始摘要、引用与URL逆补丁；不提供业务权限）。
- [全部 Markdown 盘点](platform/evidence/doc_archive_01/markdown-inventory.json)（包括排除的依赖、缓存和证据快照）。
- [历史待补档清单](platform/evidence/doc_archive_01/missing-sources.json)；MISSING_SOURCE 不等于已归档完成。
- [本次归档验收](platform/DOC-ARCHIVE-01_ACCEPTANCE_REPORT.md)。

OSS-01.2 保持部分通过；OSS-01.2-R1 保持部分通过，安全 FAIL、原生供应链 BLOCKED。D26.6.2 原 FAIL 与后续重新技术验收同时保留。
