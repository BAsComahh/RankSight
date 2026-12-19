import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: bar
    required property var segments
    required property string selectedKey
    property string disabledKey: ""
    property string variant: "workflow"
    readonly property bool sidePicker: variant === "side"
    readonly property bool registration: variant === "registration"
    signal activated(string key)

    implicitWidth: buttons.implicitWidth + 6
    implicitHeight: registration ? 32 : 34
    radius: sidePicker ? Theme.radiusSm : Theme.radiusMd
    color: Theme.bgTrack

    RowLayout {
        id: buttons
        anchors.centerIn: parent
        width: bar.sidePicker ? bar.width - 6 : implicitWidth
        height: bar.sidePicker ? bar.height - 6 : implicitHeight
        spacing: bar.sidePicker ? 4 : 3

        Repeater {
            model: bar.segments
            Button {
                id: button
                required property var modelData
                readonly property bool selected: bar.selectedKey === modelData.key
                readonly property var mode: Theme.modeStyle(modelData.key)
                readonly property bool sideA: modelData.key === "A"
                readonly property color tone: sideA ? Theme.sideA : Theme.sideB
                readonly property color selectedFill: bar.sidePicker ? (sideA ? Theme.sideASoft : Theme.sideBSoft)
                                                      : bar.registration ? Theme.accent : Theme.bgElevated
                readonly property color selectedInk: bar.sidePicker ? Theme.ink
                                                     : bar.registration ? Theme.inkOnAccent : modelData.key === "what_if" ? Theme.ink : mode.ink

                objectName: bar.sidePicker ? "unitSide_" + modelData.key : ""
                text: modelData.label
                enabled: modelData.key !== bar.disabledKey
                implicitHeight: bar.registration ? 26 : 28
                leftPadding: bar.registration ? 11 : 12
                rightPadding: leftPadding
                Layout.fillWidth: bar.sidePicker
                Layout.fillHeight: bar.sidePicker
                onClicked: bar.activated(modelData.key)

                background: Rectangle {
                    radius: bar.sidePicker ? Theme.radiusXs : Theme.radiusSm
                    color: button.selected ? button.selectedFill : button.hovered ? Theme.bgSubtle : "transparent"
                    border.width: bar.registration || !button.selected ? 0 : 1
                    border.color: bar.sidePicker ? (button.sideA ? Theme.sideABorder : Theme.sideBBorder)
                                                 : button.mode.border
                }

                contentItem: RowLayout {
                    spacing: bar.sidePicker ? 6 : 0
                    Item { Layout.fillWidth: true }
                    Rectangle {
                        visible: bar.sidePicker
                        width: 7; height: 7; radius: 4
                        color: button.tone
                        opacity: button.selected ? 1.0 : 0.45
                    }
                    Text {
                        text: button.text
                        color: button.selected ? button.selectedInk : Theme.inkSecondary
                        font.family: Theme.fontBody
                        font.pixelSize: Theme.textSm
                        font.weight: button.selected ? Font.DemiBold : Font.Normal
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        opacity: bar.registration && !button.enabled ? 0.42 : 1
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }
    }
}
