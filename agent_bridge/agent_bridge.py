"""Offline reference bridge. Only the optional, isolated draft probe uses HTTPS."""
import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATEGORIES = ("可推进", "需补信息", "需人确认", "越权拒绝", "成本受限")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
MAIL = re.compile(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+")
FIELDS = ("platform", "region", "language", "skinTone", "gender")
BOUNDS = {"follower": "followers", "avgViews": "avgViews"}


def require(ok):
    if not ok:
        raise ValueError("invalid_field")


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value))
    return value


def validate(criteria):
    require(isinstance(criteria, dict))
    bounds = {p + s for p in BOUNDS for s in ("Min", "Max")}
    for k, v in criteria.items():
        if k in bounds:
            require(type(v) is int and v >= 0)
        else:
            require(k in (*FIELDS, "mode", "aiQuery") and isinstance(v, str)
                    and v.strip() and len(v) <= 128)
    require(criteria.get("mode", "pro") in ("pro", "keyword"))
    require(("aiQuery" in criteria) == (criteria.get("mode") == "keyword"))
    for p in BOUNDS:
        require(criteria.get(p+"Min", 0) <= criteria.get(p+"Max", float("inf")))


def matches(c, criteria):
    identifier(c["creatorId"])
    if c["hasContact"] is not True:
        return False
    values = {"platform": "TikTok", "region": "Global", "language": "all", **criteria}
    for k in FIELDS:
        if k not in values or (k, values[k]) in (("region", "Global"), ("language", "all")):
            continue
        if c[k] != values[k]:
            return False
    for p, field in BOUNDS.items():
        if p+"Min" in values or p+"Max" in values:
            n = c[field]
            require(type(n) is int and n >= 0)
            if not values.get(p+"Min", 0) <= n <= values.get(p+"Max", float("inf")):
                return False
    if "aiQuery" in values:
        require(isinstance(c["name"], str))
        return values["aiQuery"].casefold() in c["name"].casefold()
    return True


def filter_creators(creators, criteria):
    validate(criteria)
    return sorted((c for c in creators if matches(c, criteria)), key=lambda c: c["creatorId"])


def plan_invite_batch(creators, project):
    """Trusted mock server records only. Tool callers supply IDs."""
    require(isinstance(creators, list) and len(creators) <= 1000)
    require(type(project["expired"]) is bool)
    existing = project["existing"]
    require(isinstance(existing, dict))
    ids, emails, rows = set(), set(), []
    for c in creators:
        cid = identifier(c["creatorId"])
        addr = c.get("email")
        mail = addr.strip().casefold() if isinstance(addr, str) else ""
        if cid in ids:
            status, reason = "duplicate", "duplicate_in_request"
        elif project["expired"]:
            status, reason = "skipped", "project_expired"
        elif cid in existing and existing[cid] not in ("queued", "sent"):
            status, reason = "failed", "invalid_existing"
        elif cid in existing:
            status, reason = "duplicate", "already_" + existing[cid]
        elif c.get("hasContact") is not True or not MAIL.fullmatch(mail):
            status, reason = "skipped", "no_email"
        elif mail in emails:
            status, reason = "duplicate", "duplicate_email"
        elif len(emails) >= 200:
            status, reason = "skipped", "batch_limit"
        else:
            emails.add(mail)
            status, reason = "planned", "eligible"
        ids.add(cid)
        rows.append(dict(creatorId=cid, status=status, reason=reason))
    return rows


def check_negotiation_items(items, deliverables):
    return isinstance(items, list) and isinstance(deliverables, list) and len(items) == len(deliverables)


