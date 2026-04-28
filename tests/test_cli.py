import base64
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from drama_cli.api import NovelAdaptProxyClient
from drama_cli.main import app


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


if __name__ == "__main__":
    unittest.main()
