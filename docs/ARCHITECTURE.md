# 技术设计

## 1. 技术栈

| 层 | 选型 | 原因 |
|---|---|---|
| 前端 | React 18 + TypeScript + Vite | 组件化管理对话/工具过程，构建后由后端直接托管，部署只要一个进程 |
| 后端 | FastAPI + SQLAlchemy 2 + SQLite | Python 生态、上手快；SQLite 零配置，适合原型与答辩演示 |
| 大模型 | DeepSeek（OpenAI 兼容接口，`deepseek-flash`） | 支持 function calling；按量计费，单次对话成本可忽略 |
| 采集 | requests + lxml + DeepSeek 结构化 | 只抓公开页；解析用 XPath，结构化成活动草稿用模型，失败退回正则 |
| 认证 | PBKDF2 密码哈希 + 自签 HS256 令牌 | 不引入额外依赖，格式与 JWT 一致 |
| 测试 | 标准库 unittest + FastAPI TestClient | 32 个用例覆盖地点解析、状态推导、ReAct 循环、采集解析、接口权限 |

## 2. 目录

```text
backend/
  app/
    main.py            FastAPI 入口、CORS、静态页托管
    config.py          .env 配置
    database.py        SQLAlchemy 引擎/会话
    models.py          users / activities / chat_* / crawl_sources / crawl_items
    security.py        密码哈希、令牌签发与校验
    campus.py          软件园校区地点库与步行路网（30 个地点）
    seed.py            管理员 + 演示活动 + 默认采集源
    agent/
      runner.py        ReAct 主循环、本地兜底
      tools.py         工具定义与执行（list_activities / walk_route）
      state.py         从历史消息推导"待选活动 / 用户选择 / 提到过的地点"
      prompts.py       系统提示词
      llm.py           DeepSeek 客户端
    crawler/
      fetcher.py       列表页/详情页抓取与 XPath 解析
      extractor.py     通知 → 活动草稿（模型优先，规则兜底）
      service.py       采集流程、草稿发布、忽略
      scheduler.py     后台定时抓取线程
    routers/           auth / activities / campus / chat / admin_crawler
  tests/               32 个用例（含离线 HTML 夹具）
  scripts/             真实模型冒烟、采集检查、预览页生成
frontend/
  src/pages/           Login / Chat / Calendar / Admin
  src/components/      MessageBubble / StepsTimeline / ChoiceCards / ActivityForm / CrawlPanel
```

## 3. 一次提问的完整链路

```mermaid
sequenceDiagram
    participant U as 浏览器
    participant A as FastAPI /chat/turns
    participant R as ReAct Runner
    participant M as DeepSeek
    participant T as 工具层
    participant D as SQLite

    U->>A: "今天工会有啥活动？我从A3多久能到"
    A->>A: 载入历史消息 + 推导会话状态
    A->>R: run_turn(history, text)
    R->>M: system + history + user + tools
    M-->>R: tool_call list_activities(date=today, organizer=工会)
    R->>T: 执行工具
    T->>D: 查已发布活动
    D-->>T: 3 场
    T-->>R: {count:3, activities:[...]}
    R->>M: 追加 tool 结果
    M-->>R: "有 3 场…你想去哪一场？"
    R-->>A: answer + steps + choices
    A->>D: 保存 user / assistant(tool_calls) / tool / assistant 消息
    A-->>U: 回答 + ReAct 过程 + 选项卡片
    U->>A: 点选"第2场"
    A->>R: run_turn(含上轮工具结果的历史, "第2场")
    R->>M: 状态块里写明"用户本轮已选择：第2场…"
    M-->>R: tool_call walk_route(A3, 大学生活动中心)
    R->>T: 路网 Dijkstra + 步速
    T-->>R: 350 米 / 5 分钟
    R->>M: 追加路线结果
    M-->>R: "从A3步行约5分钟…"
    R-->>A: answer + steps
    A-->>U: 最终回答
```

## 4. ReAct 循环

`runner._react` 是核心，最多 6 步：

