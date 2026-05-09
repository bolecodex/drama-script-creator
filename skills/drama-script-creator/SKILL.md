---
name: drama-script-creator
description: 使用中文处理小说改编剧本、漫剧脚本、NovelAdaptProxy 改编任务、剧本产物查询下载，以及剧本质检、精修、优化台词、增强卡点、压缩废话、检查前后连贯。用于需要把小说上传到 NovelAdaptProxy、启动改编、查看任务进度、拉取日志、整理/下载/优化剧本产物的场景；也用于编剧反馈、动作三要素、人物卡、场景卡、剧情卡、反派讨厌点、打脸、先抑后扬、爽感优先等短剧精修场景；不用于纯本地原创写作且无需调用改编平台的任务。
---

# 剧本创作与改编执行

这个 Skill 帮助 Codex 用中文协助用户完成“小说 -> 漫剧/剧本产物”的 API 编排、结果整理、质量质检和精修交付。优先使用仓库内 CLI `drama`，不要在对话中重复手写 OpenAPI 调用代码。

## 快速判断

- 用户要“上传小说、启动改编、查进度、下载剧本、看日志”时，使用 `drama` CLI。
- 用户要“优化剧本、精修台词、增强情绪/脑洞/卡点、检查连贯性、去掉废话和小说化描写”时，先用 `drama scripts audit`，再按需用 `drama scripts polish`。
- 用户提到编剧反馈、人物卡、场景卡、剧情卡、动作三要素、反派讨厌点、打脸、爽感优先时，读取 `references/script_quality.md` 并优先使用 `drama cards pull` + `drama scripts polish`。
- 用户只问 NovelAdaptProxy 的接口细节时，读取 `references/novel_adapt_proxy.md`。
- 用户只问剧本质量标准或精修口径时，读取 `references/script_quality.md`。
- 用户要求直接创作原创剧本且不涉及 NovelAdaptProxy 时，不要强行调用 CLI。

## 改编流程

1. 先检查配置：`drama config check`。
2. 若用户给了小说 txt，优先执行一键流程：
   `drama run <小说txt> --start-ep 1 --end-ep 100 --watch`
   默认输出到 `drama/<原小说名>_剧本`，并生成 `<原小说名>_剧本.txt` 总稿。
3. 若用户要分步控制：
   - `drama novel upload <小说txt>`
   - `drama adapt start --novel-id <novel_id> --start-ep <n> --end-ep <n>`
   - `drama job status <job_id> --watch`
   - `drama scripts pull <job_id> --out drama/<job_id>`
   - `drama cards pull <job_id> --out drama/<job_id>`
4. 任务异常时先看日志：`drama job log <job_id>`，再根据错误信息给出中文排查建议。

## 精修流程

1. 若有 `job_id`，先拉卡片：`drama cards pull <job_id> --out <输出目录>`。
2. 先质检：`drama scripts audit <剧本文件或目录> --report <输出目录>/quality_report.md`。
3. 若用户要自动精修，调用远端 job 对话：`drama scripts polish <剧本文件或目录> --job-id <job_id> --out <输出目录>`。
4. 精修后再跑一次 `drama scripts audit <输出目录>/optimized`，确认长台词、连续对白、含糊动作、站桩对白、非剧本文案和卡点问题是否减少。
5. 若 `job_chat` 字段不兼容，改用 `--payload-key content` 复试；不要覆盖原稿。

## 精修硬标准

- 情绪到位：情绪要落到动作、表情、停顿、镜头或声音。
- 脑洞吸引：每集保留并强化最大爽点、反转或悬念。
- 前后连贯且能卡点：分集、场号、人物状态要连续，结尾必须有钩子。
- 台词口语化：短句、少解释、少废话，避免书面腔。
- 长对话中穿插动作和画面，不让人物站着硬聊。
- 非对白描写精准可拍，不写小说化心理说明。
- 动作行必须有“人物 + 情绪/动机 + 行为对象/动作”，不要写“他笑得真诚”这类导演无法导戏的句子。
- 爽感优先且主线不变：先强化反派讨厌点，再让主角装弱/蓄力，最后反转打脸。
- 剧本产物名必须和原小说名对齐，并标明是剧本；不要只用 job_id 或泛化作品名作为最终交付名。

## 协作方式

- 在运行命令前，用中文说明当前步骤和目的。
- 若缺少 `VOLC_ACCESSKEY` 或 `VOLC_SECRETKEY`，提示用户配置环境变量，不要索要明文密钥。
- 下载完成后，说明输出目录和关键文件；如需要再帮助用户检查剧本内容质量。
- 对长任务可以定期查询状态，但不要伪造任务结果。

## 参考

- NovelAdaptProxy 的 path_type、认证和响应约定见 `references/novel_adapt_proxy.md`。
- 剧本质检 rubric、精修 prompt 口径和验收标准见 `references/script_quality.md`。
