import MatchTheme 1.0
import QtQuick
import QtQuick.Layouts

Item {
    id: badgeLayer
    // Badge glass and BGR side dots are fixed in both operator themes.
    property bool readOnly: false
    property bool suppressHover: false
    readonly property bool hoverEnabled: !readOnly && !suppressHover
    property var badges: []
    property Item hud: null
    property string selectedUnitId: ""
    property string targetUnitId: ""
    property string selectedTerrainId: ""
    property int hoverObjectId: -1
    property rect readoutBounds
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
    // Nearest points on the capsule and the unit's axis-aligned bounds.
    // The capsule is a horizontal segment enlarged by its end radius.
    function leaderFor(x, y, w, h, bounds) {
        if (!bounds || bounds.length !== 4) return Qt.rect(x, y, 0, 0)
        const r = Math.min(w, h) / 2
        const ux = Math.max(bounds[0]*width, Math.min(bounds[2]*width, x+w/2))
        const uy = Math.max(bounds[1]*height, Math.min(bounds[3]*height, y+h/2))
        const dx = ux - Math.max(x+r, Math.min(x+w-r, ux))
        const dy = uy - (y+h/2)
        const d = Math.hypot(dx, dy)
        const k = d > r ? 1 - r/d : 0
        return Qt.rect(ux-dx*k, uy-dy*k, dx*k, dy*k)
    }

    function position(x, y, w, h, selected, target, bounds) {
        const clampX = v => Math.max(2, Math.min(width - w - 2, v))
        const clampY = v => Math.max(2, Math.min(height - h - 2, v))
        function bounded(px, py) {
            px = clampX(px)
            py = clampY(py)
            const line = leaderFor(px, py, w, h, bounds)
            const d = Math.hypot(line.width, line.height)
            if (d <= 40) return Qt.point(px, py)
            const shift = 1 - 39.999999/d
            let x = clampX(px + line.width * shift)
            let y = clampY(py + line.height * shift)
            const clipped = leaderFor(x, y, w, h, bounds)
            if (Math.hypot(clipped.width, clipped.height) <= 40) return Qt.point(x, y)

            // A corner can clip part of the correction. Bisect inside the board
            // toward the closest feasible pill, keeping the in-range endpoint.
            let nearX = clampX((bounds[0] + bounds[2]) * width/2 - w/2)
            let nearY = clampY((bounds[1] + bounds[3]) * height/2 - h/2)
            for (let i = 0; i < 20; ++i) {
                const mx = (x + nearX)/2, my = (y + nearY)/2
                const gap = leaderFor(mx, my, w, h, bounds)
                if (Math.hypot(gap.width, gap.height) <= 40) {
                    nearX = mx
                    nearY = my
                } else {
                    x = mx
                    y = my
                }
            }
            return Qt.point(nearX, nearY)
        }
        const home = bounded(x, y)
        if (!hud || !hud.visible) return home
        const data = hud.viewData
        const blocks = []
        if (target && observer)
            blocks.push(Qt.rect(observer.x, observer.y, observer.width, observer.height))
        let leaderIndex = -1
        if (!readOnly && (data.handleRadius || (selected && data.hasPosition))) {
            const r = data.handleRadius || 12
            blocks.push(Qt.rect(data.centerX * width - r, data.centerY * height - r, 2*r, 2*r))
        }
        if (!readOnly && selected && data.tool === "select") blocks.push(hud.arcBounds)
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
            const p = bounded(px, py)
            let score = Math.hypot(p.x - home.x, p.y - home.y)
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
            readonly property bool hovered: badgeLayer.hoverEnabled && (hover.hovered || compactHover.hovered)
            readonly property bool expanded: named && (hovered || isDropHover || isSelected || isTarget)
            readonly property string displayText: expanded && modelData.fullText ? modelData.fullText : modelData.text
            objectName: "badge_" + (modelData.unitId || modelData.objectId)
            z: hovered ? 3 : isSelected ? 2 : isTarget ? 1 : 0
            // Keep dim lettering legible over snow with an independent ink/halo pair.
            readonly property real badgeOpacity: isDropHover ? 1 : (modelData.opacity ?? 1)
            readonly property bool dimmed: badgeOpacity < 1
            HoverHandler { id: hover; blocking: false; enabled: badgeLayer.hoverEnabled && pill.named }
            readonly property bool isDropHover: !badgeLayer.readOnly && isUnit && badgeLayer.hoverObjectId > 0 && modelData.objectId === badgeLayer.hoverObjectId
            readonly property bool isSelected: isTerrain
                ? (Boolean(modelData.active) || (badgeLayer.selectedTerrainId.length > 0 && modelData.unitId === badgeLayer.selectedTerrainId))
                : (named && (Boolean(modelData.active) || (badgeLayer.selectedUnitId.length > 0 && modelData.unitId === badgeLayer.selectedUnitId)))
            readonly property bool isTarget: named && badgeLayer.targetUnitId.length > 0 && modelData.unitId === badgeLayer.targetUnitId
            readonly property bool isNeedsWork: !badgeLayer.readOnly && isUnit && ((modelData.unitId || "").length === 0 || Boolean(modelData.unconfirmed))
            readonly property real targetH: Math.max(18, Math.round(modelData.h * badgeLayer.height))
            readonly property real targetW: Math.max(row.implicitWidth + 14, Math.round(modelData.w * badgeLayer.width))

            width: Math.max(0, Math.min(targetW, badgeLayer.width - 4))
            height: targetH
            function place(w) {
                return badgeLayer.position(
                    (modelData.x + modelData.w * 0.5) * badgeLayer.width - w * 0.5,
                    (modelData.y + modelData.h * 0.5) * badgeLayer.height - height * 0.5,
                    w, height, (isSelected || isTarget) && !isTerrain, isTarget && !isSelected, modelData.unitBounds)
            }
            // An expanded name can move around the ruler or the menu.
            // Keep its short ID's passive hover area alive until the pointer leaves.
            TextMetrics {
                id: shortText
                font: label.font
                text: pill.named ? pill.modelData.text : ""
            }
            Item {
                visible: pill.named
                width: Math.max(shortText.advanceWidth + (dot.visible ? dot.width + row.spacing : 0) + 14,
                                Math.round(pill.modelData.w * badgeLayer.width))
                height: pill.height
                readonly property point origin: visible ? pill.place(width) : Qt.point(0, 0)
                x: origin.x - pill.x
                y: origin.y - pill.y
                HoverHandler { id: compactHover; blocking: false; enabled: badgeLayer.hoverEnabled }
            }
            readonly property point location: place(width)
            x: location.x
            y: location.y
            readonly property real radius: height / 2
            readonly property rect leader: badgeLayer.leaderFor(x, y, width, height, modelData.unitBounds)
            Rectangle {
                objectName: "badgeLeader_" + pill.modelData.unitId
                enabled: false
                visible: width > 0
                x: pill.leader.x - pill.x
                y: pill.leader.y - pill.y - height/2
                width: Math.hypot(pill.leader.width, pill.leader.height)
                height: 1.5
                transformOrigin: Item.Left
                rotation: Math.atan2(pill.leader.height, pill.leader.width) * 180 / Math.PI
                color: pill.modelData.border
                opacity: 0.85 * pill.badgeOpacity
                antialiasing: true
            }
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
                width: Math.max(0, pill.width - 14)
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
                    Layout.minimumWidth: 0
                    Layout.fillWidth: true
                    elide: Text.ElideRight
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
