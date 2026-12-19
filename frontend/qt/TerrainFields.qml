import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: fields
    property bool editing: false
    property string terrainLabel: ""
    property string terrainKind: "difficult"
    property string terrainHeight: ""
    readonly property bool obstacle: terrainKind === "obstacle"
    readonly property var kinds: ["blocking", "difficult", "obstacle", "hill", "decorative"]

    spacing: 10

    function load(label, kind, height) {
        terrainLabel = label
        terrainKind = kind
        terrainHeight = height
    }

    function values() {
        return { label: terrainLabel, kind: terrainKind, height: obstacle ? ui.obstacleHeight : terrainHeight }
    }

    component FieldLabel: Label {
        color: Theme.inkSecondary
        font.pixelSize: fields.editing ? Theme.textXs : Theme.textSm
        font.weight: Font.DemiBold
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4

        FieldLabel { text: "Label" }
        ConsoleTextField {
            objectName: fields.editing ? "terrainEditLabel" : "terrainCreateLabel"
            Layout.fillWidth: true
            text: fields.terrainLabel
            selectByMouse: true
            highlightOnHover: !fields.editing
            placeholderText: fields.editing ? "e.g. Forest, Ruin, Hill" : ""
            onTextEdited: fields.terrainLabel = text
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4

        FieldLabel { text: "Terrain kind" }
        ConsoleComboBox {
            objectName: fields.editing ? "terrainEditKind" : "terrainCreateKind"
            Layout.fillWidth: true
            implicitHeight: fields.editing ? 32 : 34
            model: ["Blocking", "Difficult", "Obstacle", "Hill", "Decorative"]
            currentIndex: Math.max(0, fields.kinds.indexOf(fields.terrainKind))
            onActivated: index => {
                const wasObstacle = fields.obstacle
                fields.terrainKind = fields.kinds[index]
                if (fields.editing && fields.obstacle)
                    fields.terrainHeight = ui.obstacleHeight
                else if (fields.editing && wasObstacle && fields.terrainHeight === ui.obstacleHeight)
                    fields.terrainHeight = ""
            }
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4

        FieldLabel {
            text: fields.obstacle ? "Rule height (fixed for Obstacle)" : "Rule height (optional)"
        }
        ConsoleTextField {
            objectName: fields.editing ? "terrainEditHeight" : "terrainCreateHeight"
            Layout.fillWidth: true
            text: fields.obstacle ? ui.obstacleHeight : fields.terrainHeight
            readOnly: fields.obstacle
            selectByMouse: true
            highlightOnHover: !fields.editing
            fieldBackground: fields.editing && fields.obstacle ? Theme.bgSubtle : Theme.bgTrack
            emphasizeFocus: !fields.editing || !fields.obstacle
            color: fields.editing && fields.obstacle ? Theme.inkMuted : Theme.ink
            placeholderText: fields.editing ? "Leave empty if unknown" : ""
            onTextEdited: fields.terrainHeight = text
        }
    }
}
