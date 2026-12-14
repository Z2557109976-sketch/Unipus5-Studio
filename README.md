# Unipus5-Studio

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6%20%2F%20QML-41CD52?logo=qt&logoColor=white)
![Playwright](https://img.shields.io/badge/Engine-Playwright%20Async-2EAD33)
![License](https://img.shields.io/badge/License-MIT-blue)
[![Releases](https://img.shields.io/github/v/release/Z2557109976-sketch/Unipus5-Studio?label=Download)](https://github.com/Z2557109976-sketch/Unipus5-Studio/releases)

一款专为 **U校园 5.0（`ucloud.unipus.cn`）** 打造的 Windows 桌面端自动化辅助工作台。  
基于 **Playwright（原生异步）+ OpenAI SDK + edge-tts + PySide6 / QML** 构建，旨在帮大家把时间花在刀刃上，减少网页端机械重复的点击与交互操作，提供流畅的辅助学习与自动化测试体验。

> **免配置开箱即用**：已打包为独立的 Windows `.exe` 程序，**无需安装 Python 环境，也无需折腾任何第三方虚拟声卡驱动**，解压即用。

> **测试说明与维护承诺**：目前本项目仅在《大学英语视听说》教材下完成了完整测试，非常欢迎大家使用自己的教材进行测试并通过 Issues 反馈适配问题。**本项目承诺持续维护至少四年**，长期跟进 U校园 5.0 的更新与修复。

---

## 界面预览

| 深色模式主界面 | 浅色模式主界面 |
| :---: | :---: |
| ![深色模式主界面](assets/screenshot-main-dark.png) | ![浅色模式主界面](assets/screenshot-main-light.png) |

<details>
<summary>点击查看启动登录窗口与「新手必看」引导弹窗预览</summary>

| 启动登录窗口 | 「新手必看」引导弹窗 |
| :---: | :---: |
| ![启动登录窗口](assets/screenshot-login.png) | ![新手必看引导弹窗](assets/screenshot-guide.png) |

</details>

---

## 核心特性

- **开箱即用，免装虚拟声卡**：很多同类工具需要额外安装 VB-Cable 等虚拟声卡驱动，配置极其繁琐。本项目通过底层脚本注入（`add_init_script`），直接在浏览器内部接管音频流并跨 iframe 生效，配合 `edge-tts` 语音合成，直接搞定口语跟读、朗读与视频配音，零驱动折腾。
- **浏览器独立静音，挂机不打扰**：内置受控浏览器进程静音开关。开启后，自动化窗口在后台安静运行，完全不影响你同时在电脑上听歌、刷剧或打游戏。
- **全题型 AI 辅助与并发加速**：
  - 接入任意兼容 OpenAI 格式的大模型接口，自动解析单选、多选、填空、阅读理解、简答及讨论区交互。
  - 底层采用全异步架构（`asyncio`），支持教材封面并发缓存、配音音频预合成与多任务并行处理，界面全程流畅不卡顿。
- **极简桌面体验**：采用 Win11 现代视觉风格与无边框圆角设计，支持浅色 / 深色 / 跟随系统主题实时切换。登录后自动同步「我的教材」并支持一键扫描课程目录。

---

## 快速上手

### 方式一：直接下载打包版（推荐，仅限 Windows）

1. 前往本仓库右侧的 **[Releases](https://github.com/Z2557109976-sketch/Unipus5-Studio/releases)** 页面，下载最新的 `Unipus5-Studio-vX.Y.Z-win64.zip`。
2. **完整解压**压缩包（请确保 `Unipus5-Studio.exe` 与同级的 `_internal` 文件夹在同一目录下，不要单独拖出 exe）。
3. 双击运行 `Unipus5-Studio.exe`，输入 U校园 5.0 账号密码登录，软件会自动唤醒受控浏览器并进入主工作区。
4. 点击界面左侧的 **「设置」**，填入你自己的大模型 `Base URL`、`API Key` 与模型名称即可开始使用。

### 方式二：从源码运行与自行打包

如果你想查看源码或进行二次开发，可以按以下步骤在本地运行：

```powershell
# 1. 创建并激活虚拟环境
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 安装 Playwright 浏览器内核
.\.venv\Scripts\python.exe -m playwright install chromium

# 3. 启动程序
.\.venv\Scripts\python.exe app.py
```

如需自行打包为独立的 Windows 可执行程序，直接运行内置打包脚本即可：

```powershell
.\.venv\Scripts\python.exe build_exe.py
```

---

## 隐私安全与免责声明

- **数据纯本地存储**：你的账号密码、大模型 API Key 均保存在本地的 `config.json` 中，浏览器登录态与缓存保存在本地 `.cache/` 目录下。本项目没有任何后端服务器，绝不会收集或上传你的任何个人数据（AI 请求仅直接发送至你自行配置的大模型服务商）。
- **合规与免责声明**：
  - 本项目仅作为 Playwright 异步浏览器自动化与 PySide6 桌面端开发的开源技术交流项目，供学习与辅助测试使用。
  - 请严格遵守所在院校的规章制度与平台使用规范，切勿将本工具用于任何违反校纪校规或学术诚信的行为。
  - 因使用本软件而产生的任何后果均由使用者本人承担，开发者不承担任何直接或间接责任。

## License

本项目基于 [MIT License](LICENSE) 开源。如果觉得这个小工具对你有帮助，欢迎点个 Star 支持一下！
