from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


CARD_ENDPOINTS = {
    "personas": "get_personas",
    "outlines": "get_outlines",
    "story_arcs": "get_story_arcs",
    "episode_outlines": "get_episode_outlines",
}
WRITER_CARDS_DIRNAME = "剧本资料卡"
PROP_SOURCE_KEYS = (
    "active_props",
    "props",
    "key_props",
    "important_props",
    "prop_cards",
    "道具",
    "关键道具",
    "可用道具",
    "画面道具",
)
PROP_NAME_KEYS = ("name", "prop", "item", "object", "title", "名称", "道具", "物件")


def empty_cards(job_id: str, raw_files: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "characters": [],
        "scenes": [],
        "props": [],
        "plot": [],
        "source": {
            "job_id": job_id,
            "raw_files": raw_files or [],
        },
    }


def normalize_cards(job_id: str, raw: Dict[str, Any], raw_files: Optional[List[str]] = None) -> Dict[str, Any]:
    cards = empty_cards(job_id, raw_files)
    cards["characters"] = normalize_characters(raw.get("personas"))
    cards["scenes"] = normalize_scenes(raw)
    cards["props"] = normalize_props(raw)
    cards["plot"] = normalize_plot(raw)
    return cards


def normalize_characters(data: Any) -> List[Dict[str, Any]]:
    items = coerce_items(data)
    characters: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = pick_string(item, "name", "姓名", "角色名", "character", "人物")
        if not name:
            continue
        characters.append(
            {
                "name": name,
                "role": pick_string(item, "role", "身份", "定位", "type"),
                "faction": pick_string(item, "faction", "阵营", "关系阵营"),
                "personality": pick_string(item, "personality", "性格", "人设", "persona", "description"),
                "audience_position": pick_string(item, "audience_position", "观众立场", "爽点立场"),
                "hate_points": coerce_string_list(pick_value(item, "hate_points", "讨厌点", "反感点", "黑点")),
                "payoff_methods": coerce_string_list(pick_value(item, "payoff_methods", "打脸方式", "爽点回收", "惩罚方式")),
                "relationships": pick_value(item, "relationships", "关系", "人物关系") or {},
                "dialogue_style": pick_string(item, "dialogue_style", "台词风格", "说话方式"),
                "behavior_rules": coerce_string_list(pick_value(item, "behavior_rules", "行为规则", "行为模式")),
            }
        )
    return characters


