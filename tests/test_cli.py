import base64
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from drama_cli.api import NovelAdaptProxyClient, read_env
from drama_cli.main import app, normalize_chapter_headings_text, normalize_work_title


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def call(self, path_type, payload):
        self.calls.append((path_type, payload))
        if not self.responses:
            raise AssertionError(f"没有为 {path_type} 准备 mock 响应")
        response = self.responses.pop(0)
        return response(path_type, payload) if callable(response) else response


class DramaCliTest(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def invoke_with_client(self, client, args):
        with patch("drama_cli.main.build_client", return_value=client):
            return self.runner.invoke(app, args)

    def test_normalize_work_title_strips_novel_label_and_script_suffix(self):
        self.assertEqual(normalize_work_title("【小说第4章】喜欢什么花.txt"), "喜欢什么花")
        self.assertEqual(normalize_work_title("【小说】给植物人老公留种后，他气醒了_v2_前10章.txt"), "给植物人老公留种后，他气醒了_v2_前10章")
        self.assertEqual(normalize_work_title("喜欢什么花_剧本"), "喜欢什么花")

    def test_upload_encodes_file_as_base64(self):
        client = FakeClient([{"novel_id": "novel-1"}])
        with self.runner.isolated_filesystem():
            path = Path("novel.txt")
            path.write_text("第一章", encoding="utf-8")

            result = self.invoke_with_client(client, ["novel", "upload", str(path)])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(client.calls[0][0], "upload")
        payload = client.calls[0][1]
        self.assertEqual(payload["file_name"], "novel.txt")
        self.assertEqual(base64.b64decode(payload["file_data"]).decode("utf-8"), "第一章")
        self.assertIn("novel-1", result.output)

    def test_read_env_loads_local_dotenv(self):
        with self.runner.isolated_filesystem():
            Path(".env").write_text(
                'export VOLC_ACCESSKEY="ak-from-env"\n'
                'VOLC_SECRETKEY="sk-from-env"\n'
                "VOLC_REGION=cn-shanghai\n",
                encoding="utf-8",
            )
            with patch.dict(
                os.environ,
                {
                    key: value
                    for key, value in os.environ.items()
                    if key not in {"VOLC_ACCESSKEY", "VOLC_SECRETKEY", "VOLC_REGION", "DRAMA_ENV_FILE"}
                },
                clear=True,
            ):
                env = read_env()

        self.assertEqual(env["VOLC_ACCESSKEY"], "ak-from-env")
        self.assertEqual(env["VOLC_SECRETKEY"], "sk-from-env")
        self.assertEqual(env["VOLC_REGION"], "cn-shanghai")

    def test_normalize_chapter_headings_text_handles_backend_unfriendly_brackets(self):
        text, count = normalize_chapter_headings_text("【第1章 一箱白银】\n正文\n【第2章】荒地绝境\n")

        self.assertEqual(count, 2)
        self.assertIn("第1章 一箱白银", text)
        self.assertIn("第2章 荒地绝境", text)

    def test_run_normalizes_bracketed_chapter_headings_before_upload(self):
        client = FakeClient([{"novel_id": "novel-1"}, {"ok": True, "job_id": "job-1", "status": "queued"}])
        with self.runner.isolated_filesystem():
            novel = Path("novel.txt")
            novel.write_text("【第1章 一箱白银】\n正文", encoding="utf-8")
            result = self.invoke_with_client(client, ["run", str(novel), "--start-ep", "1", "--end-ep", "1", "--no-watch"])

        self.assertEqual(result.exit_code, 0, result.output)
        payload = client.calls[0][1]
        uploaded = base64.b64decode(payload["file_data"]).decode("utf-8")
        self.assertIn("第1章 一箱白银", uploaded)
        self.assertNotIn("【第1章 一箱白银】", uploaded)
        self.assertIn("已标准化章节标题", result.output)

    def test_proxy_client_injects_path_type_into_do_call_payload(self):
        class RawApi:
            def __init__(self):
                self.calls = []

            def do_call(self, info, payload):
                self.calls.append((info, payload))
                return {"ok": True, "jobs": []}

        raw_api = RawApi()
        info = object()
        client = NovelAdaptProxyClient(raw_api, info)

        response = client.call("list_jobs", {"page": 1, "page_size": 20})

        self.assertEqual(response, {"ok": True, "jobs": []})
        self.assertEqual(raw_api.calls[0][0], info)
        self.assertEqual(
            raw_api.calls[0][1],
            {"path_type": "list_jobs", "page": 1, "page_size": 20},
        )

    def test_job_log_prints_plain_text_response(self):
        client = FakeClient(["日志第一行\n日志第二行"])

        result = self.invoke_with_client(client, ["job", "log", "job-1"])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(client.calls, [("get_job_log", {"job_id": "job-1"})])
        self.assertIn("日志第一行", result.output)

    def test_scripts_pull_downloads_discovered_rel_paths(self):
        script_bytes = "第1集剧本".encode("utf-8")
        client = FakeClient(
            [
                {"ok": True, "files": [{"rel": "outputs/7_episode_scripts/ep_1.txt"}]},
                {
                    "ok": True,
                    "file_name": "ep_1.txt",
                    "file_data": base64.b64encode(script_bytes).decode("utf-8"),
                },
            ]
        )

        with self.runner.isolated_filesystem():
            result = self.invoke_with_client(
                client,
                ["scripts", "pull", "job-1", "--out", "out"],
            )
            output_path = Path("out/outputs/7_episode_scripts/ep_1.txt")
            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.read_text(encoding="utf-8"), "第1集剧本")
            self.assertTrue(Path("out/get_scripts.json").exists())
            bundle = Path("out/out_剧本.txt")
            self.assertTrue(bundle.exists())
            self.assertIn("第1集剧本", bundle.read_text(encoding="utf-8"))

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(client.calls[0], ("get_scripts", {"job_id": "job-1"}))
        self.assertEqual(
            client.calls[1],
            ("download_job_file", {"job_id": "job-1", "rel": "outputs/7_episode_scripts/ep_1.txt"}),
        )

    def test_scripts_audit_reports_quality_issues(self):
        with self.runner.isolated_filesystem():
            scripts_dir = Path("scripts")
            scripts_dir.mkdir()
            path = scripts_dir / "ep_001.txt"
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 房间 - 日 内",
                        "**出场人物**: 甲, 乙",
                        "**情节描述**:",
                        "▲甲心里仿佛世界崩塌，所有的坚强瞬间瓦解，她如同被命运碾压一样站在原地不知道该怎么办。",
                        "甲: 事实上我认为你应该明白这件事情对我来说意味着什么，所以我希望你能够认真听我把所有来龙去脉都讲清楚。",
                        "乙: 好。",
                        "甲: 你说。",
                        "乙: 我说。",
                        "<!-- 修订: 测试 -->",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(
                app,
                ["scripts", "audit", "scripts", "--report", "report.md"],
            )

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertIn("long_dialogue", report)
            self.assertIn("dialogue_run", report)
            self.assertIn("missing_cliffhanger", report)
            self.assertIn("novelistic_action", report)
            self.assertIn("non_script_note", report)

    def test_scripts_audit_reports_screenwriter_feedback_issues(self):
        with self.runner.isolated_filesystem():
            path = Path("ep_001.txt")
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 花宴 - 日 内",
                        "**出场人物**: 江北, 陈菊",
                        "**情节描述**:",
                        "▲他笑得真诚。",
                        "江北（嘲讽）: 你对菊花这么懂啊？",
                        "陈菊: 你胡说。",
                        "江北: 我说错了吗？",
                        "陈菊: 你等着。",
                        "江北: 我就在这。",
                        "**本集卡点**: 陈菊突然起身。",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(app, ["scripts", "audit", str(path), "--report", "report.md"])

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertIn("ambiguous_action_subject", report)
            self.assertIn("thin_action", report)
            self.assertIn("static_scene", report)

    def test_scripts_audit_reports_contextless_dialogue_and_scene_opening_issues(self):
        with self.runner.isolated_filesystem():
            path = Path("ep_001.txt")
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 朝堂 - 日 内",
                        "**出场人物**: 陛下, 户部尚书",
                        "**情节描述**:",
                        "▲王县丞把旧粮册扔到桌上，封皮落满灰。",
                        "陛下（压怒）: 漠北西陵，去年倒数第一。",
                        "户部尚书: 今年正月到三月，连跳十二级。",
                        "**本集卡点**: 殿外传来脚步声。",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(app, ["scripts", "audit", str(path), "--report", "report.md"])

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertIn("contextless_dialogue", report)
            self.assertIn("thin_scene_opening", report)

    def test_scripts_audit_reports_new_screenwriter_feedback_issues(self):
        with self.runner.isolated_filesystem():
            path = Path("ep_001.txt")
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 山口 - 夜 外",
                        "**出场人物**: 沈旋安, 王县丞",
                        "**情节描述**:",
                        "▲山口风声很急，沈旋安站在火把前，王县丞站在她身后。",
                        "▲王县丞站在人群边上，脸上写满不认同。",
                        "沈旋安（看向群山）: 粮有了，弩有了，城也守住了。带路。",
                        "【回忆】",
                        "▲十八年前，云娘抱着婴儿冲进雨夜。",
                        "**本集卡点**:",
                        "沈旋安准备做下一件事。",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(app, ["scripts", "audit", str(path), "--report", "report.md"])

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertIn("novelistic_visual_cliche", report)
            self.assertIn("dialogue_parenthetical_action", report)
            self.assertIn("unanchored_memory", report)
            self.assertIn("weak_cliffhanger", report)

    def test_scripts_audit_accepts_concrete_action_and_dialogue_tone(self):
        with self.runner.isolated_filesystem():
            path = Path("ep_001.txt")
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 花宴 - 日 内",
                        "**出场人物**: 江北, 陈菊",
                        "**情节描述**:",
                        "▲陈菊突然抬高声音，语气中带有几分自豪。",
                        "江北（嘲讽）: 你对菊花这么懂啊？",
                        "**本集卡点**: 陈菊脸色一变。",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(app, ["scripts", "audit", str(path), "--report", "report.md"])

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertNotIn("ambiguous_action_subject", report)
            self.assertNotIn("thin_action", report)

    def test_scripts_audit_accepts_action_before_dialogue_memory_anchor_and_strong_cliffhanger(self):
        with self.runner.isolated_filesystem():
            path = Path("ep_001.txt")
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 山口 - 夜 外",
                        "**出场人物**: 沈旋安, 王县丞",
                        "**情节描述**:",
                        "▲山口风声很急，沈旋安握住旧帕，站在火把前，王县丞把工牌扣到桌上。",
                        "▲沈旋安看向群山，合上工册。",
                        "沈旋安（冷声）: 粮有了，弩有了，城也守住了。带路。",
                        "【回忆】",
                        "▲十八年前，雨声里云娘把旧帕塞进襁褓。",
                        "【镜头回到当下】",
                        "▲沈旋安把旧帕压回袖中，转身走向山路。",
                        "**本集卡点**:",
                        "粮仓刚满，西北狼烟升起，三百骑正直扑西陵粮仓。",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(app, ["scripts", "audit", str(path), "--report", "report.md"])

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertNotIn("novelistic_visual_cliche", report)
            self.assertNotIn("dialogue_parenthetical_action", report)
            self.assertNotIn("unanchored_memory", report)
            self.assertNotIn("weak_cliffhanger", report)

    def test_scripts_audit_accepts_context_rich_dialogue_and_scene_opening(self):
        with self.runner.isolated_filesystem():
            path = Path("ep_001.txt")
            path.write_text(
                "\n".join(
                    [
                        "**第1集：测试**",
                        "**场号**: 1-1",
                        "**场景**: 朝堂 - 日 内",
                        "**出场人物**: 陛下, 户部尚书, 工部尚书",
                        "**情节描述**:",
                        "▲金銮殿内，户部尚书跪在殿心，工部尚书站在案前，陛下坐在龙案后压着账册。",
                        "陛下（压怒）: 年年倒数第一的漠北，你告诉朕它今年税收比整个大丰都多？",
                        "工部尚书: 西陵无大渠、无官坊、无大矿，如何收上来这么多赋税？",
                        "**本集卡点**: 殿外传来脚步声。",
                    ]
                ),
                encoding="utf-8",
            )

            result = self.runner.invoke(app, ["scripts", "audit", str(path), "--report", "report.md"])

            self.assertEqual(result.exit_code, 0, result.output)
            report = Path("report.md").read_text(encoding="utf-8")
            self.assertNotIn("contextless_dialogue", report)
            self.assertNotIn("thin_scene_opening", report)

    def test_scripts_polish_dry_run_generates_prompt_without_remote_call(self):
        client = FakeClient([])
        with self.runner.isolated_filesystem():
            Path("ep_001.txt").write_text(
                "**第1集：测试**\n**场号**: 1-1\n**场景**: 房间 - 日 内\n"
                "**出场人物**: 甲\n**情节描述**:\n甲: 太长的话需要修改。\n**本集卡点**: 门开了。\n",
                encoding="utf-8",
            )
            result = self.invoke_with_client(
                client,
                ["scripts", "polish", "ep_001.txt", "--job-id", "job-1", "--out", "out", "--dry-run"],
            )

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(client.calls, [])
            self.assertTrue(Path("out/quality_report.md").exists())
            prompt = Path("out/_job_chat/ep_001_prompt.md").read_text(encoding="utf-8")
            self.assertIn("硬性要求", prompt)
            self.assertIn("待精修剧本", prompt)
            self.assertIn("动作三要素", prompt)
            self.assertIn("先压后爽", prompt)
            self.assertIn("反派讨厌点", prompt)
            self.assertIn("主线不变", prompt)
            self.assertIn("信息不能丢", prompt)
            self.assertIn("场景开头", prompt)
            self.assertIn("括号里不放动作", prompt)
            self.assertIn("危机/信息差/反转", prompt)
            self.assertIn("回忆必须桥接前后文", prompt)

    def test_scripts_polish_loads_cards_context_in_prompt(self):
        client = FakeClient([])
        with self.runner.isolated_filesystem():
            Path("cards").mkdir()
            Path("cards/cards.md").write_text("# 剧本卡片库\n\n## 人物卡\n- 苏烬：讨厌圣母", encoding="utf-8")
            Path("ep_001.txt").write_text(
                "**第1集：测试**\n**场号**: 1-1\n**场景**: 房间 - 日 内\n"
                "**出场人物**: 苏烬\n**情节描述**:\n苏烬: 我来了。\n**本集卡点**: 门开了。\n",
                encoding="utf-8",
            )

            result = self.invoke_with_client(
                client,
                ["scripts", "polish", "ep_001.txt", "--job-id", "job-1", "--out", ".", "--dry-run"],
            )

            self.assertEqual(result.exit_code, 0, result.output)
            prompt = Path("_job_chat/ep_001_prompt.md").read_text(encoding="utf-8")
            self.assertIn("人物卡/场景卡/道具卡/剧情卡", prompt)
            self.assertIn("讨厌圣母", prompt)

    def test_cards_pull_writes_markdown_json_and_raw_files(self):
        client = FakeClient(
            [
                {"ok": True, "data": [{"name": "苏烬", "role": "男主", "personality": "直爽", "hate_points": ["圣母"]}]},
                {"ok": True, "data": [{"location": "办公室", "visual_anchors": ["电话"], "active_props": ["电话"], "movement_opportunities": ["按灭烟头"]}]},
                {"ok": True, "data": [{"episode": 1, "mainline": "苏烬丢工作", "payoff": "电话打脸"}]},
                {"ok": True, "data": [{"episode": 1, "conflict": "王总逼道歉", "cliffhanger": "视频曝光"}]},
            ]
        )
        with self.runner.isolated_filesystem():
            result = self.invoke_with_client(client, ["cards", "pull", "job-1", "--out", "out"])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual([call[0] for call in client.calls], ["get_personas", "get_outlines", "get_story_arcs", "get_episode_outlines"])
            self.assertTrue(Path("out/cards/raw/personas.json").exists())
            self.assertTrue(Path("out/cards/剧本资料卡/00_资料卡总览.md").exists())
            self.assertTrue(Path("out/cards/剧本资料卡/01_人物卡.md").exists())
            self.assertTrue(Path("out/cards/剧本资料卡/02_场景卡.md").exists())
            self.assertTrue(Path("out/cards/剧本资料卡/03_道具卡.md").exists())
            self.assertTrue(Path("out/cards/剧本资料卡/04_剧情卡.md").exists())
            self.assertTrue(Path("out/cards/剧本资料卡/05_分集大纲.md").exists())
            self.assertFalse(Path("out/cards/intermediate_outputs").exists())
            self.assertTrue(Path("out/cards/cards.json").exists())
            self.assertTrue(Path("out/cards/cards.md").exists())
            cards_json = Path("out/cards/cards.json").read_text(encoding="utf-8")
            cards_md = Path("out/cards/cards.md").read_text(encoding="utf-8")
            overview_md = Path("out/cards/剧本资料卡/00_资料卡总览.md").read_text(encoding="utf-8")
            props_md = Path("out/cards/剧本资料卡/03_道具卡.md").read_text(encoding="utf-8")
            episode_md = Path("out/cards/剧本资料卡/05_分集大纲.md").read_text(encoding="utf-8")
            self.assertIn("苏烬", cards_json)
            self.assertIn("人物卡", cards_md)
            self.assertIn("道具卡", cards_md)
            self.assertIn("剧情卡", cards_md)
            self.assertIn("建议阅读顺序", overview_md)
            self.assertIn("电话", props_md)
            self.assertIn("第1集", episode_md)

    def test_cards_pull_warns_when_all_cards_are_empty(self):
        client = FakeClient(
            [
                {"ok": True, "data": []},
                {"ok": True, "data": []},
                {"ok": True, "data": []},
                {"ok": True, "data": []},
            ]
        )
        with self.runner.isolated_filesystem():
            result = self.invoke_with_client(client, ["cards", "pull", "job-1", "--out", "out"])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("任务还没进入或完成剧本生成", result.output)
            self.assertIn("整理阶段", result.output)
            self.assertIn("不要把空卡片当作已整理完成", result.output)
            cards_json = Path("out/cards/cards.json").read_text(encoding="utf-8")
            cards_md = Path("out/cards/cards.md").read_text(encoding="utf-8")
            self.assertIn("warnings", cards_json)
            self.assertIn("数据警告", cards_md)
            self.assertIn("道具卡", result.output)

    def test_job_chat_uses_message_payload_and_writes_response(self):
        client = FakeClient([{"ok": True, "message": "收到"}])
        with self.runner.isolated_filesystem():
            Path("prompt.md").write_text("请精修", encoding="utf-8")
            result = self.invoke_with_client(
                client,
                ["job", "chat", "job-1", "--message-file", "prompt.md", "--out", "resp.json"],
            )

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(client.calls, [("job_chat", {"job_id": "job-1", "message": "请精修"})])
            self.assertIn("收到", Path("resp.json").read_text(encoding="utf-8"))

    def test_scripts_polish_writes_optimized_file_without_overwriting_source(self):
        optimized = "**第1集：测试**\n**场号**: 1-1\n**本集卡点**: 门外有人。\n"
        client = FakeClient([{"ok": True, "data": {"script": optimized}}])
        with self.runner.isolated_filesystem():
            original = "**第1集：测试**\n**场号**: 1-1\n甲: 原稿。\n**本集卡点**: 门响。\n"
            Path("ep_001.txt").write_text(original, encoding="utf-8")
            result = self.invoke_with_client(
                client,
                ["scripts", "polish", "ep_001.txt", "--job-id", "job-1", "--out", "out"],
            )

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(Path("ep_001.txt").read_text(encoding="utf-8"), original)
            self.assertEqual(client.calls[0][0], "job_chat")
            self.assertEqual(client.calls[0][1]["job_id"], "job-1")
            self.assertIn("待精修剧本", client.calls[0][1]["message"])
            written = Path("out/optimized/ep_001.txt").read_text(encoding="utf-8")
            self.assertIn("门外有人", written)
            self.assertTrue(Path("out/_job_chat/ep_001.json").exists())
            bundle = Path("out/out_精修剧本.txt")
            self.assertTrue(bundle.exists())
            self.assertIn("门外有人", bundle.read_text(encoding="utf-8"))

    def test_run_uses_novel_title_script_output_dir_by_default(self):
        script_bytes = "第1集剧本".encode("utf-8")
        client = FakeClient(
            [
                {"novel_id": "novel-1"},
                {"ok": True, "job_id": "job-1", "status": "queued"},
                {"ok": True, "job_id": "job-1", "status": "success"},
                {"ok": True, "files": [{"rel": "ep_001.txt"}]},
                {
                    "ok": True,
                    "file_name": "ep_001.txt",
                    "file_data": base64.b64encode(script_bytes).decode("utf-8"),
                },
                {"ok": True, "data": [{"name": "苏烬"}]},
                {"ok": True, "data": [{"location": "办公室", "active_props": ["电话"]}]},
                {"ok": True, "data": [{"episode": 1, "mainline": "主线"}]},
                {"ok": True, "data": [{"episode": 1, "cliffhanger": "卡点"}]},
            ]
        )
        with self.runner.isolated_filesystem():
            novel = Path("【小说第4章】喜欢什么花.txt")
            novel.write_text("第一章", encoding="utf-8")
            result = self.invoke_with_client(client, ["run", str(novel), "--start-ep", "1", "--end-ep", "1"])

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertTrue(Path("drama/喜欢什么花_剧本/ep_001.txt").exists())
            self.assertTrue(Path("drama/喜欢什么花_剧本/喜欢什么花_剧本.txt").exists())
            self.assertTrue(Path("drama/喜欢什么花_剧本/cards/剧本资料卡/00_资料卡总览.md").exists())
            self.assertTrue(Path("drama/喜欢什么花_剧本/cards/剧本资料卡/01_人物卡.md").exists())
            self.assertTrue(Path("drama/喜欢什么花_剧本/cards/剧本资料卡/03_道具卡.md").exists())

    def test_run_respects_explicit_out_but_keeps_novel_title_bundle(self):
        script_bytes = "第1集剧本".encode("utf-8")
        client = FakeClient(
            [
                {"novel_id": "novel-1"},
                {"ok": True, "job_id": "job-1", "status": "queued"},
                {"ok": True, "job_id": "job-1", "status": "success"},
                {"ok": True, "files": [{"rel": "ep_001.txt"}]},
                {
                    "ok": True,
                    "file_name": "ep_001.txt",
                    "file_data": base64.b64encode(script_bytes).decode("utf-8"),
                },
                {"ok": True, "data": [{"name": "苏烬"}]},
                {"ok": True, "data": [{"location": "办公室", "active_props": ["电话"]}]},
                {"ok": True, "data": [{"episode": 1, "mainline": "主线"}]},
                {"ok": True, "data": [{"episode": 1, "cliffhanger": "卡点"}]},
            ]
        )
        with self.runner.isolated_filesystem():
            novel = Path("【小说第4章】喜欢什么花.txt")
            novel.write_text("第一章", encoding="utf-8")
            result = self.invoke_with_client(
                client,
                ["run", str(novel), "--start-ep", "1", "--end-ep", "1", "--out", "custom"],
            )

            self.assertEqual(result.exit_code, 0, result.output)
            self.assertTrue(Path("custom/ep_001.txt").exists())
            self.assertTrue(Path("custom/喜欢什么花_剧本.txt").exists())
            self.assertTrue(Path("custom/cards/剧本资料卡/05_分集大纲.md").exists())
            self.assertFalse(Path("drama/喜欢什么花_剧本").exists())


if __name__ == "__main__":
    unittest.main()
