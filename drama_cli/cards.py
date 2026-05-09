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


def empty_cards(job_id: str, raw_files: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "characters": [],
        "scenes": [],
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
        "## 人物卡",
        "",
    ]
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
        for key in ("characters", "personas", "items", "data", "list", "episodes", "outlines", "story_arcs"):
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
