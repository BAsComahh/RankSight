import MatchTheme 1.0
import QtQuick
import QtQuick.Window

Window {
    id: audience
    objectName: "audienceWindow"
    transientParent: null
    flags: Qt.Window
    title: "RankSight - Audience"
    width: 1280
    height: 720
    minimumWidth: 640
    minimumHeight: 360
    color: Theme.bgAudience
    visible: ui.audienceOpen
    readonly property var aud: ui.audience
    readonly property bool preview: aud.mode === "what_if"
    readonly property color accent: preview ? Theme.audienceWhatIfAccent : Theme.audienceReplayAccent

    onClosing: close => {
        // Qt also closes hidden windows while processing the application's quit event.
        if (!ui.audienceOpen) return
        close.accepted = false
        ui.setAudienceOpen(false)
    }

    function toggleFullscreen() {
        visibility = visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen
    }
    Shortcut {
        sequence: "F11"
        context: Qt.WindowShortcut
        onActivated: audience.toggleFullscreen()
    }
    Shortcut {
        sequence: "Esc"
        context: Qt.WindowShortcut
        enabled: audience.visibility === Window.FullScreen
        onActivated: audience.visibility = Window.Windowed
    }
    TapHandler {
        onDoubleTapped: audience.toggleFullscreen()
    }

    Image {
        id: video
        objectName: "audienceVideo"
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        cache: false
        source: ui.audienceOpen && audience.aud.videoRevision
                ? "image://match/audience_video/" + audience.aud.videoRevision : ""
        onPaintedWidthChanged: reportSize.restart()
        onPaintedHeightChanged: reportSize.restart()
    }
    Timer {
        id: reportSize
        interval: 16
        onTriggered: {
            if (ui.audienceOpen && video.paintedWidth > 0 && video.paintedHeight > 0)
                ui.setAudienceViewportSize(video.paintedWidth, video.paintedHeight)
        }
    }

    Item {
        id: board
        objectName: "audienceBoard"
        anchors.centerIn: parent
        width: video.paintedWidth
        height: video.paintedHeight
        clip: true

        Image {
            objectName: "audienceOverlay"
            anchors.fill: parent
            cache: false
            source: ui.audienceOpen && audience.aud.hasOverlay
                    ? "image://match/audience_overlay/" + audience.aud.overlayRevision : ""
        }
        Image {
            objectName: "audienceInteractive"
            anchors.fill: parent
            cache: false
            source: ui.audienceOpen && audience.aud.hasInteractive
                    ? "image://match/audience_interactive/" + audience.aud.interactiveRevision : ""
        }

        Loader {
            anchors.fill: parent
            active: ui.audienceOpen
            sourceComponent: Item {
                id: annotations
                readonly property var card: audience.aud.hud || ({})
                readonly property var distance: audience.aud.distance || ({})
                readonly property bool cardShown: Boolean(card.unitId)
                readonly property rect cardBounds: Qt.rect(brief.x, brief.y, brief.width * brief.scale, brief.height * brief.scale)
                readonly property var viewData: ({
                    centerX: card.centerX, centerY: card.centerY, query: distance
                })

                BoardBadges {
                    anchors.fill: parent
                    readOnly: true
                    badges: ui.audienceBadges
                    selectedUnitId: audience.aud.selected || ""
                    targetUnitId: audience.aud.target || ""
                    hud: annotations
                    readoutBounds: readout.visible ? readout.bounds : Qt.rect(0, 0, 0, 0)
                }

                Canvas {
                    anchors.fill: parent
                    visible: annotations.cardShown
                    readonly property rect box: annotations.cardBounds
                    readonly property real unitX: (annotations.card.hasPosition ? annotations.card.centerX
                                                  : annotations.card.anchorX ?? 0) * width
                    readonly property real unitY: (annotations.card.hasPosition ? annotations.card.centerY
                                                  : annotations.card.anchorY ?? 0) * height
                    onUnitXChanged: requestPaint()
                    onUnitYChanged: requestPaint()
                    onBoxChanged: requestPaint()
                    onVisibleChanged: if (visible) requestPaint()
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        ctx.beginPath()
                        ctx.moveTo(Math.max(box.x, Math.min(box.x + box.width, unitX)),
                                   Math.max(box.y, Math.min(box.y + box.height, unitY)))
                        ctx.lineTo(unitX, unitY)
                        ctx.strokeStyle = Theme.overlaySelection
                        ctx.lineWidth = 2
                        ctx.stroke()
                    }
                }
                UnitBriefCard {
                    id: brief
                    objectName: "audienceUnitCard"
                    visible: annotations.cardShown
                    viewData: annotations.card
                    draggable: false
                    showInfoButton: false
                    stripeColor: viewData.side === "A" ? Theme.audienceSideA
                               : viewData.side === "B" ? Theme.audienceSideB : Theme.audienceTextSecondary
                    imageRect: Qt.rect(0, 0, board.width, board.height)
                    scale: Math.max(0, Math.min(1, (board.width - 16) / width, (board.height - 16) / height))
                    x: Math.max(8, Math.min(board.width - width * scale - 8,
                                            (viewData.cardX ?? 0.5) * board.width - width * scale / 2))
                    y: Math.max(8, Math.min(board.height - height * scale - 8,
                                            (viewData.cardY ?? 0.5) * board.height - height * scale / 2))
                }
                DistanceLabel {
                    id: readout
                    anchors.fill: parent
                    query: annotations.distance.showDistance ? annotations.distance
                           : ({ showDistance: false, labelX: 0.5, labelY: 0.5 })
                }
            }
        }
        Loader {
            anchors.fill: parent
            active: ui.audienceOpen && telestration.allowed && telestration.hasAnyStrokes
            sourceComponent: TelestrationLayer {
                objectName: "audienceTelestrationLayer"
                interactive: false
            }
        }
    }

    Rectangle {
        objectName: "broadcastStrip"
        visible: Boolean(audience.aud.showBadge)
        width: parent.width
        height: 2
        color: audience.accent
    }
    Rectangle {
        objectName: "broadcastPill"
        visible: Boolean(audience.aud.showBadge)
        x: 16
        y: 16
        width: Math.min(parent.width - 32, caption.implicitWidth + 42)
        height: 34
        radius: height / 2
        color: Theme.canvasGlass
        border.color: audience.preview ? Theme.audienceWhatIfBorder : Theme.audienceReplayBorder
        Rectangle {
            x: 13
            anchors.verticalCenter: parent.verticalCenter
            width: 8
            height: 8
            radius: 4
            color: audience.accent
        }
        Text {
            id: caption
            x: 28
            width: parent.width - 42
            anchors.verticalCenter: parent.verticalCenter
            text: audience.aud.badgeText || ""
            textFormat: Text.PlainText
            color: Theme.audienceTextPrimary
            font.family: Theme.fontBody
            font.pixelSize: Theme.textMd
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }
    }
}
