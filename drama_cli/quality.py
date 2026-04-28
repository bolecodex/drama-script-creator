from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, List, Optional, Sequence


LONG_DIALOGUE_WARN = 45
LONG_DIALOGUE_SEVERE = 70
LONG_ACTION_LINE = 90

EPISODE_TITLE_RE = re.compile(r"^\*\*第(\d+)集[:：](.+?)\*\*\s*$")
SCENE_RE = re.compile(r"^\*\*场号\*\*\s*[:：]\s*(.+?)\s*$")
DIALOGUE_RE = re.compile(r"^([^：:\n]{1,18})[:：]\s*(.+)$")
ACTION_PREFIXES = ("▲", "【", "（", "(", "[", "<!--")
NON_SCRIPT_SECTION_PREFIXES = (
    "**热门漫剧参考要点**",
    "**改编技巧要点**",
    "**参考资料注释**",
    "**格式自检统计**",
)

WRITTEN_STYLE_PATTERNS = (
    "我认为",
    "事实上",
    "换句话说",
    "也就是说",
    "从某种意义上",
    "我希望你能够",
    "你应该明白",
    "这种事情",
    "内心深处",
    "感到一种",
    "仿佛",
    "似乎",
)
NOVELISTIC_PATTERNS = (
    "心里",
    "内心",
    "脑海",
    "灵魂",
    "命运",
    "世界崩塌",
    "如同",
    "仿佛",
    "好像",
    "彻底绝望",
    "所有的坚强",
)


@dataclass
class ScriptIssue:
    code: str
    severity: str
    file: str
    line: int
    message: str
    excerpt: str


@dataclass
class ScriptFileAudit:
    path: Path
    issues: List[ScriptIssue]
    episode_numbers: List[int]
    has_cliffhanger: bool


def discover_script_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target]
    if not target.exists():
        raise FileNotFoundError(f"路径不存在：{target}")
    files = sorted(target.glob("ep_*.txt"))
    if files:
        return files
    return sorted(path for path in target.glob("*.txt") if path.is_file())


def visible_len(text: str) -> int:
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"（[^）]*）", "", text)
    text = re.sub(r"\s+", "", text)
    return len(text)


def is_dialogue(line: str) -> bool:
    if not line or line.startswith(ACTION_PREFIXES):
        return False
    if line.startswith("- "):
        return False
    if line.startswith("**"):
        return False
    match = DIALOGUE_RE.match(line)
    if not match:
        return False
    speaker = match.group(1).strip()
    return 1 <= len(speaker) <= 18 and not any(token in speaker for token in ("场景", "场号", "情节描述"))


def is_action_or_visual(line: str) -> bool:
    return line.startswith("▲") or line.startswith("【") or line.startswith("**情节描述**")


def clean_script_text(text: str) -> str:
    lines = text.splitlines()
    cleaned: List[str] = []
    skipping_reference_block = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("<!--") and stripped.endswith("-->"):
            continue
        if stripped.startswith(NON_SCRIPT_SECTION_PREFIXES):
            skipping_reference_block = True
            continue
        if skipping_reference_block:
            if stripped.startswith("---") or stripped.startswith("**第"):
                skipping_reference_block = False
            else:
                continue
        cleaned.append(line.rstrip())

    while cleaned and not cleaned[-1].strip():
        cleaned.pop()
    return "\n".join(cleaned).strip() + "\n"


