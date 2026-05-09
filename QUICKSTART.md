# drama-script-creator 小白使用说明

这份说明给第一次使用的同学看。你不需要理解代码，也不需要记很多命令，按步骤做就能把小说 txt 转成短剧/漫剧剧本。

## 这个技能能做什么

- 把小说 txt 上传到改编服务。
- 自动生成分集剧本。
- 自动生成和原小说名对应的剧本目录，例如 `drama/喜欢什么花_剧本`。
- 生成分集稿、总稿、人物卡/场景卡/剧情卡、质检报告。
- 按编剧反馈精修剧本，比如动作三要素、人物动起来、反派讨厌点、先压后爽、打脸爽感。

## 使用前准备

你需要准备 3 样东西：

1. 一个能运行 Agent 的环境：
   - 火山 ArkClaw 企业版里的 Hermes Agent；或
   - Trae。
2. 一个小说 txt 文件，例如：
   ```text
   novel/我的小说.txt
   ```
3. 火山引擎密钥：
   ```bash
   VOLC_ACCESSKEY
   VOLC_SECRETKEY
   ```

如果你不知道密钥是什么，先找团队里负责火山引擎账号的人要。不要把密钥发到群里，也不要提交到 Git。

## 路径 A：在 ArkClaw 企业版 Hermes Agent 使用

### 第 1 步：打开 Hermes Agent

进入火山 ArkClaw 企业版，打开集成的 Hermes Agent。

### 第 2 步：安装技能

在 Hermes Agent 的终端里执行：

```bash
DRAMA_SCRIPT_CREATOR_REPO=https://github.com/bolecodex/drama-script-creator.git \
bash <(curl -fsSL https://raw.githubusercontent.com/bolecodex/drama-script-creator/main/scripts/setup-gitee.sh)
```

如果公司网络不能访问 GitHub，可以改用 Gitee 镜像安装：

```bash
bash <(curl -fsSL https://gitee.com/bolecodex/drama-script-creator/raw/main/scripts/setup-gitee.sh)
```

### 第 3 步：配置密钥

在项目目录里新建 `.env` 文件，内容如下：

```bash
export VOLC_ACCESSKEY="你的火山引擎 Access Key ID"
export VOLC_SECRETKEY="你的火山引擎 Secret Access Key"
export VOLC_REGION="cn-north-1"
```

然后在终端里执行：

```bash
source .env
drama config check
```

看到配置检查通过，就可以继续。

### 第 4 步：放入小说文件

建议把小说放到 `novel/` 目录里，例如：

```text
novel/我的小说.txt
```

### 第 5 步：直接让 Hermes Agent 生成剧本

对 Hermes Agent 说：

```text
调用 drama-script-creator 技能，把 novel/我的小说.txt 改编成 1-30 集短剧剧本。生成后帮我拉取人物卡、场景卡、剧情卡，并做质检和精修。
```

如果只想先生成前 3 集，可以说：

```text
调用 drama-script-creator 技能，把 novel/我的小说.txt 改编成 1-3 集短剧剧本。剧本名字要和原小说对齐，并标明是剧本。
```

## 路径 B：在 Trae 使用

### 第 1 步：打开项目

在 Trae 里打开这个项目目录。

### 第 2 步：打开终端并安装技能

在 Trae 终端里执行：

```bash
DRAMA_SCRIPT_CREATOR_REPO=https://github.com/bolecodex/drama-script-creator.git \
bash <(curl -fsSL https://raw.githubusercontent.com/bolecodex/drama-script-creator/main/scripts/setup-gitee.sh)
```

如果 GitHub 访问不稳定，可以用 Gitee：

```bash
bash <(curl -fsSL https://gitee.com/bolecodex/drama-script-creator/raw/main/scripts/setup-gitee.sh)
```

### 第 3 步：配置密钥

在项目目录新建 `.env`：

```bash
export VOLC_ACCESSKEY="你的火山引擎 Access Key ID"
export VOLC_SECRETKEY="你的火山引擎 Secret Access Key"
export VOLC_REGION="cn-north-1"
```

然后执行：

```bash
source .env
drama config check
```

### 第 4 步：让 Trae Agent 生成剧本

把小说 txt 放到 `novel/` 目录后，对 Trae Agent 说：

```text
调用 drama-script-creator 技能，把 novel/我的小说.txt 改编成 1-30 集短剧剧本。生成后帮我做质检和精修。
```

## 4 个常用对话模板

### 1. 第一次生成剧本

```text
调用 drama-script-creator 技能，把 novel/我的小说.txt 改编成 1-30 集短剧剧本。生成后帮我拉取人物卡、场景卡、剧情卡，并做质检和精修。
```

### 2. 只生成少量集数试跑

```text
调用 drama-script-creator 技能，把 novel/我的小说.txt 改编成 1-3 集短剧剧本。剧本产物名必须和原小说名对齐，并标明是剧本。
```

### 3. 检查已有剧本质量

```text
调用 drama-script-creator 技能，检查 drama/我的小说_剧本 目录里的剧本，重点看动作是否清楚、人物有没有动起来、有没有站桩对白、结尾有没有卡点。
```

### 4. 按编剧反馈精修

```text
调用 drama-script-creator 技能，根据编剧反馈精修 drama/我的小说_剧本 目录里的剧本。要求动作三要素清楚，强化反派讨厌点，先压后爽，主线不变，中间桥段可以改得更爽。
```

如果任务卡住或你想看进度，可以说：

```text
调用 drama-script-creator 技能，查看最近这个改编任务的状态、日志和可下载产物。
```

## 生成结果在哪里

默认会生成在：

```text
drama/原小说名_剧本/
```

常见文件如下：

```text
drama/我的小说_剧本/
├── ep_001.txt                 # 第 1 集分集稿
├── ep_002.txt                 # 第 2 集分集稿
├── 我的小说_剧本.txt           # 汇总总稿
├── quality_report.md          # 质检报告
├── cards/
│   ├── cards.md               # 人物卡、场景卡、剧情卡
│   └── cards.json
└── optimized/
    └── ep_001.txt             # 精修稿，远端成功返回时生成
```

如果原小说名是：

```text
novel/【小说第4章】喜欢什么花.txt
```

输出目录通常是：

```text
drama/喜欢什么花_剧本/
```

## 常见问题

### 1. 提示找不到 `drama` 命令怎么办？

先执行：

```bash
export PATH="$HOME/.local/bin:$PATH"
drama config check
```

如果还是不行，重新执行安装命令。

### 2. 提示缺少 `VOLC_ACCESSKEY` 或 `VOLC_SECRETKEY` 怎么办？

说明密钥没有配置成功。检查 `.env` 文件是否存在，并执行：

```bash
source .env
drama config check
```

### 3. 小说文件应该放在哪里？

建议放在 `novel/` 目录，例如：

```text
novel/我的小说.txt
```

然后让 Agent 使用这个路径。

### 4. 生成很慢怎么办？

小说改编是远端任务，时间会受小说长度、集数和服务排队影响。你可以让 Agent 帮你查看状态：

```text
调用 drama-script-creator 技能，查看这个任务的状态和日志。
```

### 5. 精修没有生成 `optimized/` 怎么办？

有时远端精修接口只返回操作建议，不直接返回精修稿。遇到这种情况，可以让 Agent 基于本地质检报告和卡片，直接在本地重写一版合规剧本。

可以这样说：

```text
调用 drama-script-creator 技能，远端精修没有返回剧本文本，请基于原稿、quality_report.md 和 cards/cards.md 本地精修一版合规剧本。
```

