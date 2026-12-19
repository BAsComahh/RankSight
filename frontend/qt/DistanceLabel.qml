import MatchTheme 1.0
import QtQuick
import QtQuick.Layouts

Item {
    id: overlay
    required property var query
    property rect imageRect: Qt.rect(0, 0, width, height)
    property real bottomLimit: height - 6
    visible: query.showDistance
    readonly property rect bounds: Qt.rect(pill.x - imageRect.x, pill.y - imageRect.y, pill.width, pill.height)

    Rectangle {
        x: pill.x; y: pill.y + 4
        width: pill.width; height: pill.height
        radius: pill.radius; color: Theme.canvasShadow
    }

    Rectangle {
        id: pill
        objectName: "distanceLabel"
        width: Math.min(contentCol.implicitWidth + 24, Math.max(0, overlay.width - 12))
        height: contentCol.implicitHeight + 12
        readonly property real midX: overlay.imageRect.x + overlay.query.labelX * overlay.imageRect.width
        readonly property real midY: overlay.imageRect.y + overlay.query.labelY * overlay.imageRect.height
        // The support of the rectangular readout along the screen normal
        // keeps the entire tape, including both contact caps, outside it.
        readonly property point location: {
            const nx = overlay.query.labelNx ?? 0, ny = overlay.query.labelNy ?? -1
            const offset = Math.abs(nx) * width / 2 + Math.abs(ny) * height / 2 + 14
            const maxX = Math.max(6, overlay.width - width - 6)
            const maxY = Math.max(6, Math.min(overlay.height - 6, overlay.bottomLimit) - height)
            const clamp = (x, y) => Qt.point(Math.max(6, Math.min(maxX, x)), Math.max(6, Math.min(maxY, y)))
            const clearance = (p, sign) => sign * ((p.x + width / 2 - midX) * nx + (p.y + height / 2 - midY) * ny)
            const place = sign => {
                const rawX = midX + sign * offset * nx - width / 2
                const rawY = midY + sign * offset * ny - height / 2
                let p = clamp(rawX, rawY)
                const gap = offset - clearance(p, sign)
                if (gap > 0.01) {
                    const freeX = Math.abs(nx) > 1e-6 && ((sign * nx > 0 && p.x < maxX) || (sign * nx < 0 && p.x > 6))
                    const freeY = Math.abs(ny) > 1e-6 && ((sign * ny > 0 && p.y < maxY) || (sign * ny < 0 && p.y > 6))
                    if (freeX) {
                        const sx = clamp(p.x + gap / (sign * nx), p.y)
                        if (clearance(sx, sign) > clearance(p, sign)) p = sx
                    }
                    if (freeY) {
                        const sy = clamp(p.x, p.y + gap / (sign * ny))
                        if (clearance(sy, sign) > clearance(p, sign)) p = sy
                    }
                }
                return p
            }
            const upper = place(1)
            const uClear = clearance(upper, 1)
            if (uClear >= offset - 0.01) return upper
            const lower = place(-1)
            const lClear = clearance(lower, -1)
            return lClear > uClear ? lower : upper
        }
        x: location.x
        y: location.y
        radius: height / 2
        color: Theme.canvasGlass
        border.color: Theme.canvasGlassBorder
        border.width: 1.5

        Column {
            id: contentCol
            anchors.centerIn: parent
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: overlay.query.inches || ""
                color: Theme.canvasGlassInk
                font.family: Theme.fontBody
                font.pixelSize: Theme.textLg
                font.weight: Font.DemiBold
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: overlay.query.millimetres || ""
                color: Theme.canvasGlassInkSecondary
                font.family: Theme.fontMono
                font.pixelSize: Theme.textXs
            }
        }
    }
}
