import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FloatingHudCard {
    id: brief
    required property var viewData
    property bool showInfoButton: true
    property bool profileOpen: false
    signal infoRequested()
    width: 274
    height: information.implicitHeight + 20
    activeBorderWidth: 1.5

    ColumnLayout {
        id: information
        z: 1
        anchors.fill: parent
        anchors.leftMargin: 17
        anchors.rightMargin: 11
        anchors.topMargin: 10
        anchors.bottomMargin: 10
        spacing: 7

        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Text {
                text: brief.viewData.unitId || ""
                color: Theme.canvasGlassInk
                font.family: Theme.fontDisplay
                font.pixelSize: Theme.textLg
                font.weight: Font.DemiBold
                elide: Text.ElideRight
            }
            Rectangle {
                visible: (brief.viewData.pointsText || "").length > 0
                implicitWidth: ptsTxt.implicitWidth + 10
                implicitHeight: 19
                radius: height / 2
                color: Theme.canvasGlassSubtle
                Text {
                    id: ptsTxt
                    anchors.centerIn: parent
                    text: brief.viewData.pointsText || ""
                    color: Theme.canvasGlassInkSecondary
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                }
            }
            Item { Layout.fillWidth: true }
            Loader {
                active: brief.showInfoButton
                visible: active
                sourceComponent: Button {
                    id: quickEdit
                    hoverEnabled: true
                    objectName: "hudInfoButton"
                    implicitWidth: editLabel.implicitWidth + 14
                    implicitHeight: 23
                    onClicked: brief.infoRequested()
                    Accessible.name: "Open unit details and attribute editor in sidebar"
                    ConsoleToolTip {
                        host: quickEdit
                        showing: quickEdit.hovered
                        text: quickEdit.Accessible.name
                        delay: 400
                        canvasStyle: true
                    }
                    background: Rectangle {
                        radius: Theme.radiusSm
                        color: brief.profileOpen ? Theme.canvasSelectionSoft
                               : quickEdit.hovered ? Theme.canvasGlassHover : Theme.canvasGlassSubtle
                        border.color: brief.profileOpen || quickEdit.visualFocus
                                      ? Theme.overlaySelection : Theme.canvasGlassBorder
                    }
                    contentItem: Text {
                        id: editLabel
                        text: "Info"
                        font.family: Theme.fontBody
                        font.pixelSize: Theme.textXs
                        font.weight: Font.DemiBold
                        color: brief.profileOpen
                               ? Theme.overlaySelection : Theme.canvasGlassInkSecondary
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }

        ColumnLayout {
            visible: (brief.viewData.name || "").length > 0 || (brief.viewData.classification || "").length > 0
            Layout.fillWidth: true
            spacing: 1
            Text {
                visible: (brief.viewData.name || "").length > 0
                text: brief.viewData.name || ""
                color: Theme.canvasGlassInk
                font.pixelSize: Theme.textSm
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
            Text {
                visible: (brief.viewData.classification || "").length > 0
                text: brief.viewData.classification || ""
                color: Theme.canvasGlassInkSecondary
                font.pixelSize: Theme.textXs
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
        }

        Flow {
            visible: (brief.viewData.statusTags || []).length > 0
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: brief.viewData.statusTags || []
                Rectangle {
                    required property string modelData
                    implicitWidth: stTxt.implicitWidth + 10
                    implicitHeight: 18
                    radius: height / 2
                    color: Theme.canvasGlassSubtle
                    Text {
                        id: stTxt
                        anchors.centerIn: parent
                        text: modelData
                        color: modelData === "Wavering" ? Theme.canvasDanger : Theme.canvasWarning
                        font.pixelSize: Theme.textXs
                        font.weight: Font.DemiBold
                    }
                }
            }
        }

        // Kings of War army-list horizontal stat row (Sp Me Sh De US Att Ne Ht)
        StatStrip {
            Layout.fillWidth: true
            canvasStyle: true
            compact: true
            stats: brief.viewData.stats || []
        }

        Text {
            visible: (brief.viewData.rulesSummary || "").length > 0
            text: brief.viewData.rulesSummary || ""
            color: Theme.canvasGlassInkSecondary
            font.pixelSize: Theme.textXs
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }
    }
}
