# 架构决策记录索引

创建日期：2026-10-14。正式批准日期：2026-10-14。六项核心原则现为**Accepted**，归入 [Architecture Baseline v1.0](../ARCHITECTURE_BASELINE.md)。批准依据：公司软件负责人已明确确认六项核心架构原则；批准来源为本会话正式批准任务。

## 当前决策状态

| ADR | 决策 | 状态 | 创建日期 | 正式批准日期 |
|---|---|---|---|---|
| [ADR-0001](0001-single-company-modular-backend.md) | 单租户公司共享模块化后台 | Accepted | 2026-10-14 | 2026-10-14 |
| [ADR-0002](0002-desktop-and-shared-api.md) | 统一桌面客户端访问公司共享API | Accepted | 2026-10-14 | 2026-10-14 |
| [ADR-0003](0003-worker-and-controlled-execution.md) | 独立Worker与持久化受控执行 | Accepted | 2026-10-14 | 2026-10-14 |
| [ADR-0004](0004-country-router-and-provider-contract.md) | Country Source Router与受信Provider插件 | Accepted | 2026-10-14 | 2026-10-14 |
| [ADR-0005](0005-enterprise-master-and-rights.md) | 统一企业主数据和字段证据治理 | Accepted | 2026-10-14 | 2026-10-14 |
| [ADR-0006](0006-storage-and-deployment-evolution.md) | 保留SQLite并受控演进共享PostgreSQL | Accepted | 2026-10-14 | 2026-10-14 |
| [ADR-0007](0007-acra-c-observed-content-binding.md) | ACRA C 分片双阶段观测与内容快照绑定 | Accepted | 2026-11-26 | 2026-11-26 |
| [ADR-0008](0008-acra-collection-observed-binding.md) | ACRA 集合 2 的分片观测及受限批量执行 | Accepted | 2026-11-28 | 2026-11-28 |

ADR-0007 是在 Architecture Baseline v1.0 批准记录之后单独接受的 ACRA C 决策。采集执行授权仍独立。

**Accepted Architecture Principles**仅表示六项核心架构原则正式接受；**Undecided Implementation Decisions**包括部署/服务器OS/服务商、最终客户端框架、PostgreSQL迁移时间、常设授权参数/调度启用、质量权重、未验证来源合同及业务模块开发顺序。原具体设计参考、方法签名和配置示例不自动成为最终选型或实施授权。各ADR均另列批准范围与未决事项。

## 历史修订记录

2026-12-12 实施补充 · DEV-AUTHORIZATION-SIMPLIFICATION-01-IMPLEMENT 落实 ADR-0003 的有界常设委派，并复用 ADR-0009 的修订与审计模式。首批新增 BBBike 新加坡，单次授权仍可独立存在。原 ACRA 范围、旧批准和历史额度不变。独立任务按产品冲突、共享限额和运行并发判断，UNKNOWN 继续计量。 [契约 §5.2](../CONTRACTS.md#52-开发常设策略与缓存)

### 正式批准前：审阅修订（2026-10-14）

本次修订保留六项ADR编号、决策背景和替代方案；新增常设授权、多来源质量规划及独立业务模块边界，均仍为Proposed。没有创建真实执行授权或启动实施。

### 正式批准（2026-10-14）

ADR-0001–0006从Proposed变为Accepted，创建日期、背景、决策正文、替代方案及影响说明保留。增加批准日期、依据、范围/未决事项与修订记录；没有签发执行授权、启动实施或发布软件。

## 后续治理

[ADR-0009](0009-acra-standing-execution.md) 记录 OSS-01.5.4 已批准的 ACRA 常设执行、调度及定向异常处置边界。

一般基线内业务任务不必重新批准整个架构。重大变更先作影响评估，新增ADR或记录Supersedes关系；经批准后旧ADR可标Superseded并指向替代记录，正文与历史不可直接覆盖。详细触发条件和基线版本规则见 [基线](../ARCHITECTURE_BASELINE.md)。

返回 [设计报告](../README.md)；[正式批准验收](../../acceptance/platform/ARCHITECTURE_ACCEPTANCE_REPORT.md)。

## 2026-10-24 决策澄清：日常采集与开发试运行

负责人新增的[长期运行产品要求](../../product/LEAD_COLLECTION_DAILY_OPERATIONS.md)落实ADR-0003已接受的Standing Execution Authorization，并沿用现有模块化API、来源许可、统一存储/审计及独立Worker。管理员集中批准范围，获授权员工范围内常规执行不需逐次负责人批准；单次GET批准仅为开发试运行。

这是基线内产品细化及待开发安排，不新增或替换六项Accepted ADR，不更改其正文、批准日期或基线哈希，不签发常设/生产授权。D16现有精确请求、独立联网、封存和Worker审批仍有效；来源稳定后的集中业务阶段才实现并统一验收日常采集控制，正式身份与未来部署保持原边界。
