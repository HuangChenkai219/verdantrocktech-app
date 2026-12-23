# 当前公开 API 到功能映射

基于当前 create_app().openapi()，没有发送请求或启动服务。路由已注册不表示 D1.3 隔离启动器已配置对应服务；当前只读/草稿/完整隔离组合根不同，是否装配管理与发布服务以对应启动模式和原生验收为准。

| 操作 | 功能 ID |
| --- | --- |
| GET /v1/health | SHELL-CONNECTION |
| GET /v1/session | IDENTITY-DEVELOPMENT, SHELL-CONNECTION |
| GET /v1/leads | LEAD-LIST, LEAD-ADVANCED-FILTER, WORKER-TEST-INGRESS |
| GET /v1/leads/{id} | LEAD-DETAIL, WORKER-TEST-INGRESS |
| GET /v1/leads/{id}/evidence | LEAD-EVIDENCE |
| GET /v1/map/places | MAP-QUERY |
| GET /v1/leads/{id}/places | LEAD-PLACE-READ |
| GET /v1/reviews | LEAD-GLOBAL-REVIEWS |
| GET /v1/reviews/registrations/{id}/history | LEAD-REVIEW-READ |
| GET /v1/relationships | LEAD-RELATION-READ |
| GET /v1/relationships/{id} | RELATION-DETAIL |
| GET /v1/relationships/{id}/history | RELATION-DETAIL |
| GET /v1/leads/{id}/suggestions | LEAD-RELATION-READ |
| GET /v1/reviews/registrations/{id}/capabilities | REVIEW-CONFIRM, REVIEW-REJECT, REVIEW-DEFER, REVIEW-UNDO |
| GET /v1/reviews/registrations/{id}/operations/{operation_id} | REVIEW-RECEIPT |
| POST /v1/reviews/registrations/{id} | REVIEW-CONFIRM, REVIEW-REJECT, REVIEW-DEFER, REVIEW-UNDO, REVIEW-RECEIPT |
| POST /v1/reviews/relationships/{id} | RELATION-REVIEW |
| GET /v1/worker/plans | WORKER-PLANS, SETTINGS-GLOBAL |
| POST /v1/worker/plans | WORKER-CREATE |
| GET /v1/worker/plans/{id} | WORKER-PLANS |
| PUT /v1/worker/plans/{id} | WORKER-UPDATE |
| POST /v1/worker/plans/{id}/enable | WORKER-ENABLE |
| POST /v1/worker/plans/{id}/pause | WORKER-PAUSE |
| POST /v1/worker/plans/{id}/trigger | WORKER-TRIGGER |
| GET /v1/worker/runs/{id} | WORKER-HISTORY, WORKER-CHECKPOINT |
| POST /v1/worker/runs/{id}/cancel | WORKER-CANCEL |
| POST /v1/worker/runs/{id}/resume | WORKER-RESUME |
| GET /v1/worker/history | WORKER-HISTORY |
| GET /v1/worker/logs | WORKER-LOGS |
| GET /v1/worker/budget | WORKER-BUDGET |
| GET /v1/worker/authorizations/{id} | WORKER-AUTHORITY |
| POST /v1/auth/login | IDENTITY-LOGIN |
| POST /v1/auth/callback | IDENTITY-LOGIN |
| POST /v1/auth/logout | IDENTITY-SESSIONS |
| POST /v1/me/sessions/revoke | IDENTITY-SESSIONS |
| GET /v1/me | IDENTITY-PROFILE |
| PUT /v1/me/profile | IDENTITY-PROFILE |
| GET /v1/me/operations/{operation_id} | IDENTITY-PROFILE, IDENTITY-SESSIONS, NOTIFY-INBOX |
| GET /v1/employees | IDENTITY-EMPLOYEES |
| POST /v1/employees | IDENTITY-EMPLOYEES |
| GET /v1/employees/{id} | IDENTITY-EMPLOYEES |
| PUT /v1/employees/{id} | IDENTITY-EMPLOYEES |
| GET /v1/roles | IDENTITY-EMPLOYEES |
| POST /v1/employees/{id}/sessions/revoke | IDENTITY-SESSIONS |
| GET /v1/employees/{id}/history | IDENTITY-AUDIT |
| GET /v1/configuration-schema | CONFIG-COUNTRY, CONFIG-REGION, CONFIG-INDUSTRY, CONFIG-KEYWORD, CONFIG-SEARCH_RULE, CONFIG-PROVIDER, CONFIG-EXECUTION_POLICY |
| POST /v1/configurations | CONFIG-COUNTRY, CONFIG-REGION, CONFIG-INDUSTRY, CONFIG-KEYWORD, CONFIG-SEARCH_RULE, CONFIG-PROVIDER, CONFIG-EXECUTION_POLICY |
| GET /v1/configurations | CONFIG-COUNTRY, CONFIG-REGION, CONFIG-INDUSTRY, CONFIG-KEYWORD, CONFIG-SEARCH_RULE, CONFIG-PROVIDER, CONFIG-EXECUTION_POLICY, SETTINGS-GLOBAL |
| POST /v1/configurations/batch | CONFIG-BATCH |
| GET /v1/configurations/operations/{operation_id} | CONFIG-RECEIPT |
| GET /v1/configurations/{id} | CONFIG-COUNTRY, CONFIG-REGION, CONFIG-INDUSTRY, CONFIG-KEYWORD, CONFIG-SEARCH_RULE, CONFIG-PROVIDER, CONFIG-EXECUTION_POLICY |
| PUT /v1/configurations/{id} | CONFIG-COUNTRY, CONFIG-REGION, CONFIG-INDUSTRY, CONFIG-KEYWORD, CONFIG-SEARCH_RULE, CONFIG-PROVIDER, CONFIG-EXECUTION_POLICY |
| GET /v1/configurations/{id}/history | CONFIG-REVISION |
| GET /v1/configurations/{id}/activation | CONFIG-REVISION |
| POST /v1/authorization-requests | AUTH-REQUEST |
| GET /v1/authorization-requests | AUTH-REQUEST |
| GET /v1/authorization-requests/{id} | AUTH-REQUEST |
| POST /v1/authorization-requests/{id}/decision | AUTH-DECIDE |
| GET /v1/authorization-requests/{id}/history | AUTH-DECIDE |
| GET /v1/authorizations | WORKER-AUTHORITY |
| POST /v1/exports | EXPORT-REVIEW, EXPORT-SALES, EXPORT-FILTERS |
| GET /v1/exports | EXPORT-HISTORY |
| GET /v1/exports/capabilities | EXPORT-REVIEW |
| GET /v1/exports/history | EXPORT-HISTORY |
| GET /v1/exports/operations/{operation_id} | EXPORT-RECEIPT |
| GET /v1/exports/{id} | EXPORT-HISTORY |
| GET /v1/exports/{id}/history | EXPORT-HISTORY |
| GET /v1/exports/{id}/download | EXPORT-DOWNLOAD |
| GET /v1/notifications | NOTIFY-INBOX, HOME-SUMMARY |
| POST /v1/notifications/{id}/read | NOTIFY-INBOX |
| GET /v1/audit | AUDIT-GLOBAL |
| POST /v1/publications | AUTH-DRAFT |
| GET /v1/publications | AUTH-DRAFT |
| GET /v1/publications/{id} | AUTH-DRAFT |
| GET /v1/publications/{id}/diff | AUTH-DRAFT |
| GET /v1/publications/{id}/history | AUTH-DRAFT |
| POST /v1/publications/{id}/validate | AUTH-VALIDATE |
| POST /v1/publications/{id}/decision | AUTH-DECISION |
| POST /v1/publications/{id}/publish | AUTH-PUBLISH |
| POST /v1/publications/{id}/reconcile | AUTH-PUBLISH |
| POST /v1/publications/{id}/handoff | AUTH-PUBLISH |
| GET /v1/control-schema | CONTROL-RECEIPT |
| GET /v1/worker/operations/{operation_id} | CONTROL-RECEIPT |
| GET /v1/control-operations/{operation_id} | CONTROL-RECEIPT |
| GET /v1/experience/acra-reception | SOURCE-ACRA-RECEPTION, SOURCE-ACRA-DATASTORE-CAPTURE |
| GET /v1/experience/osm-trial | SOURCE-SG-OSM-TRIAL |
| GET /v1/experience/retained-sources | SOURCE-DIAGNOSTICS |
| GET /v1/experience/cross-source/{id} | LEAD-RELATION-READ |
| GET /v1/experience/retained-source | WORKER-RETAINED-INGRESS |
| GET /v1/experience/summary | HOME-SUMMARY |
| GET /v1/experience/providers | SOURCE-DIAGNOSTICS, ROUTER-PLAN, SETTINGS-GLOBAL |
| POST /v1/experience/preview | ROUTER-PLAN |
| GET /v1/experience/quality/{id} | QUALITY-READ |
| GET /v1/experience/relationship-operations/{operation_id} | RELATION-PROPOSE, CONTROL-RECEIPT |
| POST /v1/experience/relationship-proposals | RELATION-PROPOSE |
| GET /v1/experience/source-runs | SOURCE-DIAGNOSTICS |
| GET /v1/experience/source-usage | SOURCE-USAGE |
| GET /v1/experience/fields/{id} | ENRICH-FIELD-REVIEW |
| GET /v1/experience/fields/{id}/operations/{operation_id} | ENRICH-FIELD-REVIEW |
| POST /v1/experience/fields/{id}/proposals | ENRICH-FIELD-REVIEW |
| POST /v1/experience/fields/{id}/{evidence_id}/decisions | ENRICH-FIELD-REVIEW |
| POST /v1/experience/fields/{id}/actions/{action_id}/undo | ENRICH-FIELD-REVIEW |
| POST /v1/experience/compile | ROUTER-PLAN, PLAN-EXECUTE |
| GET /v1/experience/compile-runs/{identity} | WORKER-HISTORY, PLAN-EXECUTE, WORKER-TEST-INGRESS |
| GET /v1/experience/quality-profiles | QUALITY-PROFILE |
| POST /v1/experience/eteams-preview | ETEAMS-SYNC |
| GET /v1/worker/process-status | WORKER-HEALTH |
| POST /v1/auth/oidc/start | IDENTITY-OIDC |
| POST /v1/auth/oidc/callback | IDENTITY-OIDC |
| POST /v1/auth/wecom/start | IDENTITY-WECOM |
| POST /v1/auth/wecom/callback | IDENTITY-WECOM |
| GET /v1/auth/wecom/callback | IDENTITY-WECOM |
| GET /v1/crm/schema | CRM-CUSTOMER |
| GET /v1/crm/employees | CRM-CUSTOMER, CRM-FOLLOW, CRM-OPPS |
| GET /v1/crm/customers | CRM-CUSTOMER |
| POST /v1/crm/customers | CRM-CUSTOMER |
| GET /v1/crm/customers/{id} | CRM-CUSTOMER |
| PUT /v1/crm/customers/{id} | CRM-CUSTOMER |
| GET /v1/crm/customers/{id}/history | CRM-HISTORY |
| GET /v1/crm/followups | CRM-FOLLOW, HOME-SUMMARY |
| POST /v1/crm/followups | CRM-FOLLOW |
| GET /v1/crm/opportunities | CRM-OPPS, HOME-SUMMARY |
| POST /v1/crm/opportunities | CRM-OPPS |
| GET /v1/crm/opportunities/{id} | CRM-OPPS |
| PUT /v1/crm/opportunities/{id} | CRM-OPPS |
| GET /v1/crm/opportunities/{id}/history | CRM-HISTORY |
| GET /v1/crm/stats | CRM-ANALYSIS, HOME-SUMMARY |
| GET /v1/crm/exports | CRM-EXPORT |
| POST /v1/crm/exports | CRM-EXPORT |
| GET /v1/crm/exports/{id} | CRM-EXPORT |
| GET /v1/crm/exports/{id}/history | CRM-EXPORT, CRM-HISTORY |
| GET /v1/crm/exports/{id}/download | CRM-EXPORT |
| GET /v1/crm/operations/{operation_id} | CRM-RECEIPT |
| POST /v1/crm/lead-links/preview | CRM-LEAD-LINK |
| POST /v1/crm/lead-links | CRM-LEAD-LINK |
| GET /v1/crm/lead-links | CRM-LEAD-LINK |
| POST /v1/crm/lead-links/{id}/unlink | CRM-LEAD-LINK |
| GET /v1/material/schema | MATERIAL-PRODUCT, MATERIAL-EXPERIMENT, MATERIAL-EXPERIMENT-EXPORT, MATERIAL-FILES, MATERIAL-FILE-MANAGE, MATERIAL-PLAN, MATERIAL-RESULTS, MATERIAL-SUMMARY |
| GET /v1/material/employees | MATERIAL-PRODUCT |
| GET /v1/material/stats | MATERIAL-SUMMARY, HOME-SUMMARY |
| GET /v1/material/operations/{operation_id} | MATERIAL-RECEIPT |
| GET /v1/material/products | MATERIAL-PRODUCT |
| POST /v1/material/products | MATERIAL-PRODUCT |
| GET /v1/material/products/{id} | MATERIAL-PRODUCT |
| PUT /v1/material/products/{id} | MATERIAL-PRODUCT |
| DELETE /v1/material/products/{id} | MATERIAL-PRODUCT |
| GET /v1/material/products/{id}/history | MATERIAL-PRODUCT |
| GET /v1/material/projects | MATERIAL-PRODUCT, HOME-SUMMARY |
| POST /v1/material/projects | MATERIAL-PRODUCT |
| GET /v1/material/projects/{id} | MATERIAL-PRODUCT |
| PUT /v1/material/projects/{id} | MATERIAL-PRODUCT |
| DELETE /v1/material/projects/{id} | MATERIAL-PRODUCT |
| GET /v1/material/projects/{id}/history | MATERIAL-PRODUCT |
| GET /v1/material/templates | MATERIAL-EXPERIMENT |
| POST /v1/material/templates | MATERIAL-EXPERIMENT |
| GET /v1/material/templates/{id} | MATERIAL-EXPERIMENT |
| PUT /v1/material/templates/{id} | MATERIAL-EXPERIMENT |
| DELETE /v1/material/templates/{id} | MATERIAL-EXPERIMENT |
| GET /v1/material/templates/{id}/history | MATERIAL-EXPERIMENT |
| GET /v1/material/formulas | MATERIAL-EXPERIMENT |
| POST /v1/material/formulas | MATERIAL-EXPERIMENT |
| GET /v1/material/formulas/{id} | MATERIAL-EXPERIMENT |
| PUT /v1/material/formulas/{id} | MATERIAL-EXPERIMENT |
| DELETE /v1/material/formulas/{id} | MATERIAL-EXPERIMENT |
| GET /v1/material/formulas/{id}/history | MATERIAL-EXPERIMENT |
| GET /v1/material/trials | MATERIAL-EXPERIMENT |
| POST /v1/material/trials | MATERIAL-EXPERIMENT |
| GET /v1/material/trials/{id} | MATERIAL-EXPERIMENT |
| PUT /v1/material/trials/{id} | MATERIAL-EXPERIMENT |
| DELETE /v1/material/trials/{id} | MATERIAL-EXPERIMENT |
| GET /v1/material/trials/{id}/history | MATERIAL-EXPERIMENT |
| GET /v1/material/folders | MATERIAL-FILE-MANAGE |
| POST /v1/material/folders | MATERIAL-FILE-MANAGE |
| GET /v1/material/folders/{id} | MATERIAL-FILE-MANAGE |
| PUT /v1/material/folders/{id} | MATERIAL-FILE-MANAGE |
| DELETE /v1/material/folders/{id} | MATERIAL-FILE-MANAGE |
| GET /v1/material/folders/{id}/history | MATERIAL-FILE-MANAGE |
| GET /v1/material/plans | MATERIAL-PLAN, HOME-SUMMARY |
| POST /v1/material/plans | MATERIAL-PLAN |
| GET /v1/material/plans/{id} | MATERIAL-PLAN |
| PUT /v1/material/plans/{id} | MATERIAL-PLAN |
| DELETE /v1/material/plans/{id} | MATERIAL-PLAN |
| GET /v1/material/plans/{id}/history | MATERIAL-PLAN |
| GET /v1/material/results | MATERIAL-RESULTS |
| POST /v1/material/results | MATERIAL-RESULTS |
| GET /v1/material/results/{id} | MATERIAL-RESULTS |
| PUT /v1/material/results/{id} | MATERIAL-RESULTS |
| DELETE /v1/material/results/{id} | MATERIAL-RESULTS |
| GET /v1/material/results/{id}/history | MATERIAL-RESULTS |
| GET /v1/material/files | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| POST /v1/material/files | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| GET /v1/material/files/{id} | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| PUT /v1/material/files/{id} | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| DELETE /v1/material/files/{id} | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| GET /v1/material/files/{id}/history | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| POST /v1/material/files/{id}/versions | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| GET /v1/material/files/{id}/download | MATERIAL-FILES, MATERIAL-FILE-MANAGE |
| GET /v1/collection-control/catalog | COLLECT-MANUAL-TARGET, COLLECT-STANDING-DELEGATION, WORKER-EMERGENCY-STOP |
| GET /v1/collection-control/tasks | COLLECT-MANUAL-TARGET |
| POST /v1/collection-control/tasks | COLLECT-MANUAL-TARGET |
| GET /v1/collection-control/tasks/{id} | COLLECT-MANUAL-TARGET, WORKER-RUN-PAUSE |
| GET /v1/collection-control/operations/{key} | COLLECT-MANUAL-TARGET, WORKER-RUN-PAUSE, COLLECT-STANDING-DELEGATION, WORKER-EMERGENCY-STOP |
| POST /v1/collection-control/tasks/{id}/actions/{action} | COLLECT-MANUAL-TARGET, WORKER-RUN-PAUSE, WORKER-CANCEL, WORKER-ENABLE, WORKER-PAUSE |
| POST /v1/collection-control/grants | COLLECT-STANDING-DELEGATION |
| POST /v1/collection-control/grants/{id}/revoke | COLLECT-STANDING-DELEGATION |
| POST /v1/collection-control/emergency | WORKER-EMERGENCY-STOP |
| GET /v1/owner/desktop-status | GOVERNANCE-SINGLE-OWNER |
| GET /v1/worker/desktop-budget | WORKER-BUDGET, SOURCE-USAGE |
| GET /v1/worker/runs/{id}/execution-evidence | WORKER-CHECKPOINT, WORKER-HISTORY, WORKER-LOGS, WORKER-AUTHORITY |
| GET /v1/experience/acra-csv/catalog | SOURCE-ACRA-CSV |
| GET /v1/experience/acra-csv/imports | SOURCE-ACRA-CSV |
| GET /v1/experience/acra-csv/imports/{id} | SOURCE-ACRA-CSV |
| GET /v1/experience/acra-csv/operations/{key} | SOURCE-ACRA-CSV |
| POST /v1/experience/acra-csv/receive | SOURCE-ACRA-CSV |
| POST /v1/owner/control | GOVERNANCE-SINGLE-OWNER, SOURCE-ACRA-CSV |
| GET /v1/acra-batches/catalog | ACRA-BATCH, SOURCE-ACRA |
| GET /v1/acra-batches/preview | ACRA-BATCH, WORKER-AUTHORITY |
| GET /v1/acra-batches/wide | ACRA-BATCH |
| GET /v1/acra-batches/status | ACRA-BATCH, WORKER-AUTHORITY |
| GET /v1/acra-candidates | ACRA-C-ISOLATED-REVIEW |
| GET /v1/acra-candidates/{id} | ACRA-C-ISOLATED-REVIEW |
| POST /v1/acra-candidates/{id}/review | ACRA-C-ISOLATED-REVIEW |
| GET /v1/acra-candidates/{id}/review/{operation} | ACRA-C-ISOLATED-REVIEW |
| POST /v1/acra-candidates/retention/cleanup | ACRA-C-ISOLATED-REVIEW |
| GET /v1/lead-fusion/relationships/{candidate_id}/{place_id} | LEAD-FUSION, LEAD-RELATION-READ |
| POST /v1/lead-fusion/relationships/{candidate_id}/{place_id} | LEAD-FUSION, LEAD-RELATION-READ |
| GET /v1/lead-fusion/relationships/{candidate_id}/{place_id}/operations/{id} | LEAD-FUSION, LEAD-RELATION-READ |
| GET /v1/lead-fusion | LEAD-FUSION |
| GET /v1/lead-fusion/scoring | LEAD-FUSION |
| POST /v1/lead-fusion/scoring | LEAD-FUSION |
| GET /v1/lead-fusion/scoring/operations/{id} | LEAD-FUSION |
| POST /v1/lead-fusion/scoring/recompute | LEAD-FUSION |
| GET /v1/lead-fusion/scoring/recompute/{id} | LEAD-FUSION |
| GET /v1/lead-fusion/{id}/score-history | LEAD-FUSION |
| GET /v1/lead-fusion/{id} | LEAD-FUSION |
| GET /v1/formal-leads | LEAD-FORMAL-ADMISSION |
| GET /v1/formal-leads/destinations | LEAD-FORMAL-ADMISSION |
| GET /v1/formal-leads/batch-admission | LEAD-FORMAL-ADMISSION |
| POST /v1/formal-leads/batch-admission | LEAD-FORMAL-ADMISSION |
| GET /v1/formal-leads/batch-admission/operations/{operation_id} | LEAD-FORMAL-ADMISSION |
| GET /v1/formal-leads/operations/{operation_id} | LEAD-FORMAL-ADMISSION |
| GET /v1/formal-leads/followup-operations/{operation_id} | LEAD-FOLLOWUP |
| GET /v1/formal-leads/{id}/followups | LEAD-FOLLOWUP |
| POST /v1/formal-leads/{id}/followups | LEAD-FOLLOWUP |
| GET /v1/formal-leads/{enterprise_id}/admission | LEAD-FORMAL-ADMISSION, ROUTER-PLAN |
| GET /v1/formal-leads/{id} | LEAD-FORMAL-ADMISSION |
| POST /v1/formal-leads/{enterprise_id}/admit | LEAD-FORMAL-ADMISSION |
