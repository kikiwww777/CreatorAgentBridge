# Agent Bridge · 本地复核指南

在仓库根目录执行。Python 3.11+，CLI 与核心测试只用标准库。实测 Windows、Python 3.11.9。加装 jsonschema 4.26.0 可运行另外三项契约测试，缺少它会明确显示 skipped。

```sh
python -m pip install jsonschema==4.26.0
python -B -m unittest discover -s agent_bridge
python -B agent_bridge/agent_bridge.py
```

本机一次实测的测试输出与 CLI 输出如下，耗时因机器而异。

```text
................................
----------------------------------------------------------------------
Ran 32 tests in 0.033s

OK
rows=30 errors=6
```

### 看哪几行

[本地输入](fixtures/fixtures.json) 为自建虚构数据，邮箱使用保留域名。默认在本目录和仓库根目录各写一份 [report.md](report.md) 和 [errors.log](errors.log)，UTF-8、LF、覆盖写。以下是实际报告节选。

```text
| P1/1/C1 | 需人确认 | planned/eligible | 核对名单与正文，人工确认后才能入队 |
| results/I4 | 可推进 | failed/drain_budget_exceeded | 需重试，由服务端下轮处理，勿重新提交 |
```

- 6 名达人通过筛选。7 个选择行中 2 个待确认、1 个缺邮箱、4 个重复。P1/2/C1 表示项目、输入行号和达人。可推进仅指可以采取该行建议，如查看旧记录。
- 历史 results 与模拟 HTTP responses 是独立样例，不能算作 P1 的执行结果。30 行包括筛选摘要和异常对象，不代表 30 名达人。
- 日志包含 2 次缺字段、3 次 HTTP 拦截、1 次响应解析失败。R4 损坏后 R5 仍被处理。累计错误数统计隔离事件，业务跳过和历史投递失败保留在报告中。
- 双跑报告 SHA-256 实测为 `8855BE663726022E8A39E99FEFA2F86245D62921E54F3E0575F23A1BA70AAE6D`。两处报告和两处日志已分别对比字节。

### 替换样例

```sh
python -B agent_bridge/agent_bridge.py --input agent_bridge/fixtures/fixtures.json --out review
```

指定 --out 只写该目录。自定义输入时建议使用此参数，以免覆盖基准输出。文件不可读或根 JSON 损坏时写文件级错误并返回 2。有效文档中单条失败继续运行，返回 0，需同步查看错误日志。完全损坏的文档无法可靠恢复行边界，因此用 responses[].body 存放独立 JSON 字符串测试逐条解析。

| 输入字段 | 约定 |
|---|---|
| criteria、creators | 见[工具契约](../answer.md)。达人用唯一 creatorId、布尔 hasContact、platform 和筛选涉及的字段，邮箱仅为模拟服务端内部属性 |
| project、selection | projectId、布尔 expired、existing 映射当前项目已入队或已发出的达人 ID 到 queued/sent。selection 为有序 ID 数组 |
| threads | threadId、negotiationItems、deliverables。仅按数组长度检查，不判断商业合理性 |
| results | id、status、reason。queued/sent 可省略原因 |
| responses | id、http、retryAfter（秒）或成功响应 body，错误正文不参与生成 |

### 边界与接入

mock_server 返回 call_tool(tool_name, params)。筛选工具只暴露 ID，邀请工具只接收项目和 ID，内部函数处理可信模拟记录。邮箱只做基础格式检查和大小写归一化。正式环境用受控 HTTPS 客户端替换工厂返回值，在服务端执行解析、授权、计费和幂等。客户端不得下载整个达人库。CLI 未接生产 API、MCP、n8n 或真实队列，不实际发信、写订单或扣平台积分。计划状态 planned 为本地扩展。更多策略见答卷第 1 节。

### 可选的千问草稿验证

独立进程由外部密钥管理器临时注入 DASHSCOPE_API_KEY 后执行以下命令。会产生模型调用费用。无凭据时可跳过。不要把密钥写入项目、对话或命令行参数。

```sh
python -B agent_bridge/agent_bridge.py --probe
```

仅发送写在程序中的虚构报价，使用百炼北京端点，不传本地文件或任何业务数据。模型无工具权限。草稿只打印到终端，不能写入基准报告。一次实际复测输出如下。

```text
qwen3.7-flash 报价是否有调整空间？
```

首次调用生成了无依据的预算判断。复测前增加了事实范围限制与输出过滤。过滤仅覆盖常见问题，不能替代人工审核。模型输出可能变化，若格式或内容检查不通过则拒绝显示。默认 CLI 使用固定模板，不访问模型。

### 复核范围

已实际运行本地测试、CLI 与独立模型验证，核对第 2 题四份契约、两组期望输出、报告与异常日志。题面未提供真实用户数据或平台环境，配额、人工确认、异步投递、接入骨架与试点指标均为设计方案，未作线上验证。
