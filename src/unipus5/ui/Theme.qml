pragma Singleton
import QtQuick

QtObject {
    property bool dark: false
    property string mode: "system"

    readonly property string fontFamily: Qt.application.font.family
    readonly property color canvas: dark ? "#131314" : "#F8F9FB"
    readonly property color sidebar: dark ? "#18191B" : "#F1F3F6"
    readonly property color surface: dark ? "#1E1F22" : "#FFFFFF"
    readonly property color raised: dark ? "#26282C" : "#F4F6F9"
    readonly property color hover: dark ? "#2C2F34" : "#E8ECF1"
    readonly property color line: dark ? "#32353B" : "#DFE3EA"
    readonly property color subtleLine: dark ? "#282A2F" : "#ECEFF4"
    readonly property color ink: dark ? "#E8EAED" : "#1F2328"
    readonly property color secondary: dark ? "#BDC1C6" : "#4E5663"
    readonly property color muted: dark ? "#8E949E" : "#76808F"
    readonly property color accent: dark ? "#8AB4F8" : "#1A73E8"
    readonly property color accentFill: "#1A73E8"
    readonly property color accentPressed: "#1557B0"
    readonly property color navigation: dark ? "#242D3C" : "#E8F0FE"
    readonly property color success: dark ? "#81C995" : "#188038"
    readonly property color error: dark ? "#F28B82" : "#D93025"
    readonly property color warning: dark ? "#FDD663" : "#B06000"
}
