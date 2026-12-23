# 正式 Markdown 验收报告与唯一正文归档规范

本目录是绿磐科技软件任务报告及配套资料的统一归档位置（含正式验收）。[INDEX.md](INDEX.md) 按任务检索，[catalog.json](catalog.json) 是索引维护源。实施、测试、安全、审计、任务计划、调查和交付资料也在本目录分类保存，不以文件名是否含REPORT／ACCEPTANCE判断。每份报告只保留一个实际正文文件，不在旧目录和新目录长期保留重复副本；聊天不能代替工作区内的报告。

## 分类与命名

仅在用户要求正式报告或达到项目正式验收节点时，自动识别分类，保存为 `docs/acceptance/<分类>/{TASK_ID}_ACCEPTANCE_REPORT.md`。先按正式任务系列分类，再按业务模块分类；同一任务只选一类、复用已有目录。历史任务编号及文件名保留，未编号历史报告不补造编号。

| 分类 | 适用任务 | 当前情况 |
| --- | --- | --- |
| `oss/` | OSS系列开源选型、原型、替代验收 | 已使用 |
| `d-series/` | D1—D26及子任务，系列优先于具体业务模块 | 已使用 |
| `lead-collection/` | 非D／OSS系列的独立线索采集任务 | 已使用 |
| `platform/` | 桌面、身份权限、Worker基础设施、文档管理 | 已使用 |
| `crm/` | 独立CRM任务 | 有实际报告才创建 |
| `materials/` | 独立材料研发任务 | 有实际报告才创建 |
| `other/` | 无法归入上述分类 | 有实际报告才创建并说明原因 |

文档工具只打印路径或生成索引，不访问业务数据库：

```powershell
./.venv/Scripts/python.exe -B tools/doc_archive/archive.py path TASK_ID --module platform
./.venv/Scripts/python.exe -B tools/doc_archive/archive.py index
```

`--module`可选leads、crm、materials、platform；D／OSS系列优先。

普通修复、调查和中间检查只需按实际需要补充原记录或在对话中说明，不另起报告。用户明确限定只读或不写文档时，遵守该范围，不虚构归档完成。

## 正式验收归档步骤

1. 直接在分类目录写出唯一正式正文，列明实际范围、执行条件、证据、限制；不在聊天外另建一份同内容正式报告。
2. PASS、FAIL、BLOCKED、NOT RUN、NOT APPLICABLE分开记录。未执行不写PASS；复测不抹除首次失败、不重复累计独立用例。
3. 核对原报告后维护catalog.json，同任务多次补验在同一任务行分别列出历史与最终结论；实施、测试、安全、SBOM不额外计为独立验收任务。
4. 用index命令生成INDEX，检查路径和文件链接。涉及功能目录时，先逐项维护唯一docs/coverage/features.json，再用原生成器和覆盖门禁检查，不直接改派生矩阵。
5. 最终回复提供报告绝对路径。Git 操作按现有明确授权及项目版本规则执行，报告本身不授予提交或推送权限。

## 历史单份迁移与证据保护

DOC-ARCHIVE-01起初按原要求建立保护副本，随后负责人明确批准精确的唯一正文迁移：136份原件、37份文档、126处URL；涉及499保护组中5份文档和39路径基线中3份文档。该批准不适用于任意其他文件，也不授予业务权限。

- 当前分类目录中的文件是唯一正文，136份旧物理路径已撤销，不保留硬链接、符号链接或另一套正文备份。
- 原保护基线、审批、测试日志、非MD原始证据和历史结论不改。完整MD验收快照按负责人追加要求也只能存放本目录。通过新增[迁移记录](platform/evidence/doc_archive_01/relocation-ledger.json)、原／新摘要与URL逆补丁核验旧逻辑路径的原始字节。元数据和摘要不是另一份报告正文。
- 首批73份文件字节不变，63份报告只调整了774处Markdown目标URL；37份其他文档仅更新126处指向报告的URL。不得借路径迁移改日期、结论、测试数量、身份或业务事实。
- 旧校验脚本按旧物理路径查找时会报告缺失，不能伪称原路径未变。当前文档迁移用以下只读验证；它只恢复文档证据字节供摘要比较，不参与Worker、数据库、预算、Owner或业务安全校验。

