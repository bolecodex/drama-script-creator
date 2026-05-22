from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Sequence


LONG_DIALOGUE_WARN = 45
LONG_DIALOGUE_SEVERE = 70
LONG_ACTION_LINE = 90

EPISODE_TITLE_RE = re.compile(r"^\*\*第(\d+)集[:：](.+?)\*\*\s*$")
SCENE_RE = re.compile(r"^\*\*场号\*\*\s*[:：]\s*(.+?)\s*$")
DIALOGUE_RE = re.compile(r"^([^：:\n（(]{1,18})(?:[（(]([^）)]{1,30})[）)])?[:：]\s*(.+)$")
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
AMBIGUOUS_ACTION_SUBJECTS = (
    "他",
    "她",
    "它",
    "他们",
    "她们",
    "对方",
    "众人",
    "几人",
    "有人",
    "那人",
)
THIN_ACTION_PATTERNS = (
    "笑得",
    "冷笑",
    "苦笑",
    "嘴角",
    "脸色",
    "眼神",
    "目光",
    "表情",
    "沉默",
    "愣住",
    "一愣",
    "发青",
    "压不住",
    "挺胸",
)
DYNAMIC_STAGING_PATTERNS = (
    "看着",
    "盯着",
    "扫向",
    "望向",
    "指向",
    "走近",
    "走到",
    "上前",
    "退后",
    "后退",
    "后撤",
    "转身",
    "起身",
    "站起",
    "坐直",
    "靠近",
    "逼近",
    "冲到",
    "拦住",
    "挡住",
    "推开",
    "拽住",
    "抢过",
    "递给",
    "拿起",
    "放下",
    "摔",
    "扔",
    "丢",
    "拍桌",
    "一拍",
    "打断",
    "按灭",
    "合上",
    "交换眼神",
    "互相打量",
)
CONTEXT_FRAGMENT_PATTERNS = (
    "连跳十二级",
    "倒数第一",
    "无大渠",
    "无官坊",
    "无大矿",
    "无水",
    "无粮",
    "荒地",
    "粮册",
)
CONTEXT_COMPLETION_PATTERNS = (
    "税",
    "赋",
    "粮",
    "赈",
    "仓",
    "银",
    "钱",
    "收",
    "比",
    "多",
    "少",
    "为何",
    "怎么",
    "凭什么",
    "如何",
    "造假",
    "欺君",
    "证据",
    "因为",
    "所以",
    "账",
    "案本",
    "工册",
    "百姓",
)
SCENE_OPENING_POSITION_PATTERNS = (
    "站在",
    "坐在",
    "跪在",
    "靠在",
    "趴在",
    "躲在",
    "守在",
    "拦在",
    "堵在",
    "挤在",
    "围在",
    "门口",
    "窗边",
    "案前",
    "案后",
    "殿心",
    "台阶",
    "人群",
    "桌边",
    "墙边",
    "身后",
    "身侧",
    "左侧",
    "右侧",
    "前排",
    "后排",
    "推门",
    "进门",
    "冲进",
    "走进",
    "从窗边",
    "从人群",
    "转身",
    "回头",
    "抬进",
    "拖进",
    "押进",
    "跪成",
    "站成",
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


def parse_dialogue(line: str) -> Optional[tuple[str, str, str]]:
    match = DIALOGUE_RE.match(line)
    if not match:
        return None
    speaker = match.group(1).strip()
    tone = (match.group(2) or "").strip()
    dialogue = match.group(3).strip()
    if not (1 <= len(speaker) <= 18):
        return None
    if any(token in speaker for token in ("场景", "场号", "情节描述")):
        return None
    return speaker, tone, dialogue


def is_dialogue(line: str) -> bool:
    if not line or line.startswith(ACTION_PREFIXES):
        return False
    if line.startswith("- "):
        return False
    if line.startswith("**"):
        return False
    return parse_dialogue(line) is not None


def is_action_or_visual(line: str) -> bool:
    return line.startswith("▲") or line.startswith("【") or line.startswith("**情节描述**")


def strip_action_prefix(line: str) -> str:
    text = line.strip()
    if text.startswith("▲"):
        text = text[1:].strip()
    text = re.sub(r"^【[^】]{1,20}】", "", text).strip()
    return text


def extract_inline_scene_description(line: str) -> Optional[str]:
    if not line.startswith("**情节描述**"):
        return None
    parts = re.split(r"[:：]", line, maxsplit=1)
    if len(parts) < 2:
        return None
    text = parts[1].strip()
    return text or None


def has_ambiguous_action_subject(line: str) -> bool:
    text = strip_action_prefix(line)
    return any(text.startswith(subject) for subject in AMBIGUOUS_ACTION_SUBJECTS)


def has_dynamic_staging(line: str) -> bool:
    return any(pattern in line for pattern in DYNAMIC_STAGING_PATTERNS)


def has_contextless_dialogue(dialogue: str) -> bool:
    text = re.sub(r"\s+", "", dialogue)
    if visible_len(text) > 34:
        return False
    if not any(pattern in text for pattern in CONTEXT_FRAGMENT_PATTERNS):
        return False
    return not any(pattern in text for pattern in CONTEXT_COMPLETION_PATTERNS)


def has_scene_opening_position(lines: Sequence[str]) -> bool:
    text = "".join(strip_action_prefix(line) for line in lines)
    return any(pattern in text for pattern in SCENE_OPENING_POSITION_PATTERNS)


def is_thin_action(line: str) -> bool:
    text = strip_action_prefix(line)
    if not text:
        return False
    if has_dynamic_staging(text):
        return False
    if has_ambiguous_action_subject(line):
        return True
    if visible_len(text) <= 14 and any(pattern in text for pattern in THIN_ACTION_PATTERNS):
        return True
    return False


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
    static_dialogue_window: List[tuple[int, str]] = []
    pending_scene_opening = False
    opening_action_lines: List[tuple[int, str]] = []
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

    def flush_scene_opening(idx: int, excerpt: str) -> None:
        nonlocal pending_scene_opening, opening_action_lines
        if not pending_scene_opening:
            return
        if opening_action_lines:
            if not has_scene_opening_position([line for _line_idx, line in opening_action_lines]):
                first_idx, first_line = opening_action_lines[0]
                add(
                    "thin_scene_opening",
                    "warning",
                    first_idx,
                    "新场景开头缺少环境、人物站位或入场关系，容易让角色像说话时才突然出现。",
                    first_line,
                )
        else:
            add(
                "missing_scene_opening",
                "warning",
                idx,
                "新场景开头缺少动作行，应先交代环境、主要人物站位和关系张力。",
                excerpt,
            )
        pending_scene_opening = False
        opening_action_lines = []

    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            consecutive_dialogue = []
            static_dialogue_window = []
            continue

        title_match = EPISODE_TITLE_RE.match(line)
        scene_match = SCENE_RE.match(line)
        if pending_scene_opening and (
            title_match or scene_match or (line.startswith("**") and not line.startswith("**情节描述**"))
        ):
            flush_scene_opening(idx, line)

        if title_match:
            in_reference_tail = False
            episode_numbers.append(int(title_match.group(1)))
            static_dialogue_window = []

        if line.startswith(NON_SCRIPT_SECTION_PREFIXES):
            add("non_script_section", "warning", idx, "包含参考/统计附注，优化稿应保留纯剧本净稿。", line)
            in_reference_tail = True
            consecutive_dialogue = []
            continue

        if in_reference_tail:
            continue

        if scene_match:
            seen_scene = True
            static_dialogue_window = []

        if "本集卡点" in line:
            has_cliffhanger = True

        if line.startswith("<!--"):
            add("non_script_note", "warning", idx, "包含修订注释，优化稿应移除非剧本文案。", line)

        if is_dialogue(line):
            if pending_scene_opening:
                flush_scene_opening(idx, line)
            parsed = parse_dialogue(line)
            assert parsed is not None
            _speaker, _tone, dialogue = parsed
            length = visible_len(dialogue)
            if length > LONG_DIALOGUE_SEVERE:
                add("long_dialogue", "error", idx, f"对白超过 {LONG_DIALOGUE_SEVERE} 字，建议拆短并穿插动作。", line)
            elif length > LONG_DIALOGUE_WARN:
                add("long_dialogue", "warning", idx, f"对白超过 {LONG_DIALOGUE_WARN} 字，建议压缩为短句。", line)

            if any(pattern in dialogue for pattern in WRITTEN_STYLE_PATTERNS):
                add("stiff_dialogue", "warning", idx, "对白偏书面或解释感强，建议改成更口语、更有潜台词的短句。", line)

            if has_contextless_dialogue(dialogue):
                add("contextless_dialogue", "warning", idx, "对白只抛信息标签或半截结论，建议补上赋税/粮仓/目标/因果，让没读过小说的观众也听懂。", line)

            consecutive_dialogue.append((idx, line))
            static_dialogue_window.append((idx, line))
            if len(consecutive_dialogue) == 3:
                first_idx, first_line = consecutive_dialogue[0]
                add("dialogue_run", "warning", first_idx, "连续 3 句以上对白，中间应插入动作、表情或镜头。", first_line)
            elif len(consecutive_dialogue) > 3 and len(consecutive_dialogue) % 3 == 0:
                first_idx, first_line = consecutive_dialogue[-3]
                add("dialogue_run", "warning", first_idx, "长对话段仍缺少动作/画面/情绪节拍。", first_line)
            if len(static_dialogue_window) >= 4:
                first_idx, first_line = static_dialogue_window[0]
                add("static_scene", "warning", first_idx, "连续对白缺少有效调度，建议加入走位、靠近、后退、打断、递物、压迫或路人反应。", first_line)
                static_dialogue_window = static_dialogue_window[-1:]
        else:
            if line.startswith("**情节描述**"):
                if pending_scene_opening:
                    flush_scene_opening(idx, line)
                pending_scene_opening = True
                inline_opening = extract_inline_scene_description(line)
                opening_action_lines = [(idx, inline_opening)] if inline_opening else []
            if is_action_or_visual(line):
                consecutive_dialogue = []
            if pending_scene_opening and len(opening_action_lines) < 2 and line.startswith(("▲", "【")):
                opening_action_lines.append((idx, line))
            if line.startswith("▲"):
                if has_ambiguous_action_subject(line):
                    add("ambiguous_action_subject", "warning", idx, "动作行主体含糊，应用具体人物名写清楚谁带着什么情绪/动机做什么。", line)
                if is_thin_action(line):
                    add("thin_action", "warning", idx, "动作行只有表情或情绪，缺少人物、对象、动机或可导戏行为。", line)
                if visible_len(line) > LONG_ACTION_LINE:
                    add("long_action", "warning", idx, "动作/画面描述过长，建议拆成精准可拍的短镜头。", line)
                if any(pattern in line for pattern in NOVELISTIC_PATTERNS):
                    add("novelistic_action", "warning", idx, "非对白描写偏小说化，建议改成可拍的动作、表情或画面。", line)
                if has_dynamic_staging(line):
                    static_dialogue_window = []

    if pending_scene_opening:
        flush_scene_opening(max(len(lines) - 1, 0), lines[-1] if lines else "")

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
        "- 台词口语化、短句化，但不能只抛标签或半截信息。",
        "- 关键前因要回填清楚，让没读过小说的观众知道人物在争什么。",
        "- 每个新场景开头先交代环境、主要人物站位和入场关系。",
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


def build_polish_prompt(
    script_text: str,
    report_text: str,
    source_name: str,
    cards_context: Optional[str] = None,
) -> str:
    cleaned = clean_script_text(script_text)
    cards_block = ""
    if cards_context:
        cards_block = f"""
人物卡/场景卡/道具卡/剧情卡：
```markdown
{cards_context.strip()}
```
"""
    return f"""请按“短剧/漫剧分集剧本”的标准精修下面这集剧本，直接输出优化后的纯剧本文本，不要解释，不要输出分析报告。

硬性要求：
1. 动作三要素：动作行必须写清楚“人物 + 情绪/动机 + 行为对象/动作”。禁止用孤立的“他笑得真诚”“他挺胸”“她沉默”代替可导戏动作。
2. 人物必须动起来：身份揭露、羞辱、反击、关系变化时，必须加入走位、靠近、后退、转身、打断、递物、道具、眼神交换、路人反应或压迫感调度。
3. 爽感优先但主线不变：主角目标、关键反转和本集卡点不变；中间桥段、台词、路人反应、反派压迫方式可以改写得更爽。
4. 先压后爽：先让反派/对手多占一点上风，强化反派讨厌点；再让主角装弱、蓄力或故作退让；最后突然反转打脸。
5. 信息不能丢：不能为了短把赋税、粮仓、赈粮、无水无矿、无官坊、百姓工册/粮册等关键前因删掉。每场对白都要让没读过小说的观众听懂人物在争什么、怕什么、要证明什么。
6. 台词口语化：每句尽量短，少解释，少废话，但要写成白话因果句，不能只抛“连跳十二级”“无大渠、无官坊”这类半截信息。
7. 场景开头先摆清楚：每个新场景开头用 1-2 行动作交代环境、在场人物站位和关系张力；人物中途进场必须写清“推门进来/从窗边转身/从人群后走出”等入场动作。
8. 前后连贯且能卡点：保留集标题、场号、场景、出场人物；结尾必须有明确“本集卡点”。
9. 非对白描写要精准可拍，不要小说化心理描写；移除修订注释、参考资料注释、格式自检统计等非剧本文案。

格式示例：
- 不要写：▲他笑得真诚。
- 应改为：▲江北看着陈菊，故意停顿半拍，把全场注意力引到陈菊身上。
- 对白可写：江北（嘲讽）：你对菊花这么懂啊？
- 不要写：陛下（压怒）：漠北西陵，去年倒数第一。
- 应改为：陛下（压怒）：年年倒数第一的漠北，你告诉朕它今年税收比整个大丰都多？
- 不要写：工部尚书：西陵无大渠，无官坊，也无大矿。
- 应改为：工部尚书：西陵无大渠、无官坊、无大矿，如何收上来这么多赋税？

本地质检发现的问题：
{report_text.strip()}
{cards_block}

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
