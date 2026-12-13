from __future__ import annotations

import asyncio
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from unipus5.artifacts import build_docx, build_pdf, build_png, build_wav, create_attachment_file
from unipus5.config import AppConfig
from unipus5.solver import _extract_anchor_candidates, _extract_vocab_word, _parse_carousel_total, apply_accuracy_cap
from unipus5.stt import strip_subtitle_markup


class TestUnipus5Core(unittest.TestCase):
    def test_config_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            cfg = AppConfig(
                username="u1",
                password="p1",
                theme_mode="light",
                mute_browser=True,
                exclude_ungraded=True,
                target_accuracy=85,
                stt_enabled=False,
                stt_api_key="sk-stt",
                stt_base_url="https://api.siliconflow.cn/v1",
                stt_model="FunAudioLLM/SenseVoiceSmall",
            )
            cfg.save(p)
            loaded = AppConfig.load(p)
            self.assertEqual(loaded.username, "u1")
            self.assertEqual(loaded.theme_mode, "light")
            self.assertTrue(loaded.mute_browser)
            self.assertTrue(loaded.exclude_ungraded)
            self.assertEqual(loaded.target_accuracy, 85)
            self.assertFalse(loaded.stt_enabled)
            self.assertEqual(loaded.stt_api_key, "sk-stt")
            self.assertEqual(loaded.stt_base_url, "https://api.siliconflow.cn/v1")
            self.assertEqual(loaded.stt_model, "FunAudioLLM/SenseVoiceSmall")

            # Verify clamping to [60, 100]
            AppConfig(target_accuracy=10).save(p)
            self.assertEqual(AppConfig.load(p).target_accuracy, 60)
            AppConfig(target_accuracy=150).save(p)
            self.assertEqual(AppConfig.load(p).target_accuracy, 100)

    def test_accuracy_cap(self):
        orig = [0, 1, 2, 3, 0, 1, 2, 3, 0, 1]
        opt_counts = [4] * 10
        kept, flipped_100 = apply_accuracy_cap(orig, opt_counts, 100)
        self.assertEqual(flipped_100, 0)
        self.assertEqual(kept, orig)

        mutated, flipped_80 = apply_accuracy_cap(orig, opt_counts, 80)
        self.assertEqual(flipped_80, 2)
        diffs = [i for i, (a, b) in enumerate(zip(orig, mutated)) if a != b]
        self.assertEqual(len(diffs), 2)
        for i in diffs:
            self.assertTrue(0 <= mutated[i] < opt_counts[i])

    def test_strip_subtitle_markup(self):
        vtt = (
            "WEBVTT\n"
            "Kind: captions\n"
            "Language: en\n\n"
            "1\n"
            "00:00:01.000 --> 00:00:04.000\n"
            "<c>Hello</c> <b>world</b>!\n\n"
            "2\n"
            "00:00:04.500 --> 00:00:07.200\n"
            "Welcome to <i>Unipus</i>.\n"
        )
        self.assertEqual(strip_subtitle_markup(vtt), "Hello world! Welcome to Unipus.")

    def test_artifact_builders(self):
        pdf = build_pdf("Hello world. " * 250, title="Essay")
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf)

        docx = build_docx("Line 1\nLine 2", title="Doc")
        with zipfile.ZipFile(io.BytesIO(docx), "r") as zf:
            self.assertIn("word/document.xml", zf.namelist())

        self.assertTrue(build_png(64, 64).startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(build_wav(0.1).startswith(b"RIFF"))

    def test_extract_anchor_candidates(self):
        cands = _extract_anchor_candidates(
            "https://ucontent.unipus.cn/pc.html?nodeId=abcd1234abcd1234#/sec/node-xyz?anchor=targetAnchor",
            "https://ucloud.unipus.cn/home#0123456789abcdef",
        )
        self.assertIn("targetAnchor", cands)
        self.assertIn("abcd1234abcd1234", cands)
        self.assertIn("node-xyz", cands)
        self.assertIn("0123456789abcdef", cands)

    def test_extract_vocab_word(self):
        card1 = (
            "AI 评阅 计分 提交\n"
            "Try to pronounce the following words correctly and learn their part of speech and meaning.\n"
            "1 / 11 上一个 下一个\n"
            "whisk\n"
            "释义 v. to take sb. / sth. somewhere very quickly and suddenly 匆匆带走\n"
            "例句 The waiter whisked away the plates before we had finished.\n"
            "准备时长 00:03 作答时长 00:10 点击开始"
        )
        self.assertEqual(_extract_vocab_word(card1), "whisk")

        card2 = (
            "Try to pronounce the following phrases correctly.\n"
            "2 / 11\n"
            "take off\n"
            "释义 phr. to leave the ground and begin to fly\n"
        )
        self.assertEqual(_extract_vocab_word(card2), "take off")

    def test_parse_carousel_total(self):
        self.assertEqual(_parse_carousel_total("00:00 / 03:25\n1 / 4 上一个 下一个"), 4)
        self.assertEqual(_parse_carousel_total("1 / 11"), 11)
        self.assertIsNone(_parse_carousel_total("00:12 / 03:45"))

    def test_create_attachment_file(self):
        path, desc = asyncio.run(create_attachment_file("Test response", accept=".pdf"))
        self.assertTrue(Path(path).is_file())
        self.assertIn("PDF", desc)
        Path(path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