```powershell
./.venv/Scripts/python.exe -B tools/doc_archive/relocate.py verify
```

- 新发现的受保护报告如尚未获准迁移，暂由索引指向原件，不额外建立永久正文副本。先编制精确迁移方案、获得范围批准，再迁移为一个实际文件。普通无保护文件也先查引用与冲突，不能覆盖同名不同内容。
- 原始日志、数据库、安装包、大样本不作为普通报告迁移。配套实施／测试／安全报告和SBOM可随任务归档。
- 找不到完整原始验收内容时标记MISSING_SOURCE，不把聊天摘要、截图、建议补写为完整已通过报告。
- 一次性的run_doc_archive_01.py扫描／复制入口和relocate.py execute入口已冻结，不重跑；旧阶段报告生成脚本不再作为活动归档工具使用。
- 负责人追加“所有MD验收只在本目录、旧报告删除”后，又集中2份D2／D14历史快照。累计138份旧文件位置清理完成；D14快照原字节保留，D2快照仅沿用已核验D2映射调整13个URL，原SHA可恢复。补充证明见[快照迁移日志](platform/evidence/doc_archive_01/supplemental-relocations.json)，不新增独立任务或PASS。
- `scripts/check-feature-coverage.ps1` 已加入 `archive.py check-location --summary` 硬门禁：递归检查全部工作区MD（包括隐藏及忽略的临时快照），正式报告或完整MD验收快照出现在docs/acceptance之外即失败。计划、矩阵、规范与索引不冒充验收报告。

完整路径与摘要见[映射CSV](platform/evidence/doc_archive_01/path-mapping.csv)，当前保护结果见[迁移完整性核验](platform/evidence/doc_archive_01/relocation-integrity.json)，历史复制阶段观察仍保留为证据，不代表旧文件仍存在。历史命令和反引号旧路径按当时位置解释，不在归档目录重新执行。

## 统一报告模板

1. 基本信息：TASK_ID、名称、日期、环境、分支／HEAD、执行方、证据目录。
2. 目标与范围：允许／禁止事项、前置条件。
3. 实际工作：区分建议、原型、已集成及未完成。
4. 实现与架构变化：实际改动和保留边界。
5. 测试与结果：唯一测试ID、条件、命令、原始结果、首次失败与独立复测。
6. 验收标准逐项核对：状态、证据、限制。
7. 新增、修改、移动、删除文件的实际清单。
8. 数据库、API、配置、依赖变化，没有变化也写明。
9. Git前后状态，原有未提交成果与本轮改动分开。
10. 未完成事项与风险，未知保持未知。
11. 最终结论，分开技术、Windows原生、真实Owner、来源授权、生产验收。

历史补档另记原始来源、当时日期、归档日期、摘要和无法核实部分。归档测试不能代替原任务当时没有执行的测试。


## 任务资料范围与非报告例外

负责人后续明确要求TASK／M／D等任务资料都一并归档，同时“只迁移跟任务报告有关的MD，其他文件别动”。追加174份报告及配套资料已集中；总计312份旧路径迁移（含1份SBOM），目录外任务资料为0。

49份非报告MD保留原位：README、AGENTS、第三方许可证、现用接口契约、Accepted ADR、治理政策、开发及同步规范。完整路径及理由见[报告范围计划](platform/evidence/doc_archive_01/task-documents-plan.json)；不是把非报告文件也批量搬迁。Owner运行时真正读取的docs/d22/GOVERNANCE_POLICY.md路径与字节完全不变。

3份非报告规范仅按负责人另外批准适配6个URL，未移动、未改条款；其他非报告文件不迁移。README必要导航随归档路径更新，AGENTS记录长期要求。

8份动态MD矩阵由原scripts/feature_coverage.py生成至platform/generated，CSV／JSON权威源继续在docs/coverage。禁止手改派生内容；生成器已排除生成MD自身的需求指纹，避免自引用循环。

```powershell
./.venv/Scripts/python.exe -B tools/doc_archive/task_documents.py check
./.venv/Scripts/python.exe -B tools/doc_archive/task_documents.py verify
```

共同覆盖门禁已同时检查正式验收与所有已核定任务资料的位置。未知项目自有MD在目录外时需要分类核对，不能静默放行；非报告保留清单不授予任何业务权限。执行迁移入口已完成，勿重跑。