def mock_server(project, screened, threads):
    # Replace this factory's return value with an authenticated HTTPS adapter.
    def call_tool(tool_name, params):
        if tool_name == "screen_creators":
            return [c["creatorId"] for c in filter_creators(screened, params)]
        if tool_name == "plan_invite_batch":
            require(set(params) == {"creatorIds", "projectId"})
            require(identifier(params["projectId"]) == project["projectId"])
            selected = params["creatorIds"]
            require(isinstance(selected, list) and 1 <= len(selected) <= 1000)
            index = {c["creatorId"]: c for c in screened}
            require(len(index) == len(screened))
            return plan_invite_batch([index[identifier(i)] for i in selected], project)
        if tool_name == "draft_negotiation":
            require(set(params) == {"threadId"})
            t = threads[identifier(params["threadId"])]
            if not check_negotiation_items(t["negotiationItems"], t["deliverables"]):
                return None
            return "请逐项确认交付范围、报价和档期，供品牌方审核。"
        raise PermissionError
    return call_tool


def decision(category, evidence, action):
    return dict(category=CATEGORIES[category], confidence=1 if category != 1 else 0.5,
                blockers=[evidence] if category else [], recommended_next_action=action,
                evidence=[evidence])


def interpret(row, planning=False):
    status = row["status"]
    if status == "planned" and planning:
        return decision(2, "planned/eligible", "核对名单与正文，人工确认后才能入队")
    if status == "queued" and not planning:
        return decision(0, status, "仅已入队，稍后查投递状态")
    if status == "sent" and not planning:
        return decision(0, status, "服务端记录已发送，送达仍需回执")
    reason = row["reason"]
    actions = {
        "skipped": {"no_email": "补齐平台联系方式", "project_expired": "核对项目有效期",
                    "batch_limit": "另建计划并重新确认"},
        "duplicate": {"duplicate_in_request": "删除重复行", "duplicate_email": "核对共用邮箱",
                      "already_queued": "查原队列记录", "already_sent": "查原邀请记录"},
        "failed": {"drain_budget_exceeded": "需重试，由服务端下轮处理，勿重新提交",
                   "invalid_existing": "人工核验原邀请状态"}
    }
    require(isinstance(reason, str) and status in actions)
    advice = actions[status].get(reason)
    if not advice:
        return decision(1, status+"/unknown", "人工核查原因，勿自动重放")
    category = 0 if status == "duplicate" or reason == "drain_budget_exceeded" else 1
    return decision(category, status+"/"+reason, advice)


def workflow(data):
    rows, logs = [], []

    def guard(label, operation):
        try:
            return operation()
        except json.JSONDecodeError:
            code = "invalid_json"
        except KeyError:
            code = "missing_field"
        except PermissionError:
            code = "forbidden"
        except (ValueError, TypeError, AttributeError, IndexError):
            code = "invalid_field"
        logs.append(label+" "+code)
        rows.append((label, decision(3 if code == "forbidden" else 1, code, "人工检查输入或权限")))
        return None

    def group(name):
        def load():
            require(isinstance(data[name], list))
            return data[name]
        return guard(name, load) or []

    def response(r, label):
        code = r.get("http", 200)
        if code in (401, 403, 429):
            logs.append(f"{label} HTTP_{code}")
            if code == 429:
                delay = r.get("retryAfter")
                wait = f"{delay} 秒" if type(delay) is int and delay > 0 else "有效 Retry-After"
                return decision(4, "HTTP_429", "等待 "+wait+"，重新预检")
            return decision(3, "HTTP_"+str(code), "恢复认证" if code == 401 else "联系管理员核对归属")
        require(code == 200)
        return interpret(json.loads(r["body"]))

    def screen():
        criteria = data["criteria"]
        validate(criteria)
        selected = []
        for i, c in enumerate(group("creators"), 1):
            if guard(f"creator-{i}", lambda: matches(c, criteria)):
                selected.append(c)
        call_tool = mock_server(data.get("project"), selected, {})
        found = call_tool("screen_creators", criteria)
        rows.append(("screen", decision(0, f"matched={len(found)}", "核对入选名单")))
        for cid in found:
            rows.append(("screen/"+cid, decision(0, "matched/hasContact=true", "可纳入邀请预检")))
        project = data["project"]
        ids = data["selection"]
        require(isinstance(ids, list) and len(ids) <= 1000)
        allowed = set(found)
        valid = []
        for i, cid in enumerate(ids, 1):
            if guard(f"selection-{i}", lambda: require_selected(cid, allowed)):
                valid.append((i, cid))
        if valid:
            pid = identifier(project["projectId"])
            plans = call_tool("plan_invite_batch", {"projectId": pid, "creatorIds": [v for _, v in valid]})
            for (i, cid), plan in zip(valid, plans, strict=True):
                if plan["status"] == "failed":
                    logs.append(f"{pid}/{i}/{cid} invalid_existing")
                rows.append((f"{pid}/{i}/{cid}", interpret(plan, True)))

    def require_selected(cid, allowed):
        require(identifier(cid) in allowed)
        return True

    def draft(t):
        tid = identifier(t["threadId"])
        call_tool = mock_server({}, [], {tid: t})
        message = call_tool("draft_negotiation", {"threadId": tid})
        result = (decision(2, "items_aligned", "草稿待审 · "+message) if message
                  else decision(1, "items_mismatch", "核对交付项和议价项"))
        rows.append(("thread/"+tid, result))

    def record(r, source):
        label = source+"/"+identifier(r["id"])
        result = response(r, label) if source == "responses" else interpret(r)
        rows.append((label, result))

    guard("screen", screen)
    for i, t in enumerate(group("threads"), 1):
        guard(f"thread-{i}", lambda: draft(t))
    for name in ("results", "responses"):
        for i, r in enumerate(group(name), 1):
            guard(f"{name}-{i}", lambda: record(r, name))
    return rows, logs


