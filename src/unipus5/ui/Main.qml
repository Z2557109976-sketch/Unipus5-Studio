import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1220; height: 820
    minimumWidth: 960; minimumHeight: 640
    visible: false
    title: "Unipus5-Studio"
    color: Theme.canvas
    palette.window: Theme.surface
    palette.windowText: Theme.ink
    palette.base: Theme.canvas
    palette.text: Theme.ink
    palette.highlight: Theme.accentFill
    palette.highlightedText: "white"

    function centerWindow(w, h) {
        var sw = win.screen ? win.screen.desktopAvailableWidth : 1440
        var sh = win.screen ? win.screen.desktopAvailableHeight : 900
        win.x = Math.max(0, Math.round((sw - w) / 2))
        win.y = Math.max(0, Math.round((sh - h) / 2))
    }
    Component.onCompleted: centerWindow(1220, 820)

    property int page: 0  // 0: 我的教材, 1: 课程目录任务, 2: 运行日志
    property bool revealAccount: false
    function eyeIconUrl(open, hex) {
        var body = open
            ? "<path d='M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z'/><circle cx='12' cy='12' r='3'/>"
            : "<path d='M9.88 9.88a3 3 0 1 0 4.24 4.24'/><path d='M10.73 5.08A10.43 10.43 0 0 1 12 5c6.5 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68'/><path d='M6.61 6.61A13.52 13.52 0 0 0 2 12s3.5 7 10 7a9.74 9.74 0 0 0 5.39-1.61'/><line x1='2' y1='2' x2='22' y2='22'/>"
        var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
        return "data:image/svg+xml;base64," + Qt.btoa(svg)
    }
    readonly property var st: typeof studio !== "undefined" && studio ? studio.state : ({
        entered: false, ready: false, busy: false, status: "初始化", error: "",
        apiConfigured: false, apiTesting: false, apiStatus: "未配置", apiOk: false, apiFail: false,
        account: "未配置账号", model: "未配置",
        textbooks: [], units: [], activeUnit: "all", activeFilter: "all",
        excludeUngraded: false,
        counts: { all: 0, pending: 0, required: 0, done: 0 },
        totalTasks: 0, selectedCount: 0, tasks: [], logs: [], config: {}
    })
    readonly property bool isEntered: !!st.entered
    onIsEnteredChanged: {
        if (isEntered) {
            win.centerWindow(1220, 820)
            win.show()
            win.raise()
            win.requestActivate()
            loginWin.hide()
        }
    }
    readonly property real completionRate: st.counts && st.counts.all > 0 ? st.counts.done / st.counts.all : 0

    Binding {
        when: typeof studio !== "undefined" && studio !== null
        target: Theme; property: "dark"
        value: typeof studio !== "undefined" && studio ? studio.dark : false
    }
    Binding {
        when: typeof studio !== "undefined" && studio !== null
        target: Theme; property: "mode"
        value: typeof studio !== "undefined" && studio ? studio.themeMode : "system"
    }

    SettingsDialog { id: settingsDlg; visible: false }

    component FluentButton: Button {
        id: fb
        property bool primary: false
        property bool quiet: false
        property bool destructive: false
        implicitHeight: 36
        leftPadding: 16; rightPadding: 16
        hoverEnabled: true
        opacity: enabled ? 1 : 0.45
        HoverHandler { enabled: fb.enabled; cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 6
            color: fb.primary ? (fb.down || fb.hovered ? Theme.accentPressed : Theme.accentFill)
                 : fb.destructive ? (fb.down || fb.hovered ? Theme.error : Qt.rgba(Theme.error.r, Theme.error.g, Theme.error.b, 0.14))
                 : fb.down ? Theme.hover : fb.hovered ? Theme.raised
                 : fb.quiet ? "transparent" : Theme.surface
            border.width: fb.primary || fb.quiet || fb.destructive ? 0 : 1
            border.color: fb.activeFocus ? Theme.accent : Theme.line
            Behavior on color { ColorAnimation { duration: 100 } }
        }
        contentItem: Text {
            text: fb.text
            font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
            color: fb.primary ? "white" : fb.destructive ? (fb.hovered ? "white" : Theme.error) : Theme.ink
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        }
    }

    component SidebarItem: Button {
        id: si
        property bool selected: false
        property string badge: ""
        property string iconName: ""
        readonly property string iconColor: String(si.selected ? Theme.accent : Theme.secondary)
        function buildSvg(name, hex) {
            var body = ""
            if (name === "books") {
                body = "<path d='M2 5.5A2.5 2.5 0 0 1 4.5 3H9a3 3 0 0 1 3 3v14a2.5 2.5 0 0 0-2.5-2.5H4.5A2.5 2.5 0 0 1 2 15V5.5z'/><path d='M22 5.5A2.5 2.5 0 0 0 19.5 3H15a3 3 0 0 0-3 3v14a2.5 2.5 0 0 1 2.5-2.5h5A2.5 2.5 0 0 0 22 15V5.5z'/>"
            } else if (name === "logs") {
                body = "<rect x='3' y='4' width='18' height='16' rx='3'/><path d='M7.5 9.5l3 2.5-3 2.5'/><path d='M13 14.5h3.5'/>"
            } else if (name === "settings") {
                body = "<circle cx='12' cy='12' r='3'/><path d='M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z'/>"
            } else if (name === "units") {
                body = "<rect x='3.5' y='3.5' width='7' height='7' rx='1.8'/><rect x='13.5' y='3.5' width='7' height='7' rx='1.8'/><rect x='3.5' y='13.5' width='7' height='7' rx='1.8'/><rect x='13.5' y='13.5' width='7' height='7' rx='1.8'/>"
            }
            if (!body) return ""
            var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
            return "data:image/svg+xml;base64," + Qt.btoa(svg)
        }
        implicitHeight: 38
        leftPadding: 14; rightPadding: 12
        hoverEnabled: true
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 6
            color: si.selected ? Theme.navigation : si.hovered ? Theme.hover : "transparent"
            Behavior on color { ColorAnimation { duration: 110 } }
            Rectangle {
                anchors.left: parent.left; anchors.leftMargin: 2; anchors.verticalCenter: parent.verticalCenter
                width: 3; height: si.selected ? 16 : 0; radius: 1.5; color: Theme.accent
                opacity: si.selected ? 1 : 0
                Behavior on height { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                Behavior on opacity { NumberAnimation { duration: 120 } }
            }
        }
        contentItem: RowLayout {
            spacing: 10
            Image {
                visible: si.iconName !== ""
                source: si.buildSvg(si.iconName, si.iconColor)
                sourceSize: Qt.size(34, 34)
                Layout.preferredWidth: 17; Layout.preferredHeight: 17
                fillMode: Image.PreserveAspectFit
                smooth: true
            }
            Text {
                text: si.text; Layout.fillWidth: true
                font.family: Theme.fontFamily; font.pixelSize: 13
                font.weight: si.selected ? Font.DemiBold : Font.Normal
                color: si.selected ? Theme.ink : Theme.secondary
            }
            Rectangle {
                visible: si.badge !== ""
                radius: 10; color: si.selected ? Theme.surface : Theme.raised
                border.color: Theme.line; border.width: 1
                implicitWidth: Math.max(22, badgeTxt.implicitWidth + 12); implicitHeight: 20
                Text {
                    id: badgeTxt; anchors.centerIn: parent; text: si.badge
                    font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium
                    color: si.selected ? Theme.accent : Theme.secondary
                }
            }
        }
    }

    RowLayout {
        visible: !!win.st.entered
        anchors.fill: parent; spacing: 0

        // Left Win11 NavigationView Sidebar
        Rectangle {
            Layout.preferredWidth: 252; Layout.fillHeight: true
            color: Theme.sidebar
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.line }

            ColumnLayout {
                anchors.fill: parent; anchors.margins: 16; spacing: 4

                RowLayout {
                    Layout.fillWidth: true; Layout.leftMargin: 6; Layout.topMargin: 10; Layout.bottomMargin: 20; spacing: 10
                    Image {
                        source: "app_icon.png"
                        Layout.preferredWidth: 34; Layout.preferredHeight: 34
                        fillMode: Image.PreserveAspectFit
                        smooth: true; mipmap: true
                    }
                    ColumnLayout {
                        spacing: 1
                        Text { text: "Unipus5-Studio"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 16; font.weight: Font.DemiBold }
                        Text { text: "U校园 5.0 工作台"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11 }
                    }
                }

                SidebarItem {
                    Layout.fillWidth: true; text: "我的教材"; iconName: "books"
                    selected: win.page === 0
                    badge: (win.st.textbooks && win.st.textbooks.length > 0) ? String(win.st.textbooks.length) : ""
                    onClicked: win.page = 0
                }
                SidebarItem {
                    Layout.fillWidth: true; text: "运行日志"; iconName: "logs"
                    selected: win.page === 2
                    onClicked: win.page = 2
                }
                SidebarItem {
                    Layout.fillWidth: true; text: "设置"; iconName: "settings"
                    selected: false
                    onClicked: { settingsDlg.show(); settingsDlg.raise(); settingsDlg.requestActivate() }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.subtleLine; Layout.topMargin: 12; Layout.bottomMargin: 10 }

                RowLayout {
                    Layout.fillWidth: true; Layout.leftMargin: 8; Layout.rightMargin: 8; Layout.bottomMargin: 6
                    Text { text: "课程目录"; color: Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium; Layout.fillWidth: true }
                    Text { text: (win.st.units && win.st.units.length > 0) ? (win.st.units.length + " 个单元") : "待扫描"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12 }
                }

                SidebarItem {
                    Layout.fillWidth: true; text: "全部单元"; iconName: "units"
                    selected: win.page === 1 && win.st.activeUnit === "all"
                    badge: win.st.totalTasks > 0 ? String(win.st.totalTasks) : ""
                    onClicked: { studio.chooseUnit("all"); win.page = 1 }
                }

                ListView {
                    id: unitList
                    Layout.fillWidth: true; Layout.fillHeight: true; Layout.topMargin: 6
                    clip: true; spacing: 4; model: win.st.units || []
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Button {
                        id: uBtn
                        required property var modelData
                        readonly property bool sel: win.page === 1 && win.st.activeUnit === modelData.name
                        width: unitList.width; height: 54; leftPadding: 14; rightPadding: 12; hoverEnabled: true
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        onClicked: { studio.chooseUnit(modelData.name); win.page = 1 }
                        background: Rectangle {
                            radius: 6; color: uBtn.sel ? Theme.navigation : uBtn.hovered ? Theme.hover : "transparent"
                            Behavior on color { ColorAnimation { duration: 100 } }
                            Rectangle {
                                anchors.left: parent.left; anchors.leftMargin: 2; anchors.verticalCenter: parent.verticalCenter
                                width: 3; height: uBtn.sel ? 20 : 0; radius: 1.5; color: Theme.accent
                            }
                        }
                        contentItem: ColumnLayout {
                            spacing: 5
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: uBtn.modelData.name; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: uBtn.sel ? Font.DemiBold : Font.Medium; Layout.fillWidth: true }
                                Text { text: uBtn.modelData.done + "/" + uBtn.modelData.total; color: Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12 }
                            }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 8
                                Text { text: (uBtn.modelData.total - uBtn.modelData.done) + " 项未完成"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11; Layout.fillWidth: true }
                                Rectangle {
                                    Layout.preferredWidth: 62; height: 4; radius: 2; color: Theme.line
                                    Rectangle { height: 4; radius: 2; color: Theme.accent; width: parent.width * (uBtn.modelData.done / Math.max(1, uBtn.modelData.total)) }
                                }
                            }
                        }
                    }
                }
            }
        }

        // Main Workspace Area
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.topMargin: 22; Layout.bottomMargin: 20
            spacing: 16

            // Header Bar + Account Summary Card
            RowLayout {
                Layout.fillWidth: true; spacing: 20
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 4
                    Text {
                        text: win.page === 0 ? "我的教材" : win.page === 2 ? "运行日志" : (win.st.activeUnit === "all" ? "全部课程任务" : win.st.activeUnit)
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 28; font.weight: Font.DemiBold
                    }
                    Text {
                        text: win.page === 0
                            ? ((win.st.textbooks && win.st.textbooks.length > 0) ? ("共读取到 " + win.st.textbooks.length + " 本教材，点击「进入并扫描」直接读取单元任务") : "登录后自动从 U校园 5.0 读取教材列表与封面")
                            : win.page === 2 ? ((win.st.logs ? win.st.logs.length : 0) + " 条运行记录")
                            : "勾选任务后点击右下角「开始处理」，或使用「处理当前页」"
                        color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13
                    }
                }

                // Account & Model Status Card (Clean, no broken icon box)
                Rectangle {
                    Layout.preferredWidth: 336; implicitHeight: 68; radius: 10
                    color: Theme.surface; border.color: Theme.line; border.width: 1
                    ColumnLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 12; anchors.bottomMargin: 12; spacing: 6
                        RowLayout {
                            Layout.fillWidth: true; spacing: 6
                            Text { text: "账号"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; Layout.preferredWidth: 28 }
                            Text {
                                text: win.revealAccount ? (win.st.accountRaw || win.st.account || "") : (win.st.account || "")
                                color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
                                elide: Text.ElideRight
                            }
                            Button {
                                id: accEyeBtn
                                visible: !!(win.st.accountRaw && win.st.accountRaw !== "未配置账号")
                                Layout.preferredWidth: 22; Layout.preferredHeight: 22
                                implicitWidth: 22; implicitHeight: 22; padding: 0; hoverEnabled: true
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                onClicked: win.revealAccount = !win.revealAccount
                                ToolTip.visible: hovered; ToolTip.delay: 400
                                ToolTip.text: win.revealAccount ? "隐藏账号" : "显示完整账号"
                                background: Rectangle { radius: 4; color: accEyeBtn.hovered ? Theme.hover : "transparent" }
                                contentItem: Item {
                                    Image {
                                        anchors.centerIn: parent
                                        width: 14; height: 14; sourceSize: Qt.size(28, 28)
                                        source: win.eyeIconUrl(win.revealAccount, String(accEyeBtn.hovered ? Theme.ink : Theme.muted))
                                        smooth: true
                                    }
                                }
                            }
                            Item { Layout.fillWidth: true }
                            Rectangle { width: 7; height: 7; radius: 3.5; color: win.st.error ? Theme.error : win.st.busy ? Theme.accent : win.st.ready ? Theme.success : Theme.muted }
                            Text { text: win.st.status || ""; color: win.st.error ? Theme.error : Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12 }
                        }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            Text { text: "模型"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; Layout.preferredWidth: 28 }
                            Text { text: win.st.model || ""; color: win.st.apiConfigured ? Theme.accent : Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; Layout.fillWidth: true; elide: Text.ElideRight }
                            Button {
                                visible: !!win.st.apiConfigured
                                enabled: !win.st.apiTesting
                                implicitHeight: 22; leftPadding: 10; rightPadding: 10; hoverEnabled: true
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                onClicked: studio.testApi()
                                text: win.st.apiTesting ? "检测中…" : (win.st.apiStatus === "未检测" ? "测试接口" : win.st.apiStatus)
                                background: Rectangle { radius: 5; color: parent.hovered ? Theme.hover : Theme.canvas; border.color: Theme.line }
                                contentItem: Text {
                                    text: parent.text; font.family: Theme.fontFamily; font.pixelSize: 11
                                    color: win.st.apiOk ? Theme.success : win.st.apiFail ? Theme.error : Theme.secondary
                                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                }
                            }
                        }
                    }
                }
            }

            // Error banner
            Rectangle {
                visible: !!(win.st.error && win.st.error !== "")
                Layout.fillWidth: true; implicitHeight: errTxt.implicitHeight + 20; radius: 8
                color: Theme.dark ? Qt.rgba(0.95, 0.55, 0.51, 0.12) : Qt.rgba(0.85, 0.19, 0.15, 0.08)
                border.color: Theme.error
                Text { id: errTxt; anchors.fill: parent; anchors.margins: 10; text: win.st.error || ""; color: Theme.error; font.family: Theme.fontFamily; font.pixelSize: 13; wrapMode: Text.Wrap }
            }

            // Course Overview Stat Card (Page 1 only)
            Rectangle {
                visible: win.page === 1
                Layout.fillWidth: true; implicitHeight: 76; radius: 10
                color: Theme.surface; border.color: Theme.line; border.width: 1
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 24; anchors.rightMargin: 24; spacing: 24
                    Repeater {
                        model: [
                            { key: "all", label: "总任务", tone: Theme.ink },
                            { key: "done", label: "已完成", tone: Theme.success },
                            { key: "pending", label: "未完成", tone: Theme.ink }
                        ]
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true; spacing: 16
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 4
                                Text {
                                    text: modelData.label
                                    color: Theme.muted
                                    font.family: Theme.fontFamily
                                    font.pixelSize: 12
                                    font.weight: Font.Medium
                                    Layout.alignment: Qt.AlignHCenter
                                }
                                RowLayout {
                                    Layout.alignment: Qt.AlignHCenter
                                    spacing: 4
                                    Text {
                                        text: String((win.st.counts && win.st.counts[modelData.key]) || 0)
                                        color: modelData.tone
                                        font.family: "Segoe UI Variable Display"
                                        font.pixelSize: 22
                                        font.weight: Font.DemiBold
                                        font.letterSpacing: -0.4
                                        Layout.alignment: Qt.AlignBaseline
                                    }
                                    Text {
                                        text: "项"
                                        color: Theme.muted
                                        font.family: Theme.fontFamily
                                        font.pixelSize: 11
                                        Layout.alignment: Qt.AlignBaseline
                                    }
                                }
                            }
                            Rectangle { width: 1; height: 32; color: Theme.subtleLine }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 200; spacing: 8
                        RowLayout {
                            Text { text: "完成进度"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium; Layout.fillWidth: true }
                            Text { text: (win.completionRate * 100).toFixed(1) + "%"; color: Theme.ink; font.family: "Segoe UI Variable Display"; font.pixelSize: 14; font.weight: Font.DemiBold }
                        }
                        Rectangle {
                            Layout.fillWidth: true; height: 7; radius: 3.5; color: Theme.line
                            Rectangle { height: 7; radius: 3.5; color: Theme.accent; width: parent.width * win.completionRate }
                        }
                    }
                }
            }

            // Action Toolbar
            RowLayout {
                Layout.fillWidth: true; spacing: 10
                FluentButton { visible: win.page === 0; text: "刷新我的教材"; primary: true; enabled: !!win.st.ready && !win.st.busy; onClicked: studio.scanTextbooks() }
                FluentButton { visible: win.page === 1; text: "扫描全部单元"; primary: true; enabled: !!win.st.ready && !win.st.busy; onClicked: studio.scanAllUnits() }
                FluentButton { visible: win.page === 1; text: "处理当前页"; enabled: !!win.st.ready && !win.st.busy; onClicked: { studio.solveCurrentPage(); win.page = 2 } }
                Item { Layout.fillWidth: true }
                FluentButton { visible: win.page === 2; text: "复制日志"; enabled: (win.st.logs || []).length > 0; onClicked: studio.copyLogs() }
                FluentButton { visible: win.page !== 2; text: "重启浏览器"; quiet: true; enabled: !win.st.busy; onClicked: studio.restartBrowser() }
            }

            // PAGE 0: My Textbooks Grid (flat on canvas, no redundant outer box)
            Item {
                visible: win.page === 0
                Layout.fillWidth: true; Layout.fillHeight: true

                GridView {
                    id: bookGrid
                    anchors.fill: parent; clip: true
                    readonly property int cols: Math.max(2, Math.floor((width + 18) / 260))
                    readonly property int cardW: Math.floor((width - 18 * (cols - 1)) / cols)
                    cellWidth: cardW + 18; cellHeight: 312
                    model: win.st.textbooks || []
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Item {
                        id: bCell
                        required property var modelData
                        width: bookGrid.cardW; height: 294
                        Rectangle {
                            anchors.fill: parent; radius: 10
                            color: bh.hovered ? Theme.raised : Theme.surface
                            border.color: bh.hovered ? Theme.accent : Theme.line; border.width: 1
                            Behavior on color { ColorAnimation { duration: 100 } }
                            HoverHandler { id: bh }
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 12; spacing: 10
                                Rectangle {
                                    Layout.fillWidth: true; Layout.preferredHeight: 162; radius: 8; color: Theme.raised; clip: true
                                    Image { id: cov; anchors.fill: parent; source: bCell.modelData.coverPath || ""; fillMode: Image.PreserveAspectCrop; asynchronous: true; smooth: true; visible: status === Image.Ready }
                                    Text { anchors.centerIn: parent; visible: cov.status !== Image.Ready; text: "暂无封面"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12 }
                                    Rectangle {
                                        visible: !!(bCell.modelData.progress && bCell.modelData.progress !== "")
                                        anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 8
                                        radius: 6; color: "#CC111827"; implicitWidth: pTxt.implicitWidth + 14; implicitHeight: 22
                                        Text { id: pTxt; anchors.centerIn: parent; text: bCell.modelData.progress || ""; color: "white"; font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium }
                                    }
                                }
                                Text {
                                    Layout.fillWidth: true; text: bCell.modelData.title || "未命名教材"
                                    color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 14; font.weight: Font.DemiBold
                                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                                }
                                Item { Layout.fillHeight: true }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    FluentButton { Layout.fillWidth: true; implicitHeight: 34; text: "进入并扫描"; primary: true; enabled: !!win.st.ready && !win.st.busy; onClicked: { studio.openTextbook(bCell.modelData.id, true); win.page = 1 } }
                                    FluentButton { implicitHeight: 34; text: "仅打开"; quiet: true; enabled: !!win.st.ready && !win.st.busy; onClicked: studio.openTextbook(bCell.modelData.id, false) }
                                }
                            }
                        }
                    }
                }

                ColumnLayout {
                    anchors.centerIn: parent; spacing: 10
                    visible: !win.st.textbooks || win.st.textbooks.length === 0
                    Text { text: win.st.ready ? "暂无教材记录" : "正在连接 U校园 5.0…"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 17; font.weight: Font.Medium; Layout.alignment: Qt.AlignHCenter }
                    Text { text: win.st.ready ? "请确认浏览器已进入「我的课程」，然后点击上方「刷新我的教材」" : "请在弹出的 Edge 浏览器中完成登录（首次需填账号或过验证码）"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13; Layout.alignment: Qt.AlignHCenter }
                }
            }

            // PAGE 1: Course Tasks
            Rectangle {
                visible: win.page === 1
                Layout.fillWidth: true; Layout.fillHeight: true; radius: 12
                color: Theme.surface; border.color: Theme.line; border.width: 1
                ColumnLayout {
                    anchors.fill: parent; spacing: 0
                    // Filter & Search bar
                    RowLayout {
                        Layout.fillWidth: true; Layout.margins: 12; spacing: 8
                        Repeater {
                            model: [
                                { k: "all", label: "全部" },
                                { k: "pending", label: "未完成" },
                                { k: "required", label: "必修" },
                                { k: "done", label: "已完成" }
                            ]
                            Button {
                                id: fBtn
                                required property var modelData
                                readonly property bool sel: win.st.activeFilter === modelData.k
                                implicitHeight: 30; leftPadding: 12; rightPadding: 12; hoverEnabled: true
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                onClicked: studio.chooseFilter(modelData.k)
                                background: Rectangle { radius: 6; color: fBtn.sel ? Theme.navigation : fBtn.hovered ? Theme.hover : "transparent" }
                                contentItem: Text {
                                    text: fBtn.modelData.label + " " + ((win.st.counts && win.st.counts[fBtn.modelData.k]) || 0)
                                    font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: fBtn.sel ? Font.DemiBold : Font.Normal
                                    color: fBtn.sel ? Theme.accent : Theme.secondary
                                }
                            }
                        }
                        Item { Layout.fillWidth: true }
                        FluentButton { text: "选未完成必修"; quiet: true; implicitHeight: 30; onClicked: studio.selectMode("pending_required") }
                        FluentButton { text: "清空"; quiet: true; implicitHeight: 30; onClicked: studio.selectMode("none") }
                        TextField {
                            Layout.preferredWidth: 180; implicitHeight: 30
                            placeholderText: "搜索任务…"; placeholderTextColor: Theme.muted
                            color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 12
                            onTextChanged: studio.search(text)
                            background: Rectangle { radius: 6; color: Theme.canvas; border.color: parent.activeFocus ? Theme.accent : Theme.line }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.subtleLine }
                    ListView {
                        id: taskList
                        Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                        model: win.st.tasks || []
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                        delegate: Rectangle {
                            id: tRow
                            required property var modelData
                            width: taskList.width; height: 46
                            color: tRow.modelData.selected ? Theme.navigation : trH.hovered ? Theme.hover : "transparent"
                            HoverHandler { id: trH; cursorShape: Qt.PointingHandCursor }
                            MouseArea { anchors.fill: parent; onClicked: studio.toggleTask(tRow.modelData.id) }
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.subtleLine }
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16; spacing: 12
                                Rectangle {
                                    width: 18; height: 18; radius: 4
                                    color: tRow.modelData.selected ? Theme.accentFill : "transparent"
                                    border.color: tRow.modelData.selected ? Theme.accentFill : Theme.muted; border.width: 1.5
                                    Text { anchors.centerIn: parent; visible: !!tRow.modelData.selected; text: "✓"; color: "white"; font.pixelSize: 11; font.weight: Font.Bold }
                                }
                                Text { text: tRow.modelData.unit || ""; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; Layout.preferredWidth: 56 }
                                ColumnLayout {
                                    Layout.fillWidth: true; spacing: 1
                                    Text { text: tRow.modelData.title || ""; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: tRow.modelData.section || ""; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                                Rectangle {
                                    visible: !!(tRow.modelData.gradedText && tRow.modelData.gradedText !== "")
                                    radius: 4; implicitWidth: 46; implicitHeight: 22
                                    color: tRow.modelData.graded === "yes" ? Qt.rgba(0.10, 0.45, 0.91, 0.12) : Theme.raised
                                    Text {
                                        anchors.centerIn: parent
                                        text: tRow.modelData.gradedText || ""
                                        color: tRow.modelData.graded === "yes" ? Theme.accent : Theme.muted
                                        font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium
                                    }
                                }
                                Rectangle {
                                    radius: 4; implicitWidth: 42; implicitHeight: 22
                                    color: tRow.modelData.required ? Qt.rgba(0.96, 0.68, 0.33, 0.18) : Theme.raised
                                    Text { anchors.centerIn: parent; text: tRow.modelData.required ? "必修" : "选修"; color: tRow.modelData.required ? Theme.warning : Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium }
                                }
                                Rectangle {
                                    radius: 4; implicitWidth: 58; implicitHeight: 22
                                    color: tRow.modelData.status === "done" ? Qt.rgba(0.09, 0.50, 0.22, 0.15) : Theme.raised
                                    Text { anchors.centerIn: parent; text: tRow.modelData.statusText || "待确认"; color: tRow.modelData.status === "done" ? Theme.success : Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium }
                                }
                            }
                        }
                    }
                }
            }

            // PAGE 2: Logs
            Rectangle {
                visible: win.page === 2
                Layout.fillWidth: true; Layout.fillHeight: true; radius: 12
                color: Theme.surface; border.color: Theme.line; border.width: 1
                ListView {
                    id: logList
                    anchors.fill: parent; anchors.margins: 12; clip: true
                    model: win.st.logs || []
                    onCountChanged: Qt.callLater(function() { if (count > 0) positionViewAtEnd() })
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        required property var modelData
                        width: logList.width; height: Math.max(38, msgTxt.implicitHeight + 16)
                        color: modelData.level === "error" ? Qt.rgba(0.85, 0.19, 0.15, 0.07) : modelData.level === "warning" ? Qt.rgba(0.69, 0.38, 0.0, 0.06) : "transparent"
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.subtleLine }
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; spacing: 14
                            Text { text: modelData.time || ""; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; Layout.preferredWidth: 64 }
                            TextEdit {
                                id: msgTxt; readOnly: true; selectByMouse: true; wrapMode: Text.Wrap
                                text: modelData.message || ""; font.family: Theme.fontFamily; font.pixelSize: 13
                                color: modelData.level === "error" ? Theme.error : modelData.level === "warning" ? Theme.warning : modelData.level === "success" ? Theme.success : Theme.ink
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            // Bottom Execution Bar (on Tasks page or while busy)
            Rectangle {
                visible: win.page === 1 || win.st.busy
                Layout.fillWidth: true; implicitHeight: 62; radius: 10
                color: Theme.surface; border.color: Theme.line; border.width: 1
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 20; anchors.rightMargin: 16; spacing: 16
                    Text {
                        text: win.st.busy ? ("运行中：" + win.st.status) : (win.st.selectedCount > 0 ? ("已选择 " + win.st.selectedCount + " 项任务") : "点击上方任务行进行勾选")
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 14; font.weight: Font.Medium
                        Layout.fillWidth: true
                    }
                    Button {
                        id: exclBtn
                        visible: !win.st.busy
                        implicitHeight: 34; leftPadding: 10; rightPadding: 12; hoverEnabled: true
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        onClicked: studio.setExcludeUngraded(!win.st.excludeUngraded)
                        background: Rectangle {
                            radius: 7
                            color: exclBtn.hovered ? Theme.hover : Theme.canvas
                            border.width: 1
                            border.color: win.st.excludeUngraded ? Theme.accent : Theme.line
                        }
                        contentItem: RowLayout {
                            spacing: 8
                            Rectangle {
                                width: 16; height: 16; radius: 4
                                color: win.st.excludeUngraded ? Theme.accentFill : "transparent"
                                border.width: 1.5
                                border.color: win.st.excludeUngraded ? Theme.accentFill : Theme.muted
                                Text {
                                    anchors.centerIn: parent
                                    visible: !!win.st.excludeUngraded
                                    text: "✓"; color: "white"; font.pixelSize: 10; font.weight: Font.Bold
                                }
                            }
                            Text {
                                text: "排除不计分题目"
                                color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 12
                            }
                        }
                    }
                    FluentButton {
                        Layout.preferredWidth: 148; implicitHeight: 40
                        text: win.st.busy ? "停止处理" : "开始处理"
                        primary: !win.st.busy; destructive: !!win.st.busy
                        enabled: win.st.busy || (win.st.ready && win.st.selectedCount > 0)
                        onClicked: {
                            if (win.st.busy) studio.stop()
                            else { studio.runSelected(); win.page = 2 }
                        }
                    }
                }
            }
        }
    }

    // Startup Login Window (frameless rounded QQ/WeChat-style card, no separated titlebar)
    Window {
        id: loginWin
        width: 396; height: 424
        flags: Qt.Window | Qt.FramelessWindowHint
        color: "transparent"
        transientParent: null
        visible: true
        title: "Unipus5-Studio"

        Component.onCompleted: {
            var sw = loginWin.screen ? loginWin.screen.desktopAvailableWidth : 1440
            var sh = loginWin.screen ? loginWin.screen.desktopAvailableHeight : 900
            loginWin.x = Math.max(0, Math.round((sw - width) / 2))
            loginWin.y = Math.max(0, Math.round((sh - height) / 2))
            if (win.isEntered) {
                win.show()
                loginWin.hide()
            } else {
                loginWin.requestActivate()
            }
        }
        onClosing: function(close) {
            if (!win.isEntered) Qt.quit()
        }

        function closeIconUrl(hex) {
            var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'><line x1='18' y1='6' x2='6' y2='18'/><line x1='6' y1='6' x2='18' y2='18'/></svg>"
            return "data:image/svg+xml;base64," + Qt.btoa(svg)
        }

        // Soft layered outer shadow
        Rectangle {
            anchors.fill: cardRect; anchors.margins: -10; radius: 24
            color: Theme.dark ? "#22000000" : "#0A0F172A"
        }
        Rectangle {
            anchors.fill: cardRect; anchors.margins: -6; radius: 20
            color: Theme.dark ? "#33000000" : "#100F172A"
        }
        Rectangle {
            anchors.fill: cardRect; anchors.margins: -3; radius: 17
            color: Theme.dark ? "#44000000" : "#140F172A"
        }

        Rectangle {
            id: cardRect
            anchors.fill: parent
            anchors.margins: 12
            radius: 14
            clip: true
            border.color: Theme.line
            border.width: 1
            gradient: Gradient {
                GradientStop { position: 0.0; color: Theme.dark ? "#1F2430" : "#F2F7FF" }
                GradientStop { position: 1.0; color: Theme.dark ? "#1E1F22" : "#FFFFFF" }
            }

            DragHandler {
                onActiveChanged: if (active) loginWin.startSystemMove()
            }

            // Top-right close button inside unified card
            Button {
                anchors { top: parent.top; right: parent.right; topMargin: 10; rightMargin: 10 }
                implicitWidth: 30; implicitHeight: 30
                hoverEnabled: true
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                background: Rectangle {
                    radius: 8
                    color: parent.hovered ? (Theme.dark ? "#33EF4444" : "#1AEF4444") : "transparent"
                }
                contentItem: Image {
                    anchors.centerIn: parent
                    source: loginWin.closeIconUrl(parent.hovered ? "#EF4444" : String(Theme.secondary))
                    sourceSize: Qt.size(28, 28)
                    width: 14; height: 14
                    fillMode: Image.PreserveAspectFit
                }
                onClicked: Qt.quit()
            }

            ColumnLayout {
                anchors { fill: parent; leftMargin: 30; rightMargin: 30; topMargin: 34; bottomMargin: 28 }
                spacing: 14

                ColumnLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 8
                    Image {
                        source: "app_icon.png"
                        Layout.alignment: Qt.AlignHCenter
                        Layout.preferredWidth: 48; Layout.preferredHeight: 48
                        fillMode: Image.PreserveAspectFit
                        smooth: true; mipmap: true
                    }
                    Text {
                        text: "Unipus5-Studio"
                        Layout.alignment: Qt.AlignHCenter
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 20; font.weight: Font.DemiBold
                    }
                    Text {
                        text: "登录 U校园 5.0 账号"
                        Layout.alignment: Qt.AlignHCenter
                        color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    spacing: 6
                    Text {
                        text: "账号 / 手机号"
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
                    }
                    TextField {
                        id: loginUser
                        Layout.fillWidth: true; implicitHeight: 40
                        leftPadding: 12; rightPadding: 12
                        text: String((win.st.config && win.st.config.username) || "")
                        placeholderText: "请输入手机号或 U校园 账号"
                        placeholderTextColor: Theme.muted
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13
                        onAccepted: {
                            if (loginUser.text.trim().length > 0 && loginPwd.text.length > 0 && typeof studio !== "undefined" && studio) {
                                studio.loginAndBoot(loginUser.text.trim(), loginPwd.text)
                            } else {
                                loginPwd.forceActiveFocus()
                            }
                        }
                        background: Rectangle {
                            radius: 8; color: Theme.canvas
                            border.width: parent.activeFocus ? 1.5 : 1
                            border.color: parent.activeFocus ? Theme.accent : Theme.line
                            Behavior on border.color { ColorAnimation { duration: 100 } }
                        }
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Text {
                        text: "密码"
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
                    }
                    TextField {
                        id: loginPwd
                        property bool revealed: false
                        Layout.fillWidth: true; implicitHeight: 40
                        leftPadding: 12; rightPadding: 40
                        text: String((win.st.config && win.st.config.password) || "")
                        placeholderText: "请输入登录密码"
                        placeholderTextColor: Theme.muted
                        echoMode: revealed ? TextInput.Normal : TextInput.Password
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13
                        onAccepted: {
                            if (loginUser.text.trim().length > 0 && loginPwd.text.length > 0 && typeof studio !== "undefined" && studio) {
                                studio.loginAndBoot(loginUser.text.trim(), loginPwd.text)
                            }
                        }
                        background: Rectangle {
                            radius: 8; color: Theme.canvas
                            border.width: parent.activeFocus ? 1.5 : 1
                            border.color: parent.activeFocus ? Theme.accent : Theme.line
                            Behavior on border.color { ColorAnimation { duration: 100 } }
                        }
                        Button {
                            anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                            implicitWidth: 28; implicitHeight: 28
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            background: Rectangle { radius: 5; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: win.eyeIconUrl(loginPwd.revealed, String(Theme.secondary))
                                sourceSize: Qt.size(32, 32)
                                width: 16; height: 16
                                fillMode: Image.PreserveAspectFit
                            }
                            onClicked: loginPwd.revealed = !loginPwd.revealed
                        }
                    }
                }

                Item { Layout.fillHeight: true }

                FluentButton {
                    Layout.fillWidth: true
                    implicitHeight: 40
                    primary: true
                    text: "登录"
                    enabled: loginUser.text.trim().length > 0 && loginPwd.text.length > 0
                    onClicked: {
                        if (typeof studio !== "undefined" && studio) {
                            studio.loginAndBoot(loginUser.text.trim(), loginPwd.text)
                        }
                    }
                }
            }
        }
    }
}
