# 通知采集说明（B 档：公开页采集 + 人工审核）

## 1. 目标与边界

**做什么**：把学校官网"通知公告"里的活动通知，变成系统里一条条待审草稿，管理员确认后发布成活动。

**不做什么**：

- 不接学校数据库/接口（拿不到授权）；
- 不爬公众号（没有开放接口，抓取有封号风险）；
- 不绕过登录、验证码、反爬；
- 不自动发布：所有采集结果都要人工确认。

## 2. 流程

```text
列表页 (html/984/)
   │  parse_list：li.item → h2.title > a，span.category 取日期
   ▼
逐条详情页
   │  限速 1 秒/条，最多 8 条/次
   ▼
parse_detail：h1.content-title + div.art-content + "作者："
   ▼
extract_activity
   ├─ 大模型（DeepSeek）：判断是否活动，抽标题/时间/地点/主办方，时间按发布年份推断
   └─ 规则兜底：正则找「12月9日12:00」「地点：…」
   ▼
crawl_items（status=pending / not_activity / failed）
   ▼  管理员审核（可改字段）
activities（source_type=crawl，带 source_url）
   ▼
list_activities 工具 → 智能体
```

## 3. 默认解析规则

学校站点（`www.neusoft.edu.cn`）当前结构：

| 位置 | XPath | 说明 |
|---|---|---|
| 列表项 | `//li[contains(@class,'item')]` | 每条通知一个 li |
| 标题/链接 | `.//h2[contains(@class,'title')]/a` | href 相对路径，`title` 属性更完整 |
| 日期 | `.//*[contains(@class,'category')]` | 文本形如 `2026-12-03 通知公告` |
| 详情标题 | `//h1[contains(@class,'content-title')]` | |
| 详情正文 | `//div[contains(@class,'art-content')]` | |
| 作者 | 正则 `作者：xxx` | 用来填主办方 |

数据源存在 `crawl_sources` 表里，XPath 留空就用上表默认值。换一个栏目时，只要页面还是这套模板，改 `list_url` 即可。

### 新增一个数据源

```json
POST /api/admin/sources
{
  "name": "校工会新闻",
  "list_url": "https://www.neusoft.edu.cn/html/977/",
  "max_items": 10
}
```

如果目标页面模板不同，把 `item_xpath`、`link_xpath`、`meta_xpath`、`detail_body_xpath` 一起填上。

## 4. 抽取的两个通道

**大模型通道**（配置了 `LLM_API_KEY` 时）：

- 输入：标题、发布日期、作者、正文前 4000 字；
- 输出：`is_activity / title / organizer / start_at / end_at / location_name / description / confidence`；
- 时间规则写死在提示词里：`12月9日12:00` 按发布年份补全；推算日期比发布日早 30 天以上则视为下一年；报名截止时间不算活动开始时间；
- 没有明确时间的，`is_activity=false`，不生成草稿。

**规则通道**（模型不可用或返回异常）：正则找日期时间、`地点：`、`作者：`，关键词判断是否活动。

两条通道都会在 `crawl_items.extracted.method` 里标明 `llm` 或 `heuristic`，界面显示"模型抽取/规则抽取"。

## 5. 去重、限速与状态

- **去重**：`crawl_items.url` 唯一；已经发布成活动的 URL 也不会再采；
- **限速**：每条详情间隔 `CRAWL_DELAY_SECONDS`（默认 1.2 秒），每次最多 `CRAWL_MAX_ITEMS`（默认 8 条）；
- **状态**：
  - `pending` 待审核
  - `not_activity` 判定为非活动（通知、公示、规定）
  - `failed` 详情页抓取失败
  - `ignored` 管理员忽略
  - `approved` 已发布成活动
- **定时**：服务启动后每 `CRAWL_INTERVAL_MINUTES`（默认 360 分钟）跑一次；设为 0 关闭，只保留手动抓取。

## 6. 审核与发布

- 草稿卡片展示：原文标题、通知日期、抽取的活动时间/地点、置信度、原文链接；
- 点"审核发布"打开和手工新建一样的表单，**默认预填抽取结果**，管理员可改时间、换地点、补主办方；
- 发布时会把地点文字映射到校园地点库（例如"三期田径场"→运动场），映射不上就留空，智能体的路线工具会提示认不出；
- 同一条草稿不能重复发布；已发布的活动带 `source_url`，对话回答里会给出原文链接。

## 7. 合规与安全

- 只抓公开页面，User-Agent 标注为 `XiaoxiaozhiBot/0.1 (student project; local demo)`；
- 站点 `robots.txt` 返回 404（无禁止规则），仍按低频、少量抓取；
- 不保存登录态、不提交表单、不下载附件；
- 采集接口仅管理员可调用；
- 注意：管理员可以填任意 URL，服务端会去请求，这是内网演示工具的信任边界，公网部署前必须加域名白名单。

## 8. 已知限制与排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 抓取结果 0 条 | 列表页改版，XPath 失效 | 更新 `crawl_sources` 的 XPath |
| 正文乱码 | 页面编码声明错误 | 抓取器用 `apparent_encoding` 兜底，仍乱码就检查页面 |
| 时间抽错 | 通知里写了多个时间（报名截止、活动开始） | 审核时手工改 |
| 地点认不出 | 博川校区等不在软件园地点库 | 发布时改地点或忽略 |
| 外链混进列表 | 转载文章 | 已按主域名过滤，只保留 `neusoft.edu.cn` |
| 模型抽取慢 | 每条一次调用 | 每次最多 8 条；可调小 `CRAWL_MAX_ITEMS` |