def normalize_scenes(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = coerce_items(raw.get("episode_outlines")) or coerce_items(raw.get("outlines"))
    scenes: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        location = pick_string(item, "location", "scene", "场景", "地点", "place")
        visual = coerce_string_list(pick_value(item, "visual_anchors", "画面锚点", "视觉元素"))
        props = coerce_string_list(pick_value(item, "active_props", "道具", "关键道具"))
        power = pick_string(item, "power_relations", "权力关系", "压迫关系", "人物关系")
        movement = coerce_string_list(pick_value(item, "movement_opportunities", "调度机会", "动作机会"))
        if not any((location, visual, props, power, movement)):
            continue
        scene_id = pick_string(item, "id", "scene_id", "场号") or f"scene-{idx}"
        if scene_id in seen:
            scene_id = f"{scene_id}-{idx}"
        seen.add(scene_id)
        scenes.append(
            {
                "id": scene_id,
                "location": location,
                "visual_anchors": visual,
                "active_props": props,
                "power_relations": power,
                "movement_opportunities": movement,
            }
        )
    return scenes


def normalize_props(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    props: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for source_name in ("props", "episode_outlines", "outlines", "story_arcs"):
        for idx, parent in enumerate(coerce_items(raw.get(source_name)), start=1):
            if not isinstance(parent, dict):
                continue
            for key in PROP_SOURCE_KEYS:
                for entry in iter_prop_entries(pick_value(parent, key)):
                    card = build_prop_card(entry, parent, idx)
                    name = card.get("name")
                    if not name:
                        continue
                    prop_key = normalize_prop_key(name)
                    if prop_key not in props:
                        props[prop_key] = card
                        order.append(prop_key)
                    else:
                        merge_prop_card(props[prop_key], card)
    return [props[key] for key in order]


def iter_prop_entries(value: Any) -> List[Dict[str, Any]]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        return [{"name": item} for item in coerce_string_list(value)]
    if isinstance(value, list):
        entries: List[Dict[str, Any]] = []
        for item in value:
            entries.extend(iter_prop_entries(item))
        return entries
    if isinstance(value, dict):
        name = pick_string(value, *PROP_NAME_KEYS)
        if name:
            return [value]
        entries = []
        for key, item in value.items():
            if key in PROP_SOURCE_KEYS:
                entries.extend(iter_prop_entries(item))
            elif isinstance(item, dict):
                entry = {"name": key, **item}
                entries.append(entry)
            elif isinstance(item, list):
                entries.append({"name": key, "dramatic_function": "、".join(coerce_string_list(item))})
            elif item not in (None, ""):
                entries.append({"name": key, "dramatic_function": str(item)})
        return entries
    return [{"name": str(value)}]


def build_prop_card(entry: Dict[str, Any], parent: Dict[str, Any], fallback_episode: int) -> Dict[str, Any]:
    name = pick_string(entry, *PROP_NAME_KEYS)
    episode = pick_value(parent, "episode", "episode_number", "集数", "第几集") or fallback_episode
    scene = pick_string(parent, "location", "scene", "场景", "地点", "place")
    dramatic_function = pick_string(entry, "dramatic_function", "function", "作用", "剧情作用", "功能", "purpose")
    if not dramatic_function:
        dramatic_function = pick_string(parent, "key_event", "关键事件", "mainline", "主线", "conflict", "冲突")
    return {
        "name": name,
        "category": pick_string(entry, "category", "type", "类别", "类型"),
        "first_episode": episode,
        "episodes": [episode] if episode not in (None, "") else [],
        "related_scenes": [scene] if scene else [],
        "visual_use": pick_string(entry, "visual_use", "visual", "画面用途", "视觉用途", "usage", "用法", "使用方式"),
        "dramatic_function": dramatic_function,
        "payoff": pick_string(entry, "payoff", "reversal", "爽点", "回收", "伏笔回收"),
        "handling_rules": coerce_string_list(pick_value(entry, "handling_rules", "rules", "使用规则", "注意事项")),
    }


def normalize_prop_key(name: str) -> str:
    return rejoin_whitespace(name).lower()


def rejoin_whitespace(value: str) -> str:
    return " ".join(str(value).strip().split())


def merge_prop_card(target: Dict[str, Any], incoming: Dict[str, Any]) -> None:
    for key in ("category", "visual_use", "dramatic_function", "payoff"):
        if not target.get(key) and incoming.get(key):
            target[key] = incoming[key]
    if not target.get("first_episode") and incoming.get("first_episode"):
        target["first_episode"] = incoming["first_episode"]
    for key in ("episodes", "related_scenes", "handling_rules"):
        target[key] = merge_string_lists(target.get(key), incoming.get(key))


def normalize_plot(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = coerce_items(raw.get("episode_outlines")) or coerce_items(raw.get("story_arcs")) or coerce_items(raw.get("outlines"))
    plot: List[Dict[str, Any]] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        episode = pick_value(item, "episode", "episode_number", "集数", "第几集") or idx
        mainline = pick_string(item, "mainline", "主线", "summary", "概要", "剧情")
        conflict = pick_string(item, "conflict", "冲突", "矛盾")
        suppression = pick_string(item, "suppression", "压制", "先压", "对手上风")
        reversal = pick_string(item, "reversal", "反转", "打脸")
        payoff = pick_string(item, "payoff", "爽点", "爽感", "回收")
        cliffhanger = pick_string(item, "cliffhanger", "卡点", "钩子")
        if not any((mainline, conflict, suppression, reversal, payoff, cliffhanger)):
            continue
        plot.append(
            {
                "episode": episode,
                "mainline": mainline,
                "conflict": conflict,
                "suppression": suppression,
                "reversal": reversal,
                "payoff": payoff,
                "cliffhanger": cliffhanger,
            }
        )
    return plot


def render_cards_markdown(cards: Dict[str, Any], missing_sections: Optional[List[str]] = None) -> str:
    lines = [
        "# 剧本卡片库",
        "",
        f"- job_id：{cards.get('source', {}).get('job_id', '')}",
        f"- 原始文件：{', '.join(cards.get('source', {}).get('raw_files', [])) or '无'}",
        "",
    ]
    warnings = cards.get("source", {}).get("warnings") or []
    if warnings:
        lines.extend(["## 数据警告", ""])
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    lines.extend(["## 人物卡", ""])
    characters = cards.get("characters") or []
    if not characters:
        lines.append("- 待补充")
    for char in characters:
        lines.append(f"### {char.get('name')}")
        lines.append(f"- 身份/定位：{char.get('role') or '待补充'}")
        lines.append(f"- 阵营：{char.get('faction') or '待补充'}")
        lines.append(f"- 性格：{char.get('personality') or '待补充'}")
        lines.append(f"- 观众立场：{char.get('audience_position') or '待补充'}")
        lines.append(f"- 反感点：{join_or_pending(char.get('hate_points'))}")
        lines.append(f"- 打脸/爽点回收：{join_or_pending(char.get('payoff_methods'))}")
        lines.append(f"- 台词风格：{char.get('dialogue_style') or '待补充'}")
        lines.append(f"- 行为规则：{join_or_pending(char.get('behavior_rules'))}")
        lines.append("")

    lines.extend(["## 场景卡", ""])
    scenes = cards.get("scenes") or []
    if not scenes:
        lines.append("- 待补充")
    for scene in scenes:
        lines.append(f"### {scene.get('id')}")
        lines.append(f"- 地点：{scene.get('location') or '待补充'}")
        lines.append(f"- 画面锚点：{join_or_pending(scene.get('visual_anchors'))}")
        lines.append(f"- 可用道具：{join_or_pending(scene.get('active_props'))}")
        lines.append(f"- 权力关系：{scene.get('power_relations') or '待补充'}")
        lines.append(f"- 调度机会：{join_or_pending(scene.get('movement_opportunities'))}")
        lines.append("")

    lines.extend(["## 道具卡", ""])
    props = cards.get("props") or []
    if not props:
        lines.append("- 待补充")
    for prop in props:
        lines.append(f"### {prop.get('name') or '未命名道具'}")
        lines.append(f"- 类别：{prop.get('category') or '待补充'}")
        lines.append(f"- 首次出现：{format_episode(prop.get('first_episode'))}")
        lines.append(f"- 关联场景：{join_or_pending(prop.get('related_scenes'))}")
        lines.append(f"- 画面用途：{prop.get('visual_use') or '待补充'}")
        lines.append(f"- 剧情作用：{prop.get('dramatic_function') or '待补充'}")
        lines.append(f"- 爽点/回收：{prop.get('payoff') or '待补充'}")
        lines.append(f"- 使用规则：{join_or_pending(prop.get('handling_rules'))}")
        lines.append("")

    lines.extend(["## 剧情卡", ""])
    plot = cards.get("plot") or []
    if not plot:
        lines.append("- 待补充")
    for beat in plot:
        lines.append(f"### 第{beat.get('episode')}集")
        lines.append(f"- 主线：{beat.get('mainline') or '待补充'}")
        lines.append(f"- 冲突：{beat.get('conflict') or '待补充'}")
        lines.append(f"- 先压：{beat.get('suppression') or '待补充'}")
        lines.append(f"- 反转：{beat.get('reversal') or '待补充'}")
        lines.append(f"- 爽点：{beat.get('payoff') or '待补充'}")
        lines.append(f"- 卡点：{beat.get('cliffhanger') or '待补充'}")
        lines.append("")

    if missing_sections:
        lines.extend(["## 待补充接口", ""])
        for section in missing_sections:
            lines.append(f"- {section}")
    return "\n".join(lines).strip() + "\n"


def render_writer_overview(job_id: str, raw_files: List[str], cards: Dict[str, Any], missing_sections: Optional[List[str]] = None) -> str:
    missing = set(missing_sections or [])
    lines = [
        "# 资料卡总览",
        "",
        f"- job_id：{job_id}",
        "- 说明：这里是给编剧阅读的剧本资料卡，用来快速了解人物、场景、道具、剧情和分集规划。",
        "- 原始接口响应仍保留在 `../raw/`，用于排查和复盘，不建议编剧优先阅读。",
        "",
        "## 建议阅读顺序",
        "",
        "1. `01_人物卡.md`：先看人物性格、关系和台词风格。",
        "2. `02_场景卡.md`：再看主要场景、道具和调度机会。",
        "3. `03_道具卡.md`：确认关键物件、画面用途和伏笔回收。",
        "4. `04_剧情卡.md`：确认主线、冲突、反转和爽点。",
        "5. `05_分集大纲.md`：最后看每集怎么推进、怎么卡点。",
        "",
        "## 数据状态",
        "",
    ]
    lines.append(f"- 人物卡：{format_card_status(len(cards.get('characters') or []), 'personas' in missing)}")
    lines.append(f"- 场景卡：{format_card_status(len(cards.get('scenes') or []), {'outlines', 'episode_outlines'}.issubset(missing))}")
    lines.append(f"- 道具卡：{format_card_status(len(cards.get('props') or []), False)}")
    lines.append(f"- 剧情卡：{format_card_status(len(cards.get('plot') or []), {'outlines', 'story_arcs', 'episode_outlines'}.issubset(missing))}")
    lines.append(f"- 分集大纲：{'待补充/接口失败' if 'episode_outlines' in missing else '已保存'}")

    lines.extend(["", "## 原始 API 响应", ""])
    for raw_file in raw_files:
        lines.append(f"- `{raw_file}`")
    return "\n".join(lines).strip() + "\n"


def render_writer_characters(cards: Dict[str, Any], missing_sections: Optional[List[str]] = None) -> str:
    lines = ["# 人物卡", ""]
    if "personas" in set(missing_sections or []):
        lines.extend(["- 待补充：人物卡接口未返回可用数据。", ""])
        return "\n".join(lines).strip() + "\n"

    characters = cards.get("characters") or []
    if not characters:
        lines.extend(["- 待补充：暂未提取到人物信息。", ""])
        return "\n".join(lines).strip() + "\n"

    for char in characters:
        lines.append(f"## {char.get('name') or '未命名人物'}")
        lines.append(f"- 身份/定位：{char.get('role') or '待补充'}")
        lines.append(f"- 阵营：{char.get('faction') or '待补充'}")
        lines.append(f"- 性格：{char.get('personality') or '待补充'}")
        lines.append(f"- 观众立场：{char.get('audience_position') or '待补充'}")
        lines.append(f"- 讨厌点：{join_or_pending(char.get('hate_points'))}")
        lines.append(f"- 爽点回收：{join_or_pending(char.get('payoff_methods'))}")
        lines.append(f"- 人物关系：{format_relationships(char.get('relationships'))}")
        lines.append(f"- 台词风格：{char.get('dialogue_style') or '待补充'}")
        lines.append(f"- 行为规则：{join_or_pending(char.get('behavior_rules'))}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_writer_scenes(cards: Dict[str, Any], missing_sections: Optional[List[str]] = None) -> str:
    lines = ["# 场景卡", ""]
    if {"outlines", "episode_outlines"}.issubset(set(missing_sections or [])):
        lines.extend(["- 待补充：场景相关接口未返回可用数据。", ""])
        return "\n".join(lines).strip() + "\n"

    scenes = cards.get("scenes") or []
    if not scenes:
        lines.extend(["- 待补充：暂未提取到明确场景。", ""])
        return "\n".join(lines).strip() + "\n"

    for scene in scenes:
        lines.append(f"## {scene.get('id') or '未命名场景'}")
        lines.append(f"- 地点：{scene.get('location') or '待补充'}")
        lines.append(f"- 视觉锚点：{join_or_pending(scene.get('visual_anchors'))}")
        lines.append(f"- 可用道具：{join_or_pending(scene.get('active_props'))}")
        lines.append(f"- 权力关系：{scene.get('power_relations') or '待补充'}")
        lines.append(f"- 可用调度：{join_or_pending(scene.get('movement_opportunities'))}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_writer_props(cards: Dict[str, Any]) -> str:
    lines = ["# 道具卡", ""]
    props = cards.get("props") or []
    if not props:
        lines.extend(["- 待补充：暂未从大纲中提取到关键道具。", ""])
        return "\n".join(lines).strip() + "\n"

    for prop in props:
        lines.append(f"## {prop.get('name') or '未命名道具'}")
        lines.append(f"- 类别：{prop.get('category') or '待补充'}")
        lines.append(f"- 首次出现：{format_episode(prop.get('first_episode'))}")
        lines.append(f"- 关联集数：{join_or_pending([format_episode(value) for value in prop.get('episodes') or []])}")
        lines.append(f"- 关联场景：{join_or_pending(prop.get('related_scenes'))}")
        lines.append(f"- 画面用途：{prop.get('visual_use') or '待补充'}")
        lines.append(f"- 剧情作用：{prop.get('dramatic_function') or '待补充'}")
        lines.append(f"- 爽点/回收：{prop.get('payoff') or '待补充'}")
        lines.append(f"- 使用规则：{join_or_pending(prop.get('handling_rules'))}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_writer_plot(cards: Dict[str, Any], missing_sections: Optional[List[str]] = None) -> str:
    lines = ["# 剧情卡", ""]
    if {"outlines", "story_arcs", "episode_outlines"}.issubset(set(missing_sections or [])):
        lines.extend(["- 待补充：剧情相关接口未返回可用数据。", ""])
        return "\n".join(lines).strip() + "\n"

    plot = cards.get("plot") or []
    if not plot:
        lines.extend(["- 待补充：暂未提取到剧情卡。", ""])
        return "\n".join(lines).strip() + "\n"

    for beat in plot:
        lines.append(f"## 第{beat.get('episode')}集")
        lines.append(f"- 主线：{beat.get('mainline') or '待补充'}")
        lines.append(f"- 冲突：{beat.get('conflict') or '待补充'}")
        lines.append(f"- 先压：{beat.get('suppression') or '待补充'}")
        lines.append(f"- 反转：{beat.get('reversal') or '待补充'}")
        lines.append(f"- 爽点：{beat.get('payoff') or '待补充'}")
        lines.append(f"- 卡点：{beat.get('cliffhanger') or '待补充'}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_writer_episode_outlines(raw_episode_outlines: Any, missing_sections: Optional[List[str]] = None) -> str:
    lines = ["# 分集大纲", ""]
    if "episode_outlines" in set(missing_sections or []):
        lines.extend(["- 待补充：分集大纲接口未返回可用数据。", ""])
        return "\n".join(lines).strip() + "\n"

    items = coerce_items(raw_episode_outlines)
    if not items:
        lines.extend(["- 待补充：暂未提取到分集大纲。", ""])
        return "\n".join(lines).strip() + "\n"

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            lines.append(f"## 第{idx}集")
            lines.append(f"- 内容：{item}")
            lines.append("")
            continue
        episode = pick_value(item, "episode", "episode_number", "集数", "第几集") or idx
        title = pick_string(item, "title", "标题", "episode_title")
        heading = f"第{episode}集" + (f"：{title}" if title else "")
        lines.append(f"## {heading}")
        lines.append(f"- 主线：{pick_string(item, 'mainline', '主线', 'summary', '概要', '剧情') or '待补充'}")
        lines.append(f"- 关键事件：{pick_string(item, 'key_event', '关键事件', 'event', '事件') or '待补充'}")
        lines.append(f"- 冲突：{pick_string(item, 'conflict', '冲突', '矛盾') or '待补充'}")
        lines.append(f"- 爽点：{pick_string(item, 'payoff', '爽点', '爽感') or '待补充'}")
        lines.append(f"- 结尾钩子：{pick_string(item, 'cliffhanger', '卡点', '钩子') or '待补充'}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_writer_cards(job_id: str, cards: Dict[str, Any], raw: Dict[str, Any], raw_files: List[str], missing_sections: Optional[List[str]] = None) -> Dict[str, str]:
    return {
        "00_资料卡总览.md": render_writer_overview(job_id, raw_files, cards, missing_sections),
        "01_人物卡.md": render_writer_characters(cards, missing_sections),
        "02_场景卡.md": render_writer_scenes(cards, missing_sections),
        "03_道具卡.md": render_writer_props(cards),
        "04_剧情卡.md": render_writer_plot(cards, missing_sections),
        "05_分集大纲.md": render_writer_episode_outlines(raw.get("episode_outlines"), missing_sections),
    }


def load_cards_context(base_dir: Path) -> Optional[str]:
    cards_dir = base_dir / "cards"
    markdown_path = cards_dir / "cards.md"
    json_path = cards_dir / "cards.json"
    if markdown_path.exists():
        text = markdown_path.read_text(encoding="utf-8").strip()
        return text or None
    if json_path.exists():
        data = json_path.read_text(encoding="utf-8").strip()
        if not data:
            return None
        try:
            parsed = json.loads(data)
        except json.JSONDecodeError:
            return data
        return render_cards_markdown(parsed).strip()
    return None


def coerce_items(value: Any) -> List[Any]:
    value = unwrap_payload(value)
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("characters", "personas", "items", "data", "list", "episodes", "outlines", "story_arcs", "props"):
            nested = value.get(key)
            if isinstance(nested, list):
                return nested
        return [value]
    return []


def unwrap_payload(value: Any) -> Any:
    while isinstance(value, dict) and len(value) == 1 and next(iter(value)) in {"ok", "data", "result"}:
        value = next(iter(value.values()))
    if isinstance(value, dict) and "data" in value and isinstance(value["data"], (dict, list)):
        return value["data"]
    if isinstance(value, dict) and "result" in value and isinstance(value["result"], (dict, list)):
        return value["result"]
    return value


def pick_value(item: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in item and item[key] not in (None, ""):
            return item[key]
    return None


def pick_string(item: Dict[str, Any], *keys: str) -> str:
    value = pick_value(item, *keys)
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def coerce_string_list(value: Any) -> List[str]:
    if value is None or value == "":
        return []
    if isinstance(value, str):
        parts = [part.strip() for part in value.replace("；", "、").replace(";", "、").split("、")]
        return [part for part in parts if part]
    if isinstance(value, list):
        return [pick_string({"v": item}, "v") for item in value if item not in (None, "")]
    if isinstance(value, dict):
        return [json.dumps(value, ensure_ascii=False)]
    return [str(value)]


def join_or_pending(values: Any) -> str:
    items = coerce_string_list(values)
    return "、".join(items) if items else "待补充"


def merge_string_lists(first: Any, second: Any) -> List[str]:
    merged: List[str] = []
    seen: set[str] = set()
    for value in coerce_string_list(first) + coerce_string_list(second):
        key = rejoin_whitespace(value)
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(value)
    return merged


def format_episode(value: Any) -> str:
    if value in (None, ""):
        return "待补充"
    text = str(value).strip()
    if text.startswith("第"):
        return text
    return f"第{text}集"


def format_card_status(count: int, missing: bool = False) -> str:
    if missing:
        return "待补充/接口失败"
    if count <= 0:
        return "待补充"
    return f"已保存（{count}条）"


def format_relationships(value: Any) -> str:
    if not value:
        return "待补充"
    if isinstance(value, dict):
        parts = [f"{key}：{pick_string({'v': item}, 'v')}" for key, item in value.items()]
        return "；".join(parts) if parts else "待补充"
    if isinstance(value, list):
        parts = [pick_string({"v": item}, "v") for item in value if item not in (None, "")]
        return "；".join(parts) if parts else "待补充"
    return str(value)