```python
messages = [system_prompt(当前时间, 会话状态)] + 历史 + [本轮输入]
for step in range(max_steps):
    reply = llm.chat(messages, TOOLS)
    if reply.tool_calls:
        for call in reply.tool_calls:
            result = execute_tool(call.name, call.arguments)   # 工具层
            记录 step（名称/参数/结果/耗时）
            messages.append(tool_message(result))              # 观察结果
        continue
    # 模型给出最终回答前，做一次"有没有瞎说分钟数"的校验
    if 含有"N分钟" and 本轮没有成功调用 walk_route: 追加校验提示并重试一次
    return answer
```

工具的返回值就是"观察"（Observation），模型据此决定下一步。整个过程不问"这是第几步"，只问"现在信息够不够回答"。

### 工具契约

| 工具 | 参数 | 返回 |
|---|---|---|
| `list_activities` | `date?` `organizer?` `keyword?` | `{date, count, activities:[{id,title,organizer,start,end,location_id,location_name}]}` |
| `walk_route` | `origin` `destination` | `{origin,destination,distance_m,minutes,steps[],summary,note,map_points[][],map_size}` |
| `save_intent` | `activity_id` `origin?` `remind_minutes_before?` | `{ok, depart_at, remind_at, walk_minutes, reminder_note}` |
| `list_my_intents` | 无 | `{count, items:[{title, start, depart_at, remind_at}]}` |
| `cancel_intent` | `activity_id` | `{ok}` |

工具是**真实函数**，不是给模型看的假数据：查 SQLite、跑 Dijkstra、按 75 米/分钟换算、写行程和提醒。

## 5. 会话状态怎么来

模型本身没有记忆，每一轮都要把"上一步到哪了"重新告诉它。状态不是单独存一份，而是**从历史消息里的工具结果反推**（`agent/state.py`）：

- 最后一次 `list_activities` 返回 ≥1 场，且之后没有成功的 `walk_route` → `pending`（待选清单）；
- 用户本轮输入能对上序号（第2场 / 2 / 第二个）、标题、地点 → `selection`；
- 扫描用户所有发言里出现的地点 → `mentioned_places`（用来当起点）。

这些状态会以一小段文字注入系统提示词：

```text
【会话状态】
- 用户提到过的地点：A3-A5 教学楼（a35）
- 待选活动（用户还没选）：
  1. 教职工健康讲座…｜16:00-17:00｜大学生活动中心
  ...
```

好处：不依赖 LangGraph 之类的状态机，SQLite 里存的就是可回放的对话；坏处：上下文长了要截断（当前保留最近 30 条）。

## 6. 通知采集管道

```mermaid
flowchart LR
    S[(crawl_sources)] --> L[列表页]
    L -->|parse_list| D[详情页]
    D -->|parse_detail| X{extract_activity}
    X -->|LLM| C[(crawl_items<br/>pending)]
    X -->|规则兜底| C
    C -->|管理员审核| A[(activities<br/>source_type=crawl)]
    A --> T[list_activities 工具]
    T --> G[智能体]
```

- **只抓公开页**：不登录、不绕验证码；列表里的外站转载按主域名过滤；
- **抽取两道**：大模型判断"这是不是一场要发生的活动"并抽时间地点；模型不可用时正则兜底；
- **审核门**：采集结果只进 `crawl_items`，管理员点"审核发布"才写 `activities`，避免把过期/错误通知推给学生；
- **调度**：`CrawlScheduler` 守护线程按 `CRAWL_INTERVAL_MINUTES` 跑，管理员也可手动"立即抓取"；
- **发布时的地点映射**：`location_name` 经 `campus.resolve_place` 映射到地点 id（"三期田径场"→运动场），映射失败就留空，路线工具会提示认不出；
- **过期归档**：`lifecycle.expire_overdue` 由提醒线程每 30 秒调用一次，把已结束的已发布活动标成 `expired`；演示数据不归档；
- **发布查重**：`dedupe.find_similar` 按"标题相似度 0.6 + 时间窗 0.3 + 地点 0.1"打分，≥0.7 时发布接口返回 409，管理员可合并（把新 URL 追加到 `extra_sources`）或强制新建。

