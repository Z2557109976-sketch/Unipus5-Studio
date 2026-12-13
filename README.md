# Unipus5-Studio

面向 **U校园 5.0（`ucloud.unipus.cn/portal` / `course-v3`）** 设计的桌面工作台。  
基于 **Playwright（原生异步 WebSocket）+ asyncio + OpenAI SDK + edge-tts + PySide6 / QML** 构建，采用 MIT 协议开源。

## 核心特点

- **极简启动与登录体验**：内置无边框圆角启动登录窗口，填写 U校园 5.0 账号密码后自动进入主工作区并唤醒受控浏览器；支持账号与密码可视化切换。
- **异步驱动与并发提速**：基于原生 `asyncio` + Playwright 自动等待，支持教材封面并发缓存、视频配音 TTS 并发预合成、多讨论框 AI 并发生成。
- **内置虚拟麦克风注入**：通过 `context.add_init_script()` 自动注入跨 iframe 虚拟麦克风，兼容口语录音、朗读与视频配音等多种交互题型。
- **U校园 5.0 全流程支持**：登录后自动读取「我的教材」并支持一键扫描课程目录，涵盖选择、填空、简答、附件上传、讨论区发帖、音视频学习、视频配音与口语作答。
- **Win11 + Antigravity 视觉风格**：支持浅色 / 深色 / 跟随系统主题实时切换，支持受控浏览器静音。

## 使用方式

### 方式一：直接下载打包版（Windows）

1. 前往本仓库右侧 **Releases** 页面下载最新的 `Unipus5-Studio-vX.Y.Z-win64.zip`。
2. 解压完整目录（保留 `Unipus5-Studio.exe` 及同级 `_internal` 文件夹），双击运行 `Unipus5-Studio.exe`。
3. 首次使用请在软件右上角或左侧进入「设置」，配置兼容 OpenAI 接口的 `Base URL`、`API Key` 与模型名称。

### 方式二：从源码运行与打包

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe app.py
```

如需自行打包为 Windows 可执行程序，可运行：

```powershell
.\.venv\Scripts\python.exe build_exe.py
```

## 隐私与免责声明

- **本地隐私保护**：账号密码、模型 API Key 均保存在本地 `config.json`，浏览器登录态与封面缓存保存在本地 `.cache/`，不会上传至任何第三方服务器（模型接口请求仅发往你自行配置的 API 服务商）。
- **免责声明**：本项目仅用于学习交流与自动化技术研究，请遵守所在学校及平台的相关规定，勿用于任何违规用途。

## License

[MIT License](LICENSE)
