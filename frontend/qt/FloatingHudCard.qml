import MatchTheme 1.0
import QtQuick

Item {
    id: card
    UiFade { target: card }
    required property rect imageRect
    required property color stripeColor
    property bool draggable: true
    property real activeBorderWidth: 1
    readonly property bool dragging: pointer.drag.active
    default property alias content: surface.data
    signal moved(real normalX, real normalY)

    transformOrigin: Item.TopLeft

    Rectangle {
        y: 5
        width: card.width
        height: card.height
        radius: Theme.radiusLg + 1
        color: Theme.canvasShadow
    }

    Rectangle {
        id: surface
        anchors.fill: parent
        radius: Theme.radiusLg
        color: Theme.canvasGlass
        border.width: card.dragging ? card.activeBorderWidth : 1
        border.color: card.dragging ? Theme.overlaySelection : Theme.canvasGlassBorder
        clip: true

        MouseArea {
            id: pointer
            enabled: card.draggable
            anchors.fill: parent
            property bool didDrag: false
            onPressed: didDrag = false
            drag.onActiveChanged: if (drag.active) didDrag = true
            drag.target: card
            drag.threshold: 4
            drag.minimumX: 8
            drag.maximumX: Math.max(8, card.parent.width - card.width * card.scale - 8)
            drag.minimumY: 8
            drag.maximumY: Math.max(8, card.parent.height - card.height * card.scale - 8)
            cursorShape: !enabled ? Qt.ArrowCursor : drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            onReleased: {
                if (!didDrag) return
                const x = (card.x + card.width * card.scale * 0.5 - card.imageRect.x) / Math.max(1, card.imageRect.width)
                const y = (card.y + card.height * card.scale * 0.5 - card.imageRect.y) / Math.max(1, card.imageRect.height)
                card.moved(x, y)
            }
        }

        Rectangle {
            x: 8; y: 10
            width: 3.5
            height: Math.max(0, parent.height - 20)
            radius: Theme.radiusXs
            color: card.stripeColor
        }
    }
}