## 7. 代码护栏（不只是靠提示词）

模型会犯错，所以关键规则在代码里再拦一层：

1. **没选活动不许算路线**：`walk_route` 发现目标是待选活动的场地、且用户没选，直接返回 error，模型只能回去追问；
2. **分钟数必须有出处**：最终回答出现"N 分钟"但本轮没成功调用 `walk_route`，插入校验消息让它重来一次；
3. **地点解析**：`A1` 不能误命中 `A15`，按最长别名匹配；认不出时返回候选；
4. **大模型挂了的兜底**：`_fallback` 用同一套工具按规则跑完"查活动 → 列选项 / 算路线"，并在界面标"本地兜底"。

## 8. 数据表

| 表 | 用途 |
|---|---|
| `users` | 账号、密码哈希、角色（student/operator/admin）、学院年级、禁用标记 |
| `activities` | 活动，含状态（published/draft/expired）、来源（`source_type`：seed/manual/crawl）、`source_url`、`extra_sources`（合并进来的其他来源链接） |
| `chat_sessions` | 会话，按用户隔离 |
| `chat_messages` | 每轮消息；`payload` 存 tool_calls、工具结果、ReAct 步骤、选项卡片 |
| `crawl_sources` | 采集源：列表页、XPath 覆盖、关键词过滤、启停、上次运行结果 |
| `crawl_items` | 采集到的通知与抽取结果，状态 pending/approved/ignored/not_activity/failed |
| `crawl_runs` | 每次抓取的记录：条数、失败数、错误摘要，后台可查 |
| `audit_logs` | 管理员操作日志：谁、什么时候、改了什么 |
| `settings` | 在线设置（步行速度、提醒默认值、采集间隔） |
| `activity_intents` | "我要去"：活动、起点、步行分钟、出发时间、提醒时间、提醒状态 |
| `notifications` | 站内通知（出发提醒、候补转正），含已读时间 |

`chat_messages.payload` 是让界面能"回放"ReAct 过程的关键：刷新页面后，展开某条回答仍能看到当时调了哪些工具。

## 9. API

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/auth/register` | 公开 | 学生注册 |
| POST | `/api/auth/login` | 公开 | 登录，返回令牌 |
| GET | `/api/auth/me` | 登录 | 当前用户 |
| GET | `/api/activities` | 登录 | 按日期/主办方/关键词查活动 |
| POST/PUT/DELETE | `/api/activities[/{id}]` | 管理员 | 活动增删改 |
| GET | `/api/campus/places` | 登录 | 地点库 |
| GET | `/api/campus/route` | 登录 | 两点步行路线 |
| POST | `/api/chat/sessions` | 登录 | 新建会话 |
| GET | `/api/chat/sessions[/{id}]` | 登录 | 会话列表 / 详情 |
| POST | `/api/chat/sessions/{id}/turns` | 登录 | 一次提问，返回回答 + 步骤 + 选项 |
| GET | `/api/admin/sources` | 管理员 | 采集源列表（含待审数量） |
| POST | `/api/admin/sources` | 管理员 | 新增采集源 |
| POST | `/api/admin/sources/{id}/fetch` | 管理员 | 立即抓取一次 |
| GET | `/api/admin/crawl-items` | 管理员 | 草稿列表，按状态筛选 |
| POST | `/api/admin/crawl-items/{id}/publish` | 管理员 | 审核发布为活动；有疑似重复返回 409，`?force=true` 强制新建 |
| POST | `/api/admin/crawl-items/{id}/merge` | 管理员 | 合并到已有活动，新来源记入 `extra_sources` |
| POST | `/api/admin/crawl-items/{id}/ignore` | 管理员 | 忽略草稿 |
| GET | `/api/intents` | 登录 | 我的"我要去"列表 |
| DELETE | `/api/intents/{id}` | 登录 | 取消行程 |
| GET | `/api/notifications` | 登录 | 站内通知与未读数 |
| POST | `/api/notifications/{id}/read` | 登录 | 标记已读 |
| POST | `/api/notifications/read-all` | 登录 | 全部已读 |
| GET | `/api/health` `/api/config` | 公开 | 健康检查 / 站点信息 |

## 10. 安全与限制

- `.env` 存密钥，已加入 `.gitignore`；接口不回传密钥；
- 密码 PBKDF2-SHA256 21 万次迭代 + 随机盐；
- 会话按 `user_id` 校验归属，越权返回 404；
- 这是本地演示服务（127.0.0.1），没有限流、审计、HTTPS，不能直接开公网；
- 步行距离来自人工整理的路网，不是测绘数据；
- 采集只抓公开页、低频少量，但管理员可以填任意 URL 让服务器请求，公网部署前必须加域名白名单（SSRF 防护）。

## 11. 我要去 + 出发提醒

```text
用户：这场我要去，我在 A3，提前 30 分钟提醒我
  → 模型调 save_intent(activity_id, origin=A3, remind_minutes_before=30)
  → 工具：resolve_place(A3) → Dijkstra 算 5 分钟
         出发时间 = 12:00 - 5 分钟 = 11:55
         提醒时间 = 12:00 - 30 分钟 = 11:30
  → 写 activity_intents（going）
  → 回答：11:55 出发、11:30 提醒
