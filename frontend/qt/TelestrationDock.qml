import MatchTheme 1.0
import QtQuick
import QtQuick.Controls

Rectangle {
    id: dock
    required property real maximumWidth
    width: Math.min(maximumWidth, tools.implicitWidth + 10)
    height: 40
    radius: height / 2
    color: Theme.canvasGlass
    border.color: Theme.telestrationDockBorder
    opacity: hover.hovered || telestration.drawing || telestration.paletteOpen ? 0.96 : 0.52
    Behavior on opacity { NumberAnimation { duration: 130 } }
    HoverHandler { id: hover }
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onPressed: mouse => {
            if (mouse.button === Qt.RightButton) telestration.exitDrawing()
        }
    }

    component Tool: ConsoleButton {
        width: 32
        height: 32
        padding: 0
        leftPadding: 0
        rightPadding: 0
        canvasStyle: true
        cornerRadius: 16
        variant: "ghost"
        focusPolicy: Qt.NoFocus
    }

    Row {
        id: tools
        anchors.centerIn: parent
        spacing: 2
        scale: Math.min(1, (dock.maximumWidth - 10) / Math.max(1, implicitWidth))

        Tool {
            objectName: "inkPointer"
            iconKind: "select"
            tooltipText: "Pointer"
            active: telestration.tool === "pointer"
            onClicked: telestration.selectPointer()
        }
        Tool {
            objectName: "inkLaser"
            iconKind: "laser"
            tooltipText: "Laser pen (fades after 2.5s · click again for colors)"
            active: telestration.tool === "laser"
            onClicked: telestration.selectLaser()
            Rectangle {
                x: 21
                y: 21
                width: 8
                height: 8
                radius: 4
                border.color: Theme.telestrationOutline
                color: Theme.inkColor(telestration.colorKey)
            }
        }
        Tool {
            objectName: "inkPen"
            iconKind: "pen"
            tooltipText: "Pen (click again for colors)"
            active: telestration.tool === "pen"
            onClicked: telestration.pressPen()
            Rectangle {
                x: 21
                y: 21
                width: 8
                height: 8
                radius: 4
                border.color: Theme.telestrationOutline
                color: Theme.inkColor(telestration.colorKey)
            }
        }
        Row {
            visible: telestration.paletteOpen && telestration.drawing
            Repeater {
                model: ["red", "amber", "cyan", "white"]
                delegate: AbstractButton {
                    id: swatch
                    required property string modelData
                    objectName: "inkColor_" + modelData
                    width: 27
                    height: 32
                    focusPolicy: Qt.NoFocus
                    hoverEnabled: true
                    text: modelData[0].toUpperCase() + modelData.slice(1)
                    onClicked: telestration.selectColor(modelData)
                    ConsoleToolTip {
                        host: swatch
                        showing: swatch.hovered
                        text: swatch.text
                        canvasStyle: true
                        delay: 450
                    }
                    background: Item {
                        Rectangle {
                            anchors.centerIn: parent
                            width: 23
                            height: 23
                            radius: 12
                            color: "transparent"
                            border.width: telestration.colorKey === swatch.modelData ? 2 : swatch.hovered ? 1 : 0
                            border.color: Theme.telestrationSwatchBorder
                            Rectangle {
                                anchors.centerIn: parent
                                width: 15
                                height: 15
                                radius: 8
                                color: Theme.inkColor(swatch.modelData)
                            }
                        }
                    }
                }
            }
        }
        Tool {
            objectName: "inkUndo"
            visible: telestration.hasPenStrokes
            iconKind: "undo"
            tooltipText: "Undo last stroke"
            onClicked: telestration.undoPen()
        }
        Tool {
            objectName: "inkClear"
            visible: telestration.hasAnyStrokes
            iconKind: "remove"
            tooltipText: "Clear all drawings"
            onClicked: telestration.clearAll()
        }
    }
}
