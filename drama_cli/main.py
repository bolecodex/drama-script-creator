from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import click
import click.decorators as click_decorators
import typer
from rich.console import Console
from rich.table import Table
from typer import rich_utils

from .api import (
    ACTION,
    DEFAULT_REGION,
    SERVICE,
    VERSION,
    DramaApiError,
    NovelAdaptProxyClient,
    missing_required_env,
    read_env,
    sdk_available,
)
from .cards import (
    CARD_ENDPOINTS,
    WRITER_CARDS_DIRNAME,
    load_cards_context,
    normalize_cards,
    render_cards_markdown,
    render_writer_cards,
)
from .quality import (
    audit_scripts,
    build_polish_prompt,
    clean_script_text,
    extract_script_text,
    render_audit_report,
    response_to_json_text,
)


console = Console()


def _localize_help() -> None:
    rich_utils.ARGUMENTS_PANEL_TITLE = "参数"
    rich_utils.OPTIONS_PANEL_TITLE = "选项"
    rich_utils.COMMANDS_PANEL_TITLE = "命令"
    rich_utils.ERRORS_PANEL_TITLE = "错误"
    rich_utils.DEFAULT_STRING = "[默认：{}]"
    rich_utils.ENVVAR_STRING = "[环境变量：{}]"
    rich_utils.REQUIRED_LONG_STRING = "[必填]"
    rich_utils.RICH_HELP = "可运行 [blue]'{command_path} {help_option}'[/] 查看帮助。"

    def format_usage_zh(command: click.Command, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        pieces = command.collect_usage_pieces(ctx)
        formatter.write_usage(ctx.command_path, " ".join(pieces), prefix="用法：")

    class ChineseHelpOption(click_decorators.HelpOption):
        def __init__(self, param_decls=None, **kwargs):
            kwargs.setdefault("help", "显示帮助信息并退出。")
            super().__init__(param_decls, **kwargs)

    click.core.Command.format_usage = format_usage_zh
    click_decorators.HelpOption = ChineseHelpOption


_localize_help()

app = typer.Typer(
    help="中文剧本创作 CLI：编排 NovelAdaptProxy 的上传、改编、查询、剧本下载与精修。",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="检查本地调用配置。", no_args_is_help=True)
novel_app = typer.Typer(help="小说文件上传相关命令。", no_args_is_help=True)
adapt_app = typer.Typer(help="改编任务启动相关命令。", no_args_is_help=True)
job_app = typer.Typer(help="任务状态、日志与产物查询。", no_args_is_help=True)
scripts_app = typer.Typer(help="剧本产物下载与整理。", no_args_is_help=True)
cards_app = typer.Typer(help="人物卡、场景卡、道具卡与剧情卡。", no_args_is_help=True)

app.add_typer(config_app, name="config")
app.add_typer(novel_app, name="novel")
app.add_typer(adapt_app, name="adapt")
app.add_typer(job_app, name="job")
app.add_typer(scripts_app, name="scripts")
app.add_typer(cards_app, name="cards")

TERMINAL_STATUSES = {
    "success",
    "succeeded",
    "completed",
    "complete",
    "done",
    "finished",
    "failed",
    "error",
    "canceled",
    "cancelled",
}
SUCCESS_STATUSES = {"success", "succeeded", "completed", "complete", "done", "finished"}
DOWNLOAD_REL_KEYS = {"rel", "path", "file_path", "relative_path"}
NOVEL_LABEL_RE = re.compile(r"^【[^】]*小说[^】]*】\s*")
CHAPTER_NUMBER_PATTERN = r"[0-9零〇一二三四五六七八九十百千万两]+"
STANDARD_CHAPTER_RE = re.compile(
    rf"(?m)^[ \t\u3000]*第[ \t\u3000]*{CHAPTER_NUMBER_PATTERN}[ \t\u3000]*章(?:[ \t\u3000:：、.-]+[^\r\n]+)?[ \t\u3000]*$"
)
BRACKETED_CHAPTER_TRAILING_RE = re.compile(
    rf"(?m)^(?P<indent>[ \t\u3000]*)【[ \t\u3000]*第[ \t\u3000]*(?P<num>{CHAPTER_NUMBER_PATTERN})[ \t\u3000]*章[ \t\u3000]*】[ \t\u3000]*(?P<title>[^\r\n]+)$"
)
BRACKETED_CHAPTER_LINE_RE = re.compile(
    rf"(?m)^(?P<indent>[ \t\u3000]*)【[ \t\u3000]*第[ \t\u3000]*(?P<num>{CHAPTER_NUMBER_PATTERN})[ \t\u3000]*章[ \t\u3000]*(?P<title>[^】\r\n]*)】[ \t\u3000]*$"
)
EMPTY_CARDS_WARNING = (
    "未整理出人物卡、场景卡、道具卡或剧情卡；通常说明任务还没进入或完成剧本生成/卡片整理阶段。"
)


def build_client() -> NovelAdaptProxyClient:
    return NovelAdaptProxyClient.from_env()


def fail(message: str) -> None:
    console.print(f"[red]错误：{message}[/red]")
    raise typer.Exit(1)


def print_json(data: Any) -> None:
    console.print_json(json.dumps(data, ensure_ascii=False, indent=2))


def normalize_work_title(value: str) -> str:
    title = re.sub(r"\.[^.]+$", "", Path(value).name).strip()
    title = NOVEL_LABEL_RE.sub("", title).strip()
    title = re.sub(r"[_-]?input(?:_episodes_all)?$", "", title, flags=re.I).strip()
    title = re.sub(r"[_-]?剧本$", "", title).strip()
    title = re.sub(r"[_-]?精修剧本$", "", title).strip()
    return title or "未命名作品"


def count_standard_chapter_headings(text: str) -> int:
    return len(STANDARD_CHAPTER_RE.findall(text))


def normalize_chapter_headings_text(text: str) -> Tuple[str, int]:
    replacements = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal replacements
        replacements += 1
        indent = match.group("indent") or ""
        num = re.sub(r"[ \t\u3000]+", "", match.group("num") or "")
        title = (match.group("title") or "").strip()
        return f"{indent}第{num}章{(' ' + title) if title else ''}"

    text = BRACKETED_CHAPTER_TRAILING_RE.sub(repl, text)
    text = BRACKETED_CHAPTER_LINE_RE.sub(repl, text)
    return text, replacements


def decode_novel_text(raw: bytes) -> Tuple[Optional[str], Optional[str]]:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return None, None


def prepare_upload_bytes(txt_file: Path, normalize_chapters: bool = True) -> Tuple[bytes, Dict[str, Any]]:
    raw = txt_file.read_bytes()
    text, encoding = decode_novel_text(raw)
    stats: Dict[str, Any] = {
        "text_file": text is not None,
        "encoding": encoding,
        "original_standard_chapters": 0,
        "normalized_chapters": 0,
        "final_standard_chapters": 0,
    }
    if text is None:
        return raw, stats

    stats["original_standard_chapters"] = count_standard_chapter_headings(text)
    if normalize_chapters:
        text, normalized = normalize_chapter_headings_text(text)
        stats["normalized_chapters"] = normalized
    stats["final_standard_chapters"] = count_standard_chapter_headings(text)
    return text.encode("utf-8"), stats


def report_upload_preflight(stats: Dict[str, Any]) -> None:
    if not stats.get("text_file"):
        console.print("[yellow]未能按文本解码小说文件，已按原始字节上传，无法预检章节标题。[/yellow]")
        return
    if stats.get("normalized_chapters"):
        console.print(
            "[green]已标准化章节标题：[/green]"
            f"{stats['normalized_chapters']} 处 `【第X章】` -> `第X章`，远端更容易识别章节。"
        )
    if not stats.get("final_standard_chapters"):
        console.print(
            "[yellow]未检测到标准章节标题 `第X章 标题`，远端可能无法正确拆章；"
            "建议确认小说文本包含清晰章节行。[/yellow]"
        )
    else:
        console.print(f"[green]检测到章节标题：[/green] {stats['final_standard_chapters']} 处。")


def script_output_dir_for_novel(txt_file: Path) -> Path:
    return Path("drama") / f"{normalize_work_title(txt_file.name)}_剧本"


def infer_work_title(target: Path) -> str:
    if target.is_file():
        parent = target.parent
        if parent.name not in ("", "."):
            return normalize_work_title(parent.name)
        return normalize_work_title(target.name)
    return normalize_work_title(target.name)


def script_bundle_path(out_dir: Path, title: str) -> Path:
    return out_dir / f"{title}_剧本.txt"


def polished_bundle_path(out_dir: Path, title: str) -> Path:
    return out_dir / f"{title}_精修剧本.txt"


def ensure_success(response: Any) -> Any:
    if isinstance(response, dict) and response.get("ok") is False:
        fail(str(response.get("error") or response))
    return response


def call_proxy(client: NovelAdaptProxyClient, path_type: str, payload: Dict[str, Any]) -> Any:
    try:
        return ensure_success(client.call(path_type, payload))
    except DramaApiError as exc:
        fail(str(exc))


def status_value(response: Any) -> str:
    if not isinstance(response, dict):
        return ""
    return str(response.get("status") or response.get("state") or "").lower()


def is_terminal_status(response: Any) -> bool:
    return status_value(response) in TERMINAL_STATUSES


def is_success_status(response: Any) -> bool:
    value = status_value(response)
    if not value:
        return isinstance(response, dict) and response.get("ok") is True
    return value in SUCCESS_STATUSES


def print_status(response: Any) -> None:
    if not isinstance(response, dict):
        console.print(response)
        return

    table = Table(title="任务进度", show_header=True, header_style="bold")
    table.add_column("字段")
    table.add_column("值")
    for key in ("job_id", "status", "stage", "progress", "updated_at"):
        if key in response:
            value = response[key]
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            table.add_row(key, str(value))
    console.print(table)


def wait_for_job(
    client: NovelAdaptProxyClient,
    job_id: str,
    interval: int,
    timeout: Optional[int],
) -> Any:
    started = time.monotonic()
    last_response: Any = None
    while True:
        last_response = call_proxy(client, "get_job_progress", {"job_id": job_id})
        print_status(last_response)
        if is_terminal_status(last_response):
            return last_response
        if timeout is not None and time.monotonic() - started >= timeout:
            status = status_value(last_response) or "未知"
            fail(
                f"等待超时：{timeout} 秒内任务未结束；job_id={job_id}，当前状态={status}。"
                "请继续运行 `drama job status <job_id> --watch`，或用 "
                "`drama job log <job_id>` / `drama job artifacts <job_id>` 确认是否已进入剧本生成和卡片整理阶段。"
            )
        time.sleep(interval)


def collect_download_rels(data: Any) -> List[str]:
    found: List[str] = []
    seen: Set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in DOWNLOAD_REL_KEYS and isinstance(item, str) and looks_like_script_path(item):
                    if item not in seen:
                        seen.add(item)
                        found.append(item)
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(data)
    return found


def looks_like_script_path(value: str) -> bool:
    lower = value.lower()
    if lower.startswith(("http://", "https://")):
        return False
    tokens = ("script", "scripts", "episode_scripts", "7_episode_scripts", "剧本")
    if any(token in lower for token in tokens):
        return True
    return lower.endswith((".txt", ".md"))


def safe_output_path(out_dir: Path, rel: str, file_name: Optional[str]) -> Path:
    raw = rel or file_name or "downloaded_file"
    raw = raw.replace("\\", "/").lstrip("/")
    parts = [part for part in raw.split("/") if part and part not in (".", "..")]
    if not parts and file_name:
        parts = [file_name]
    if not parts:
        parts = ["downloaded_file"]
    return out_dir.joinpath(*parts)


def write_downloaded_file(out_dir: Path, rel: str, response: Dict[str, Any]) -> Path:
    file_data = response.get("file_data")
    if not isinstance(file_data, str):
        fail(f"下载响应缺少 file_data：{rel}")

    target = safe_output_path(out_dir, rel, response.get("file_name"))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        raw = base64.b64decode(file_data)
    except Exception as exc:
        raise typer.BadParameter(f"无法解码下载文件 {rel}: {exc}") from exc
    target.write_bytes(raw)
    return target


def write_json_artifact(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_text_artifact(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_script_bundle(paths: List[Path], bundle_path: Path) -> Optional[Path]:
    text_parts: List[str] = []
    for path in sorted(paths):
        if not path.is_file() or path.suffix.lower() != ".txt":
            continue
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        text_parts.append(text)
    if not text_parts:
        return None
    write_text_artifact(bundle_path, "\n\n---\n\n".join(text_parts).strip() + "\n")
    return bundle_path


def pull_scripts_to_dir(
    client: NovelAdaptProxyClient,
    job_id: str,
    out_dir: Path,
    title: Optional[str] = None,
) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    scripts_response = call_proxy(client, "get_scripts", {"job_id": job_id})
    write_json_artifact(out_dir / "get_scripts.json", scripts_response)

    rels = collect_download_rels(scripts_response)
    if not rels:
        artifacts_response = call_proxy(client, "get_job_artifacts", {"job_id": job_id})
        write_json_artifact(out_dir / "get_job_artifacts.json", artifacts_response)
        rels = collect_download_rels(artifacts_response)

    if not rels:
        console.print(
            "[yellow]没有在产物结构中找到可下载的剧本文件路径；"
            "任务可能尚未进入或完成剧本生成阶段。[/yellow]"
        )
        return []

    written: List[Path] = []
    for rel in rels:
        response = call_proxy(client, "download_job_file", {"job_id": job_id, "rel": rel})
        if not isinstance(response, dict):
            fail(f"下载响应格式异常：{rel}")
        target = write_downloaded_file(out_dir, rel, response)
        written.append(target)
        console.print(f"[green]已下载[/green] {target}")
    if title:
        bundle = write_script_bundle(written, script_bundle_path(out_dir, title))
        if bundle:
            console.print(f"[green]已生成剧本总稿：[/green] {bundle}")
    return written


def pull_cards_to_dir(
    client: NovelAdaptProxyClient,
    job_id: str,
    out_dir: Path,
) -> Dict[str, Any]:
    cards_dir = out_dir / "cards"
    raw_dir = cards_dir / "raw"
    writer_cards_dir = cards_dir / WRITER_CARDS_DIRNAME
    raw: Dict[str, Any] = {}
    raw_files: List[str] = []
    missing: List[str] = []

    for name, path_type in CARD_ENDPOINTS.items():
        try:
            response = client.call(path_type, {"job_id": job_id})
        except DramaApiError as exc:
            response = {"ok": False, "error": str(exc)}
        raw[name] = response
        raw_path = raw_dir / f"{name}.json"
        write_json_artifact(raw_path, response)
        raw_files.append(str(raw_path.relative_to(cards_dir)))
        if isinstance(response, dict) and response.get("ok") is False:
            missing.append(name)

    cards = normalize_cards(job_id, raw, raw_files)
    if cards_are_empty(cards):
        cards.setdefault("source", {}).setdefault("warnings", []).append(EMPTY_CARDS_WARNING)
    write_json_artifact(cards_dir / "cards.json", cards)
    write_text_artifact(cards_dir / "cards.md", render_cards_markdown(cards, missing))
    for filename, text in render_writer_cards(job_id, cards, raw, raw_files, missing).items():
        write_text_artifact(writer_cards_dir / filename, text)
    return cards


def card_counts(cards: Dict[str, Any]) -> Dict[str, int]:
    return {
        "characters": len(cards.get("characters") or []),
        "scenes": len(cards.get("scenes") or []),
        "props": len(cards.get("props") or []),
        "plot": len(cards.get("plot") or []),
    }


def cards_are_empty(cards: Dict[str, Any]) -> bool:
    counts = card_counts(cards)
    return counts["characters"] == 0 and counts["scenes"] == 0 and counts["props"] == 0 and counts["plot"] == 0


def warn_if_empty_cards(cards: Dict[str, Any], job_id: str) -> None:
    if not cards_are_empty(cards):
        return
    console.print(
        "[yellow]"
        f"{EMPTY_CARDS_WARNING} job_id={job_id}。请先查看 `drama job status {job_id} --watch` "
        f"和 `drama job artifacts {job_id}`，不要把空卡片当作已整理完成。"
        "[/yellow]"
    )


@config_app.command("check")
def config_check() -> None:
    """检查 AK/SK、Region 与 SDK 依赖。"""
    env = read_env()
    table = Table(title="本地配置检查", show_header=True, header_style="bold")
    table.add_column("项目")
    table.add_column("状态")
    table.add_row("Service", SERVICE)
    table.add_row("Version", VERSION)
    table.add_row("Action", ACTION)
    table.add_row("VOLC_REGION", env["VOLC_REGION"] or DEFAULT_REGION)

    for name in ("VOLC_ACCESSKEY", "VOLC_SECRETKEY"):
        table.add_row(name, "已配置" if env.get(name) else "未配置")

    table.add_row("volcengine-python-sdk", "已安装" if sdk_available() else "未安装")
    console.print(table)

    missing = list(missing_required_env())
    if not sdk_available():
        missing.append("volcengine-python-sdk")
    if missing:
        fail("请先补齐配置：" + "、".join(missing))


@novel_app.command("upload")
def novel_upload(
    txt_file: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="小说 txt 文件路径。",
        metavar="TXT文件",
    ),
    normalize_chapters: bool = typer.Option(
        True,
        "--normalize-chapters/--no-normalize-chapters",
        help="上传前将 `【第X章 标题】` 标准化为 `第X章 标题`，便于远端拆章。",
        show_default=False,
    ),
) -> None:
    """以 JSON base64 方式上传小说，返回 novel_id。"""
    raw, stats = prepare_upload_bytes(txt_file, normalize_chapters)
    report_upload_preflight(stats)
    payload = {
        "file_name": txt_file.name,
        "file_data": base64.b64encode(raw).decode("utf-8"),
    }
    response = call_proxy(build_client(), "upload", payload)
    print_json(response)
    if isinstance(response, dict) and response.get("novel_id"):
        console.print(f"[green]novel_id:[/green] {response['novel_id']}")


@adapt_app.command("start")
def adapt_start(
    novel_id: str = typer.Option(..., "--novel-id", help="上传小说后得到的 novel_id。", metavar="小说ID"),
    start_ep: int = typer.Option(1, "--start-ep", min=1, help="起始集数。", metavar="集数"),
    end_ep: int = typer.Option(100, "--end-ep", min=1, help="结束集数。", metavar="集数"),
) -> None:
    """启动小说改编任务。"""
    if end_ep < start_ep:
        fail("--end-ep 不能小于 --start-ep")

    response = call_proxy(
        build_client(),
        "adapt",
        {"novel_id": novel_id, "start_ep": start_ep, "end_ep": end_ep},
    )
    print_json(response)


@job_app.command("status")
def job_status(
    job_id: str = typer.Argument(..., help="任务 ID。", metavar="任务ID"),
    watch: bool = typer.Option(False, "--watch", help="持续轮询直到任务结束。"),
    interval: int = typer.Option(5, "--interval", min=1, help="轮询间隔秒数。", metavar="秒"),
    timeout: Optional[int] = typer.Option(None, "--timeout", min=1, help="最长等待秒数。", metavar="秒"),
) -> None:
    """查询任务进度；可选择持续轮询。"""
    client = build_client()
    if watch:
        response = wait_for_job(client, job_id, interval, timeout)
    else:
        response = call_proxy(client, "get_job_progress", {"job_id": job_id})
        print_status(response)
    print_json(response)


@job_app.command("log")
def job_log(
    job_id: str = typer.Argument(..., help="任务 ID。", metavar="任务ID"),
) -> None:
    """获取任务日志；该接口可能返回纯文本。"""
    response = call_proxy(build_client(), "get_job_log", {"job_id": job_id})
    if isinstance(response, (dict, list)):
        print_json(response)
    else:
        console.print(str(response))


@job_app.command("artifacts")
def job_artifacts(
    job_id: str = typer.Argument(..., help="任务 ID。", metavar="任务ID"),
) -> None:
    """查看任务产物结构。"""
    response = call_proxy(build_client(), "get_job_artifacts", {"job_id": job_id})
    print_json(response)


@job_app.command("chat")
def job_chat(
    job_id: str = typer.Argument(..., help="任务 ID。", metavar="任务ID"),
    message_file: Path = typer.Option(
        ...,
        "--message-file",
        exists=True,
        dir_okay=False,
        readable=True,
        help="要发送给 job_chat 的中文消息文件。",
        metavar="文件",
    ),
    out: Optional[Path] = typer.Option(None, "--out", help="响应保存路径；不填则打印到终端。", metavar="文件"),
    payload_key: str = typer.Option(
        "message",
        "--payload-key",
        help="消息字段名；默认 message，若后端要求可改为 content。",
        metavar="字段",
    ),
) -> None:
    """向单个任务发送精修对话，便于调试 job_chat。"""
    if payload_key not in {"message", "content"}:
        fail("--payload-key 只能是 message 或 content")
    message = message_file.read_text(encoding="utf-8")
    payload = {"job_id": job_id, payload_key: message}
    response = call_proxy(build_client(), "job_chat", payload)
    text = response_to_json_text(response) if isinstance(response, (dict, list)) else str(response)
    if out:
        write_text_artifact(out, text)
        console.print(f"[green]已保存响应：[/green] {out}")
    else:
        console.print(text)


@scripts_app.command("pull")
def scripts_pull(
    job_id: str = typer.Argument(..., help="任务 ID。", metavar="任务ID"),
    out: Optional[Path] = typer.Option(None, "--out", help="输出目录；默认 drama/<job_id>。", metavar="目录"),
) -> None:
    """下载剧本相关产物到本地目录。"""
    out_dir = out or Path("drama") / job_id
    written = pull_scripts_to_dir(build_client(), job_id, out_dir, infer_work_title(out_dir))
    console.print(f"[green]完成：[/green] 输出目录 {out_dir}，下载 {len(written)} 个文件。")


@cards_app.command("pull")
def cards_pull(
    job_id: str = typer.Argument(..., help="任务 ID。", metavar="任务ID"),
    out: Optional[Path] = typer.Option(None, "--out", help="输出目录；默认 drama/<job_id>。", metavar="目录"),
) -> None:
    """拉取并整理人物卡、场景卡、道具卡与剧情卡。"""
    out_dir = out or Path("drama") / job_id
    cards = pull_cards_to_dir(build_client(), job_id, out_dir)
    cards_dir = out_dir / "cards"
    warn_if_empty_cards(cards, job_id)
    console.print(f"[green]完成：[/green] 卡片目录 {cards_dir}")
    console.print(
        "人物卡 {characters} 张，场景卡 {scenes} 张，道具卡 {props} 张，剧情卡 {plot} 张。".format(
            characters=len(cards.get("characters") or []),
            scenes=len(cards.get("scenes") or []),
            props=len(cards.get("props") or []),
            plot=len(cards.get("plot") or []),
        )
    )


@scripts_app.command("audit")
def scripts_audit(
    target: Path = typer.Argument(..., exists=True, readable=True, help="剧本文本文件或目录。", metavar="文件或目录"),
    report: Optional[Path] = typer.Option(None, "--report", help="质检报告路径；默认写入目标目录 quality_report.md。", metavar="文件"),
) -> None:
    """按短剧/漫剧标准做本地静态质检。"""
    audits, issues = audit_scripts(target)
    report_text = render_audit_report(audits, issues)
    report_path = report
    if report_path is None:
        report_path = (target.parent if target.is_file() else target) / "quality_report.md"
    write_text_artifact(report_path, report_text)

    error_count = sum(1 for issue in issues if issue.severity == "error")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    console.print(f"[green]质检完成：[/green] {report_path}")
    console.print(f"检查 {len(audits)} 个文件，严重问题 {error_count} 个，提醒问题 {warning_count} 个。")


@scripts_app.command("polish")
def scripts_polish(
    target: Path = typer.Argument(..., exists=True, readable=True, help="剧本文本文件或目录。", metavar="文件或目录"),
    job_id: str = typer.Option(..., "--job-id", help="用于 NovelAdaptProxy job_chat 的任务 ID。", metavar="任务ID"),
    out: Optional[Path] = typer.Option(None, "--out", help="输出根目录；默认使用目标目录。", metavar="目录"),
    dry_run: bool = typer.Option(False, "--dry-run", help="只生成质检报告和精修 prompt，不调用远端。"),
    payload_key: str = typer.Option(
        "message",
        "--payload-key",
        help="job_chat 消息字段名；默认 message，若后端要求可改为 content。",
        metavar="字段",
    ),
) -> None:
    """质检剧本后调用 job_chat 精修，默认不覆盖原稿。"""
    if payload_key not in {"message", "content"}:
        fail("--payload-key 只能是 message 或 content")

    audits, issues = audit_scripts(target)
    report_text = render_audit_report(audits, issues)
    out_root = out or (target.parent if target.is_file() else target)
    optimized_dir = out_root / "optimized"
    chat_dir = out_root / "_job_chat"
    write_text_artifact(out_root / "quality_report.md", report_text)

    client = None if dry_run else build_client()
    written = 0
    cards_context = load_cards_context(out_root)
    optimized_paths: List[Path] = []
    for audit in audits:
        source_text = audit.path.read_text(encoding="utf-8")
        prompt = build_polish_prompt(source_text, report_text, audit.path.name, cards_context)
        prompt_path = chat_dir / f"{audit.path.stem}_prompt.md"
        write_text_artifact(prompt_path, prompt)

        if dry_run:
            console.print(f"[yellow]已生成精修 prompt：[/yellow] {prompt_path}")
            continue

        assert client is not None
        response = call_proxy(client, "job_chat", {"job_id": job_id, payload_key: prompt})
        response_path = chat_dir / f"{audit.path.stem}.json"
        write_text_artifact(response_path, response_to_json_text(response))

        polished = extract_script_text(response)
        if not polished:
            console.print(f"[yellow]未能从远端响应提取优化稿：[/yellow] {response_path}")
            continue

        target_path = optimized_dir / audit.path.name
        write_text_artifact(target_path, clean_script_text(polished))
        optimized_paths.append(target_path)
        written += 1
        console.print(f"[green]已写入优化稿：[/green] {target_path}")

    if optimized_paths:
        title = infer_work_title(out_root)
        bundle = write_script_bundle(optimized_paths, polished_bundle_path(out_root, title))
        if bundle:
            console.print(f"[green]已生成精修剧本总稿：[/green] {bundle}")

    console.print(
        f"[green]完成：[/green] 输出目录 {out_root}，报告 1 份，"
        f"{'生成 prompt' if dry_run else '优化'} {len(audits) if dry_run else written} 个文件。"
    )


@app.command("run")
def run_pipeline(
    txt_file: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="小说 txt 文件路径。",
        metavar="TXT文件",
    ),
    start_ep: int = typer.Option(1, "--start-ep", min=1, help="起始集数。", metavar="集数"),
    end_ep: int = typer.Option(100, "--end-ep", min=1, help="结束集数。", metavar="集数"),
    watch: bool = typer.Option(
        True,
        "--watch/--no-watch",
        help="是否等待任务结束后下载剧本。",
        show_default=False,
    ),
    interval: int = typer.Option(5, "--interval", min=1, help="轮询间隔秒数。", metavar="秒"),
    timeout: Optional[int] = typer.Option(None, "--timeout", min=1, help="最长等待秒数。", metavar="秒"),
    out: Optional[Path] = typer.Option(None, "--out", help="输出目录；默认 drama/<小说文件名>。", metavar="目录"),
    normalize_chapters: bool = typer.Option(
        True,
        "--normalize-chapters/--no-normalize-chapters",
        help="上传前将 `【第X章 标题】` 标准化为 `第X章 标题`，便于远端拆章。",
        show_default=False,
    ),
) -> None:
    """串联上传、启动改编、等待完成与下载剧本产物。"""
    if end_ep < start_ep:
        fail("--end-ep 不能小于 --start-ep")

    client = build_client()
    title = normalize_work_title(txt_file.name)
    output_dir = out or script_output_dir_for_novel(txt_file)

    console.print("[bold]步骤 1/4：上传小说[/bold]")
    raw, stats = prepare_upload_bytes(txt_file, normalize_chapters)
    report_upload_preflight(stats)
    upload_response = call_proxy(
        client,
        "upload",
        {
            "file_name": txt_file.name,
            "file_data": base64.b64encode(raw).decode("utf-8"),
        },
    )
    if not isinstance(upload_response, dict) or not upload_response.get("novel_id"):
        fail("上传响应缺少 novel_id")
    novel_id = str(upload_response["novel_id"])
    console.print(f"[green]novel_id:[/green] {novel_id}")

    console.print("[bold]步骤 2/4：启动改编[/bold]")
    adapt_response = call_proxy(
        client,
        "adapt",
        {"novel_id": novel_id, "start_ep": start_ep, "end_ep": end_ep},
    )
    print_json(adapt_response)
    job_id = novel_id
    if isinstance(adapt_response, dict):
        job_id = str(adapt_response.get("job_id") or novel_id)
    console.print(f"[green]job_id:[/green] {job_id}")

    if not watch:
        console.print("[yellow]已按 --no-watch 跳过等待与下载。[/yellow]")
        return

    console.print("[bold]步骤 3/4：等待任务结束[/bold]")
    final_status = wait_for_job(client, job_id, interval, timeout)
    if not is_success_status(final_status):
        fail(f"任务未成功结束，当前状态：{status_value(final_status) or final_status}")

    console.print("[bold]步骤 4/4：下载剧本和资料卡[/bold]")
    written = pull_scripts_to_dir(client, job_id, output_dir, title)
    if not written:
        fail(
            f"任务状态显示成功，但没有下载到剧本文件；job_id={job_id}。"
            "请查看 `drama job artifacts <job_id>` 是否存在 episode_scripts/episodes，"
            "确认远端是否真正完成剧本生成阶段。"
        )
    cards = pull_cards_to_dir(client, job_id, output_dir)
    warn_if_empty_cards(cards, job_id)
    console.print(
        f"[green]完成：[/green] 输出目录 {output_dir}，下载剧本 {len(written)} 个文件，"
        f"保存人物卡 {len(cards.get('characters') or [])} 张、场景卡 {len(cards.get('scenes') or [])} 张、"
        f"道具卡 {len(cards.get('props') or [])} 张、剧情卡 {len(cards.get('plot') or [])} 条。"
    )
    console.print(f"[green]已保存剧本资料卡：[/green] {output_dir / 'cards' / WRITER_CARDS_DIRNAME}")
