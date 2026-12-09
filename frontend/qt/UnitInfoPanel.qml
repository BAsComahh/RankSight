import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: panel
    property var rows: []

    radius: Theme.radiusLg
    color: Theme.bgSurface
    border.color: Theme.border

    function loadFields() {
        rows = (flow.fields || []).map(row => ({
            key: row.key,
            label: row.label,
            kind: row.kind,
            value: row.value,
            options: row.options || [],
            optionLabels: row.optionLabels || []
        }))
    }

    Component.onCompleted: loadFields()
    onVisibleChanged: if (visible) loadFields()

    Connections {
        target: flow
        function onProfileLoaded() { panel.loadFields() }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                width: 8; height: 8; radius: 4
                color: Theme.selection
            }
            Text {
                text: flow.formTitle || "Unit information"
                color: Theme.ink
                font.family: Theme.fontDisplay
                font.pixelSize: Theme.textLg
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
            ConsoleButton {
                objectName: "closeUnitInfo"
                iconKind: "close"
                text: ""
                variant: "ghost"
                implicitWidth: 28
                implicitHeight: 26
                leftPadding: 0
                rightPadding: 0
                tooltipText: "Close (Esc)"
                onClicked: flow.closeProfile()
            }
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.borderSoft }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

            ColumnLayout {
                width: parent.width
                spacing: 10

                Repeater {
                    model: panel.rows
                    ColumnLayout {
                        id: fieldCol
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        spacing: 4

                        Text {
                            visible: fieldCol.modelData.kind !== "bool"
                            text: fieldCol.modelData.label
                            color: Theme.inkSecondary
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                        }

                        // Army-list stat strip matching the floating UnitHud card
                        StatStrip {
                            visible: fieldCol.modelData.kind === "stats"
                            Layout.fillWidth: true
                            stats: fieldCol.modelData.kind === "stats" ? (fieldCol.modelData.value || []) : []
                        }

                        ConsoleTextField {
                            Layout.fillWidth: true
                            visible: fieldCol.modelData.kind === "text" || fieldCol.modelData.kind === "number"
                            text: (fieldCol.modelData.kind === "text" || fieldCol.modelData.kind === "number")
                                  ? String(fieldCol.modelData.value) : ""
                            selectByMouse: true
                            onTextEdited: panel.rows[fieldCol.index].value = text
                        }

                        SegmentedBar {
                            visible: fieldCol.modelData.kind === "side"
                            variant: "side"
                            selectedKey: visible ? String(fieldCol.modelData.value || "").trim().toUpperCase() : ""
                            Layout.fillWidth: true
                            segments: [{ key: "A", label: "Side A" }, { key: "B", label: "Side B" }]
                            onActivated: key => {
                                selectedKey = key
                                panel.rows[fieldCol.index].value = key
                            }
                        }

                        // Multi-line auto-wrapping editor for Special rules (no single-line truncation)
                        TextArea {
                            id: rulesArea
                            objectName: fieldCol.modelData.kind === "rules" ? "unitSpecialRules" : ""
                            Layout.fillWidth: true
                            visible: fieldCol.modelData.kind === "rules"
                            implicitHeight: Math.max(58, contentHeight + topPadding + bottomPadding)
                            text: fieldCol.modelData.kind === "rules" ? String(fieldCol.modelData.value || "") : ""
                            wrapMode: TextEdit.Wrap
                            selectByMouse: true
                            color: Theme.ink
                            placeholderText: "e.g. Crushing Strength(1), Fly, Nimble"
                            placeholderTextColor: Theme.inkMuted
                            selectionColor: Theme.accentSoft
                            selectedTextColor: Theme.ink
                            font.family: Theme.fontBody
                            font.pixelSize: Theme.textSm
                            leftPadding: 10
                            rightPadding: 10
                            topPadding: 7
                            bottomPadding: 7
                            background: Rectangle {
                                radius: Theme.radiusSm
                                color: Theme.bgTrack
                                border.width: rulesArea.activeFocus ? 1.5 : 1
                                border.color: rulesArea.activeFocus ? Theme.selection : Theme.border
                            }
                            onTextChanged: {
                                if (fieldCol.modelData.kind === "rules" && fieldCol.index >= 0 && fieldCol.index < panel.rows.length) {
                                    panel.rows[fieldCol.index].value = text
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            visible: fieldCol.modelData.kind === "readonly"
                            implicitHeight: refText.implicitHeight + 12
                            radius: Theme.radiusSm
                            color: Theme.bgSubtle
                            border.color: Theme.borderSoft

                            TextEdit {
                                id: refText
                                anchors.fill: parent
                                anchors.margins: 6
                                text: fieldCol.modelData.kind === "readonly" ? String(fieldCol.modelData.value || "") : ""
                                textFormat: TextEdit.PlainText
                                readOnly: true
                                selectByMouse: true
                                wrapMode: TextEdit.Wrap
                                color: Theme.ink
                                font.family: Theme.fontBody
                                font.pixelSize: Theme.textXs
                            }
                        }

                        ConsoleComboBox {
                            id: infoCombo
                            Layout.fillWidth: true
                            visible: fieldCol.modelData.kind === "choice"
                            model: fieldCol.modelData.optionLabels || fieldCol.modelData.options || []
                            currentIndex: {
                                const opts = fieldCol.modelData.options || []
                                const found = opts.indexOf(String(fieldCol.modelData.value))
                                return found >= 0 ? found : 0
                            }
                            onActivated: idx => {
                                const opts = fieldCol.modelData.options || []
                                if (idx >= 0 && idx < opts.length) {
                                    panel.rows[fieldCol.index].value = opts[idx]
                                }
                            }
                        }

                        ConsoleCheckBox {
                            id: infoChk
                            visible: fieldCol.modelData.kind === "bool"
                            text: fieldCol.modelData.label
                            checked: Boolean(fieldCol.modelData.value)
                            onToggled: panel.rows[fieldCol.index].value = checked
                        }
                    }
                }
            }
        }

        ErrorBanner { message: flow.formError }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ConsoleButton {
                text: "Cancel"
                variant: "subtle"
                Layout.fillWidth: true
                onClicked: flow.closeProfile()
            }
            ConsoleButton {
                objectName: "saveUnitInfo"
                text: "Save"
                primary: true
                Layout.fillWidth: true
                onClicked: flow.saveProfile(panel.rows)
            }
        }
    }
}
