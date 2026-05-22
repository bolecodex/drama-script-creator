# drama-script-creator

小白用户请先看：[USER_GUIDE.md](USER_GUIDE.md)

中文剧本创作 CLI 与 ArkClaw/Codex Skill。它通过 NovelAdaptProxy 完成小说上传、改编任务启动、进度查询、日志查看、剧本下载，并支持人物卡/场景卡/道具卡/剧情卡整理、本地质检和远端精修。

## ArkClaw 一键安装

导入到 Gitee 后，推荐在 ArkClaw 里执行：

```bash
bash <(curl -fsSL https://gitee.com/bolecodex/drama-script-creator/raw/main/scripts/setup-gitee.sh)
```

如果暂时从 GitHub 安装，使用：

```bash
DRAMA_SCRIPT_CREATOR_REPO=https://github.com/bolecodex/drama-script-creator.git \
bash <(curl -fsSL https://raw.githubusercontent.com/bolecodex/drama-script-creator/main/scripts/setup-gitee.sh)
```

安装脚本会做三件事：

- 安装 CLI 到 `~/.drama-script-creator/.venv/bin/drama`
- 创建 `~/.local/bin/drama` 软链
- 安装 Skill 到 `${CODEX_HOME:-~/.codex}/skills/drama-script-creator`

如果 `drama` 命令不可见，把 `~/.local/bin` 加入 PATH：

```bash
export PATH="$HOME/.local/bin:$PATH"
```

可选环境变量：

```bash
DRAMA_SCRIPT_CREATOR_REPO=https://gitee.com/bolecodex/drama-script-creator.git
DRAMA_SCRIPT_CREATOR_REF=main
DRAMA_SCRIPT_CREATOR_INSTALL_ROOT="$HOME/.drama-script-creator"
DRAMA_SCRIPT_CREATOR_SKILLS_DIR="$HOME/.codex/skills"
DRAMA_SCRIPT_CREATOR_BIN_DIR="$HOME/.local/bin"
```

## .env 配置

复制示例文件：

```bash
cp .env.example .env
```

编辑 `.env`：

```bash
export VOLC_ACCESSKEY="你的火山引擎 Access Key ID"
export VOLC_SECRETKEY="你的火山引擎 Secret Access Key"
export VOLC_REGION="cn-north-1"
```

检查配置：

```bash
drama config check
```

CLI 会自动读取当前目录或上级目录里的 `.env`。如果你已经在 shell 里导出了同名环境变量，会优先使用 shell 里的值。`.env` 包含密钥，已经在 `.gitignore` 中忽略，不要提交。

## CLI 使用示例

上传小说并一键改编：

```bash
drama run novel/【小说第4章】喜欢什么花.txt --start-ep 1 --end-ep 1 --watch --out drama/喜欢什么花_剧本
```

未传 `--out` 时，CLI 会自动从原小说名推导输出目录：

```bash
drama run novel/【小说第4章】喜欢什么花.txt --start-ep 1 --end-ep 1 --watch
# 输出目录：drama/喜欢什么花_剧本
# 总稿文件：drama/喜欢什么花_剧本/喜欢什么花_剧本.txt
# 剧本资料卡：drama/喜欢什么花_剧本/cards/剧本资料卡/
```

分步执行：

```bash
drama novel upload novel/你的小说.txt
drama adapt start --novel-id <novel_id> --start-ep 1 --end-ep 30
drama job status <job_id> --watch
drama scripts pull <job_id> --out drama/<作品名>_剧本
drama cards pull <job_id> --out drama/<作品名>_剧本
```

查看日志和产物：

```bash
drama job log <job_id>
drama job artifacts <job_id>
```

章节标题预检：

```bash
drama run novel/你的小说.txt --start-ep 1 --end-ep 30 --watch
# 上传前会检测标准章节行，并自动把 `【第1章 标题】` 转成 `第1章 标题`
```

如果终端提示没有检测到 `第X章 标题`，先整理小说章节标题再上传。后端拆章失败时，任务可能长时间停在前置阶段，后续不会真正进入剧本生成和卡片整理。

剧本质检与精修：

```bash
drama scripts audit drama/<作品名>_剧本 --report drama/<作品名>_剧本/quality_report.md
drama cards pull <job_id> --out drama/<作品名>_剧本
drama scripts polish drama/<作品名>_剧本 --job-id <job_id> --out drama/<作品名>_剧本
drama scripts audit drama/<作品名>_剧本/optimized --report drama/<作品名>_剧本/optimized_quality_report.md
```

