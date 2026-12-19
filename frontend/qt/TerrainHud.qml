import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: hud
    property bool sidebarOpen: true
    signal sidebarRequested()
    property var terrainData: ({})
    property real centerX: 0.5
    property real centerY: 0.5
    property real cardX: 0.35
    property real cardY: 0.5
    property bool infoOpen: false
    property rect imageRect: Qt.rect(0, 0, width, height)
    readonly property color accentColor: (terrainData && terrainData.color) ? terrainData.color : Theme.modeTerrain

    readonly property real targetCardX: Math.max(8, Math.min(Math.max(8, width - brief.width - 8),
        imageRect.x + cardX * imageRect.width - brief.width * 0.5))
    readonly property real targetCardY: Math.max(8, Math.min(Math.max(8, height - brief.height - 8),
        imageRect.y + cardY * imageRect.height - brief.height * 0.5))

    onTargetCardXChanged: if (!brief.dragging) brief.x = targetCardX
    onTargetCardYChanged: if (!brief.dragging) brief.y = targetCardY
    Component.onCompleted: {
        brief.x = targetCardX
        brief.y = targetCardY
    }
    onTerrainDataChanged: leader.requestPaint()
    onCenterXChanged: leader.requestPaint()
    onCenterYChanged: leader.requestPaint()
    onWidthChanged: leader.requestPaint()
    onHeightChanged: leader.requestPaint()
    onImageRectChanged: leader.requestPaint()
    onVisibleChanged: {
        if (visible && !brief.dragging) {
            brief.x = targetCardX
            brief.y = targetCardY
        }
        leader.requestPaint()
    }

    Connections {
        target: Theme
        function onDarkChanged() { leader.requestPaint() }
    }

    Canvas {
        id: leader
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            const ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (!hud.visible) return
            const px = hud.imageRect.x + hud.centerX * hud.imageRect.width
            const py = hud.imageRect.y + hud.centerY * hud.imageRect.height
            const bx0 = brief.x
            const by0 = brief.y
            const bx1 = brief.x + brief.width
            const by1 = brief.y + brief.height
            const edgeX = Math.max(bx0, Math.min(bx1, px))
            const edgeY = Math.max(by0, Math.min(by1, py))

            ctx.save()
            ctx.lineCap = "round"
            ctx.beginPath()
            ctx.moveTo(edgeX, edgeY)
            ctx.lineTo(px, py)
            ctx.strokeStyle = String(Theme.overlayHalo)
            ctx.lineWidth = 4.0
            ctx.stroke()

            ctx.strokeStyle = String(Theme.overlaySelection)
            ctx.lineWidth = 1.8
            ctx.stroke()

            ctx.beginPath()
            ctx.arc(px, py, 4.5, 0, Math.PI * 2)
            ctx.fillStyle = String(Theme.overlaySelection)
            ctx.fill()
            ctx.lineWidth = 2.0
            ctx.strokeStyle = String(Theme.overlayOutline)
            ctx.stroke()
            ctx.restore()
        }
    }

    FloatingHudCard {
        id: brief
        objectName: "terrainHudCard"
        width: 232
        height: contentCol.implicitHeight + 20
        imageRect: hud.imageRect
        stripeColor: hud.accentColor
        onXChanged: leader.requestPaint()
        onYChanged: leader.requestPaint()
        onHeightChanged: leader.requestPaint()
        onMoved: (x, y) => flow.moveTerrainCard(x, y)

        ColumnLayout {
            id: contentCol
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
                    text: (hud.terrainData && hud.terrainData.label) ? hud.terrainData.label : "Terrain"
                    color: Theme.canvasGlassInk
                    font.family: Theme.fontDisplay
                    font.pixelSize: Theme.textLg
                    font.weight: Font.DemiBold
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                Rectangle {
                    visible: Boolean(hud.terrainData && hud.terrainData.id)
                    implicitWidth: idTxt.implicitWidth + 10
                    implicitHeight: 18
                    radius: height / 2
                    color: Theme.canvasGlassSubtle
                    Text {
                        id: idTxt
                        anchors.centerIn: parent
                        text: (hud.terrainData && hud.terrainData.id) ? hud.terrainData.id : ""
                        color: Theme.canvasGlassInkSecondary
                        font.family: Theme.fontMono
                        font.pixelSize: Theme.textXs
                    }
                }
                Button {
                    id: infoBtn
                    hoverEnabled: true
                    objectName: "terrainHudInfoButton"
                    implicitWidth: infoLbl.implicitWidth + 14
                    implicitHeight: 22
                    onClicked: {
                        if (hud.infoOpen && !hud.sidebarOpen) hud.sidebarRequested()
                        else flow.openTerrainInfo()
                    }
                    Accessible.name: "Configure or delete this terrain in the sidebar"
                    ConsoleToolTip {
                        host: infoBtn
                        showing: infoBtn.hovered
                        text: infoBtn.Accessible.name
                        delay: 350
                        canvasStyle: true
                    }
                    background: Rectangle {
                        radius: Theme.radiusSm
                        color: hud.infoOpen ? Theme.canvasSelectionSoft
                               : (infoBtn.hovered ? Theme.canvasGlassHover : Theme.canvasGlassSubtle)
                        border.color: (hud.infoOpen || infoBtn.visualFocus) ? Theme.overlaySelection : Theme.canvasGlassBorder
                    }
                    contentItem: Text {
                        id: infoLbl
                        text: "Info"
                        font.family: Theme.fontBody
                        font.pixelSize: Theme.textXs
                        font.weight: Font.DemiBold
                        color: (hud.infoOpen || infoBtn.visualFocus) ? Theme.overlaySelection : Theme.canvasGlassInkSecondary
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 36
                    radius: Theme.radiusSm
                    color: Theme.canvasGlassSubtle
                    Column {
                        anchors.centerIn: parent
                        spacing: 1
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: "KIND"
                            color: Theme.canvasGlassInkMuted
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.text2xs
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: (hud.terrainData && hud.terrainData.kindLabel) ? hud.terrainData.kindLabel : "—"
                            color: Theme.canvasGlassInk
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 36
                    radius: Theme.radiusSm
                    color: Theme.canvasGlassSubtle
                    Column {
                        anchors.centerIn: parent
                        spacing: 1
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: "HEIGHT"
                            color: Theme.canvasGlassInkMuted
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.text2xs
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: (hud.terrainData && hud.terrainData.heightText) ? hud.terrainData.heightText : "—"
                            color: Theme.canvasGlassInk
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Text {
                    text: (hud.terrainData && hud.terrainData.areaText) ? hud.terrainData.areaText : ""
                    color: Theme.canvasGlassInkMuted
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                Button {
                    id: dismissBtn
                    hoverEnabled: true
                    objectName: "terrainHudClose"
                    implicitWidth: 20
                    implicitHeight: 20
                    onClicked: flow.clearTerrainSelection()
                    Accessible.name: "Dismiss terrain card (Esc)"
                    ConsoleToolTip {
                        host: dismissBtn
                        showing: dismissBtn.hovered
                        text: dismissBtn.Accessible.name
                        delay: 350
                        canvasStyle: true
                    }
                    background: Rectangle {
                        radius: Theme.radiusXs
                        color: dismissBtn.hovered ? Theme.canvasGlassHover : "transparent"
                    }
                    contentItem: Text {
                        text: "×"
                        color: dismissBtn.hovered ? Theme.canvasGlassInk : Theme.canvasGlassInkMuted
                        font.pixelSize: Theme.textMd
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                }
            }
        }
    }
}