```

- **提醒线程**：`ReminderScheduler` 每 `REMINDER_INTERVAL_SECONDS`（默认 30 秒）调用 `dispatch_due`，把到点的行程转成 `notifications`，并写 `reminded_at` 防重复；服务停机期间到点的，下次启动补发（标题前缀"补发提醒"）；
- **默认提醒**：用户没说提前量时，按"步行时间 + 5 分钟"算，保证提醒时还来得及出门；
- **边界**：活动已开始/结束不保存；提醒时间已过则立刻发一条通知并说明；
- **取消**：`cancel_intent` / DELETE `/api/intents/{id}` 把状态改为 cancelled，提醒不再发送；
- **前端**：顶栏铃铛每 60 秒拉一次未读数，"我的日程"页展示出发/提醒时间并可取消。

## 12. 管理端

- 三级角色：`student` / `operator` / `admin`；`require_admin` 放行前两者，`require_super` 只放行 admin；
- 后台左侧导航七块：概览、活动、报名、采集、用户、日志、设置；运营看不到"用户管理、系统设置"；
- 概览接口 `/api/admin/overview` 一次返回六个计数 + 最近 8 条操作；
- 报名名单 `/api/admin/activities/{id}/enrollments`：确认名单 + 候补队列，支持手动加人、移出（自动候补转正并通知）、导出 CSV；
- 数据源管理支持启停、关键词过滤、删除、查看抓取历史（`crawl_runs`）；
- 每个管理动作写 `audit_logs`：活动增删改、批量操作、采集发布/合并/忽略、源修改/删除、用户修改/重置密码、设置保存；
- 设置存 `settings` 表，步行速度与提醒默认值在工具调用时读取，采集间隔由调度线程每轮读取。

## 12. 路线示意图

- `campus.py` 里维护 `MAP_JUNCTIONS`（示意图上的路口坐标，1279×1645）和 `MAP_CHAINS`（路口之间的连线）；
- 算完步行路线后，`map_points(start, end)` 在路口图上跑一次 Dijkstra，返回折线坐标；
- `walk_route` 工具和 `/api/campus/route` 都把 `map_points`、`map_size` 带给前端；
- 前端 `CampusMap` 用 `<svg viewBox>` 把影像和折线一起裁剪到路线附近：短路线自动放大，长路线显示全段；
- 没有坐标的地点（食堂、快递站等）返回空数组，前端就不显示"查看路线图"按钮；
- 坐标是人工对照示意图标的，只用于示意，不代表真实测绘位置。