def audit_script_file(path: Path) -> ScriptFileAudit:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    issues: List[ScriptIssue] = []
    episode_numbers: List[int] = []
    has_cliffhanger = False
    consecutive_dialogue: List[tuple[int, str]] = []
    seen_scene = False
    in_reference_tail = False

    def add(code: str, severity: str, idx: int, message: str, excerpt: str) -> None:
        issues.append(
            ScriptIssue(
                code=code,
                severity=severity,
                file=str(path),
                line=idx + 1,
                message=message,
                excerpt=excerpt.strip()[:160],
            )
        )

    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            consecutive_dialogue = []
            continue

        title_match = EPISODE_TITLE_RE.match(line)
        if title_match:
            in_reference_tail = False
            episode_numbers.append(int(title_match.group(1)))

        if line.startswith(NON_SCRIPT_SECTION_PREFIXES):
            add("non_script_section", "warning", idx, "包含参考/统计附注，优化稿应保留纯剧本净稿。", line)
            in_reference_tail = True
            consecutive_dialogue = []
            continue

        if in_reference_tail:
            continue

        if SCENE_RE.match(line):
            seen_scene = True

        if "本集卡点" in line:
            has_cliffhanger = True

        if line.startswith("<!--"):
            add("non_script_note", "warning", idx, "包含修订注释，优化稿应移除非剧本文案。", line)

        if is_dialogue(line):
            match = DIALOGUE_RE.match(line)
            assert match is not None
            dialogue = match.group(2).strip()
            length = visible_len(dialogue)
            if length > LONG_DIALOGUE_SEVERE:
                add("long_dialogue", "error", idx, f"对白超过 {LONG_DIALOGUE_SEVERE} 字，建议拆短并穿插动作。", line)
            elif length > LONG_DIALOGUE_WARN:
                add("long_dialogue", "warning", idx, f"对白超过 {LONG_DIALOGUE_WARN} 字，建议压缩为短句。", line)

            if any(pattern in dialogue for pattern in WRITTEN_STYLE_PATTERNS):
                add("stiff_dialogue", "warning", idx, "对白偏书面或解释感强，建议改成更口语、更有潜台词的短句。", line)

            consecutive_dialogue.append((idx, line))
            if len(consecutive_dialogue) == 3:
                first_idx, first_line = consecutive_dialogue[0]
                add("dialogue_run", "warning", first_idx, "连续 3 句以上对白，中间应插入动作、表情或镜头。", first_line)
            elif len(consecutive_dialogue) > 3 and len(consecutive_dialogue) % 3 == 0:
                first_idx, first_line = consecutive_dialogue[-3]
                add("dialogue_run", "warning", first_idx, "长对话段仍缺少动作/画面/情绪节拍。", first_line)
        else:
            if is_action_or_visual(line):
                consecutive_dialogue = []
            if line.startswith("▲"):
                if visible_len(line) > LONG_ACTION_LINE:
                    add("long_action", "warning", idx, "动作/画面描述过长，建议拆成精准可拍的短镜头。", line)
                if any(pattern in line for pattern in NOVELISTIC_PATTERNS):
                    add("novelistic_action", "warning", idx, "非对白描写偏小说化，建议改成可拍的动作、表情或画面。", line)

    if not episode_numbers:
        add("missing_episode_title", "error", 0, "缺少“**第X集：标题**”格式标题。", lines[0] if lines else "")
    if not seen_scene:
        add("missing_scene", "error", 0, "缺少场号，无法判断分场节奏。", lines[0] if lines else "")
    if not has_cliffhanger:
        add("missing_cliffhanger", "error", max(len(lines) - 1, 0), "缺少“本集卡点”，结尾钩子不明确。", lines[-1] if lines else "")

    return ScriptFileAudit(path=path, issues=issues, episode_numbers=episode_numbers, has_cliffhanger=has_cliffhanger)


def audit_scripts(target: Path) -> tuple[List[ScriptFileAudit], List[ScriptIssue]]:
    files = discover_script_files(target)
    audits = [audit_script_file(path) for path in files]
    issues: List[ScriptIssue] = []
    all_episode_numbers: List[tuple[int, Path]] = []
    for audit in audits:
        issues.extend(audit.issues)
        for number in audit.episode_numbers:
            all_episode_numbers.append((number, audit.path))

    if len(all_episode_numbers) > 1:
        sorted_numbers = sorted(number for number, _path in all_episode_numbers)
        expected = list(range(sorted_numbers[0], sorted_numbers[-1] + 1))
        missing = sorted(set(expected) - set(sorted_numbers))
        duplicates = sorted({number for number in sorted_numbers if sorted_numbers.count(number) > 1})
        anchor = all_episode_numbers[0][1]
        if missing:
            issues.append(
                ScriptIssue(
                    code="missing_episode",
                    severity="error",
                    file=str(anchor),
                    line=1,
                    message="合集/目录分集不连续，缺少：" + "、".join(f"第{number}集" for number in missing),
                    excerpt="",
                )
            )
        if duplicates:
            issues.append(
                ScriptIssue(
                    code="duplicate_episode",
                    severity="error",
                    file=str(anchor),
                    line=1,
                    message="合集/目录存在重复集数：" + "、".join(f"第{number}集" for number in duplicates),
                    excerpt="",
                )
            )

    return audits, issues