def render(rows):
    lines = ["# 合作工作流报告", "", "筛选、计划、历史回执分别列示。计划未执行，发送记录不能证明送达。"]
    for category in CATEGORIES:
        subset = [(k, v) for k, v in rows if v["category"] == category]
        lines.extend(["", f"## {category}（{len(subset)}）", "",
                      "| 对象 | 分类 | 证据 | 建议下一步 |", "|---|---|---|---|"])
        for k, v in subset:
            lines.append(f"| {k} | {category} | {v['evidence'][0]} | {v['recommended_next_action']} |")
    return "\n".join(lines)+"\n"


def run(path, targets):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        require(isinstance(data, dict))
    except (ValueError, OSError):
        rows, logs = [("file", decision(1, "invalid_json", "检查文件与编码"))], ["file invalid_json"]
        rc = 2
    else:
        rows, logs = workflow(data)
        rc = 0
    for target in targets:
        target.mkdir(parents=True, exist_ok=True)
        (target/"report.md").write_bytes(render(rows).encode())
        (target/"errors.log").write_bytes("".join(line+"\n" for line in logs).encode())
    print(f"rows={len(rows)} errors={len(logs)}")
    return rc


def probe():
    # Synthetic only. No user data, tool grants or report writes.
    payload = dict(model="qwen3.7-flash", enable_thinking=False, max_tokens=120,
                   messages=[dict(role="user", content="唯一事实是一条短视频报价250美元。写一句待人工审核的中文问句，仅询问报价是否有调整空间。不推测预算、差距、档期或合作意向，不加数字，不接受报价，不承诺，不发信。只输出问句，以中文问号结束。")])
    req = urllib.request.Request("https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
                                 json.dumps(payload).encode(),
                                 {"Authorization": "Bearer "+os.environ.pop("DASHSCOPE_API_KEY"),
                                  "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as result:
        output = json.load(result)
    require(output["model"] == payload["model"])
    draft = output["choices"][0]["message"]["content"].strip()
    require(re.fullmatch(r"[一-鿿，、]{5,80}？", draft))
    require(not re.search("预算|差距|档期|接受|确认|承诺|同意|已发", draft))
    print("qwen3.7-flash", draft)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=HERE/"fixtures"/"fixtures.json")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    if args.probe:
        try:
            probe()
        except Exception:
            sys.exit("Model probe failed. Check credentials and availability.")
    else:
        sys.exit(run(args.input, [args.out] if args.out else [HERE, HERE.parent]))
