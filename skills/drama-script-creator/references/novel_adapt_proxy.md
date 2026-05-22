# NovelAdaptProxy 参考

NovelAdaptProxy 是 VSOP OpenAPI 下的统一代理接口，用于小说改编、任务查询、日志获取、产物下载和对话精修。对外调用依赖 OpenAPI SDK 完成 IAM 签名。

## 固定参数

- 外部域名：`https://open.volcengineapi.com`
- ServiceCode：`cdp_saas`
- Version：`2022-08-01`
- Action：`NovelAdaptProxy`
- 推荐区域：`cn-north-1`

## 认证

CLI 只读取环境变量：

- `VOLC_ACCESSKEY`
- `VOLC_SECRETKEY`
- `VOLC_REGION`，未设置时默认 `cn-north-1`

不要手工构造 `x-top-*` 头；OpenAPI 网关会根据 AK/SK 所属账号注入身份信息。若出现 403 或签名错误，优先检查 IAM 权限 `cdp_saas:NovelAdaptProxy`、AK/SK、Region 和白名单。

## 常用 path_type

- `upload`：上传小说 txt。CLI 使用 JSON base64 方式，响应包含 `novel_id`。
- `adapt`：启动改编任务，参数包含 `novel_id`、`start_ep`、`end_ep`。
- `get_job_progress`：查询任务进度。
- `get_job_artifacts`：获取任务产物结构。
- `get_job_log`：获取任务日志，可能返回纯文本而不是 JSON。
- `download_job_file`：按相对路径下载产物，响应包含 base64 的 `file_data`。
- `get_personas`：获取人物卡中间产物。
- `get_outlines`：获取 Step2/3 剧情大纲中间产物。
- `get_story_arcs`：获取 Step4 故事弧线中间产物。
- `get_episode_outlines`：获取 Step6 分集大纲中间产物。
- `get_quotes`：获取金句/台词库相关产物。
- `get_scripts`：获取 Step7 剧本内容与下载指引。
- `job_chat`：面向单个 job 的对话精修入口，CLI 默认发送 `job_id` 与 `message`。
- `get_job_messages`：获取 job 对话历史。

## CLI 映射

- `drama config check` -> 本地配置检查。
- `drama novel upload <txt>` -> `upload`。
- `drama adapt start --novel-id <id> --start-ep <n> --end-ep <n>` -> `adapt`。
- `drama job status <job_id> --watch` -> `get_job_progress`。
- `drama job log <job_id>` -> `get_job_log`。
- `drama job artifacts <job_id>` -> `get_job_artifacts`。
- `drama job chat <job_id> --message-file <prompt.md>` -> `job_chat`。
- `drama scripts pull <job_id> --out <dir>` -> `get_scripts` + `download_job_file`，必要时回退读取 `get_job_artifacts`。
- `drama cards pull <job_id> --out <dir>` -> `get_personas` + `get_outlines` + `get_story_arcs` + `get_episode_outlines`，写入给编剧看的 `cards/剧本资料卡/*.md`，包含人物卡、场景卡、道具卡、剧情卡和分集大纲；道具卡从大纲里的关键道具/可用道具字段归一化生成，同时在 `cards/raw/*.json` 保留原始响应。
- `drama scripts audit <file-or-dir>` -> 本地剧本质量质检，不调用远端。
- `drama scripts polish <file-or-dir> --job-id <job_id>` -> 本地质检 + `job_chat` 精修。
- `drama run <txt> --watch --out <dir>` -> 上传、启动、等待、下载的一键编排。

## 响应约定

大多数接口返回 JSON，失败时常见格式为：

```json
{ "ok": false, "error": "not_found" }
```

`get_job_log` 可能返回纯文本。`download_job_file` 的 `file_data` 需要 base64 解码后落盘。
