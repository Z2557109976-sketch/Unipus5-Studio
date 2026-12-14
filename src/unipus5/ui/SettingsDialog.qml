import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: dlg
    title: "Unipus5-Studio 设置"
    width: 640; height: 740
    minimumWidth: 520; minimumHeight: 520
    flags: Qt.Window | Qt.FramelessWindowHint
    color: "transparent"
    palette.window: Theme.surface
    palette.windowText: Theme.ink

    property bool showAdvanced: false
    property string browserChoice: String(dlg.cfg.browser || "msedge")
    property string skipChoice: String(dlg.cfg.skip_record_mode || "off")
    property int accuracyChoice: Number(dlg.cfg.target_accuracy || 100)
    readonly property var cfg: typeof studio !== "undefined" && studio && studio.state ? (studio.state.config || {}) : ({})

    function chromeIconUrl(kind, hex) {
        var body = ""
        if (kind === "min") {
            body = "<line x1='5' y1='12' x2='19' y2='12'/>"
        } else if (kind === "max") {
            body = "<rect x='5' y='5' width='14' height='14' rx='1.5'/>"
        } else if (kind === "restore") {
            body = "<rect x='4' y='8' width='12' height='12' rx='1.5'/><path d='M8 8V5.5A1.5 1.5 0 0 1 9.5 4H18.5A1.5 1.5 0 0 1 20 5.5V14.5A1.5 1.5 0 0 1 18.5 16H16'/>"
        } else if (kind === "close") {
            body = "<line x1='18' y1='6' x2='6' y2='18'/><line x1='6' y1='6' x2='18' y2='18'/>"
        }
        var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
        return "data:image/svg+xml;base64," + Qt.btoa(svg)
    }

    onVisibleChanged: {
        if (visible) {
            var sw = dlg.screen ? dlg.screen.desktopAvailableWidth : 1440
            var sh = dlg.screen ? dlg.screen.desktopAvailableHeight : 900
            dlg.x = Math.max(0, Math.round((sw - dlg.width) / 2))
            dlg.y = Math.max(0, Math.round((sh - dlg.height) / 2))
            browserChoice = String(dlg.cfg.browser || "msedge")
            skipChoice = String(dlg.cfg.skip_record_mode || "off")
            accuracyChoice = Number(dlg.cfg.target_accuracy || 100)
            pwdField.revealed = false
            keyField.revealed = false
            sttKeyField.revealed = false
        }
    }

    // Group Header: bold section title, generous top spacing between groups
    component SectionTitle: Text {
        color: Theme.ink
        font.family: Theme.fontFamily
        font.pixelSize: 15
        font.weight: Font.DemiBold
        Layout.fillWidth: true
        Layout.bottomMargin: 4
    }

    // Subtle hairline divider between items inside a group
    component Hairline: Rectangle {
        Layout.fillWidth: true
        height: 1
        color: Theme.subtleLine
    }

    // Setting Row: name + optional description on the LEFT, control on the RIGHT, 1 setting per row
    component SettingRow: RowLayout {
        property string label: ""
        property string hint: ""
        default property alias control: rightSlot.data
        Layout.fillWidth: true
        Layout.topMargin: 6
        Layout.bottomMargin: 6
        spacing: 20

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text {
                text: label
                color: Theme.ink
                font.family: Theme.fontFamily
                font.pixelSize: 13
                font.weight: Font.Medium
                Layout.fillWidth: true
            }
            Text {
                visible: hint !== ""
                text: hint
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
        }
        RowLayout {
            id: rightSlot
            spacing: 8
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
        }
    }

    // Form Field: label on TOP, full-width input area BELOW
    component FormField: ColumnLayout {
        property string label: ""
        property string hint: ""
        default property alias field: inputSlot.data
        Layout.fillWidth: true
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                text: label
                color: Theme.ink
                font.family: Theme.fontFamily
                font.pixelSize: 13
                font.weight: Font.Medium
            }
            Text {
                visible: hint !== ""
                text: hint
                color: Theme.muted
                font.family: Theme.fontFamily
                font.pixelSize: 11
                Layout.fillWidth: true
            }
        }
        ColumnLayout {
            id: inputSlot
            Layout.fillWidth: true
            spacing: 0
        }
    }

    component InputBox: TextField {
        Layout.fillWidth: true
        implicitHeight: 38
        leftPadding: 12; rightPadding: 12
        placeholderTextColor: Theme.muted
        color: Theme.ink
        font.family: Theme.fontFamily
        font.pixelSize: 13
        background: Rectangle {
            radius: 7
            color: Theme.surface
            border.width: parent.activeFocus ? 1.5 : 1
            border.color: parent.activeFocus ? Theme.accent : Theme.line
            Behavior on border.color { ColorAnimation { duration: 100 } }
        }
    }

    component SecretInputBox: TextField {
        id: secField
        property bool revealed: false
        function eyeSvg(open, hex) {
            var body = open
                ? "<path d='M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z'/><circle cx='12' cy='12' r='3'/>"
                : "<path d='M9.88 9.88a3 3 0 1 0 4.24 4.24'/><path d='M10.73 5.08A10.43 10.43 0 0 1 12 5c6.5 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68'/><path d='M6.61 6.61A13.52 13.52 0 0 0 2 12s3.5 7 10 7a9.74 9.74 0 0 0 5.39-1.61'/><line x1='2' y1='2' x2='22' y2='22'/>"
            var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
            return "data:image/svg+xml;base64," + Qt.btoa(svg)
        }
        Layout.fillWidth: true
        implicitHeight: 38
        leftPadding: 12; rightPadding: 40
        echoMode: revealed ? TextInput.Normal : TextInput.Password
        placeholderTextColor: Theme.muted
        color: Theme.ink
        font.family: Theme.fontFamily
        font.pixelSize: 13
        background: Rectangle {
            radius: 7
            color: Theme.surface
            border.width: parent.activeFocus ? 1.5 : 1
            border.color: parent.activeFocus ? Theme.accent : Theme.line
            Behavior on border.color { ColorAnimation { duration: 100 } }
        }
        Button {
            id: eyeBtn
            anchors.right: parent.right; anchors.rightMargin: 6
            anchors.verticalCenter: parent.verticalCenter
            width: 28; height: 28; padding: 0; hoverEnabled: true
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            onClicked: secField.revealed = !secField.revealed
            ToolTip.visible: hovered; ToolTip.delay: 400
            ToolTip.text: secField.revealed ? "隐藏" : "显示"
            background: Rectangle { radius: 5; color: eyeBtn.hovered ? Theme.hover : "transparent" }
            contentItem: Item {
                Image {
                    anchors.centerIn: parent
                    width: 16; height: 16
                    sourceSize: Qt.size(32, 32)
                    source: secField.eyeSvg(secField.revealed, String(eyeBtn.hovered ? Theme.ink : Theme.muted))
                    smooth: true
                }
            }
        }
    }

    component SegmentedPill: Rectangle {
        property var items: []
        property string currentKey: ""
        signal picked(string key)
        implicitHeight: 32
        implicitWidth: Math.max(180, items.length * 74)
        radius: 7
        color: Theme.raised
        border.color: Theme.line
        border.width: 1

        RowLayout {
            anchors.fill: parent; anchors.margins: 3; spacing: 3
            Repeater {
                model: items
                Button {
                    required property var modelData
                    readonly property bool active: currentKey === modelData.key
                    Layout.fillWidth: true; Layout.fillHeight: true; padding: 0; hoverEnabled: true
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    onClicked: picked(modelData.key)
                    background: Rectangle {
                        radius: 5
                        color: active ? Theme.surface : parent.hovered ? Theme.hover : "transparent"
                        border.width: active ? 1 : 0
                        border.color: Theme.line
                    }
                    contentItem: Text {
                        text: modelData.label
                        color: active ? Theme.accent : Theme.secondary
                        font.family: Theme.fontFamily; font.pixelSize: 12
                        font.weight: active ? Font.DemiBold : Font.Normal
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
    }

    component DangerButton: Button {
        id: db
        implicitHeight: 32
        leftPadding: 14; rightPadding: 14
        hoverEnabled: true
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 6
            color: db.down || db.hovered ? Theme.error : "transparent"
            border.width: 1
            border.color: Theme.error
            Behavior on color { ColorAnimation { duration: 110 } }
        }
        contentItem: Text {
            text: db.text
            color: db.down || db.hovered ? "white" : Theme.error
            font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        }
    }

    // Root Shell Container (matching Main.qml Win11 Frameless Integrated Chrome)
    Rectangle {
        id: dlgShell
        anchors.fill: parent
        radius: dlg.visibility === Window.Maximized ? 0 : 10
        color: Theme.shell
        border.color: Theme.line
        border.width: dlg.visibility === Window.Maximized ? 0 : 1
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
                    onActiveChanged: if (active) dlg.startSystemMove()
                }
                TapHandler {
                    onDoubleTapped: {
                        if (dlg.visibility === Window.Maximized) dlg.showNormal()
                        else dlg.showMaximized()
                    }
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
                            text: "Unipus5-Studio 设置"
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
                            onClicked: dlg.showMinimized()
                            background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: dlg.chromeIconUrl("min", String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 12; height: 12; fillMode: Image.PreserveAspectFit
                            }
                        }
                        Button {
                            implicitWidth: 36; implicitHeight: 30
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: {
                                if (dlg.visibility === Window.Maximized) dlg.showNormal()
                                else dlg.showMaximized()
                            }
                            background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: dlg.chromeIconUrl(dlg.visibility === Window.Maximized ? "restore" : "max", String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 11; height: 11; fillMode: Image.PreserveAspectFit
                            }
                        }
                        Button {
                            implicitWidth: 36; implicitHeight: 30
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: dlg.close()
                            background: Rectangle { radius: 6; color: parent.hovered ? "#E81123" : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: dlg.chromeIconUrl("close", parent.hovered ? "#FFFFFF" : String(Theme.secondary))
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

                    // Top Page Header (flat, no outer box)
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.topMargin: 20; Layout.bottomMargin: 14
                        spacing: 4
                        Text { text: "设置"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 22; font.weight: Font.DemiBold }
                        Text { text: "外观设置即时生效，表单项点击底部「保存设置」后生效"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12 }
                    }

        Hairline {}

        // Scrollable Flat Settings Canvas (NO outer card border)
        ScrollView {
            id: sc
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                width: sc.availableWidth
                spacing: 0

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 32; Layout.rightMargin: 32
                    Layout.topMargin: 22; Layout.bottomMargin: 28
                    spacing: 28  // Generous whitespace BETWEEN groups

                    // ── Group 1: 外观与偏好 (Left name, Right control, 1 per row) ──
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4  // Tight spacing WITHIN group

                        SectionTitle { text: "外观与偏好" }

                        SettingRow {
                            label: "外观主题"
                            hint: "切换浅色、深色或跟随 Windows 11 系统主题"
                            SegmentedPill {
                                items: [
                                    { key: "light", label: "浅色" },
                                    { key: "dark", label: "深色" },
                                    { key: "system", label: "跟随系统" }
                                ]
                                currentKey: Theme.mode
                                onPicked: function(k) {
                                    if (typeof studio !== "undefined" && studio) studio.setThemeMode(k)
                                }
                            }
                        }

                        Hairline {}

                        SettingRow {
                            label: "浏览器启动静音"
                            hint: "受控浏览器默认静音，不影响虚拟麦克风朗读与录音"
                            Switch {
                                id: muteCheck
                                checked: dlg.cfg.mute_browser !== false
                                Layout.preferredWidth: 42; Layout.preferredHeight: 22
                                implicitWidth: 42; implicitHeight: 22
                                padding: 0; hoverEnabled: true
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                indicator: Rectangle {
                                    anchors.fill: parent; radius: 11
                                    color: muteCheck.checked ? Theme.accentFill : Theme.surface
                                    border.width: muteCheck.checked ? 0 : 1.5
                                    border.color: muteCheck.hovered ? Theme.secondary : Theme.muted
                                    Behavior on color { ColorAnimation { duration: 140 } }
                                    Rectangle {
                                        width: muteCheck.down ? 16 : 14; height: 14; radius: 7
                                        anchors.verticalCenter: parent.verticalCenter
                                        x: muteCheck.checked ? (parent.width - width - 4) : 4
                                        color: muteCheck.checked ? "white" : Theme.secondary
                                        Behavior on x { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
                                        Behavior on width { NumberAnimation { duration: 100 } }
                                    }
                                }
                                contentItem: Item {}
                            }
                        }
                    }

                    // ── Group 2: U校园账号 (Form: label on TOP, full-width input BELOW) ──
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        SectionTitle { text: "U校园账号" }

                        FormField {
                            label: "账号 *"
                            InputBox { id: userField; text: String(dlg.cfg.username || ""); placeholderText: "手机号 / 邮箱 / 学号" }
                        }
                        FormField {
                            label: "密码 *"
                            SecretInputBox { id: pwdField; text: String(dlg.cfg.password || ""); placeholderText: "请输入登录密码" }
                        }
                    }

                    // ── Group 3: 大模型接口 (Form: label on TOP, full-width input BELOW) ──
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        SectionTitle { text: "大模型接口" }

                        SettingRow {
                            label: "服务商预设"
                            hint: "选预设自动填入地址和模型，只需粘贴 API Key"
                            SegmentedPill {
                                items: [
                                    { key: "zhipu", label: "智谱免费" },
                                    { key: "siliconflow", label: "硅基流动" },
                                    { key: "deepseek", label: "DeepSeek" },
                                    { key: "custom", label: "自定义" }
                                ]
                                currentKey: {
                                    var u = urlField.text.trim()
                                    if (u.indexOf("open.bigmodel.cn") >= 0) return "zhipu"
                                    if (u.indexOf("siliconflow.cn") >= 0) return "siliconflow"
                                    if (u.indexOf("deepseek.com") >= 0) return "deepseek"
                                    return "custom"
                                }
                                onPicked: function(k) {
                                    if (k === "zhipu") {
                                        urlField.text = "https://open.bigmodel.cn/api/paas/v4"
                                        modelField.text = "glm-4-flash"
                                    } else if (k === "siliconflow") {
                                        urlField.text = "https://api.siliconflow.cn/v1"
                                        modelField.text = "Qwen/Qwen2.5-7B-Instruct"
                                    } else if (k === "deepseek") {
                                        urlField.text = "https://api.deepseek.com"
                                        modelField.text = "deepseek-chat"
                                    }
                                }
                            }
                        }

                        FormField {
                            label: "API Key"
                            SecretInputBox { id: keyField; text: String(dlg.cfg.api_key || ""); placeholderText: "OpenAI 兼容接口密钥（sk-...）" }
                        }
                        FormField {
                            label: "API 地址"
                            InputBox { id: urlField; text: String(dlg.cfg.base_url || ""); placeholderText: "例如 https://api.deepseek.com/v1" }
                        }
                        FormField {
                            label: "模型名称"
                            InputBox { id: modelField; text: String(dlg.cfg.model || ""); placeholderText: "例如 deepseek-chat" }
                        }
                    }

                    // ── Group 4: 高级设置 (Collapsible) ──
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Button {
                            Layout.fillWidth: true; implicitHeight: 28; padding: 0; hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: dlg.showAdvanced = !dlg.showAdvanced
                            background: Rectangle { color: "transparent" }
                            contentItem: RowLayout {
                                Text { text: "高级设置"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                Text { text: dlg.showAdvanced ? "收起 ▴" : "展开（浏览器、录音策略、TTS 代理） ▾"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12 }
                            }
                        }

                        ColumnLayout {
                            visible: dlg.showAdvanced
                            Layout.fillWidth: true
                            spacing: 6

                            SettingRow {
                                label: "受控浏览器"
                                hint: "修改后需点击「重启浏览器」生效"
                                SegmentedPill {
                                    implicitWidth: 168
                                    items: [
                                        { key: "msedge", label: "Edge" },
                                        { key: "chrome", label: "Chrome" }
                                    ]
                                    currentKey: dlg.browserChoice
                                    onPicked: function(k) { dlg.browserChoice = k }
                                }
                            }

                            Hairline {}

                            SettingRow {
                                label: "录音跳过策略"
                                hint: "控制遇到跟读/录音题时是否自动跳过"
                                SegmentedPill {
                                    implicitWidth: 230
                                    items: [
                                        { key: "off", label: "不跳过" },
                                        { key: "follow_aloud", label: "仅跟读" },
                                        { key: "all", label: "全部跳过" }
                                    ]
                                    currentKey: dlg.skipChoice
                                    onPicked: function(k) { dlg.skipChoice = k }
                                }
                            }

                            Hairline {}

                            SettingRow {
                                label: "客观题控分上限"
                                hint: "低于 100% 时按比例随机错少量客观题，避免全满分"
                                SegmentedPill {
                                    implicitWidth: 236
                                    items: [
                                        { key: "100", label: "100%" },
                                        { key: "90", label: "90%" },
                                        { key: "85", label: "85%" },
                                        { key: "80", label: "80%" }
                                    ]
                                    currentKey: String(dlg.accuracyChoice)
                                    onPicked: function(k) { dlg.accuracyChoice = Number(k) }
                                }
                            }

                            Hairline {}

                            FormField {
                                Layout.topMargin: 6
                                label: "TTS 代理地址"
                                hint: "可选，Edge 语音合成直连缓慢时填写"
                                InputBox { id: proxyField; text: String(dlg.cfg.tts_proxy || ""); placeholderText: "例如 http://127.0.0.1:7890" }
                            }

                            Hairline {}

                            FormField {
                                Layout.topMargin: 6
                                label: "盲听语音转写 API 地址"
                                hint: "可选，如 https://api.siliconflow.cn/v1（本机装有 whisper 可留空）"
                                InputBox { id: sttUrlField; text: String(dlg.cfg.stt_base_url || ""); placeholderText: "可选，如 https://api.siliconflow.cn/v1（本机装有 whisper 可留空）" }
                            }

                            FormField {
                                Layout.topMargin: 4
                                label: "盲听语音转写 API Key"
                                hint: "可选，留空时自动尝试本机 Whisper 或主 Key"
                                SecretInputBox { id: sttKeyField; text: String(dlg.cfg.stt_api_key || ""); placeholderText: "可选，留空时自动尝试本机 Whisper 或主 Key" }
                            }

                            FormField {
                                Layout.topMargin: 4
                                label: "盲听语音转写模型"
                                hint: "支持 OpenAI 兼容 /audio/transcriptions 接口的模型名"
                                InputBox { id: sttModelField; text: String(dlg.cfg.stt_model || "FunAudioLLM/SenseVoiceSmall"); placeholderText: "例如 FunAudioLLM/SenseVoiceSmall 或 whisper-1" }
                            }
                        }
                    }

                    // ── Group 5: 危险与重置操作（删除/清空类操作单独隔离放置） ──
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 4
                        spacing: 4

                        Text {
                            text: "数据与重置"
                            color: Theme.error
                            font.family: Theme.fontFamily
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                            Layout.bottomMargin: 4
                        }

                        SettingRow {
                            label: "清除本地登录缓存"
                            hint: "删除已保存的 U校园 登录态，下次启动或重启浏览器需重新登录"
                            DangerButton {
                                text: "清除登录态"
                                onClicked: if (typeof studio !== "undefined" && studio) studio.clearAuthCache()
                            }
                        }

                        Hairline {}

                        SettingRow {
                            label: "恢复默认设置"
                            hint: "清空已保存的账号、API 密钥与偏好项并重置为初始状态"
                            DangerButton {
                                text: "重置设置"
                                onClicked: {
                                    if (typeof studio !== "undefined" && studio) studio.resetSettings()
                                    dlg.close()
                                }
                            }
                        }
                    }
                }
            }
        }

        Hairline {}

        // Bottom Sticky Action Bar
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.topMargin: 14; Layout.bottomMargin: 16
            spacing: 10
            Item { Layout.fillWidth: true }
            Button {
                text: "取消"; implicitHeight: 36; leftPadding: 18; rightPadding: 18; hoverEnabled: true
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                onClicked: dlg.close()
                background: Rectangle { radius: 7; color: parent.hovered ? Theme.hover : "transparent"; border.color: Theme.line; border.width: 1 }
                contentItem: Text { text: parent.text; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Button {
                text: "保存设置"; implicitHeight: 36; leftPadding: 22; rightPadding: 22; hoverEnabled: true
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                onClicked: {
                    if (typeof studio !== "undefined" && studio) {
                        studio.saveSettings({
                            "username": userField.text.trim(),
                            "password": pwdField.text,
                            "api_key": keyField.text.trim(),
                            "base_url": urlField.text.trim(),
                            "model": modelField.text.trim(),
                            "mute_browser": muteCheck.checked,
                            "browser": dlg.browserChoice || "msedge",
                            "tts_proxy": proxyField.text.trim(),
                            "skip_record_mode": dlg.skipChoice || "off",
                            "target_accuracy": Number(dlg.accuracyChoice || 100),
                            "stt_base_url": sttUrlField.text.trim(),
                            "stt_api_key": sttKeyField.text.trim(),
                            "stt_model": sttModelField.text.trim() || "FunAudioLLM/SenseVoiceSmall"
                        })
                    }
                    dlg.close()
                }
                background: Rectangle { radius: 7; color: parent.hovered ? Theme.accentPressed : Theme.accentFill }
                contentItem: Text { text: parent.text; color: "white"; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
        }
                }
            }
        }

        // Native Edge Resize Handles (when not maximized)
        MouseArea {
            z: 100; visible: dlg.visibility !== Window.Maximized
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
            width: 5; cursorShape: Qt.SizeHorCursor
            onPressed: dlg.startSystemResize(Qt.LeftEdge)
        }
        MouseArea {
            z: 100; visible: dlg.visibility !== Window.Maximized
            anchors { right: parent.right; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
            width: 5; cursorShape: Qt.SizeHorCursor
            onPressed: dlg.startSystemResize(Qt.RightEdge)
        }
        MouseArea {
            z: 100; visible: dlg.visibility !== Window.Maximized
            anchors { top: parent.top; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
            height: 5; cursorShape: Qt.SizeVerCursor
            onPressed: dlg.startSystemResize(Qt.TopEdge)
        }
        MouseArea {
            z: 100; visible: dlg.visibility !== Window.Maximized
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
            height: 5; cursorShape: Qt.SizeVerCursor
            onPressed: dlg.startSystemResize(Qt.BottomEdge)
        }
    }
}
