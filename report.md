# 合作工作流报告

筛选、计划、历史回执分别列示。计划未执行，发送记录不能证明送达。

## 可推进（16）

| 对象 | 分类 | 证据 | 建议下一步 |
|---|---|---|---|
| screen | 可推进 | matched=6 | 核对入选名单 |
| screen/C1 | 可推进 | matched/hasContact=true | 可纳入邀请预检 |
| screen/C2 | 可推进 | matched/hasContact=true | 可纳入邀请预检 |
| screen/C3 | 可推进 | matched/hasContact=true | 可纳入邀请预检 |
| screen/C5 | 可推进 | matched/hasContact=true | 可纳入邀请预检 |
| screen/C6 | 可推进 | matched/hasContact=true | 可纳入邀请预检 |
| screen/C8 | 可推进 | matched/hasContact=true | 可纳入邀请预检 |
| P1/2/C1 | 可推进 | duplicate/duplicate_in_request | 删除重复行 |
| P1/4/C3 | 可推进 | duplicate/duplicate_email | 核对共用邮箱 |
| P1/5/C5 | 可推进 | duplicate/already_queued | 查原队列记录 |
| P1/6/C6 | 可推进 | duplicate/already_sent | 查原邀请记录 |
| results/I1 | 可推进 | queued | 仅已入队，稍后查投递状态 |
| results/I3 | 可推进 | duplicate/duplicate_email | 核对共用邮箱 |
| results/I4 | 可推进 | failed/drain_budget_exceeded | 需重试，由服务端下轮处理，勿重新提交 |
| results/I7 | 可推进 | sent | 服务端记录已发送，送达仍需回执 |
| responses/R5 | 可推进 | queued | 仅已入队，稍后查投递状态 |

## 需补信息（8）

| 对象 | 分类 | 证据 | 建议下一步 |
|---|---|---|---|
| creator-9 | 需补信息 | missing_field | 人工检查输入或权限 |
| P1/3/C2 | 需补信息 | skipped/no_email | 补齐平台联系方式 |
| thread/T2 | 需补信息 | items_mismatch | 核对交付项和议价项 |
| thread-3 | 需补信息 | missing_field | 人工检查输入或权限 |
| results/I2 | 需补信息 | skipped/no_email | 补齐平台联系方式 |
| results/I5 | 需补信息 | skipped/project_expired | 核对项目有效期 |
| results/I6 | 需补信息 | failed/unknown | 人工核查原因，勿自动重放 |
| responses-4 | 需补信息 | invalid_json | 人工检查输入或权限 |

## 需人确认（3）

| 对象 | 分类 | 证据 | 建议下一步 |
|---|---|---|---|
| P1/1/C1 | 需人确认 | planned/eligible | 核对名单与正文，人工确认后才能入队 |
| P1/7/C8 | 需人确认 | planned/eligible | 核对名单与正文，人工确认后才能入队 |
| thread/T1 | 需人确认 | items_aligned | 草稿待审 · 请逐项确认交付范围、报价和档期，供品牌方审核。 |

## 越权拒绝（2）

| 对象 | 分类 | 证据 | 建议下一步 |
|---|---|---|---|
| responses/R2 | 越权拒绝 | HTTP_401 | 恢复认证 |
| responses/R3 | 越权拒绝 | HTTP_403 | 联系管理员核对归属 |

## 成本受限（1）

| 对象 | 分类 | 证据 | 建议下一步 |
|---|---|---|---|
| responses/R1 | 成本受限 | HTTP_429 | 等待 60 秒，重新预检 |