`drama run --watch` 成功后会自动保存剧本和给编剧看的剧本资料卡。`drama cards pull` 会保存 NovelAdaptProxy 的人物卡、剧情大纲、故事弧线、分集大纲原始响应到 `cards/raw/`，同时整理出可直接阅读的 `cards/剧本资料卡/*.md`；其中道具卡会从大纲里的关键道具、可用道具、画面道具等字段归一化生成。`audit` 会额外检查动作主体含糊、动作只有表情情绪、连续站桩对白等编剧反馈问题。`polish` 会自动读取 `drama/<作品名>_剧本/cards/cards.md` 或 `cards.json`，按“动作三要素、先压后爽、反派讨厌点、主线不变”的口径精修。

当没有整理出人物卡、场景卡、道具卡、剧情卡时，CLI 会在终端和 `cards/cards.md` 里写入数据警告。不要把 0 张卡片当作已完成交付；应继续查看 `drama job status <job_id> --watch`、`drama job log <job_id>` 和 `drama job artifacts <job_id>`，确认产物里出现剧本文件或分集产物后再下载整理。

默认命名会和原小说对齐并标明是剧本：`【小说第4章】喜欢什么花.txt` 会输出到 `drama/喜欢什么花_剧本`，并生成总稿 `喜欢什么花_剧本.txt`；精修后会生成 `喜欢什么花_精修剧本.txt`。

## 产物结构

一次完整改编和精修后，目录结构通常如下：

```text
drama/喜欢什么花_剧本/
├── ep_001.txt
├── 喜欢什么花_剧本.txt
├── quality_report.md
├── cards/
│   ├── cards.md
│   ├── cards.json
│   ├── 剧本资料卡/
│   │   ├── 00_资料卡总览.md
│   │   ├── 01_人物卡.md
│   │   ├── 02_场景卡.md
│   │   ├── 03_道具卡.md
│   │   ├── 04_剧情卡.md
│   │   └── 05_分集大纲.md
│   └── raw/
│       ├── personas.json
│       ├── outlines.json
│       ├── story_arcs.json
│       └── episode_outlines.json
├── _job_chat/
│   └── ep_001_prompt.md
└── optimized/
    └── ep_001.txt
```

- `ep_*.txt`：远端下载或本地整理后的分集脚本。
- `<作品名>_剧本.txt`：分集脚本汇总稿。
- `cards/cards.md` 与 `cards/cards.json`：人物卡、场景卡、道具卡、剧情卡；远端接口失败时会保留 raw 响应并在 Markdown 中标记待补充。
- `cards/剧本资料卡/`：给编剧直接看的资料卡，包含人物卡、场景卡、道具卡、剧情卡和分集大纲。
- `cards/raw/`：后台保留的 API 原始 JSON 响应，用于排查和复盘。
- `quality_report.md`：本地质检报告。
- `_job_chat/*_prompt.md`：发给远端精修的完整 prompt，便于复盘。
- `optimized/` 与 `<作品名>_精修剧本.txt`：远端成功返回精修稿时生成。

## 质检规则

`drama scripts audit` 会保留原有长对白、小说化描写、缺少卡点、分集不连续等检查，并新增编剧反馈相关问题码：

| 问题码 | 含义 |
| --- | --- |
| `ambiguous_action_subject` | 动作行以“他/她/对方/众人”等含糊主体开头，需要明确人物。 |
| `thin_action` | 动作行只有表情或情绪，缺少人物、对象、动机或可导戏行为。 |
| `static_scene` | 连续对白缺少走位、靠近、后退、道具、打断、路人反应等有效调度。 |

对白解析支持带状态标注的格式，例如：

```text
江北（嘲讽）：你对菊花这么懂啊？
老李（电话音，气急败坏）：他那是跟小静闹着玩！
```

推荐动作行写法：

```text
▲江北看着陈菊，故意停顿半拍，把全场注意力引到陈菊身上。
江北（嘲讽）：你对菊花这么懂啊？
```

通用 job_chat 调试：

```bash
drama job chat <job_id> --message-file prompt.md --out response.json
```

## Skill 调用示例

在 ArkClaw/Codex 对话里可以这样说：

```text
调用 drama-script-creator 这个技能，把 novel/我的小说.txt 改编成 1-30 集漫剧脚本。
```

```text
调用 drama-script-creator 技能，检查 drama/我的作品 目录里的剧本，按“情绪到位、脑洞吸引、前后连贯且能卡点、台词口语化、动作画面穿插、描写不小说化”的标准精修。
```

```text
调用 drama-script-creator 技能，查看 job_id=<job_id> 的日志和产物，把已经生成的剧本下载到 drama/<作品名>。
```

Skill 会优先使用仓库内 `drama` CLI，不会让 Agent 在对话里重复手写 NovelAdaptProxy API 调用。

## 开发验证

```bash
python3 -m unittest tests/test_cli.py
python3 -m py_compile drama_cli/*.py tests/test_cli.py
bash -n scripts/setup-gitee.sh
```
