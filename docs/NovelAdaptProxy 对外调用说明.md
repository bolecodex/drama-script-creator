背景与定位
NovelAdaptProxy 是 VSOP OpenAPI（ServiceCode=cdp_saas，Version=2022-08-01）下的一个统一代理接口，用于对外提供“小说改编（motion comic adaptation）”相关能力。
从代码实现看，它不是“单一业务接口”，而是一个 Multiplex Proxy：调用方通过 path_type 指定具体的业务动作（上传、启动改编、查询任务、下载产物、对话精修等），后端在同一个 HTTP 入口内做分发。
与代码的对应关系（调用链）
- 前端在 TOP 模式下，通过 frontend/src/api/topService.ts 定义的 OpenAPI Action NovelAdaptProxy 发起调用：
  - proxy(pathType, params) → novelAdaptService.NovelAdaptProxy({ path_type: pathType, ...params })
- 后端收口路由为：POST /api/top/proxy（backend/server.py）
  - top_proxy() → _dispatch_top_proxy(path_type, payload, user, request) → backend/services.py 中对应的业务函数。
基本信息
外部 OpenAPI 域名
https://open.volcengineapi.com
ServiceCode
cdp_saas
Version
2022-08-01
Action
NovelAdaptProxy
该接口对外通过 OpenAPI 网关域名访问，SDK 会自动完成 IAM 签名并路由转发；服务端内部域名不会对外暴露。
VSOP 页面上 path_type 标记为 Query 参数；而服务端实现是从 JSON body / multipart field 读取。为了兼容不同调用方式，建议通过平台提供的 OpenAPI SDK/调试台调用（会自动适配），或在自行拼请求时同时在 query 与 body/form 中都携带 path_type。
鉴权与访问控制
1) 网关鉴权（IAM）
该接口使用 网关鉴权（IAM）。仓库代码中没有实现 AK/SK 签名算法，说明签名与鉴权由 VSOP/OpenAPI 网关与其 SDK 侧完成。
推荐的对外调用方式是：使用 VSOP/OpenAPI 平台提供的调用方式（调试台或 SDK），由 SDK 自动完成签名与鉴权。
2) 白名单
VSOP 页面显示该接口开启白名单访问（调用方需在白名单内）。如需新增客户账号，请走平台/对接同学添加白名单。
3) 身份透传与隔离（x-top-* Header）
后端会使用 TOP 网关透传的用户信息做数据隔离（owner 维度）。代码逻辑为：只要请求头里存在 x-top-account-id，就按 TOP 身份处理。
Header
用途
x-top-account-id
TOP 用户/账号标识，后端用其作为 owner_id（关键开关）。
x-top-identityname
用户展示标识（通常为邮箱），用于日志/记录。
x-top-user-id
用户 ID 透传字段。
安全边界假设：/api/top/* 应当只暴露在可信的 OpenAPI/TOP 网关之后，由网关负责鉴权与注入 x-top-* 头。若绕过网关直接访问并伪造 x-top-*，后端无法校验来源。
4) 跨域
VSOP 页面显示“允许跨域访问：否”，因此不建议从浏览器前端直接跨域调用该接口。
请求格式
JSON 调用（绝大多数 path_type）
- Content-Type: application/json
- Body 至少包含：path_type
{
  "path_type": "list_jobs",
  "page": 1,
  "page_size": 20
}

multipart 上传（仅 path_type=upload）
- Content-Type: multipart/form-data
- 表单字段：
  - path_type=upload
  - file=@<novel.txt>
通用响应约定
- 大多数 path_type 返回 JSON。
- 少数 path_type 返回“非 JSON”：
  - get_job_log：返回纯文本（日志尾部最多 200KB）。
通用 JSON 响应会包含 ok 字段：
{ "ok": true, "data": "..." }

失败时通常为：
{ "ok": false, "error": "not_found" }

path_type 列表（服务端支持范围）
以下为服务端当前支持的 path_type 枚举（来自 backend/server.py::_dispatch_top_proxy）。不同 path_type 的入参与响应结构不同。
path_type
类别
说明（概览）
upload
上传
上传小说 txt，返回 novel_id（后续用于启动改编）。
adapt
执行
启动改编任务（从上传的 novel_id 开始跑流水线）。
list_jobs
任务
分页列出任务。
get_job
任务
获取单个任务详情（snapshot）。
get_job_progress
任务
获取任务进度与阶段。
get_job_artifacts
任务
获取任务产物结构。
get_job_retries
任务
获取任务重试历史。
cancel_job
任务
取消任务。
retry_job
任务
重试任务（从推断的起点重新跑）。
delete_job
任务
删除任务（受状态与 demo 任务限制）。
get_job_log
任务
获取任务日志（纯文本）。
download_job_file
下载
下载指定相对路径文件（以 base64 形式返回）。
get_outlines
查询
获取 Step2/3 相关大纲产物。
get_story_arcs
查询
获取 Step4 故事弧线产物。
get_episode_outlines
查询
获取 Step6 分集大纲。
get_personas
查询
获取人物卡（可能来自人工编辑或 KB 产物）。
get_quotes
查询
获取金句/台词库相关产物。
get_scripts
查询
获取 Step7 剧本内容与下载指引。
update_manual_personas
人工编辑
人工更新人物卡（列表形式）。
confirm_manual_edit
人工编辑
确认人工编辑完成，继续执行 Step7。
chat
对话
全局对话入口（意图识别 + 动作建议）。
job_chat
对话
面向单个 job 的精修对话。
get_job_messages
对话
获取 job 对话历史。
关键接口详解与示例
1) upload（上传）
multipart（推荐）
请求（示例）：
该处原先的 curl 示例使用的是服务端内部域名，仅用于内部调试；对外客户请使用 OpenAPI SDK（Python/Java/Go/JS）或 VSOP 调试台，由 SDK 自动完成 IAM 签名并请求 https://open.volcengineapi.com。
响应（示例）：
{ "novel_id": "<uuid>" }

JSON base64（兼容）
{
  "path_type": "upload",
  "file_name": "novel.txt",
  "file_data": "<base64>"
}

2) adapt（启动改编）
请求：
{
  "path_type": "adapt",
  "novel_id": "<novel_id>",
  "start_ep": 1,
  "end_ep": 100
}

响应（示例）：
{
  "ok": true,
  "job_id": "<novel_id>",
  "status": "queued",
  "status_url": "/api/jobs/<job_id>",
  "log_url": "/api/jobs/<job_id>/log",
  "cancel_url": "/api/jobs/<job_id>/cancel"
}

3) list_jobs（分页列出任务）
请求：
{ "path_type": "list_jobs", "page": 1, "page_size": 20 }

响应字段较多，至少包含：jobs[]、total、page、page_size。
4) get_job_progress（查询任务进度）
请求：
{ "path_type": "get_job_progress", "job_id": "<job_id>" }

响应（示例）：
{
  "ok": true,
  "job_id": "<job_id>",
  "status": "running",
  "stage": {"index": 3, "label": "摘要聚合整理"},
  "progress": {"current": 3, "total": 7, "percent": 42},
  "updated_at": 1710000000
}

5) download_job_file（下载产物文件，base64 返回）
请求：
{
  "path_type": "download_job_file",
  "job_id": "<job_id>",
  "rel": "outputs/7_episode_scripts/<novel>/<file>.txt"
}

响应：
{
  "ok": true,
  "file_name": "ep_1.txt",
  "content_type": "text/plain",
  "file_data": "<base64>"
}

6) get_job_log（获取日志，纯文本）
请求：
{ "path_type": "get_job_log", "job_id": "<job_id>" }

响应：text/plain（非 JSON）。
关于外部客户如何“直接访问”
从实现与 VSOP 页面信息看，外部客户应通过 VSOP/OpenAPI 网关发起调用，由网关完成 IAM 鉴权与注入身份头（x-top-*）。本仓库的前端同样是通过 @volcengine/console-web-sdk 调用 OpenAPI Action NovelAdaptProxy，签名细节在 SDK 内部完成。
如果需要给客户提供“可运行的 SDK 示例代码”，建议以客户侧语言栈为准（Python/Java/Go/JS），使用与 VSOP 平台一致的 OpenAPI SDK；本仓库无法从源码中导出签名算法的细节实现。

---
使用 Python SDK 调用 NovelAdaptProxy
下面示例使用火山 OpenAPI Python SDK（volcengine-python-sdk）的 UniversalApi 来调用 cdp_saas 服务下的 NovelAdaptProxy action，SDK 会自动做 IAM 签名并请求 open.volcengineapi.com。
安装依赖
pip install volcengine-python-sdk

准备环境变量（建议）
- VOLC_ACCESSKEY：子账号 AK
- VOLC_SECRETKEY：子账号 SK
- VOLC_REGION：区域（默认 cn-north-1）
如何获取火山账号的 AK/SK
客户侧调用 OpenAPI SDK 时，需要使用其火山账号对应的 Access Key ID (AK) 与 Secret Access Key (SK) 进行签名鉴权。AK/SK 由火山控制台创建与管理。
获取当前登录身份的 AK/SK（主账号或已登录的 IAM 用户）
- 登录火山引擎控制台后，点击右上角头像
- 进入 API 访问密钥
- 点击 新建密钥，即可生成 Access Key ID 与 Secret Access Key
控制台入口： https://console.volcengine.com/iam/keymanage/
获取指定 IAM 子用户的 AK/SK（推荐对外使用子账号）
- 进入 访问控制 / 用户：https://console.volcengine.com/iam/identitymanage/user
- 点击目标用户名进入用户详情
- 切换到 密钥 页签，新建密钥即可
重要：Secret Access Key 创建后通常只展示一次，请创建完成后立即保存；遗失后需要重新创建或轮转密钥。
对外最佳实践是为客户创建/使用 IAM 子用户 的 AK/SK，并仅授予调用本接口所需的最小权限（如 cdp_saas:NovelAdaptProxy）。
示例脚本（list_jobs → upload(base64) → adapt）
import base64
import os

from volcenginesdkcore.configuration import Configuration
from volcenginesdkcore.universal import UniversalApi, UniversalInfo


def new_client():
    cfg = Configuration()
    cfg.ak = os.getenv("VOLC_ACCESSKEY")
    cfg.sk = os.getenv("VOLC_SECRETKEY")
    cfg.region = os.getenv("VOLC_REGION", "cn-north-1")

    api = UniversalApi()
    api.api_client.configuration = cfg

    info = UniversalInfo(
        method="POST",
        service="cdp_saas",
        version="2022-08-01",
        action="NovelAdaptProxy",
        content_type="application/json",
    )
    return api, info


def call(api: UniversalApi, info: UniversalInfo, payload: dict):
    # payload 对应后端 /api/top/proxy 的 JSON body（至少包含 path_type）
    return api.do_call(info, payload)


if __name__ == "__main__":
    api, info = new_client()

    # 1) 列出任务
    jobs = call(api, info, {"path_type": "list_jobs", "page": 1, "page_size": 20})
    print("list_jobs=", jobs)

    # 2) 上传小说（JSON base64 方式；multipart 上传通常用于服务端直连，不建议在 OpenAPI SDK 内走）
    raw = open("novel.txt", "rb").read()
    upload_resp = call(
        api,
        info,
        {
            "path_type": "upload",
            "file_name": "novel.txt",
            "file_data": base64.b64encode(raw).decode("utf-8"),
        },
    )
    novel_id = upload_resp["novel_id"]
    print("novel_id=", novel_id)

    # 3) 启动改编
    start_resp = call(
        api,
        info,
        {"path_type": "adapt", "novel_id": novel_id, "start_ep": 1, "end_ep": 100},
    )
    print("adapt=", start_resp)

OpenAPI 网关会根据 AK/SK 所属账号自动注入身份信息（例如 x-top-account-id），调用方不需要也不应该手工构造这些 header。
漫剧子账号授权流程（外部客户）
访问入口： https://console.volcengine.com/cdp/open/page/motion_comic/main
Step1：创建子账号并授予调用权限
[图片]
[图片]
[图片]
[图片]
为子账号绑定允许调用该接口的 IAM 权限策略（示例）：
{
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["cdp_saas:NovelAdaptProxy"],
      "Resource": ["*"]
    }
  ]
}

[图片]
[图片]
[图片]
Step2：创建访问密钥（AK/SK）并在客户侧配置
[图片]
[图片]
[图片]
[图片]
将生成的 AK/SK 配置到调用脚本（建议通过环境变量 VOLC_ACCESSKEY/VOLC_SECRETKEY），即可使用上一节的 Python SDK 示例进行访问。
如果客户侧遇到网关层面的 403/签名错误，请优先排查：1）子账号是否绑定了 cdp_saas:NovelAdaptProxy 权限；2）AK/SK 是否正确；3）调用的 Region 是否与账号资源一致；4）是否满足白名单访问要求。