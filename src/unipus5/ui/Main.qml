import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1220; height: 820
    minimumWidth: 960; minimumHeight: 640
    flags: Qt.Window | Qt.FramelessWindowHint
    color: "transparent"
    visible: false
    title: "Unipus5-Studio"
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

    property int page: 0  // 0: 总览, 1: 我的教材, 2: 课程任务, 3: 运行日志
    property bool sidebarExpanded: true
    property bool revealAccount: false

    function eyeIconUrl(open, hex) {
        var body = open
            ? "<path d='M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z'/><circle cx='12' cy='12' r='3'/>"
            : "<path d='M9.88 9.88a3 3 0 1 0 4.24 4.24'/><path d='M10.73 5.08A10.43 10.43 0 0 1 12 5c6.5 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68'/><path d='M6.61 6.61A13.52 13.52 0 0 0 2 12s3.5 7 10 7a9.74 9.74 0 0 0 5.39-1.61'/><line x1='2' y1='2' x2='22' y2='22'/>"
        var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
        return "data:image/svg+xml;base64," + Qt.btoa(svg)
    }

    function chromeIconUrl(kind, hex) {
        var body = ""
        if (kind === "menu") {
            body = "<line x1='4' y1='6' x2='20' y2='6'/><line x1='4' y1='12' x2='20' y2='12'/><line x1='4' y1='18' x2='20' y2='18'/>"
        } else if (kind === "search") {
            body = "<circle cx='11' cy='11' r='7'/><line x1='20' y1='20' x2='16.2' y2='16.2'/>"
        } else if (kind === "min") {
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

    readonly property var st: typeof studio !== "undefined" && studio ? studio.state : ({
        entered: false, ready: false, busy: false, status: "初始化", error: "",
        apiConfigured: false, apiTesting: false, apiStatus: "未配置", apiOk: false, apiFail: false,
        account: "未配置账号", accountRaw: "未配置账号", model: "未配置",
        textbooks: [], units: [], activeUnit: "all", activeFilter: "all",
        excludeUngraded: false,
        counts: { all: 0, pending: 0, required: 0, done: 0 },
        totalTasks: 0, selectedCount: 0, tasks: [], logs: [], config: {}
    })
    readonly property bool isEntered: !!st.entered
    property bool guideAutoShown: false
    onIsEnteredChanged: {
        if (isEntered) {
            win.centerWindow(1220, 820)
            win.show()
            win.raise()
            win.requestActivate()
            loginWin.hide()
            if (!win.guideAutoShown && !(win.st.config && win.st.config.hide_guide)) {
                win.guideAutoShown = true
                Qt.callLater(function() {
                    guideDlg.show()
                    guideDlg.raise()
                    guideDlg.requestActivate()
                })
            }
        } else {
            var sw = loginWin.screen ? loginWin.screen.desktopAvailableWidth : 1440
            var sh = loginWin.screen ? loginWin.screen.desktopAvailableHeight : 900
            loginWin.x = Math.max(0, Math.round((sw - loginWin.width) / 2))
            loginWin.y = Math.max(0, Math.round((sh - loginWin.height) / 2))
            loginWin.show()
            loginWin.raise()
            loginWin.requestActivate()
            win.hide()
            loginUser.forceActiveFocus()
            loginUser.selectAll()
        }
    }
    readonly property real completionRate: st.counts && st.counts.all > 0 ? st.counts.done / st.counts.all : 0
    readonly property var miniLogs: {
        var arr = st.logs || []
        return arr.length > 6 ? arr.slice(arr.length - 6) : arr
    }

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
    GuideDialog {
        id: guideDlg
        visible: false
        onOpenSettingsRequested: { settingsDlg.show(); settingsDlg.raise(); settingsDlg.requestActivate() }
    }

    component FluentButton: Button {
        id: fb
        property bool primary: false
        property bool quiet: false
        property bool destructive: false
        implicitHeight: 34
        leftPadding: 14; rightPadding: 14
        hoverEnabled: true
        opacity: enabled ? 1 : 0.45
        HoverHandler { enabled: fb.enabled; cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 7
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
        property bool collapsed: false
        property string badge: ""
        property string iconName: ""
        readonly property string iconColor: String(si.selected ? Theme.accent : Theme.secondary)
        function buildSvg(name, hex) {
            var body = ""
            if (name === "home") {
                body = "<path d='M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5.5v-6h-5v6H4a1 1 0 0 1-1-1z'/>"
            } else if (name === "books") {
                body = "<path d='M2 5.5A2.5 2.5 0 0 1 4.5 3H9a3 3 0 0 1 3 3v14a2.5 2.5 0 0 0-2.5-2.5H4.5A2.5 2.5 0 0 1 2 15V5.5z'/><path d='M22 5.5A2.5 2.5 0 0 0 19.5 3H15a3 3 0 0 0-3 3v14a2.5 2.5 0 0 1 2.5-2.5h5A2.5 2.5 0 0 0 22 15V5.5z'/>"
            } else if (name === "tasks") {
                body = "<rect x='4' y='3.5' width='16' height='17' rx='2.5'/><path d='M8.5 9l2 2 4.5-4.5'/><line x1='8.5' y1='14.5' x2='15.5' y2='14.5'/>"
            } else if (name === "logs") {
                body = "<rect x='3' y='4' width='18' height='16' rx='3'/><path d='M7.5 9.5l3 2.5-3 2.5'/><path d='M13 14.5h3.5'/>"
            } else if (name === "settings") {
                body = "<circle cx='12' cy='12' r='3'/><path d='M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.01a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z'/>"
            } else if (name === "guide") {
                body = "<circle cx='12' cy='12' r='9'/><path d='M9.5 9a2.5 2.5 0 0 1 5 .5c0 1.5-2.5 2-2.5 3.5'/><circle cx='12' cy='16.5' r='0.5'/>"
            } else if (name === "units") {
                body = "<rect x='3.5' y='3.5' width='7' height='7' rx='1.8'/><rect x='13.5' y='3.5' width='7' height='7' rx='1.8'/><rect x='3.5' y='13.5' width='7' height='7' rx='1.8'/><rect x='13.5' y='13.5' width='7' height='7' rx='1.8'/>"
            }
            if (!body) return ""
            var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' stroke='" + hex + "' stroke-width='1.85' stroke-linecap='round' stroke-linejoin='round'>" + body + "</svg>"
            return "data:image/svg+xml;base64," + Qt.btoa(svg)
        }
        implicitHeight: 36
        leftPadding: si.collapsed ? 0 : 12; rightPadding: si.collapsed ? 0 : 10
        hoverEnabled: true
        ToolTip.visible: si.collapsed && hovered
        ToolTip.delay: 350
        ToolTip.text: si.text
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 7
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
            spacing: si.collapsed ? 0 : 10
            Item { Layout.fillWidth: si.collapsed }
            Image {
                visible: si.iconName !== ""
                source: si.buildSvg(si.iconName, si.iconColor)
                sourceSize: Qt.size(34, 34)
                Layout.preferredWidth: 16; Layout.preferredHeight: 16
                fillMode: Image.PreserveAspectFit
                smooth: true
            }
            Item { Layout.fillWidth: si.collapsed }
            Text {
                visible: !si.collapsed
                text: si.text; Layout.fillWidth: true
                font.family: Theme.fontFamily; font.pixelSize: 13
                font.weight: si.selected ? Font.DemiBold : Font.Normal
                color: si.selected ? Theme.ink : Theme.secondary
            }
            Rectangle {
                visible: !si.collapsed && si.badge !== ""
                radius: 9; color: si.selected ? Theme.surface : Theme.raised
                border.color: Theme.line; border.width: 1
                implicitWidth: Math.max(20, badgeTxt.implicitWidth + 10); implicitHeight: 18
                Text {
                    id: badgeTxt; anchors.centerIn: parent; text: si.badge
                    font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium
                    color: si.selected ? Theme.accent : Theme.secondary
                }
            }
        }
    }

    // Root Shell Container (Win11 Frameless Integrated Chrome)
    Rectangle {
        id: rootShell
        anchors.fill: parent
        radius: win.visibility === Window.Maximized ? 0 : 10
        color: Theme.shell
        border.color: Theme.line
        border.width: win.visibility === Window.Maximized ? 0 : 1
        clip: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // Top Integrated Title Bar (54px)
            Item {
                Layout.fillWidth: true
                Layout.preferredHeight: 54
                Layout.minimumHeight: 54
                Layout.maximumHeight: 54

                DragHandler {
                    target: null
                    onActiveChanged: if (active) win.startSystemMove()
                }
                TapHandler {
                    onDoubleTapped: {
                        if (win.visibility === Window.Maximized) win.showNormal()
                        else win.showMaximized()
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 22; anchors.rightMargin: 12
                    spacing: 12

                    RowLayout {
                        spacing: 10
                        Layout.alignment: Qt.AlignVCenter
                        Image {
                            source: "app_icon.png"
                            Layout.preferredWidth: 20; Layout.preferredHeight: 20
                            fillMode: Image.PreserveAspectFit
                            smooth: true; mipmap: true
                        }
                        Text {
                            text: "Unipus5-Studio v2.0"
                            color: Theme.ink
                            font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold
                        }
                    }

                    Item { Layout.fillWidth: true }

                    // Win11 Window Control Buttons
                    RowLayout {
                        spacing: 2
                        Layout.alignment: Qt.AlignVCenter
                        Button {
                            implicitWidth: 38; implicitHeight: 32
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: win.showMinimized()
                            background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: win.chromeIconUrl("min", String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 13; height: 13; fillMode: Image.PreserveAspectFit
                            }
                        }
                        Button {
                            implicitWidth: 38; implicitHeight: 32
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: {
                                if (win.visibility === Window.Maximized) win.showNormal()
                                else win.showMaximized()
                            }
                            background: Rectangle { radius: 6; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: win.chromeIconUrl(win.visibility === Window.Maximized ? "restore" : "max", String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 12; height: 12; fillMode: Image.PreserveAspectFit
                            }
                        }
                        Button {
                            implicitWidth: 38; implicitHeight: 32
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: Qt.quit()
                            background: Rectangle { radius: 6; color: parent.hovered ? "#E81123" : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: win.chromeIconUrl("close", parent.hovered ? "#FFFFFF" : String(Theme.secondary))
                                sourceSize: Qt.size(24, 24); width: 13; height: 13; fillMode: Image.PreserveAspectFit
                            }
                        }
                    }
                }

                // True-centered Global Search Bar with generous top/bottom margin
                TextField {
                    id: globalSearch
                    anchors.centerIn: parent
                    width: Math.min(360, Math.max(220, parent.width * 0.32))
                    height: 32
                    leftPadding: 34; rightPadding: 12
                    placeholderText: "搜索教材、单元或任务…"
                    placeholderTextColor: Theme.muted
                    color: Theme.ink
                    font.family: Theme.fontFamily; font.pixelSize: 12
                    onTextChanged: if (typeof studio !== "undefined" && studio) studio.search(text)
                    onAccepted: win.page = 2
                    background: Rectangle {
                        radius: 16
                        color: Theme.surface
                        border.width: globalSearch.activeFocus ? 1.5 : 1
                        border.color: globalSearch.activeFocus ? Theme.accent : Theme.line
                        Behavior on border.color { ColorAnimation { duration: 100 } }
                    }
                    Image {
                        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                        source: win.chromeIconUrl("search", String(Theme.muted))
                        sourceSize: Qt.size(28, 28)
                        width: 14; height: 14
                        fillMode: Image.PreserveAspectFit
                    }
                }
            }

            // Main Body: Left Collapsible Sidebar + Right Inset Rounded Workspace
            RowLayout {
                Layout.fillWidth: true; Layout.fillHeight: true
                spacing: 0

                // Left Collapsible NavigationView Sidebar
                Item {
                    Layout.preferredWidth: win.sidebarExpanded ? 232 : 66
                    Layout.fillHeight: true
                    Behavior on Layout.preferredWidth { NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.topMargin: 6; anchors.bottomMargin: 14
                        spacing: 4

                        // Hamburger Toggle Button
                        Button {
                            Layout.preferredWidth: 38; Layout.preferredHeight: 34
                            Layout.alignment: win.sidebarExpanded ? Qt.AlignLeft : Qt.AlignHCenter
                            hoverEnabled: true
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: win.sidebarExpanded = !win.sidebarExpanded
                            background: Rectangle { radius: 7; color: parent.hovered ? Theme.hover : "transparent" }
                            contentItem: Image {
                                anchors.centerIn: parent
                                source: win.chromeIconUrl("menu", String(Theme.secondary))
                                sourceSize: Qt.size(28, 28); width: 16; height: 16; fillMode: Image.PreserveAspectFit
                            }
                        }

                        SidebarItem {
                            Layout.fillWidth: true; text: "总览"; iconName: "home"
                            collapsed: !win.sidebarExpanded
                            selected: win.page === 0
                            onClicked: win.page = 0
                        }
                        SidebarItem {
                            Layout.fillWidth: true; text: "我的教材"; iconName: "books"
                            collapsed: !win.sidebarExpanded
                            selected: win.page === 1
                            badge: (win.st.textbooks && win.st.textbooks.length > 0) ? String(win.st.textbooks.length) : ""
                            onClicked: win.page = 1
                        }
                        SidebarItem {
                            Layout.fillWidth: true; text: "课程任务"; iconName: "tasks"
                            collapsed: !win.sidebarExpanded
                            selected: win.page === 2
                            badge: win.st.totalTasks > 0 ? String(win.st.totalTasks) : ""
                            onClicked: { studio.chooseUnit("all"); win.page = 2 }
                        }
                        SidebarItem {
                            Layout.fillWidth: true; text: "运行日志"; iconName: "logs"
                            collapsed: !win.sidebarExpanded
                            selected: win.page === 3
                            onClicked: win.page = 3
                        }
                        SidebarItem {
                            Layout.fillWidth: true; text: "设置"; iconName: "settings"
                            collapsed: !win.sidebarExpanded
                            selected: false
                            onClicked: { settingsDlg.show(); settingsDlg.raise(); settingsDlg.requestActivate() }
                        }
                        SidebarItem {
                            Layout.fillWidth: true; text: "新手必看"; iconName: "guide"
                            collapsed: !win.sidebarExpanded
                            selected: false
                            onClicked: { guideDlg.show(); guideDlg.raise(); guideDlg.requestActivate() }
                        }

                        // Expanded Unit Quick Navigator
                        Rectangle {
                            visible: win.sidebarExpanded && win.st.units && win.st.units.length > 0
                            Layout.fillWidth: true; height: 1; color: Theme.subtleLine
                            Layout.topMargin: 8; Layout.bottomMargin: 6
                        }
                        RowLayout {
                            visible: win.sidebarExpanded && win.st.units && win.st.units.length > 0
                            Layout.fillWidth: true; Layout.leftMargin: 8; Layout.rightMargin: 6; Layout.bottomMargin: 2
                            Text { text: "课程目录"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium; Layout.fillWidth: true }
                            Text { text: (win.st.units ? win.st.units.length : 0) + " 单元"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11 }
                        }
                        ListView {
                            id: unitList
                            visible: win.sidebarExpanded && win.st.units && win.st.units.length > 0
                            Layout.fillWidth: true; Layout.fillHeight: true
                            clip: true; spacing: 3; model: win.st.units || []
                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                            delegate: Button {
                                id: uBtn
                                required property var modelData
                                readonly property bool sel: win.page === 2 && win.st.activeUnit === modelData.name
                                width: unitList.width; height: 36; leftPadding: 10; rightPadding: 10; hoverEnabled: true
                                HoverHandler { cursorShape: Qt.PointingHandCursor }
                                onClicked: { studio.chooseUnit(modelData.name); win.page = 2 }
                                background: Rectangle {
                                    radius: 6; color: uBtn.sel ? Theme.navigation : uBtn.hovered ? Theme.hover : "transparent"
                                    Behavior on color { ColorAnimation { duration: 100 } }
                                }
                                contentItem: RowLayout {
                                    spacing: 6
                                    Text { text: uBtn.modelData.name; color: uBtn.sel ? Theme.ink : Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: uBtn.sel ? Font.DemiBold : Font.Normal; Layout.fillWidth: true; elide: Text.ElideRight }
                                    Text { text: uBtn.modelData.done + "/" + uBtn.modelData.total; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11 }
                                }
                            }
                        }

                        Item {
                            visible: !(win.sidebarExpanded && win.st.units && win.st.units.length > 0)
                            Layout.fillHeight: true
                        }

                        // Bottom Account Card with Quick Switch Menu (Dark Mode remains in Settings)
                        Rectangle {
                            id: accountPill
                            Layout.fillWidth: true
                            implicitHeight: 44
                            radius: 8
                            color: accHover.hovered ? Theme.hover : Theme.surface
                            border.color: accHover.hovered ? Theme.accent : Theme.line; border.width: 1
                            Behavior on color { ColorAnimation { duration: 100 } }
                            HoverHandler { id: accHover; cursorShape: Qt.PointingHandCursor }
                            ToolTip.visible: accHover.hovered && !sideEyeBtn.hovered
                            ToolTip.delay: 400
                            ToolTip.text: "点击切换账号或管理登录态"
                            MouseArea {
                                anchors.fill: parent
                                onClicked: accountMenu.open()
                            }

                            Menu {
                                id: accountMenu
                                y: -height - 6
                                background: Rectangle {
                                    implicitWidth: 168
                                    radius: 8
                                    color: Theme.surface
                                    border.color: Theme.line; border.width: 1
                                }
                                MenuItem {
                                    text: "切换账号"
                                    enabled: !win.st.busy
                                    onTriggered: if (typeof studio !== "undefined" && studio) studio.switchAccount()
                                }
                                MenuItem {
                                    text: "清除登录缓存"
                                    enabled: !win.st.busy
                                    onTriggered: if (typeof studio !== "undefined" && studio) studio.clearAuthCache()
                                }
                                MenuItem {
                                    text: "账号与模型设置"
                                    onTriggered: { settingsDlg.show(); settingsDlg.raise(); settingsDlg.requestActivate() }
                                }
                            }

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: win.sidebarExpanded ? 10 : 0
                                anchors.rightMargin: win.sidebarExpanded ? 8 : 0
                                spacing: 8

                                Item { Layout.fillWidth: !win.sidebarExpanded }
                                Rectangle {
                                    width: 24; height: 24; radius: 12
                                    color: Theme.navigation
                                    Text {
                                        anchors.centerIn: parent
                                        text: {
                                            var raw = String(win.st.accountRaw || "U")
                                            return raw.length > 0 ? raw.charAt(0).toUpperCase() : "U"
                                        }
                                        color: Theme.accent
                                        font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Bold
                                    }
                                    Rectangle {
                                        width: 7; height: 7; radius: 3.5
                                        anchors { right: parent.right; bottom: parent.bottom }
                                        border.color: Theme.surface; border.width: 1
                                        color: win.st.error ? Theme.error : win.st.busy ? Theme.accent : win.st.ready ? Theme.success : Theme.muted
                                    }
                                }
                                Item { Layout.fillWidth: !win.sidebarExpanded }

                                ColumnLayout {
                                    visible: win.sidebarExpanded
                                    Layout.fillWidth: true
                                    spacing: 0
                                    Text {
                                        text: win.revealAccount ? (win.st.accountRaw || win.st.account || "") : (win.st.account || "")
                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium
                                        elide: Text.ElideRight; Layout.fillWidth: true
                                    }
                                    Text {
                                        text: (win.st.status || "就绪") + " · 点击切换"
                                        color: win.st.error ? Theme.error : Theme.muted
                                        font.family: Theme.fontFamily; font.pixelSize: 10
                                        elide: Text.ElideRight; Layout.fillWidth: true
                                    }
                                }

                                Button {
                                    id: sideEyeBtn
                                    visible: win.sidebarExpanded && !!(win.st.accountRaw && win.st.accountRaw !== "未配置账号")
                                    implicitWidth: 22; implicitHeight: 22; padding: 0; hoverEnabled: true
                                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                                    onClicked: win.revealAccount = !win.revealAccount
                                    background: Rectangle { radius: 4; color: sideEyeBtn.hovered ? Theme.hover : "transparent" }
                                    contentItem: Image {
                                        anchors.centerIn: parent; width: 13; height: 13; sourceSize: Qt.size(26, 26)
                                        source: win.eyeIconUrl(win.revealAccount, String(sideEyeBtn.hovered ? Theme.ink : Theme.muted))
                                        fillMode: Image.PreserveAspectFit
                                    }
                                }
                            }
                        }
                    }
                }

                // Right Rounded Inset Workspace Sheet
                Rectangle {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Layout.rightMargin: 14; Layout.bottomMargin: 14
                    radius: 10
                    color: Theme.canvas
                    border.color: Theme.line; border.width: 1
                    clip: true

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 26; anchors.rightMargin: 26; anchors.topMargin: 22; anchors.bottomMargin: 20
                        spacing: 16

                        // Error Banner
                        Rectangle {
                            visible: !!(win.st.error && win.st.error !== "")
                            Layout.fillWidth: true; implicitHeight: errTxt.implicitHeight + 18; radius: 8
                            color: Theme.dark ? Qt.rgba(0.95, 0.55, 0.51, 0.12) : Qt.rgba(0.85, 0.19, 0.15, 0.08)
                            border.color: Theme.error
                            Text { id: errTxt; anchors.fill: parent; anchors.margins: 9; text: win.st.error || ""; color: Theme.error; font.family: Theme.fontFamily; font.pixelSize: 12; wrapMode: Text.Wrap }
                        }

                        // ==========================================
                        // PAGE 0: 总览 (Bento Dashboard)
                        // ==========================================
                        ColumnLayout {
                            visible: win.page === 0
                            Layout.fillWidth: true; Layout.fillHeight: true
                            spacing: 16

                            // Header + Toolbar
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 4
                                Text {
                                    text: "课程总览与自动化"
                                    color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 24; font.weight: Font.DemiBold
                                }
                                Text {
                                    text: "管理 U校园 5.0 教材进度、AI 自动作答与语音合成"
                                    color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true; spacing: 10
                                Rectangle {
                                    radius: 8
                                    color: Theme.surface
                                    border.color: Theme.line; border.width: 1
                                    implicitHeight: 34
                                    implicitWidth: bookSummaryRow.implicitWidth + 24
                                    RowLayout {
                                        id: bookSummaryRow
                                        anchors.centerIn: parent
                                        spacing: 8
                                        Rectangle {
                                            width: 7; height: 7; radius: 3.5
                                            color: (win.st.textbooks && win.st.textbooks.length > 0) ? Theme.success : Theme.muted
                                        }
                                        Text {
                                            text: (win.st.textbooks && win.st.textbooks.length > 0)
                                                ? ("已读取 " + win.st.textbooks.length + " 本教材" + ((win.st.units && win.st.units.length > 0) ? (" · " + win.st.units.length + " 个单元") : ""))
                                                : (win.st.ready ? "暂未读取到教材" : "正在读取教材列表…")
                                            color: Theme.ink
                                            font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
                                        }
                                    }
                                }
                                Item { Layout.fillWidth: true }
                                FluentButton {
                                    visible: !!win.st.busy
                                    text: "停止处理"; destructive: true
                                    onClicked: studio.stop()
                                }
                                FluentButton {
                                    text: "刷新教材"; primary: true
                                    enabled: !!win.st.ready && !win.st.busy
                                    onClicked: studio.scanTextbooks()
                                }
                                FluentButton {
                                    text: "重启浏览器"
                                    enabled: !win.st.busy
                                    onClicked: studio.restartBrowser()
                                }
                            }

                            // Bento Split: Left Cards (~66%) + Right Status (~34%)
                            RowLayout {
                                Layout.fillWidth: true; Layout.fillHeight: true
                                spacing: 16

                                // Left Column: Unit Cards / Textbook Cards + Quick Config
                                ColumnLayout {
                                    Layout.fillWidth: true; Layout.fillHeight: true
                                    spacing: 14

                                    // Unit Progress Cards Grid (when units scanned)
                                    GridView {
                                        id: dashUnitGrid
                                        visible: win.st.units && win.st.units.length > 0
                                        Layout.fillWidth: true; Layout.fillHeight: true
                                        clip: true
                                        readonly property int cols: Math.max(1, Math.floor(width / 250))
                                        readonly property int cardW: Math.min(320, Math.max(210, Math.floor(width / cols) - 14))
                                        cellWidth: cardW + 14
                                        cellHeight: 136
                                        model: win.st.units || []
                                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                                        delegate: Item {
                                            id: duCell
                                            required property var modelData
                                            readonly property real ratio: modelData.total > 0 ? modelData.done / modelData.total : 0
                                            readonly property bool completed: modelData.total > 0 && modelData.done >= modelData.total
                                            readonly property bool inProgress: !completed && modelData.done > 0
                                            width: dashUnitGrid.cardW; height: 124

                                            Rectangle {
                                                anchors.fill: parent; radius: 10
                                                color: Theme.surface
                                                border.color: duHover.hovered ? Theme.accent : Theme.line
                                                border.width: 1
                                                Behavior on border.color { ColorAnimation { duration: 100 } }
                                                HoverHandler { id: duHover; cursorShape: Qt.PointingHandCursor }
                                                MouseArea {
                                                    anchors.fill: parent
                                                    onClicked: { studio.chooseUnit(duCell.modelData.name); win.page = 2 }
                                                }

                                                ColumnLayout {
                                                    anchors.fill: parent; anchors.margins: 16; spacing: 10
                                                    Text {
                                                        text: duCell.modelData.name || ""
                                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 15; font.weight: Font.DemiBold
                                                        elide: Text.ElideRight; Layout.fillWidth: true
                                                    }
                                                    Rectangle {
                                                        radius: 10; implicitWidth: stPillTxt.implicitWidth + 16; implicitHeight: 22
                                                        color: duCell.completed ? (Theme.dark ? "#1B3A24" : "#E7F6EC")
                                                             : duCell.inProgress ? (Theme.dark ? "#1B2E4B" : "#E8F2FC")
                                                             : Theme.raised
                                                        Text {
                                                            id: stPillTxt; anchors.centerIn: parent
                                                            text: duCell.completed ? "已完成" : duCell.inProgress ? "进行中" : "未开始"
                                                            color: duCell.completed ? Theme.success : duCell.inProgress ? Theme.accent : Theme.muted
                                                            font.family: Theme.fontFamily; font.pixelSize: 11; font.weight: Font.Medium
                                                        }
                                                    }
                                                    RowLayout {
                                                        Layout.fillWidth: true; spacing: 10
                                                        Rectangle {
                                                            Layout.fillWidth: true; height: 6; radius: 3; color: Theme.subtleLine
                                                            Rectangle {
                                                                height: 6; radius: 3
                                                                color: duCell.completed ? Theme.success : Theme.accentFill
                                                                width: parent.width * duCell.ratio
                                                            }
                                                        }
                                                        Text {
                                                            text: Math.round(duCell.ratio * 100) + "%"
                                                            color: Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium
                                                        }
                                                    }
                                                    Text {
                                                        text: duCell.modelData.done + " / " + duCell.modelData.total + " 项已完成"
                                                        color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
                                                    }
                                                }
                                            }
                                        }
                                    }

                                    // Fallback when no units scanned yet: show Textbook Quick Cards or Connection Hint
                                    Item {
                                        visible: !win.st.units || win.st.units.length === 0
                                        Layout.fillWidth: true; Layout.fillHeight: true

                                        GridView {
                                            id: dashBookGrid
                                            visible: win.st.textbooks && win.st.textbooks.length > 0
                                            anchors.fill: parent; clip: true
                                            readonly property int cols: Math.max(1, Math.floor(width / 260))
                                            readonly property int cardW: Math.min(300, Math.max(220, Math.floor(width / cols) - 14))
                                            cellWidth: cardW + 14
                                            cellHeight: 248
                                            model: win.st.textbooks || []
                                            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                                            delegate: Item {
                                                id: dbCell
                                                required property var modelData
                                                width: dashBookGrid.cardW; height: 236
                                                Rectangle {
                                                    anchors.fill: parent; radius: 10
                                                    color: Theme.surface
                                                    border.color: dbH.hovered ? Theme.accent : Theme.line; border.width: 1
                                                    HoverHandler { id: dbH }
                                                    ColumnLayout {
                                                        anchors.fill: parent; anchors.margins: 12; spacing: 8
                                                        Rectangle {
                                                            Layout.fillWidth: true; Layout.preferredHeight: 122; radius: 7; color: Theme.raised; clip: true
                                                            Image { id: dcov; anchors.fill: parent; source: dbCell.modelData.coverPath || ""; fillMode: Image.PreserveAspectCrop; asynchronous: true; smooth: true; visible: status === Image.Ready }
                                                            Text { anchors.centerIn: parent; visible: dcov.status !== Image.Ready; text: "暂无封面"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12 }
                                                        }
                                                        Text {
                                                            Layout.fillWidth: true; text: dbCell.modelData.title || "未命名教材"
                                                            color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.DemiBold
                                                            elide: Text.ElideRight
                                                        }
                                                        FluentButton {
                                                            Layout.fillWidth: true; implicitHeight: 32; text: "进入并扫描"; primary: true
                                                            enabled: !!win.st.ready && !win.st.busy
                                                            onClicked: studio.openTextbook(dbCell.modelData.id, true)
                                                        }
                                                    }
                                                }
                                            }
                                        }

                                        Rectangle {
                                            visible: !win.st.textbooks || win.st.textbooks.length === 0
                                            anchors.fill: parent; radius: 10
                                            color: Theme.surface; border.color: Theme.line; border.width: 1
                                            ColumnLayout {
                                                anchors.centerIn: parent; spacing: 8
                                                Text {
                                                    text: win.st.ready ? "选择左侧教材或点击「刷新教材」" : "正在连接 U校园 5.0…"
                                                    color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 15; font.weight: Font.DemiBold
                                                    Layout.alignment: Qt.AlignHCenter
                                                }
                                                Text {
                                                    text: win.st.ready ? "进入教材后将自动展示各单元实时进度卡片" : "请在弹出的浏览器中确认登录状态"
                                                    color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
                                                    Layout.alignment: Qt.AlignHCenter
                                                }
                                            }
                                        }
                                    }
                                }

                                // Right Column: System Status & Live Mini Logs Card
                                Rectangle {
                                    Layout.preferredWidth: 292; Layout.fillHeight: true
                                    radius: 10
                                    color: Theme.surface
                                    border.color: Theme.line; border.width: 1

                                    ColumnLayout {
                                        anchors.fill: parent; anchors.margins: 18; spacing: 14

                                        Text {
                                            text: "运行状态"
                                            color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 15; font.weight: Font.DemiBold
                                        }

                                        ColumnLayout {
                                            Layout.fillWidth: true; spacing: 4
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Rectangle { width: 8; height: 8; radius: 4; color: win.st.error ? Theme.error : win.st.busy ? Theme.accent : win.st.ready ? Theme.success : Theme.muted }
                                                Text { text: "浏览器会话"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; Layout.fillWidth: true }
                                                Text { text: win.st.status || "初始化"; color: win.st.error ? Theme.error : Theme.secondary; font.family: Theme.fontFamily; font.pixelSize: 12 }
                                            }
                                            Text {
                                                text: "账号：" + (win.revealAccount ? (win.st.accountRaw || win.st.account || "") : (win.st.account || ""))
                                                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
                                            }
                                        }

                                        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.subtleLine }

                                        ColumnLayout {
                                            Layout.fillWidth: true; spacing: 6
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Text { text: "大模型接口"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; Layout.fillWidth: true }
                                                Button {
                                                    visible: !!win.st.apiConfigured
                                                    enabled: !win.st.apiTesting
                                                    implicitHeight: 24; leftPadding: 10; rightPadding: 10; hoverEnabled: true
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
                                            Text {
                                                text: win.st.model || "未配置"
                                                color: win.st.apiConfigured ? Theme.accent : Theme.muted
                                                font.family: Theme.fontFamily; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
                                            }
                                        }

                                        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.subtleLine }

                                        ColumnLayout {
                                            Layout.fillWidth: true; spacing: 6
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text { text: "总体进度"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium; Layout.fillWidth: true }
                                                Text { text: (win.completionRate * 100).toFixed(1) + "%"; color: Theme.ink; font.family: "Segoe UI Variable Display"; font.pixelSize: 13; font.weight: Font.DemiBold }
                                            }
                                            Rectangle {
                                                Layout.fillWidth: true; height: 6; radius: 3; color: Theme.subtleLine
                                                Rectangle { height: 6; radius: 3; color: Theme.accentFill; width: parent.width * win.completionRate }
                                            }
                                            Text {
                                                text: "已完成 " + ((win.st.counts && win.st.counts.done) || 0) + " / " + ((win.st.counts && win.st.counts.all) || 0) + " 项"
                                                color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12
                                            }
                                        }

                                        // Embedded Live Mini Log Box
                                        Rectangle {
                                            Layout.fillWidth: true; Layout.fillHeight: true
                                            radius: 8
                                            color: Theme.raised
                                            border.color: Theme.subtleLine; border.width: 1
                                            clip: true

                                            MouseArea {
                                                anchors.fill: parent
                                                cursorShape: Qt.PointingHandCursor
                                                onClicked: win.page = 3
                                            }

                                            ColumnLayout {
                                                anchors.fill: parent; anchors.margins: 10; spacing: 4
                                                Repeater {
                                                    model: win.miniLogs
                                                    Text {
                                                        required property var modelData
                                                        Layout.fillWidth: true
                                                        text: "[" + (modelData.time || "") + "] " + (modelData.message || "")
                                                        font.family: "Consolas"; font.pixelSize: 11
                                                        color: modelData.level === "error" ? Theme.error
                                                             : modelData.level === "warning" ? Theme.warning
                                                             : modelData.level === "success" ? Theme.success
                                                             : Theme.secondary
                                                        elide: Text.ElideRight
                                                    }
                                                }
                                                Text {
                                                    visible: win.miniLogs.length === 0
                                                    text: "暂无运行日志…"
                                                    font.family: "Consolas"; font.pixelSize: 11; color: Theme.muted
                                                }
                                                Item { Layout.fillHeight: true }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // ==========================================
                        // PAGE 1: 我的教材
                        // ==========================================
                        ColumnLayout {
                            visible: win.page === 1
                            Layout.fillWidth: true; Layout.fillHeight: true
                            spacing: 14

                            RowLayout {
                                Layout.fillWidth: true; spacing: 10
                                ColumnLayout {
                                    spacing: 3
                                    Text { text: "我的教材"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 24; font.weight: Font.DemiBold }
                                    Text {
                                        text: (win.st.textbooks && win.st.textbooks.length > 0) ? ("共读取到 " + win.st.textbooks.length + " 本教材，点击「进入并扫描」读取单元任务") : "登录后自动从 U校园 5.0 读取教材列表与封面"
                                        color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13
                                    }
                                }
                                Item { Layout.fillWidth: true }
                                FluentButton { text: "刷新我的教材"; primary: true; enabled: !!win.st.ready && !win.st.busy; onClicked: studio.scanTextbooks() }
                                FluentButton { text: "重启浏览器"; quiet: true; enabled: !win.st.busy; onClicked: studio.restartBrowser() }
                            }

                            Item {
                                Layout.fillWidth: true; Layout.fillHeight: true
                                GridView {
                                    id: bookGrid
                                    anchors.fill: parent; clip: true
                                    readonly property int cols: Math.max(1, Math.floor(width / 260))
                                    readonly property int cardW: Math.min(300, Math.max(220, Math.floor(width / cols) - 16))
                                    cellWidth: cardW + 16
                                    cellHeight: 312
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
                                                    FluentButton { Layout.fillWidth: true; implicitHeight: 34; text: "进入并扫描"; primary: true; enabled: !!win.st.ready && !win.st.busy; onClicked: { studio.openTextbook(bCell.modelData.id, true); win.page = 2 } }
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
                        }

                        // ==========================================
                        // PAGE 2: 课程任务
                        // ==========================================
                        ColumnLayout {
                            visible: win.page === 2
                            Layout.fillWidth: true; Layout.fillHeight: true
                            spacing: 12

                            RowLayout {
                                Layout.fillWidth: true; spacing: 10
                                ColumnLayout {
                                    spacing: 3
                                    Text { text: win.st.activeUnit === "all" ? "全部课程任务" : win.st.activeUnit; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 24; font.weight: Font.DemiBold }
                                    Text { text: "勾选任务后点击右下角「开始处理」，或使用「处理当前页」"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13 }
                                }
                                Item { Layout.fillWidth: true }
                                FluentButton { text: "扫描全部单元"; primary: true; enabled: !!win.st.ready && !win.st.busy; onClicked: studio.scanAllUnits() }
                                FluentButton { text: "处理当前页"; enabled: !!win.st.ready && !win.st.busy; onClicked: { studio.solveCurrentPage(); win.page = 3 } }
                            }

                            // Course Overview Stat Card
                            Rectangle {
                                Layout.fillWidth: true; implicitHeight: 72; radius: 10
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
                                                Layout.fillWidth: true; spacing: 2
                                                Text {
                                                    text: modelData.label; color: Theme.muted
                                                    font.family: Theme.fontFamily; font.pixelSize: 12; font.weight: Font.Medium
                                                    Layout.alignment: Qt.AlignHCenter
                                                }
                                                RowLayout {
                                                    Layout.alignment: Qt.AlignHCenter; spacing: 4
                                                    Text {
                                                        text: String((win.st.counts && win.st.counts[modelData.key]) || 0)
                                                        color: modelData.tone; font.family: "Segoe UI Variable Display"; font.pixelSize: 21; font.weight: Font.DemiBold
                                                        Layout.alignment: Qt.AlignBaseline
                                                    }
                                                    Text { text: "项"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 11; Layout.alignment: Qt.AlignBaseline }
                                                }
                                            }
                                            Rectangle { width: 1; height: 30; color: Theme.subtleLine }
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
                                            Rectangle { height: 7; radius: 3.5; color: Theme.accentFill; width: parent.width * win.completionRate }
                                        }
                                    }
                                }
                            }

                            // Tasks List Card
                            Rectangle {
                                Layout.fillWidth: true; Layout.fillHeight: true; radius: 10
                                color: Theme.surface; border.color: Theme.line; border.width: 1
                                ColumnLayout {
                                    anchors.fill: parent; spacing: 0
                                    RowLayout {
                                        Layout.fillWidth: true; Layout.margins: 10; spacing: 8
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
                                                        anchors.centerIn: parent; text: tRow.modelData.gradedText || ""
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

                            // Bottom Execution Bar
                            Rectangle {
                                Layout.fillWidth: true; implicitHeight: 58; radius: 10
                                color: Theme.surface; border.color: Theme.line; border.width: 1
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 18; anchors.rightMargin: 14; spacing: 14
                                    Text {
                                        text: win.st.busy ? ("运行中：" + win.st.status) : (win.st.selectedCount > 0 ? ("已选择 " + win.st.selectedCount + " 项任务") : "点击上方任务行进行勾选")
                                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
                                        Layout.fillWidth: true
                                    }
                                    Button {
                                        id: exclBtn
                                        visible: !win.st.busy
                                        implicitHeight: 32; leftPadding: 10; rightPadding: 12; hoverEnabled: true
                                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                                        onClicked: studio.setExcludeUngraded(!win.st.excludeUngraded)
                                        background: Rectangle {
                                            radius: 7; color: exclBtn.hovered ? Theme.hover : Theme.canvas
                                            border.width: 1; border.color: win.st.excludeUngraded ? Theme.accent : Theme.line
                                        }
                                        contentItem: RowLayout {
                                            spacing: 8
                                            Rectangle {
                                                width: 15; height: 15; radius: 4
                                                color: win.st.excludeUngraded ? Theme.accentFill : "transparent"
                                                border.width: 1.5; border.color: win.st.excludeUngraded ? Theme.accentFill : Theme.muted
                                                Text { anchors.centerIn: parent; visible: !!win.st.excludeUngraded; text: "✓"; color: "white"; font.pixelSize: 10; font.weight: Font.Bold }
                                            }
                                            Text { text: "排除不计分题目"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 12 }
                                        }
                                    }
                                    FluentButton {
                                        Layout.preferredWidth: 138; implicitHeight: 38
                                        text: win.st.busy ? "停止处理" : "开始处理"
                                        primary: !win.st.busy; destructive: !!win.st.busy
                                        enabled: win.st.busy || (win.st.ready && win.st.selectedCount > 0)
                                        onClicked: {
                                            if (win.st.busy) studio.stop()
                                            else { studio.runSelected(); win.page = 3 }
                                        }
                                    }
                                }
                            }
                        }

                        // ==========================================
                        // PAGE 3: 运行日志
                        // ==========================================
                        ColumnLayout {
                            visible: win.page === 3
                            Layout.fillWidth: true; Layout.fillHeight: true
                            spacing: 12

                            RowLayout {
                                Layout.fillWidth: true; spacing: 10
                                ColumnLayout {
                                    spacing: 3
                                    Text { text: "运行日志"; color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 24; font.weight: Font.DemiBold }
                                    Text { text: ((win.st.logs ? win.st.logs.length : 0) + " 条运行记录"); color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 13 }
                                }
                                Item { Layout.fillWidth: true }
                                FluentButton {
                                    visible: !!win.st.busy
                                    text: "停止当前任务"; destructive: true
                                    onClicked: studio.stop()
                                }
                                FluentButton {
                                    text: "复制日志"
                                    enabled: (win.st.logs || []).length > 0
                                    onClicked: studio.copyLogs()
                                }
                            }

                            Rectangle {
                                Layout.fillWidth: true; Layout.fillHeight: true; radius: 10
                                color: Theme.surface; border.color: Theme.line; border.width: 1
                                ListView {
                                    id: logList
                                    anchors.fill: parent; anchors.margins: 12; clip: true
                                    model: win.st.logs || []
                                    onCountChanged: Qt.callLater(function() { if (count > 0) positionViewAtEnd() })
                                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                                    delegate: Rectangle {
                                        required property var modelData
                                        width: logList.width; height: Math.max(36, msgTxt.implicitHeight + 14)
                                        color: modelData.level === "error" ? Qt.rgba(0.85, 0.19, 0.15, 0.07) : modelData.level === "warning" ? Qt.rgba(0.69, 0.38, 0.0, 0.06) : "transparent"
                                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.subtleLine }
                                        RowLayout {
                                            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12; spacing: 14
                                            Text { text: modelData.time || ""; color: Theme.muted; font.family: "Consolas"; font.pixelSize: 12; Layout.preferredWidth: 64 }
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
                        }
                    }
                }
            }
        }

        // Native Edge Resize Handles (when not maximized)
        MouseArea {
            z: 100; visible: win.visibility !== Window.Maximized
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
            width: 5; cursorShape: Qt.SizeHorCursor
            onPressed: win.startSystemResize(Qt.LeftEdge)
        }
        MouseArea {
            z: 100; visible: win.visibility !== Window.Maximized
            anchors { right: parent.right; top: parent.top; bottom: parent.bottom; topMargin: 8; bottomMargin: 8 }
            width: 5; cursorShape: Qt.SizeHorCursor
            onPressed: win.startSystemResize(Qt.RightEdge)
        }
        MouseArea {
            z: 100; visible: win.visibility !== Window.Maximized
            anchors { top: parent.top; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
            height: 5; cursorShape: Qt.SizeVerCursor
            onPressed: win.startSystemResize(Qt.TopEdge)
        }
        MouseArea {
            z: 100; visible: win.visibility !== Window.Maximized
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
            height: 5; cursorShape: Qt.SizeVerCursor
            onPressed: win.startSystemResize(Qt.BottomEdge)
        }
    }

    // Startup Login Window (frameless rounded QQ/WeChat-style card, no separated titlebar)
    Window {
        id: loginWin
        width: 344; height: 468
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
            anchors.fill: cardRect; anchors.margins: -10; radius: 26
            color: Theme.dark ? "#22000000" : "#0A0F172A"
        }
        Rectangle {
            anchors.fill: cardRect; anchors.margins: -6; radius: 22
            color: Theme.dark ? "#33000000" : "#100F172A"
        }
        Rectangle {
            anchors.fill: cardRect; anchors.margins: -3; radius: 19
            color: Theme.dark ? "#44000000" : "#140F172A"
        }

        Rectangle {
            id: cardRect
            anchors.fill: parent
            anchors.margins: 12
            radius: 16
            clip: true
            border.color: Theme.line
            border.width: 1
            gradient: Gradient {
                GradientStop { position: 0.0; color: Theme.dark ? "#1E2636" : "#EAF3FF" }
                GradientStop { position: 0.38; color: Theme.dark ? "#1F2127" : "#F8FBFF" }
                GradientStop { position: 1.0; color: Theme.dark ? "#1E1F22" : "#FFFFFF" }
            }

            DragHandler {
                target: null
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
                anchors { fill: parent; leftMargin: 28; rightMargin: 28; topMargin: 44; bottomMargin: 32 }
                spacing: 14

                ColumnLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 8
                    Image {
                        source: "app_icon.png"
                        Layout.alignment: Qt.AlignHCenter
                        Layout.preferredWidth: 60; Layout.preferredHeight: 60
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
                    Layout.topMargin: 14
                    spacing: 6
                    Text {
                        text: "账号"
                        color: Theme.ink; font.family: Theme.fontFamily; font.pixelSize: 13; font.weight: Font.Medium
                    }
                    TextField {
                        id: loginUser
                        Layout.fillWidth: true; implicitHeight: 40
                        leftPadding: 12; rightPadding: 12
                        text: String((win.st.config && win.st.config.username) || "")
                        placeholderText: "请输入 U校园 账号"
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
                    implicitHeight: 42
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
