# drama-script-creator

中文剧本创作 CLI 与 ArkClaw/Codex Skill。它通过 NovelAdaptProxy 完成小说上传、改编任务启动、进度查询、日志查看、剧本下载，并支持对已生成剧本做本地质检和远端精修。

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

在当前 shell 生效：

```bash
source .env
drama config check
```

`.env` 包含密钥，已经在 `.gitignore` 中忽略，不要提交。

## CLI 使用示例

上传小说并一键改编：

```bash
source .env
drama run novel/你的小说.txt --start-ep 1 --end-ep 30 --watch --out drama/你的作品名
```

分步执行：

```bash
drama novel upload novel/你的小说.txt
drama adapt start --novel-id <novel_id> --start-ep 1 --end-ep 30
drama job status <job_id> --watch
drama scripts pull <job_id> --out drama/<作品名>
```

查看日志和产物：

```bash
drama job log <job_id>
drama job artifacts <job_id>
```

剧本质检与精修：

```bash
drama scripts audit drama/<作品名> --report drama/<作品名>/quality_report.md
drama scripts polish drama/<作品名> --job-id <job_id> --out drama/<作品名>
drama scripts audit drama/<作品名>/optimized --report drama/<作品名>/optimized_quality_report.md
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
