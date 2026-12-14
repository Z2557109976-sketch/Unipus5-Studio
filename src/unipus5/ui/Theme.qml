pragma Singleton
import QtQuick

QtObject {
    property bool dark: false
    property string mode: "system"

    readonly property string fontFamily: Qt.application.font.family
    readonly property color shell: dark ? "#141518" : "#F3F4F6"
    readonly property color canvas: dark ? "#1A1B1F" : "#F9FAFB"
    readonly property color sidebar: dark ? "#141518" : "#F3F4F6"
    readonly property color surface: dark ? "#202227" : "#FFFFFF"
    readonly property color raised: dark ? "#282B32" : "#F3F5F8"
    readonly property color hover: dark ? "#2E3139" : "#EAECEF"
    readonly property color line: dark ? "#30333B" : "#E5E7EB"
    readonly property color subtleLine: dark ? "#272A31" : "#F0F2F5"
    readonly property color ink: dark ? "#F3F4F6" : "#111827"
    readonly property color secondary: dark ? "#D1D5DB" : "#4B5563"
    readonly property color muted: dark ? "#9CA3AF" : "#6B7280"
    readonly property color accent: dark ? "#60CDFF" : "#0067C0"
    readonly property color accentFill: dark ? "#0078D4" : "#0067C0"
    readonly property color accentPressed: dark ? "#005A9E" : "#004F98"
    readonly property color navigation: dark ? "#232B38" : "#E8F2FC"
    readonly property color success: dark ? "#6CCB5F" : "#0F7B0F"
    readonly property color error: dark ? "#FF99A4" : "#C42B1C"
    readonly property color warning: dark ? "#FCE100" : "#9D5D00"
}
