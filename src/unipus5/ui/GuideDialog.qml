import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: guide
    title: "新手必看 · 快速上手指南"
    width: 600; height: 610
    minimumWidth: 500; minimumHeight: 480
    flags: Qt.Window | Qt.FramelessWindowHint
    color: "transparent"
    palette.window: Theme.surface
    palette.windowText: Theme.ink

    signal openSettingsRequested()

    readonly property var cfg: typeof studio !== "undefined" && studio && studio.state ? (studio.state.config || {}) : ({})

    function chromeIconUrl(kind, hex) {
        var body = ""
        if (kind === "min") {
            body = "<line x1='5' y1='12' x2='19' y2='12'/>"
        } else if (kind === "close") {
            body = "<line x1='18' y1='6' x2='6' y2='18'/><line x1='6' y1='6' x2='18' y2='18'/>"
        }
        var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
        return "data:image/svg+xml;base64," + Qt.btoa(svg)
    }

    onVisibleChanged: {
        if (visible) {
            var sw = guide.screen ? guide.screen.desktopAvailableWidth : 1440
            var sh = guide.screen ? guide.screen.desktopAvailableHeight : 900
            guide.x = Math.max(0, Math.round((sw - guide.width) / 2))
            guide.y = Math.max(0, Math.round((sh - guide.height) / 2))
        }
    }

    component GuideCard: Rectangle {
        default property alias body: innerCol.data
        Layout.fillWidth: true
        implicitHeight: innerCol.implicitHeight + 28
        radius: 10
        color: Theme.surface
        border.color: Theme.line; border.width: 1

        ColumnLayout {
            id: innerCol
            anchors { fill: parent; margins: 14 }
            spacing: 8
        }
    }

    // Root Shell Container (Win11 Fluent v2.0 Frameless Integrated Chrome)
    Rectangle {
        id: guideShell
        anchors.fill: parent
        radius: 10
        color: Theme.shell
        border.color: Theme.line; border.width: 1
        clip: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // Top Integrated Title Bar (48px)
            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 48
                Layout.minimumHeight: 48
                Layout.maximumHeight: 48

                DragHandler {
                    target: null
                    onActiveChanged: if (active) guide.startSystemMove()
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 18; anchors.rightMargin: 10
                    spacing: 10

                    RowLayout {
                        spacing: 9
                        Layout.alignment: Qt.AlignVCenter
                        Image {
                            source: "app_icon.png"
                            Layout.preferredWidth: 18; Layout.preferredHeight: 18
                            fillMode: Image.PreserveAspectFit
                            smooth: true; mipmap: true
                        }
                        Text {
                            text: "新手必看 · 快速上手指南"
                            color: Theme.ink
                            font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold
                        }
                    }

                    Item { Layout.fillWidth: true }

                    RowLayout {
                        spacing: 2
                        Layout.alignment: Qt.AlignVCenter
                        Button {
                            implicitWidth: 36; implicitHeight: 30
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: guide.showMinimized()
                            background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: guide.chromeIconUrl("min", String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 12; height: 12; fillMode: Image.PreserveAspectFit
                            }
                        }
                        Button {
                            implicitWidth: 36; implicitHeight: 30
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: guide.close()
                            background: Rectangle { radius: 6; color: parent.hovered ? "#E81123" : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: guide.chromeIconUrl("close", parent.hovered ? "#FFFFFF" : String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 12; height: 12; fillMode: Image.PreserveAspectFit
                            }
                        }
                    }
                }
            }

            // Inset Rounded Content Sheet
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.bottomMargin: 12
                radius: 10
                color: Theme.canvas
                border.color: Theme.line; border.width: 1
                clip: true

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0

                    ScrollView {
                        id: gScroll
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        contentWidth: availableWidth
                        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                        ColumnLayout {
                            width: gScroll.availableWidth
                            spacing: 0

                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.leftMargin: 24; Layout.rightMargin: 24
                                Layout.topMargin: 20; Layout.bottomMargin: 20
                                spacing: 14

                                // Welcome Header
                                ColumnLayout {
                                    Layout.fillWidth: true; spacing: 4
                                    Text {
                                        text: "欢迎使用 Unipus5-Studio v2.0"
                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 20; font.weight: Font.DemiBold
                                    }
                                    Text {
                                        text: "免装虚拟声卡 · 独立静音挂机 · 数据纯本地存储"
                                        color: Theme.accent; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium
                                    }
                                }

                                // Section 1: 3 步快速上手
                                GuideCard {
                                    Text {
                                        text: "① 3 步快速上手"
                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold
                                    }
                                    Text {
                                        Layout.fillWidth: true; wrapMode: Text.Wrap
                                        text: "1. 在下方选一个免费 AI 平台注册并复制 API Key，点击「一键填入地址和模型」后粘贴保存。\n2. 在「总览」页面点击你的教材卡片「进入并扫描」，自动读取全部单元与任务。\n3. 进入「课程任务」勾选未完成任务，点击右下角「开始处理」即可全自动运行。"
                                        color: Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12; lineHeight: 1.5
                                    }
                                }

                                // Section 2: 免费 AI 接口推荐（国内直连）
                                GuideCard {
                                    Text {
                                        text: "② 免费 AI 接口推荐（国内直连，零成本）"
                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold
                                    }

                                    // Zhipu BigModel
                                    Rectangle {
                                        Layout.fillWidth: true
                                        implicitHeight: zCol.implicitHeight + 20
                                        radius: 8; color: Theme.raised; border.color: Theme.subtleLine; border.width: 1
                                        ColumnLayout {
                                            id: zCol
                                            anchors { fill: parent; margins: 10 }
                                            spacing: 8
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Text { text: "智谱 BigModel（最推荐 · glm-4-flash 长期免费）"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                            }
                                            Text {
                                                Layout.fillWidth: true; wrapMode: Text.Wrap
                                                text: "注册即可创建 API Key，无需充值即可完成客观题、简答题与讨论区发帖。"
                                                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
                                            }
                                            RowLayout {
                                                spacing: 8
                                                Button {
                                                    text: "打开官网注册 ↗"; implicitHeight: 28; leftPadding: 12; rightPadding: 12; hoverEnabled: true
                                                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                                                    onClicked: Qt.openUrlExternally("https://open.bigmodel.cn/")
                                                    background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : Theme.surface; border.color: Theme.line; border.width: 1 }
                                                    contentItem: Text { text: parent.text; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                }
                                                Button {
                                                    text: "一键填入地址和模型"; implicitHeight: 28; leftPadding: 12; rightPadding: 12; hoverEnabled: true
                                                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                                                    onClicked: {
                                                        if (typeof studio !== "undefined" && studio) {
                                                            studio.applyAiPreset("https://open.bigmodel.cn/api/paas/v4", "glm-4-flash")
                                                        }
                                                        guide.close()
                                                        guide.openSettingsRequested()
                                                    }
                                                    background: Rectangle { radius: 6; color: parent.hovered ? Theme.accentPressed : Theme.accentFill }
                                                    contentItem: Text { text: parent.text; color: "white"; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                }
                                            }
                                        }
                                    }

                                    // SiliconFlow
                                    Rectangle {
                                        Layout.fillWidth: true
                                        implicitHeight: sCol.implicitHeight + 20
                                        radius: 8; color: Theme.raised; border.color: Theme.subtleLine; border.width: 1
                                        ColumnLayout {
                                            id: sCol
                                            anchors { fill: parent; margins: 10 }
                                            spacing: 8
                                            Text { text: "硅基流动 SiliconFlow（答题 + 听力语音转写一站式）"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                            Text {
                                                Layout.fillWidth: true; wrapMode: Text.Wrap
                                                text: "提供免费模型 Qwen/Qwen2.5-7B-Instruct，且同一个 Key 可复用至听力语音转写（SenseVoiceSmall）。"
                                                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
                                            }
                                            RowLayout {
                                                spacing: 8
                                                Button {
                                                    text: "打开官网注册 ↗"; implicitHeight: 28; leftPadding: 12; rightPadding: 12; hoverEnabled: true
                                                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                                                    onClicked: Qt.openUrlExternally("https://cloud.siliconflow.cn/")
                                                    background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : Theme.surface; border.color: Theme.line; border.width: 1 }
                                                    contentItem: Text { text: parent.text; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                }
                                                Button {
                                                    text: "一键填入地址和模型"; implicitHeight: 28; leftPadding: 12; rightPadding: 12; hoverEnabled: true
                                                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                                                    onClicked: {
                                                        if (typeof studio !== "undefined" && studio) {
                                                            studio.applyAiPreset("https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct")
                                                        }
                                                        guide.close()
                                                        guide.openSettingsRequested()
                                                    }
                                                    background: Rectangle { radius: 6; color: parent.hovered ? Theme.accentPressed : Theme.accentFill }
                                                    contentItem: Text { text: parent.text; color: "white"; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                }
                                            }
                                        }
                                    }
                                }

                                // Section 3: 隐私与免责声明
                                GuideCard {
                                    Text {
                                        text: "③ 隐私与免责声明"
                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold
                                    }
                                    Text {
                                        Layout.fillWidth: true; wrapMode: Text.Wrap
                                        text: "• 本地隐私保护：账号密码与 API Key 均仅保存在本地 config.json，浏览器会话保存在本地 .cache/，无任何后端服务器。\n• 合规声明：本项目基于 MIT 协议开源，仅用于 Playwright 自动化与桌面端技术学习交流，请遵守所在院校及平台规范。"
                                        color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; lineHeight: 1.5
                                    }
                                }
                            }
                        }
                    }

                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.subtleLine }

                    // Bottom Sticky Bar
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 24; Layout.rightMargin: 24; Layout.topMargin: 12; Layout.bottomMargin: 14
                        spacing: 10

                        Button {
                            id: noAutoBtn
                            implicitHeight: 30; leftPadding: 4; rightPadding: 8; hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: {
                                if (typeof studio !== "undefined" && studio) {
                                    studio.setHideGuide(!guide.cfg.hide_guide)
                                }
                            }
                            background: Rectangle { radius: 6; color: noAutoBtn.hovered ? Theme.hover : "transparent" }
                            contentItem: RowLayout {
                                spacing: 8
                                Rectangle {
                                    width: 16; height: 16; radius: 4
                                    color: guide.cfg.hide_guide ? Theme.accentFill : "transparent"
                                    border.width: 1.5; border.color: guide.cfg.hide_guide ? Theme.accentFill : Theme.muted
                                    Text { anchors.centerIn: parent; visible: !!guide.cfg.hide_guide; text: "✓"; color: "white"; font.pixelSize: 10; font.weight: Font.Bold }
                                }
                                Text { text: "下次不再自动弹出"; color: Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12 }
                            }
                        }

                        Item { Layout.fillWidth: true }

                        Button {
                            text: "去设置"; implicitHeight: 34; leftPadding: 16; rightPadding: 16; hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: { guide.close(); guide.openSettingsRequested() }
                            background: Rectangle { radius: 7; color: parent.hovered ? Theme.hover : "transparent"; border.color: Theme.line; border.width: 1 }
                            contentItem: Text { text: parent.text; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }

                        Button {
                            text: "我知道了"; implicitHeight: 34; leftPadding: 20; rightPadding: 20; hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: guide.close()
                            background: Rectangle { radius: 7; color: parent.hovered ? Theme.accentPressed : Theme.accentFill }
                            contentItem: Text { text: parent.text; color: "white"; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        }
                    }
                }
            }
        }
    }
}
