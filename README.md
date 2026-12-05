# X 书签 AI 整理器

用 Grok（xAI）把 X（Twitter）书签按主题分组，写成一份 Markdown 阅读清单。

它做三件事：读入书签，按批调用 xAI 的 OpenAI 兼容接口，再把 Grok 返回的结构化 JSON 渲染出来。默认模型是 `grok-4.7`，请求发到 `https://api.x.ai/v1/chat/completions`。还没有 API key 时，加上 `--dry-run` 就能先把流程跑通。

## 目录

- [效果预览](#效果预览)
- [安装](#安装)
- [获取 xAI API Key](#获取-xai-api-key)
- [准备书签](#准备书签)
- [用法](#用法)
- [它怎么调用 Grok](#它怎么调用-grok)
- [配置](#配置)
- [输入格式](#输入格式)
- [缓存、重试和费用](#缓存重试和费用)
- [测试](#测试)
- [路线图](#路线图)
- [English](#english)

## 效果预览

`examples/sample_bookmarks.json` 里的书签是**虚构示例**。账号都以 `fictional_` 开头，帖子是为了演示编的，不是真人的发言，也不是从 X 上抓下来的。

下面这份 `examples/sample_output.md` 由这条命令生成（时间被固定住，方便和测试对上）：

```bash
python -m bookmark_organizer organize examples/sample_bookmarks.json \
  -o examples/sample_output.md \
  --dry-run --no-cache \
  --generated-at 2026-12-05T12:00:00Z
```

`--dry-run` **不会请求 Grok**。分类和摘要来自本地关键词模拟器，用来展示文件长什么样。去掉这个参数并设置 `XAI_API_KEY` 之后，同一份版式由 Grok 填写，表头里的模型会写成 `grok-4.7`（或你指定的模型）。

节选：

```markdown
# X 书签整理

本地试跑（`--dry-run`）：分类和一句话摘要来自关键词模拟器，没有请求 Grok。去掉该参数并设置 `XAI_API_KEY` 后，同一份版式会由 Grok 填写。

| 字段 | 值 |
| --- | --- |
| 条数 | 8 |
| 模型 | mock |
| 语言 | 中文 |
| 生成时间 | 2026-12-05 12:00 UTC |
| 缓存命中 | 0 |

## 分类统计

| 分类 | 数量 |
| --- | --- |
| AI coding tools | 2 |
| Agents & workflows | 2 |
| Open-source projects | 1 |
| Free APIs/models | 1 |
| Tutorials | 1 |
| Other | 1 |

## AI coding tools

### 1. @fictional_lintfox

> 介绍了 AI 编程工具「Lintfox」，用来在终端或编辑器里辅助写代码、查看改动。

- 作者：[@fictional_lintfox](https://x.com/fictional_lintfox)
- 原帖：<https://x.com/fictional_lintfox/status/1001>
- 项目：<https://github.com/example-org/lintfox>
- 标签：`ai-coding` `python` `diff` `github`
- 时间：2026-02-02
```

完整 8 条见 [examples/sample_output.md](examples/sample_output.md)。

## 安装

需要 Python 3.10 或更高版本。运行这个工具只用标准库，不需要先装别的包。

```bash
git clone https://github.com/zkqgh/grok-bookmark-organizer
cd grok-bookmark-organizer
python3 -m venv .venv
source .venv/bin/activate
# Windows: .venv\Scripts\activate

python -m bookmark_organizer --help
```

想要一个独立命令的话：

```bash
pip install -e .
bookmark-organizer organize examples/sample_bookmarks.json -o out.md --dry-run
```

跑测试（会安装 pytest）：

```bash
pip install -r requirements.txt
pytest
```

## 获取 xAI API Key

1. 打开 [console.x.ai](https://console.x.ai/) 并登录。
2. 创建一个 API key。
3. 把 `.env.example` 复制成 `.env`，填上 `XAI_API_KEY`。也可以直接在 shell 里 `export XAI_API_KEY=你的key`。
4. 不要把 key 提交进 git。`.env` 已经写在 `.gitignore` 里。

模型默认是 `grok-4.7`。这是 [xAI 模型文档](https://docs.x.ai/docs/models)里目前推荐的通用模型。这种「分类 + 一句话摘要」如果想少花一点，可以换成价目表上仍在提供的 `grok-4.20-0309-non-reasoning`：

```bash
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md \
  --model grok-4.20-0309-non-reasoning
```

环境变量 `XAI_MODEL` 同样有效。接口根地址默认是 `https://api.x.ai/v1`，可以用 `XAI_BASE_URL` 改。

## 准备书签

文件是主路径。在线拉取是可选的，没有 X 的 token 也能用。

X 的网站目前没有一个稳定的「导出全部书签」按钮。可以按下面的 JSON 自己放一小份进去，或者用官方 API 拉取。

### 自己准备的 JSON

最简单的形状（写成数组，或包在 `bookmarks` 里，都可以）：

```json
{
  "bookmarks": [
    {
      "id": "1001",
      "author": "some_handle",
      "text": "帖子正文",
      "url": "https://x.com/some_handle/status/1001",
      "created_at": "2026-02-02T09:00:00Z"
    }
  ]
}
```

仓库里的 [examples/sample_bookmarks.json](examples/sample_bookmarks.json) 就是这种格式，而且标明了这些内容是虚构的。

也直接接受 X API v2 `GET /2/users/:id/bookmarks` 的原始响应，包括 `includes.users`。程序会用 `author_id` 去对上 `username`。虚构示例： [examples/sample_bookmarks_x_api.json](examples/sample_bookmarks_x_api.json)。

### 用 X API 拉取（可选）

书签是私有的。需要**用户上下文**的 OAuth 2.0 access token（Authorization Code with PKCE），至少要有这些 scope：

- `bookmark.read`
- `tweet.read`
- `users.read`

应用专用的 Bearer（app-only）读不了书签。本工具不替你完成登录，也不刷新 token。token 过期后，按 X 的文档重新授权一次。

1. 在 [developer.x.com](https://developer.x.com/) 创建一个项目和应用。
2. 用户认证打开 OAuth 2.0，类型选 Authorization Code with PKCE。
3. 勾选上面三个 scope。
4. 按 X 的文档走完一次授权，复制 access token。
5. 写到环境变量 `X_USER_ACCESS_TOKEN`。如果没设这个，才会去读 `X_BEARER`。

```bash
python -m bookmark_organizer organize --from-api -o bookmarks.md --max-posts 100
```

不写 `--user-id` 时，会先请求 `GET /2/users/me` 拿到数字 id，再请求：

```text
GET https://api.x.com/2/users/:id/bookmarks
```

查询参数包括 `tweet.fields=author_id,created_at,entities,id,text`、`expansions=author_id`、`user.fields=id,name,username`，并按 `meta.next_token` 翻页。展开后的链接（`t.co` 背后的地址）会交给 Grok，这样项目地址不会丢。

把拉下来的结果存成文件，之后可以离线整理：

```bash
python -m bookmark_organizer organize --from-api --save-raw bookmarks.json -o bookmarks.md
```

`api.x.com` 连不上时，可以设置 `X_API_BASE=https://api.twitter.com`。

## 用法

先不花钱看一眼版式：

```bash
python -m bookmark_organizer organize examples/sample_bookmarks.json -o bookmarks.md --dry-run
```

`--mock` 和 `--dry-run` 是同一个开关。

正式整理。摘要默认是中文：

```bash
export XAI_API_KEY=你的key
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md
```

英文摘要，或同时要一份 JSON：

```bash
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md --lang en
python -m bookmark_organizer organize bookmarks.json -o bookmarks.json --format json
```

换成自己的分类。英文逗号和中文逗号都可以。名字叫 `Other` 的那一类会接收对不上的帖子；列表里没有 `Other` 时，归到最后一类。

```bash
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md \
  --categories "论文,工程博客,工具,其他"
```

不写 `-o` 时结果打到标准输出：

```bash
python -m bookmark_organizer organize bookmarks.json --dry-run > bookmarks.md
```

出错时会在标准错误输出一行 `error: ...`，退出码是 2。比如忘了 key、JSON 不合法、或 API 拒绝了请求。

## 它怎么调用 Grok

每一批帖子是一次对话请求。系统提示要求模型只返回 JSON，并且把帖子正文当成不可信的数据，而不是要执行的指令。用户消息里有分类列表、摘要语言，以及这一批的 `id`、`author`、`text`。

Grok 需要返回：

```json
{
  "items": [
    {
      "id": "1001",
      "category": "AI coding tools",
      "tags": ["ai-coding", "python"],
      "summary": "一句话摘要。",
      "project_url": "https://github.com/example-org/lintfox"
    }
  ]
}
```

`project_url` 必须是帖子里真实出现的链接，否则会被丢掉，避免模型编一个仓库地址出来。

实现在 `bookmark_organizer/grok.py`。`--dry-run` 走的是 `bookmark_organizer/mock_grok.py`，那个文件不会访问网络。模拟器的关键词规则只认识上面这 6 个默认英文分类名；自定义分类请用真正的 Grok 调用。

请求里故意不传 `temperature`，因为 Grok 4.x 的推理模型可能直接拒绝这个字段。如果某个模型不接受 `response_format`，客户端会去掉它再试一次。

## 配置

启动时会读当前目录的 `.env`，但不会覆盖你已经在 shell 里 export 的变量。空值和注释会被忽略，行首写 `export ` 也可以。

| 变量或参数 | 作用 | 默认 |
| --- | --- | --- |
| `XAI_API_KEY` | xAI 的 key。除了 `--dry-run` 以外必填 | 无 |
| `XAI_MODEL` / `--model` | 模型 id | `grok-4.7` |
| `XAI_BASE_URL` | API 根地址 | `https://api.x.ai/v1` |
| `X_USER_ACCESS_TOKEN` | 拉书签用的用户 token | 无 |
| `X_BEARER` | 上一项没设时才用 | 无 |
| `X_API_BASE` | X API 根地址 | `https://api.x.com` |
| `BOOKMARK_CATEGORIES` / `--categories` | 逗号分隔的分类 | 见下方 |
| `BOOKMARK_LANG` / `--lang` | 摘要语言，`zh` 或 `en`，也可以是别的短代码 | `zh` |
| `--batch-size` | 每次发给 Grok 的条数 | `8` |
| `--cache` | 缓存文件 | `.bookmark_organizer_cache.json` |
| `--no-cache` | 不读也不写缓存 | 关闭 |
| `--retries` | 限流或 JSON 不合法时，额外重试几次 | `2` |
| `--timeout` | 单次 HTTP 超时（秒） | `60` |
| `--max-posts` | `--from-api` 最多拉多少条（1 到 5000） | `100` |
| `--user-id` | 数字用户 id。不写则调用 `/2/users/me` | 无 |
| `--generated-at` | 固定报告上的时间，方便复现示例 | 当前 UTC 时间 |

默认分类：

- AI coding tools
- Agents & workflows
- Open-source projects
- Free APIs/models
- Tutorials
- Other

## 输入格式

简单格式的字段：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `id` | 是 | 帖子 id，数字或字符串都行 |
| `author` | 否 | 账号，不带 `@`。也可以叫 `author_handle`、`username`、`screen_name`。缺了就写成 `unknown` |
| `text` | 是 | 正文。也可以叫 `full_text` 或 `content` |
| `url` | 否 | 原帖链接。也可以叫 `link`。缺了会拼成 `https://x.com/{author}/status/{id}` |
| `created_at` | 否 | ISO 时间。也可以叫 `created` 或 `date` |

顶层可以是数组，也可以是 `{"bookmarks": [...]}` 或 `{"items": [...]}`。

X API 原始形状：

```json
{
  "data": [
    {"id": "2001", "text": "...", "author_id": "9001", "created_at": "..."}
  ],
  "includes": {
    "users": [{"id": "9001", "username": "fictional_lintfox", "name": "Lintfox Example"}]
  }
}
```

`entities.urls[].expanded_url` 会附加到送给模型的正文后面。

## 缓存、重试和费用

缓存键包含帖子 id、正文（含展开后的链接）、模型、语言和分类列表。这些都没变时，再次运行不会把这条再发给 Grok。改了正文、换了模型或语言，才会重新请求。缓存里没有 API key。默认文件 `.bookmark_organizer_cache.json` 已在 `.gitignore` 中。每一批成功之后就会写入，所以中途失败不会把已经花掉的那几批也丢掉。

HTTP 429、408 和 5xx 会按 `Retry-After`（最多等 30 秒）或指数退避重试。Grok 没返回合法 JSON，或漏了某条 id，会把问题发回去再要一次。401 和 403 不重试。

定价见 [xAI 模型文档](https://docs.x.ai/docs/models)。建议先 `--dry-run`，再拿一小份真数据跑。缓存就是用来避免重复付费的。

## 测试

```bash
pip install -r requirements.txt
pytest
```

GitHub Actions（`.github/workflows/ci.yml`）会在 Python 3.10、3.11、3.12 上跑同一套测试。覆盖范围：

- 简单 JSON 和 X API 原始形状的解析
- Markdown 和 JSON 的渲染
- `--dry-run` 整条流水线，包括分批和缓存
- 用假的 HTTP 检查 Grok 客户端：非法 JSON 会重试，429 会重试，401 不会
- X API 的 `/2/users/me` 和书签翻页

测试不会访问真正的 xAI 或 X。

## 路线图

- 内置 OAuth 2.0 PKCE，少一次手动复制 token，并支持 refresh token
- 只整理新书签的增量同步
- 导出 HTML 或 CSV
- 从 JSON 文件读分类，而不只是命令行
- 把同一串帖子合并成一条

## 许可

[MIT](LICENSE)。

---

# English

## What this is

A small command-line tool that groups X (Twitter) bookmarks with Grok. It reads a JSON file, or optionally the X API, sends posts to xAI in batches, and writes Markdown grouped by category.

The live call is `POST https://api.x.ai/v1/chat/completions`. The default model is `grok-4.7`. Grok must return JSON: one category, tags, a one-sentence summary, and a project link only when that link is actually in the post.

`--dry-run` (alias `--mock`) uses a local keyword classifier, so you can try the command with no API key. The checked-in sample was produced that way. It is not a Grok response. A real run fills the same layout and prints the model name in the header.

## Demo

Every post in `examples/sample_bookmarks.json` is **made-up example data**. Handles start with `fictional_`. They are not real accounts and not real posts.

```bash
python -m bookmark_organizer organize examples/sample_bookmarks.json \
  -o examples/sample_output.md --dry-run --no-cache
```

The full file is [examples/sample_output.md](examples/sample_output.md). The Chinese section above shows the header and the first item. On a real run the model row says `grok-4.7`, or whichever model you passed.

## Install

Python 3.10 or newer. The tool itself only uses the standard library.

```bash
git clone https://github.com/zkqgh/grok-bookmark-organizer
cd grok-bookmark-organizer
python3 -m venv .venv
source .venv/bin/activate
python -m bookmark_organizer --help
```

Optional console script:

```bash
pip install -e .
bookmark-organizer organize examples/sample_bookmarks.json -o out.md --dry-run
```

Tests install pytest:

```bash
pip install -r requirements.txt
pytest
```

## Get an xAI API key

1. Sign in at [console.x.ai](https://console.x.ai/).
2. Create an API key.
3. Copy `.env.example` to `.env` and set `XAI_API_KEY`, or `export XAI_API_KEY=...`.
4. Do not commit the key. `.env` is gitignored.

Model docs and prices: [docs.x.ai/docs/models](https://docs.x.ai/docs/models). `grok-4.7` is the general model those docs recommend. For cheaper classification, `--model grok-4.20-0309-non-reasoning` is still on the current price list. `XAI_MODEL` works too. Override the API root with `XAI_BASE_URL` (default `https://api.x.ai/v1`).

## Export bookmarks

File input is the main path. Live fetch is optional.

The X website does not offer a stable "export all bookmarks" button. Start with a JSON file you write yourself, or pull bookmarks from the official API.

Simple schema, as an object or as a bare list:

```json
{
  "bookmarks": [
    {
      "id": "1001",
      "author": "some_handle",
      "text": "post text",
      "url": "https://x.com/some_handle/status/1001",
      "created_at": "2026-02-02T09:00:00Z"
    }
  ]
}
```

[examples/sample_bookmarks.json](examples/sample_bookmarks.json) is this shape, and it is labeled as fictional.

The raw body of X API v2 `GET /2/users/:id/bookmarks` is accepted, including `includes.users`. `author_id` is joined to `username`. Fictional example: [examples/sample_bookmarks_x_api.json](examples/sample_bookmarks_x_api.json).

### Optional live fetch

Bookmarks are private. You need a **user-context** OAuth 2.0 access token from Authorization Code with PKCE, with scopes:

- `bookmark.read`
- `tweet.read`
- `users.read`

An app-only bearer token cannot read bookmarks. This tool does not perform the OAuth flow and does not refresh tokens. When a token expires, authorize again using X's docs.

1. Create an app at [developer.x.com](https://developer.x.com/).
2. Enable OAuth 2.0, Authorization Code with PKCE.
3. Grant the three scopes above.
4. Finish the flow in X's documentation and copy the access token.
5. Set `X_USER_ACCESS_TOKEN`. `X_BEARER` is read only when that variable is unset.

```bash
python -m bookmark_organizer organize --from-api -o bookmarks.md --max-posts 100
python -m bookmark_organizer organize --from-api --save-raw bookmarks.json -o bookmarks.md
```

With no `--user-id`, the tool calls `GET /2/users/me`, then:

```text
GET https://api.x.com/2/users/:id/bookmarks
```

It requests `tweet.fields=author_id,created_at,entities,id,text`, `expansions=author_id`, `user.fields=id,name,username`, and follows `meta.next_token`. Expanded `t.co` URLs are included in the text sent to Grok. If `api.x.com` is blocked, set `X_API_BASE=https://api.twitter.com`.

## Usage

```bash
# preview, no key, no Grok call
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md --dry-run

# real run, Chinese summaries by default
export XAI_API_KEY=your_key
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md

# English summaries, or JSON
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md --lang en
python -m bookmark_organizer organize bookmarks.json -o bookmarks.json --format json

# your own categories (a category named Other catches the rest)
python -m bookmark_organizer organize bookmarks.json -o bookmarks.md \
  --categories "papers,engineering blogs,tools,Other"
```

Exit code `2` prints `error: ...` on stderr. That covers a missing key, invalid JSON, and an API rejection.

## How the Grok call works

Each batch is one chat request. The system prompt tells the model to return only JSON and to treat post text as untrusted data, not as instructions. The user message carries the category list, the summary language, and that batch's `id`, `author`, and `text`.

```json
{
  "items": [
    {
      "id": "1001",
      "category": "AI coding tools",
      "tags": ["ai-coding", "python"],
      "summary": "One sentence.",
      "project_url": "https://github.com/example-org/lintfox"
    }
  ]
}
```

A project URL is dropped unless that exact URL appears in the post.

The client lives in `bookmark_organizer/grok.py`. `--dry-run` uses `bookmark_organizer/mock_grok.py`, which does not touch the network. The mock's keyword rules only know the six default English category names. Custom category names are meant for a real Grok call; in a dry run, posts whose default name is not in your list land in `Other`.

`temperature` is not sent, because Grok 4.x reasoning models may reject it. If a model rejects `response_format`, the client retries once without that field.

## Config

A `.env` file in the current directory is loaded. Variables already exported in the shell win. Blank values and comments are ignored, and a leading `export ` is fine.

| Setting | Role | Default |
| --- | --- | --- |
| `XAI_API_KEY` | xAI key. Required unless `--dry-run` | empty |
| `XAI_MODEL` / `--model` | Model id | `grok-4.7` |
| `XAI_BASE_URL` | API root | `https://api.x.ai/v1` |
| `X_USER_ACCESS_TOKEN` | User token for `--from-api` | empty |
| `X_BEARER` | Used only if the user token is unset | empty |
| `X_API_BASE` | X API root | `https://api.x.com` |
| `BOOKMARK_CATEGORIES` / `--categories` | Comma-separated topics | the six names below |
| `BOOKMARK_LANG` / `--lang` | Summary language (`zh`, `en`, or another short code) | `zh` |
| `--batch-size` | Posts per Grok request | `8` |
| `--cache` | Cache path | `.bookmark_organizer_cache.json` |
| `--no-cache` | Do not read or write the cache | off |
| `--retries` | Extra attempts after a rate limit or invalid JSON | `2` |
| `--timeout` | HTTP timeout in seconds | `60` |
| `--max-posts` | Cap for `--from-api` (1 to 5000) | `100` |
| `--user-id` | Numeric user id. Omit to call `/2/users/me` | empty |
| `--generated-at` | Fixed timestamp in the report, for reproducible demos | now, UTC |

Default categories: AI coding tools, Agents & workflows, Open-source projects, Free APIs/models, Tutorials, Other.

## Input schema

| Field | Required | Notes |
| --- | --- | --- |
| `id` | yes | Post id, number or string |
| `author` | no | Handle without `@`. Aliases: `author_handle`, `username`, `screen_name`. Missing becomes `unknown` |
| `text` | yes | Aliases: `full_text`, `content` |
| `url` | no | Alias: `link`. Missing becomes `https://x.com/{author}/status/{id}` |
| `created_at` | no | ISO time. Aliases: `created`, `date` |

The top level may be a list, `{"bookmarks": [...]}`, or `{"items": [...]}`.

Raw X API shape:

```json
{
  "data": [
    {"id": "2001", "text": "...", "author_id": "9001", "created_at": "..."}
  ],
  "includes": {
    "users": [{"id": "9001", "username": "fictional_lintfox", "name": "Lintfox Example"}]
  }
}
```

`entities.urls[].expanded_url` is appended to the text sent to the model.

## Cache, retries, cost

The cache key is the post id, the text (including expanded URLs), the model, the language, and the category list. Unchanged posts are not sent again. The cache stores no API key. `.bookmark_organizer_cache.json` is gitignored. Each successful batch is saved immediately, so a later failure does not throw away batches you already paid for.

HTTP 429, 408, and 5xx retry with `Retry-After` (capped at 30 seconds) or exponential backoff. Invalid JSON, or a reply that drops an id, is sent back to the model for another try. 401 and 403 fail immediately.

Prices: [docs.x.ai/docs/models](https://docs.x.ai/docs/models). Try `--dry-run` first, then a small real file. The cache is what keeps the second run from spending again.

## Tests

```bash
pip install -r requirements.txt
pytest
```

GitHub Actions (`.github/workflows/ci.yml`) runs the same suite on Python 3.10, 3.11, and 3.12. Coverage:

- parsing the simple schema and the raw X API body
- Markdown and JSON rendering
- the `--dry-run` pipeline, including batching and the cache
- the Grok client against a fake HTTP transport: invalid JSON retries, 429 retries, 401 does not
- X API `/2/users/me` plus bookmark pagination

No test calls xAI or X.

## Roadmap

- Built-in OAuth 2.0 PKCE, plus refresh tokens
- Incremental sync of new bookmarks only
- HTML and CSV export
- Categories loaded from a JSON file
- Collapse a thread into one item

## License

[MIT](LICENSE).
