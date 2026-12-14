from __future__ import annotations

import asyncio
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set

from PySide6.QtCore import Property, QObject, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

from .browser import BrowserSession
from .config import AppConfig, CONFIG_PATH
from .llm import AsyncLLMClient
from .portal import ensure_logged_in, fetch_textbooks, is_course_v2_url, open_textbook, scan_units
from .solver import CourseV3Solver
from .solver_v2 import CourseV2Solver
from .stt import AsyncAudioTranscriber
from .tts import AsyncTTSEngine


def detect_system_dark(app=None) -> bool:
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return int(val) == 0
        except Exception:
            pass
    try:
        inst = app or QGuiApplication.instance()
        if inst is not None:
            return inst.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        pass
    return False


class StudioController(QObject):
    """Thread-safe bridge between QML UI and background asyncio Playwright loop."""

    stateChanged = Signal()
    themeChanged = Signal()

    def __init__(self, config_path: Path = CONFIG_PATH, app=None, parent=None):
        super().__init__(parent)
        self.config_path = Path(config_path)
        self._app = app or QGuiApplication.instance()
        self.config = AppConfig.load(self.config_path)
        self._system_dark = detect_system_dark(self._app)
        self._apply_qt_scheme()

        self._entered = False
        self._ready = False
        self._busy = False
        self._status = "等待登录"
        self._error = ""
        self._textbooks: List[Dict[str, Any]] = []
        self._tasks: List[Dict[str, Any]] = []
        self._selected: Set[str] = set()
        self._active_unit = "all"
        self._active_filter = "all"
        self._query = ""
        self._logs: List[Dict[str, str]] = []
        self._api_status = "未检测" if self.config.ai_ready else "未配置"
        self._api_ok = False
        self._api_fail = False
        self._api_testing = False

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="u5-async")
        self._thread.start()

        self._session = BrowserSession(self.config)
        self._llm = AsyncLLMClient(self.config)
        self._tts = AsyncTTSEngine(self.config.tts_engine, self.config.tts_voice, self.config.tts_proxy)
        self._stt = AsyncAudioTranscriber(self.config, self._log)
        self._solver = CourseV3Solver(self._session, self._llm, self._tts, self.config, self._log, stt=self._stt)
        self._solver_v2 = CourseV2Solver(self._session, self._llm, self._tts, self.config, self._log, stt=self._stt)

        self._theme_timer = QTimer(self)
        self._theme_timer.setInterval(3000)
        self._theme_timer.timeout.connect(self._poll_theme)
        self._theme_timer.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _submit(self, coro) -> None:
        asyncio.run_coroutine_threadsafe(coro, self._loop)

    def _log(self, msg: str, level: str = "info") -> None:
        text = str(msg)
        if level == "info":
            if any(k in text for k in ("失败", "异常", "错误")):
                level = "error"
            elif any(k in text for k in ("跳过", "超时", "停止", "未找到")):
                level = "warning"
            elif any(k in text for k in ("成功", "完成", "就绪", "已保存", "已读取")):
                level = "success"
        self._logs.append({"time": datetime.now().strftime("%H:%M:%S"), "level": level, "message": text})
        self._logs = self._logs[-400:]
        self.stateChanged.emit()

    def _apply_qt_scheme(self) -> None:
        if self._app is None:
            return
        try:
            hints = self._app.styleHints()
            if self.config.theme_mode == "dark":
                hints.setColorScheme(Qt.ColorScheme.Dark)
            elif self.config.theme_mode == "light":
                hints.setColorScheme(Qt.ColorScheme.Light)
            else:
                hints.setColorScheme(Qt.ColorScheme.Unknown)
        except Exception:
            pass

    def _poll_theme(self) -> None:
        if self.config.theme_mode != "system":
            return
        now = detect_system_dark(self._app)
        if now != self._system_dark:
            self._system_dark = now
            self.themeChanged.emit()

    @Property(bool, notify=themeChanged)
    def dark(self) -> bool:
        if self.config.theme_mode == "dark":
            return True
        if self.config.theme_mode == "light":
            return False
        return self._system_dark

    @Property(str, notify=themeChanged)
    def themeMode(self) -> str:
        return self.config.theme_mode

    @Property("QVariantMap", notify=stateChanged)
    def state(self) -> Dict[str, Any]:
        # Build per-unit summary (excluding explicitly ungraded tasks when exclude_ungraded is enabled; unknown is NEVER excluded)
        excl = bool(self.config.exclude_ungraded)
        active_pool = [t for t in self._tasks if not (excl and t.get("graded") == "no")]
        units = []
        for u in dict.fromkeys(t["unit"] for t in active_pool):
            grp = [t for t in active_pool if t["unit"] == u]
            units.append({
                "name": u,
                "total": len(grp),
                "done": sum(1 for t in grp if t["status"] == "done"),
            })
        scoped = [t for t in active_pool if self._active_unit == "all" or t["unit"] == self._active_unit]
        counts = {
            "all": len(scoped),
            "pending": sum(1 for t in scoped if t["status"] != "done"),
            "required": sum(1 for t in scoped if t.get("required")),
            "done": sum(1 for t in scoped if t["status"] == "done"),
        }
        q = self._query
        visible = []
        for t in scoped:
            if q and q not in f"{t['title']} {t['section']} {t['unit']}".casefold():
                continue
            if self._active_filter == "pending" and t["status"] == "done":
                continue
            if self._active_filter == "required" and not t.get("required"):
                continue
            if self._active_filter == "done" and t["status"] != "done":
                continue
            row = dict(t)
            row["selected"] = t["id"] in self._selected
            visible.append(row)

        user = self.config.username.strip()
        masked = f"{user[:3]}••••{user[-4:]}" if len(user) > 7 else (user or "未配置账号")

        return {
            "entered": self._entered,
            "ready": self._ready,
            "busy": self._busy,
            "status": self._status,
            "error": self._error,
            "apiConfigured": self.config.ai_ready,
            "apiTesting": self._api_testing,
            "apiStatus": self._api_status,
            "apiOk": self._api_ok,
            "apiFail": self._api_fail,
            "account": masked,
            "accountRaw": user or "未配置账号",
            "model": self.config.model or "未配置",
            "textbooks": list(self._textbooks),
            "units": units,
            "activeUnit": self._active_unit,
            "activeFilter": self._active_filter,
            "excludeUngraded": excl,
            "counts": counts,
            "totalTasks": len(active_pool),
            "selectedCount": len(self._selected),
            "tasks": visible,
            "logs": list(self._logs),
            "config": self.config.to_dict(),
        }

    @Slot(str)
    def setThemeMode(self, mode: str) -> None:
        if mode not in ("light", "dark", "system") or mode == self.config.theme_mode:
            return
        self.config.theme_mode = mode
        if mode == "system":
            self._system_dark = detect_system_dark(self._app)
        self._apply_qt_scheme()
        self.config.save(self.config_path)
        self.themeChanged.emit()
        self.stateChanged.emit()

    @Slot(str)
    def chooseUnit(self, unit: str) -> None:
        self._active_unit = unit or "all"
        self.stateChanged.emit()

    @Slot(str)
    def chooseFilter(self, flt: str) -> None:
        self._active_filter = flt or "all"
        self.stateChanged.emit()

    @Slot(str)
    def search(self, query: str) -> None:
        self._query = (query or "").strip().casefold()
        self.stateChanged.emit()

    @Slot(str)
    def toggleTask(self, task_id: str) -> None:
        if self._busy:
            return
        if task_id in self._selected:
            self._selected.remove(task_id)
        else:
            self._selected.add(task_id)
        self.stateChanged.emit()

    @Slot(bool)
    def setExcludeUngraded(self, val: bool) -> None:
        self.config.exclude_ungraded = bool(val)
        self.config.save(self.config_path)
        if self.config.exclude_ungraded:
            ungraded_ids = {t["id"] for t in self._tasks if t.get("graded") == "no"}
            self._selected -= ungraded_ids
        self.stateChanged.emit()

    @Slot(bool)
    def setHideGuide(self, val: bool) -> None:
        self.config.hide_guide = bool(val)
        self.config.save(self.config_path)
        self.stateChanged.emit()

    @Slot(str, str)
    def applyAiPreset(self, base_url: str, model: str) -> None:
        self.config.base_url = (base_url or "").strip()
        self.config.model = (model or "").strip()
        self.config.save(self.config_path)
        self._llm = AsyncLLMClient(self.config)
        self._solver.llm = self._llm
        self._solver.config = self.config
        self._solver_v2.llm = self._llm
        self._solver_v2.config = self.config
        self._api_status = "未检测" if self.config.ai_ready else "未配置"
        self._log(f"已填入免费模型预设：{self.config.model}（请粘贴 API Key 后保存）", "info")
        self.stateChanged.emit()

    @Slot(str)
    def selectMode(self, mode: str) -> None:
        if self._busy:
            return
        excl = bool(self.config.exclude_ungraded)
        pool = [t for t in self._tasks if not (excl and t.get("graded") == "no")]
        if mode == "none":
            self._selected.clear()
        elif mode == "pending_required":
            self._selected = {t["id"] for t in pool if t.get("required") and t["status"] != "done"}
        elif mode == "all":
            self._selected = {t["id"] for t in pool if self._active_unit == "all" or t["unit"] == self._active_unit}
        self.stateChanged.emit()

    @Slot("QVariantMap")
    def saveSettings(self, values: Dict[str, Any]) -> None:
        from .config import AUTH_STATE_PATH

        old_user = self.config.username.strip()
        old_pwd = self.config.password
        for k, v in values.items():
            if hasattr(self.config, k):
                setattr(self.config, k, v)
        self.config.save(self.config_path)
        self._llm = AsyncLLMClient(self.config)
        self._tts = AsyncTTSEngine(self.config.tts_engine, self.config.tts_voice, self.config.tts_proxy)
        self._stt = AsyncAudioTranscriber(self.config, self._log)
        self._solver.llm = self._llm
        self._solver.tts = self._tts
        self._solver.stt = self._stt
        self._solver.config = self.config
        self._solver_v2.llm = self._llm
        self._solver_v2.tts = self._tts
        self._solver_v2.stt = self._stt
        self._solver_v2.config = self.config
        self._api_status = "未检测" if self.config.ai_ready else "未配置"

        account_changed = (self.config.username.strip() != old_user) or (self.config.password != old_pwd)
        if account_changed:
            try:
                if self._session.state_file.exists():
                    self._session.state_file.unlink()
                if AUTH_STATE_PATH.exists():
                    AUTH_STATE_PATH.unlink()
            except Exception:
                pass
            self._textbooks = []
            self._tasks = []
            self._selected.clear()
            self._active_unit = "all"
            self._log("检测到账号变更，已隔离登录态并正在切换至新账号...", "warning")
            self.stateChanged.emit()
            self._submit(self._restart_async())
            return

        self._log("设置已保存", "success")
        self.stateChanged.emit()

    @Slot()
    def clearAuthCache(self) -> None:
        from .config import CACHE_DIR
        try:
            removed = 0
            if CACHE_DIR.is_dir():
                for p in CACHE_DIR.glob("auth_state*.json"):
                    p.unlink()
                    removed += 1
            self._textbooks = []
            self._tasks = []
            self._selected.clear()
            self._log(f"已清除本地登录缓存（{removed} 份），正在重启浏览器...", "warning")
            self.stateChanged.emit()
            if not self._busy:
                self._submit(self._restart_async())
        except Exception as exc:
            self._log(f"清除登录缓存失败: {exc}", "error")

    @Slot()
    def resetSettings(self) -> None:
        self.config = AppConfig()
        self.config.save(self.config_path)
        self._session.config = self.config
        self._apply_qt_scheme()
        self._llm = AsyncLLMClient(self.config)
        self._tts = AsyncTTSEngine(self.config.tts_engine, self.config.tts_voice, self.config.tts_proxy)
        self._stt = AsyncAudioTranscriber(self.config, self._log)
        self._solver.llm = self._llm
        self._solver.tts = self._tts
        self._solver.stt = self._stt
        self._solver.config = self.config
        self._solver_v2.llm = self._llm
        self._solver_v2.tts = self._tts
        self._solver_v2.stt = self._stt
        self._solver_v2.config = self.config
        self._api_status = "未配置"
        self._api_ok = False
        self._api_fail = False
        self._log("已恢复默认设置", "warning")
        self.themeChanged.emit()
        self.stateChanged.emit()

    @Slot()
    def copyLogs(self) -> None:
        QGuiApplication.clipboard().setText("\n".join(f"{r['time']}  {r['message']}" for r in self._logs))
        self._log("运行日志已复制到剪贴板", "info")

    @Slot()
    def boot(self) -> None:
        self._entered = True
        self.stateChanged.emit()
        self._submit(self._boot_async())

    @Slot()
    def switchAccount(self) -> None:
        if self._busy:
            return
        self._entered = False
        self.stateChanged.emit()

    @Slot(str, str)
    def loginAndBoot(self, username: str, password: str) -> None:
        if self._busy:
            return
        from .config import AUTH_STATE_PATH

        user = (username or "").strip()
        old_user = self.config.username.strip()
        old_pwd = self.config.password
        account_changed = (user != old_user) or (password != old_pwd)
        self.config.username = user
        self.config.password = password
        self.config.save(self.config_path)
        if account_changed:
            try:
                if self._session.state_file.exists():
                    self._session.state_file.unlink()
                if AUTH_STATE_PATH.exists():
                    AUTH_STATE_PATH.unlink()
            except Exception:
                pass
            self._textbooks = []
            self._tasks = []
            self._selected.clear()
            self._active_unit = "all"
            self._entered = True
            self._status = "正在切换账号"
            self._log("检测到切换账号，已隔离旧登录态并正在重新登录 U校园 5.0...", "warning")
            self.stateChanged.emit()
            self._submit(self._restart_async())
            return

        if self._ready:
            self._entered = True
            self.stateChanged.emit()
            return

        self._entered = True
        self._status = "正在启动浏览器"
        self.stateChanged.emit()
        self._submit(self._boot_async())

    @Slot()
    def skipLoginAndBoot(self) -> None:
        if self._busy:
            return
        self._entered = True
        self._status = "正在启动浏览器"
        self.stateChanged.emit()
        self._submit(self._boot_async())

    @Slot()
    def restartBrowser(self) -> None:
        if self._busy:
            return
        self._submit(self._restart_async())

    async def _restart_async(self) -> None:
        self._busy = True
        self._ready = False
        self._status = "正在重启浏览器"
        self.stateChanged.emit()
        await self._session.close()
        await self._boot_async()

    async def _boot_async(self) -> None:
        self._busy = True
        self._error = ""
        self._status = "正在启动浏览器"
        self.stateChanged.emit()
        try:
            await self._session.start()
            self._status = "等待登录"
            self.stateChanged.emit()
            ok = await ensure_logged_in(self._session.page, self.config.username, self.config.password, self._log)
            if ok:
                await self._session.save_auth_state()
                self._ready = True
                self._status = "正在读取教材"
                self.stateChanged.emit()
                self._textbooks = await fetch_textbooks(self._session.page, self._log)
                self._status = "就绪"
            else:
                self._status = "登录超时"
                self._error = "未检测到登录完成，请在浏览器中登录后点击「重启浏览器」或「刷新教材」"
        except Exception as exc:
            self._status = "需要检查"
            self._error = str(exc)[:200]
            self._log(f"启动失败: {exc}", "error")
        finally:
            self._busy = False
            self.stateChanged.emit()

    @Slot()
    def scanTextbooks(self) -> None:
        if self._busy or not self._ready:
            return
        self._submit(self._run_guarded("正在读取教材", self._do_scan_textbooks))

    async def _do_scan_textbooks(self) -> None:
        self._textbooks = await fetch_textbooks(self._session.page, self._log)

    @Slot()
    def scanAllUnits(self) -> None:
        if self._busy or not self._ready:
            return
        self._submit(self._run_guarded("正在扫描单元", self._do_scan_units))

    async def _do_scan_units(self) -> None:
        self._tasks = await scan_units(self._session.page, self._log)
        excl = bool(self.config.exclude_ungraded)
        self._selected = {
            t["id"]
            for t in self._tasks
            if t.get("required") and t["status"] != "done" and not (excl and t.get("graded") == "no")
        }

    @Slot(str, bool)
    def openTextbook(self, book_id: str, auto_scan: bool = True) -> None:
        if self._busy or not self._ready:
            return
        book = next((b for b in self._textbooks if b["id"] == book_id), None)
        if not book:
            return
        self._submit(self._run_guarded("正在打开教材", lambda: self._do_open_textbook(book, auto_scan)))

    async def _do_open_textbook(self, book: Dict[str, Any], auto_scan: bool) -> None:
        self._session.page = await open_textbook(self._session.page, book, self._log)
        if auto_scan:
            self._status = "正在扫描单元"
            self.stateChanged.emit()
            await self._do_scan_units()

    @Slot()
    def runSelected(self) -> None:
        if self._busy or not self._ready or not self._selected:
            return
        excl = bool(self.config.exclude_ungraded)
        selected = [
            t for t in self._tasks
            if t["id"] in self._selected and not (excl and t.get("graded") == "no")
        ]
        if not selected:
            return
        self._solver.clear_stop()
        self._solver_v2.clear_stop()

        def _mark_done(task: Dict[str, Any]) -> None:
            task["status"] = "done"
            task["statusText"] = "已完成"
            self._selected.discard(task["id"])
            self.stateChanged.emit()

        async def _dispatch():
            v2_tasks = [t for t in selected if t.get("engine") == "course-v2"]
            v3_tasks = [t for t in selected if t.get("engine") != "course-v2"]
            if v3_tasks:
                await self._solver.process_selected_tasks(self._session.page, v3_tasks, on_done=_mark_done)
            if v2_tasks:
                await self._solver_v2.process_selected_tasks(self._session.page, v2_tasks, on_done=_mark_done)
            if not self._solver.stop_event.is_set() and v3_tasks:
                try:
                    page = self._session.page
                    first_dir_url = next((t.get("dirUrl") for t in v3_tasks if t.get("dirUrl")), "")
                    if first_dir_url and await page.locator('[class*="unitTabScrollContainer"]').count() == 0:
                        await page.goto(first_dir_url, wait_until="domcontentloaded", timeout=25000)
                        await page.wait_for_selector('[class*="unitTabScrollContainer"]', timeout=12000)
                    self._status = "正在同步目录状态"
                    self.stateChanged.emit()
                    await self._do_scan_units()
                except Exception as exc:
                    self._log(f"自动复扫目录失败（可手动点击「扫描全部单元」刷新状态）: {exc}", "warning")

        self._submit(self._run_guarded("正在处理任务", _dispatch))

    @Slot()
    def solveCurrentPage(self) -> None:
        if self._busy or not self._ready:
            return
        self._solver.clear_stop()
        self._solver_v2.clear_stop()

        async def _dispatch_cur():
            if is_course_v2_url(self._session.page.url or ""):
                await self._solver_v2.solve_current_page(self._session.page, visible_only=True)
            else:
                await self._solver.solve_current_page(self._session.page, visible_only=True)

        self._submit(self._run_guarded("正在处理当前页", _dispatch_cur))

    @Slot()
    def testApi(self) -> None:
        if self._api_testing:
            return
        self._submit(self._do_test_api())

    async def _do_test_api(self) -> None:
        self._api_testing = True
        self._api_status = "检测中…"
        self.stateChanged.emit()
        ok, text = await self._llm.ping()
        self._api_testing = False
        self._api_ok = ok
        self._api_fail = not ok
        self._api_status = text
        self._log(f"模型接口检测：{text}", "success" if ok else "warning")
        self.stateChanged.emit()

    @Slot()
    def stop(self) -> None:
        self._solver.request_stop()
        self._solver_v2.request_stop()
        self._log("已请求停止当前任务", "warning")

    async def _run_guarded(self, status_text: str, coro_fn) -> None:
        self._busy = True
        self._error = ""
        self._status = status_text
        self.stateChanged.emit()
        try:
            await coro_fn()
            self._status = "就绪"
        except Exception as exc:
            self._status = "需要检查"
            self._error = str(exc)[:200]
            self._log(f"执行异常: {exc}", "error")
        finally:
            self._busy = False
            self.stateChanged.emit()

    @Slot()
    def shutdown(self) -> None:
        self._solver.request_stop()
        self._solver_v2.request_stop()
        try:
            fut = asyncio.run_coroutine_threadsafe(self._session.close(), self._loop)
            fut.result(timeout=4.0)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