def render_audit_report(audits: Sequence[ScriptFileAudit], issues: Sequence[ScriptIssue]) -> str:
    error_count = sum(1 for issue in issues if issue.severity == "error")
    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    lines = [
        "# 剧本质量质检报告",
        "",
        f"- 检查文件数：{len(audits)}",
        f"- 严重问题：{error_count}",
        f"- 提醒问题：{warning_count}",
        "",
        "## 质检标准",
        "",
        "- 情绪必须落到动作、表情和可拍画面上。",
        "- 脑洞/爽点要明确，结尾必须有卡点。",
        "- 分集、场号、剧情信息要前后连贯。",
        "- 台词口语化、短句化，避免解释和废话。",
        "- 长对话中必须穿插动作、画面和情绪节拍。",
        "- 非对白描写只写可拍信息，不写小说化心理说明。",
        "",
    ]

    if not issues:
        lines.extend(["## 问题明细", "", "未发现明显问题。"])
        return "\n".join(lines).strip() + "\n"

    lines.extend(["## 问题明细", ""])
    for issue in issues:
        rel = issue.file
        lines.append(f"- [{issue.severity}] `{issue.code}` {rel}:{issue.line} - {issue.message}")
        if issue.excerpt:
            lines.append(f"  - 原文：{issue.excerpt}")
    return "\n".join(lines).strip() + "\n"


def build_polish_prompt(script_text: str, report_text: str, source_name: str) -> str:
    cleaned = clean_script_text(script_text)
    return f"""请按“短剧/漫剧分集剧本”的标准精修下面这集剧本，直接输出优化后的纯剧本文本，不要解释，不要输出分析报告。

硬性要求：
1. 情绪到位：情绪必须落在动作、表情、停顿、镜头或声音上。
2. 脑洞吸引：保留并强化本集最大爽点/反转/悬念。
3. 前后连贯且能卡点：保留集标题、场号、场景、出场人物；结尾必须有明确“本集卡点”。
4. 台词口语化：每句尽量短，少解释，少废话，避免书面腔。
5. 长台词和多轮对话之间必须插入动作、画面或情绪，不要让人物站着硬聊。
6. 非对白描写要精准可拍，不要小说化心理描写。
7. 移除修订注释、参考资料注释、格式自检统计等非剧本文案，保留纯剧本净稿。

本地质检发现的问题：
{report_text.strip()}

待精修文件：{source_name}

待精修剧本：
```text
{cleaned.strip()}
```
"""


def extract_script_text(response: Any) -> Optional[str]:
    if isinstance(response, str):
        return response.strip() or None
    if not isinstance(response, dict):
        return None

    for key in ("script", "content", "message", "text", "answer", "result"):
        value = response.get(key)
        if isinstance(value, str) and value.strip():
            return strip_code_fence(value.strip())
        nested = extract_script_text(value)
        if nested:
            return nested

    data = response.get("data")
    nested = extract_script_text(data)
    if nested:
        return nested

    return None


def strip_code_fence(text: str) -> str:
    match = re.search(r"```(?:text|markdown|md)?\s*(.*?)```", text, flags=re.S)
    if match:
        return match.group(1).strip() + "\n"
    return text.strip() + "\n"


def response_to_json_text(response: Any) -> str:
    return json.dumps(response, ensure_ascii=False, indent=2)
