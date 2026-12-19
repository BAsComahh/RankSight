import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: control
    hoverEnabled: true
    property bool canvasStyle: false
    property bool primary: false
    property string variant: primary ? "primary" : "default"
    property bool active: false
    property real cornerRadius: Theme.radiusMd
    property string shortcut: ""
    property string tooltipText: ""
    property string iconKind: ""
    readonly property bool disabledPrimary: variant === "primary" && !enabled
    readonly property color labelColor: {
        if (disabledPrimary) return Theme.primaryDisabledText
        if (control.variant === "primary") return Theme.primaryInk
        if (control.variant === "danger") return Theme.dangerInk
        if (control.variant === "dangerSubtle") return Theme.dangerText
        if (control.canvasStyle) return control.active ? Theme.overlaySelection : Theme.canvasGlassInk
        if (control.active) return Theme.selection
        return Theme.ink
    }

    implicitHeight: 34
    leftPadding: 12
    rightPadding: 12
    scale: control.enabled && control.down ? 0.985 : 1.0
    Behavior on scale { NumberAnimation { duration: 70 } }

    Accessible.name: text || tooltipText
    ConsoleToolTip {
        host: control
        showing: control.hovered
        text: control.tooltipText
        delay: 450
        canvasStyle: control.canvasStyle
    }

    background: Rectangle {
        radius: control.cornerRadius
        color: {
            if (control.disabledPrimary) return Theme.primaryDisabledBg
            if (control.variant === "primary") {
                return control.hovered ? Theme.primaryHover : Theme.primaryBg
            }
            if (control.variant === "danger") {
                return control.hovered ? Theme.dangerHover : Theme.danger
            }
            if (control.variant === "dangerSubtle") {
                return control.hovered ? Theme.dangerSoft : Theme.bgSubtle
            }
            if (control.canvasStyle) {
                if (control.active) return Theme.canvasSelectionSoft
                if (control.hovered) return Theme.canvasGlassHover
                return control.variant === "ghost" ? "transparent" : Theme.canvasGlassSubtle
            }
            if (control.variant === "subtle") {
                if (control.active) return Theme.accentSoft
                return control.hovered ? Theme.bgHover : Theme.bgSubtle
            }
            if (control.variant === "ghost") {
                if (control.active) return Theme.accentSoft
                return control.hovered ? Theme.bgElevated : "transparent"
            }
            if (control.active) return Theme.accentSoft
            return control.hovered ? Theme.bgElevated : Theme.bgSubtle
        }
        border.width: control.visualFocus ? 2 : 1
        border.color: {
            if (control.disabledPrimary) return Theme.primaryDisabledBorder
            if (control.visualFocus) return control.canvasStyle ? Theme.overlaySelection : Theme.selection
            if (control.variant === "primary") return control.hovered ? Theme.primaryHover : Theme.primaryBorder
            if (control.variant === "danger") return Theme.dangerHover
            if (control.variant === "dangerSubtle") return control.hovered ? Theme.danger : Theme.dangerBorder
            if (control.variant === "ghost" && !control.active && !control.hovered) return "transparent"
            if (control.canvasStyle) return control.active ? Theme.overlaySelection : Theme.canvasGlassBorder
            if (control.active) return Theme.accentBorder
            return control.hovered ? Theme.borderStrong : Theme.border
        }
        opacity: control.enabled || control.disabledPrimary ? 1 : 0.42
    }

    contentItem: RowLayout {
        spacing: control.text.length > 0 ? 6 : 0
        ConsoleIcon {
            visible: control.iconKind.length > 0
            Layout.alignment: Qt.AlignVCenter | (control.text.length > 0 ? Qt.AlignLeft : Qt.AlignHCenter)
            kind: control.iconKind
            ink: control.labelColor
            opacity: control.enabled || control.disabledPrimary ? 1 : 0.42
        }
        Text {
            visible: control.text.length > 0
            text: control.text
            font.family: Theme.fontBody
            font.pixelSize: Theme.textSm
            font.weight: (control.variant === "primary" || control.variant === "danger" || control.active)
                         ? Font.DemiBold : Font.Medium
            color: control.labelColor
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            Layout.fillWidth: true
            elide: Text.ElideRight
            opacity: control.enabled || control.disabledPrimary ? 1 : 0.42
        }
        Rectangle {
            visible: control.shortcut.length > 0
            implicitWidth: keyLabel.implicitWidth + 10
            implicitHeight: 18
            radius: Theme.radiusXs
            color: control.disabledPrimary ? Theme.keycapBg : control.variant === "primary" ? Theme.primaryKeyBg
                   : control.variant === "danger" ? Theme.dangerKeyBg : Theme.keycapBg
            border.color: control.disabledPrimary ? Theme.keycapBorder : control.variant === "primary" ? Theme.primaryKeyBorder
                          : control.variant === "danger" ? Theme.dangerKeyBorder : Theme.keycapBorder
            opacity: control.enabled || control.disabledPrimary ? 1 : 0.42
            Text {
                id: keyLabel
                anchors.centerIn: parent
                text: control.shortcut
                font.family: Theme.fontMono
                font.pixelSize: Theme.textXs
                color: control.variant === "primary" ? control.labelColor
                       : control.variant === "danger" ? Theme.dangerInk : Theme.inkMuted
            }
        }
    }
}
