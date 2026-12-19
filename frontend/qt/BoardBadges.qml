import MatchTheme 1.0
import QtQuick
import QtQuick.Layouts

Item {
    id: badgeLayer
    property var badges: []
    property Item hud: null
    property string selectedUnitId: ""
    property string targetUnitId: ""
    property string selectedTerrainId: ""
    property int hoverObjectId: -1
    property rect readoutBounds
    readonly property bool compact: hud !== null && hud.visible &&
        (hud.viewData.tool === "distance" || hud.viewData.facingArrows?.length > 0)
    // Solve the observer first. Only the second endpoint depends on its final box.
    readonly property Item observer: {
        if (!targetUnitId || !selectedUnitId) return null
        for (let i = 0; i < pills.count; ++i) {
            const item = pills.itemAt(i)
            if (item && item.named && item.modelData.unitId === selectedUnitId) return item
        }
        return null
    }

    // The card solver sees the short pill. Resolve the actual expanded text
    // against the final scaled controls, without moving a tracking anchor.
    function position(x, y, w, h, selected, target) {
        const clampX = v => Math.max(2, Math.min(width - w - 2, v))
        const clampY = v => Math.max(2, Math.min(height - h - 2, v))
        const home = Qt.point(clampX(x), clampY(y))
        if (!hud || !hud.visible) return home
        const data = hud.viewData
        const blocks = []
        if (target && observer)
            blocks.push(Qt.rect(observer.x, observer.y, observer.width, observer.height))
        let leaderIndex = -1
        if (data.handleRadius || (selected && data.hasPosition)) {
            const r = data.handleRadius || 12
            blocks.push(Qt.rect(data.centerX * width - r, data.centerY * height - r, 2*r, 2*r))
        }
        if (selected && data.tool === "select") blocks.push(hud.arcBounds)
        if (selected && hud.cardShown) {
            const card = hud.cardBounds
            blocks.push(card)
            // Keep the final stretch of the leader off the expanded name.
            const ux = data.centerX * width, uy = data.centerY * height
            const ex = Math.max(card.x, Math.min(card.x + card.width, ux))
            const ey = Math.max(card.y, Math.min(card.y + card.height, uy))
            leaderIndex = blocks.length
            blocks.push(Qt.rect(Math.min(ux, ex)-2, Math.min(uy, ey)-2, Math.abs(ux-ex)+4, Math.abs(uy-ey)+4))
        }
        if (selected && data.facingArrows?.length) {
            for (const arrow of data.facingArrows) blocks.push(hud.facingBounds(arrow))
        }
        if (selected && data.query.showDistance) {
            if (readoutBounds.width) blocks.push(readoutBounds)
            const [a,b] = data.query.contacts
            blocks.push(Qt.rect(Math.min(a[0],b[0])*width - 9, Math.min(a[1],b[1])*height - 9,
                                Math.abs(a[0]-b[0])*width + 18, Math.abs(a[1]-b[1])*height + 18))
        }
        function overlaps(p, b) {
            return p.x < b.x + b.width + 2 && p.x + w > b.x - 2
                && p.y < b.y + b.height + 2 && p.y + h > b.y - 2
        }
        if (!blocks.some(b => overlaps(home, b))) return home
        const xs = [home.x], ys = [home.y]
        for (const b of blocks) {
            xs.push(clampX(b.x - w - 3), clampX(b.x + b.width + 3))
            ys.push(clampY(b.y - h - 3), clampY(b.y + b.height + 3))
        }
        let best = home, cost = Infinity
        for (const px of xs) for (const py of ys) {
            const p = Qt.point(px, py)
            let score = Math.hypot(px - home.x, py - home.y)
            for (let i = 0; i < blocks.length; ++i) {
                if (overlaps(p, blocks[i])) score += i === 0 ? 1e6 : i === leaderIndex ? 500 : 1e4
            }
            if (score < cost) { best = p; cost = score }
        }
        return best
    }

    // Pointer coordinates and delegate geometry share the painted surface.
    function hitIndex(px, py, unitsOnly) {
        if (!visible || px < 0 || py < 0 || px >= width || py >= height)
            return -1
        let hit = -1, top = -1
        for (let i = pills.count - 1; i >= 0; --i) {
            const item = pills.itemAt(i)
            if (!item || !item.visible || !(item.isUnit || (!unitsOnly && item.isTerrain)))
                continue
            const r = Math.min(item.radius, item.width / 2, item.height / 2)
            const dx = Math.max(0, Math.abs(px - item.x - item.width / 2) - item.width / 2 + r)
            const dy = Math.max(0, Math.abs(py - item.y - item.height / 2) - item.height / 2 + r)
            if (dx * dx + dy * dy <= r * r && item.z > top) {
                hit = i
                top = item.z
            }
        }
        return hit
    }

    Repeater {
        id: pills
        model: badgeLayer.badges
        Item {
            id: pill
            required property var modelData
            readonly property bool isTerrain: modelData.kind === "terrain"
            readonly property bool isUnit: modelData.kind === "unit"
            readonly property bool named: isUnit || modelData.kind === "retained_tray"
            readonly property bool queryBadge: badgeLayer.compact && named && (isSelected || isTarget)
            readonly property bool hovered: hover.hovered || compactHover.hovered
            readonly property bool expanded: named && (hovered || isDropHover
                || (!badgeLayer.compact && (isSelected || isTarget)))
            readonly property string displayText: expanded && modelData.fullText ? modelData.fullText : modelData.text
            objectName: "badge_" + (modelData.unitId || modelData.objectId)
            z: hovered ? 3 : isSelected ? 2 : isTarget ? 1 : 0
            // Keep dim lettering legible over snow with an independent ink/halo pair.
            readonly property real badgeOpacity: isDropHover ? 1 : (modelData.opacity ?? 1)
            readonly property bool dimmed: badgeOpacity < 1
            HoverHandler { id: hover; blocking: false; enabled: pill.named }
            readonly property bool isDropHover: isUnit && badgeLayer.hoverObjectId > 0 && modelData.objectId === badgeLayer.hoverObjectId
            readonly property bool isSelected: isTerrain
                ? (Boolean(modelData.active) || (badgeLayer.selectedTerrainId.length > 0 && modelData.unitId === badgeLayer.selectedTerrainId))
                : (named && (Boolean(modelData.active) || (badgeLayer.selectedUnitId.length > 0 && modelData.unitId === badgeLayer.selectedUnitId)))
            readonly property bool isTarget: named && badgeLayer.targetUnitId.length > 0 && modelData.unitId === badgeLayer.targetUnitId
            readonly property bool isNeedsWork: isUnit && ((modelData.unitId || "").length === 0 || Boolean(modelData.unconfirmed))
            readonly property real targetH: Math.max(18, Math.round(modelData.h * badgeLayer.height))
            readonly property real targetW: Math.max(row.implicitWidth + 14, Math.round(modelData.w * badgeLayer.width))

            width: targetW
            height: targetH
            function place(w) {
                return badgeLayer.position(
                    (modelData.x + modelData.w * 0.5) * badgeLayer.width - w * 0.5,
                    (modelData.y + modelData.h * 0.5) * badgeLayer.height - height * 0.5,
                    w, height, (isSelected || isTarget) && !isTerrain, isTarget && !isSelected)
            }
            // An expanded name can move around the ruler or a facing button.
            // Keep its short ID's passive hover area alive until the pointer leaves.
            TextMetrics {
                id: shortText
                font: label.font
                text: pill.queryBadge ? pill.modelData.text : ""
            }
            Item {
                visible: pill.queryBadge
                width: Math.max(shortText.advanceWidth + (dot.visible ? dot.width + row.spacing : 0) + 14,
                                Math.round(pill.modelData.w * badgeLayer.width))
                height: pill.height
                readonly property point origin: visible ? pill.place(width) : Qt.point(0, 0)
                x: origin.x - pill.x
                y: origin.y - pill.y
                HoverHandler { id: compactHover; blocking: false }
            }
            readonly property point location: place(width)
            x: location.x
            y: location.y
            readonly property real radius: height / 2
            Rectangle {
                anchors.fill: parent
                opacity: pill.badgeOpacity
                radius: height / 2
                color: pill.isDropHover ? Theme.badgeDropFill
                     : pill.isSelected ? Theme.badgeSelectedFill
                     : pill.isNeedsWork ? Theme.badgeNeedsWorkFill
                     : (pill.isTerrain ? Theme.badgeTerrainFill : Theme.badgeFill)
                border.width: pill.isDropHover ? 2 : (pill.isSelected || pill.isTarget || pill.isNeedsWork) ? 1.5 : 1
                border.color: pill.isDropHover ? Theme.badgeDropBorder
                            : pill.isSelected ? Theme.overlaySelection
                            : pill.isTarget ? Theme.overlayTarget
                            : pill.isNeedsWork ? Theme.badgeNeedsWorkBorder
                            : !pill.isUnit ? pill.modelData.border
                            : Theme.badgeBorder
            }

            RowLayout {
                id: row
                anchors.centerIn: parent
                spacing: 5

                Rectangle {
                    id: dot
                    visible: (pill.modelData.dot || "").length > 0 || pill.isNeedsWork
                    width: Math.max(6, Math.round(pill.height * 0.34))
                    height: width
                    radius: width / 2
                    opacity: pill.badgeOpacity
                    color: (pill.modelData.dot || "").length > 0 ? pill.modelData.dot : Theme.overlayNeedsWork
                }

                Text {
                    id: label
                    text: pill.displayText
                    textFormat: Text.PlainText
                    color: pill.dimmed ? Theme.badgeQuietInk : pill.isSelected ? Theme.overlaySelection : Theme.badgeInk
                    style: pill.dimmed ? Text.Outline : Text.Normal
                    styleColor: Theme.overlayOutline
                    font.family: Theme.fontBody
                    font.pixelSize: Math.max(Theme.text2xs, Math.min(Theme.textSm, Math.round(pill.height * 0.55)))
                    font.weight: Font.DemiBold
                }
            }
        }
    }
}
