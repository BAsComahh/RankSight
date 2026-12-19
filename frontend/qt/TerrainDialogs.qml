import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: dialogs
    readonly property bool formOpen: editor.visible || undoTerrainDialog.visible

    function openUndoConfirm() {
        undoTerrainDialog.open()
    }

    ModalDialog {
        id: undoTerrainDialog
        title: "Remove last terrain?"
        standardButtons: Dialog.Yes | Dialog.No
        Label {
            text: "Remove the most recently saved terrain polygon from the match scene?"
            color: Theme.inkSecondary
            font.pixelSize: Theme.textSm
        }
        onAccepted: flow.action("undoTerrain")
    }

    ModalDialog {
        id: editor
        title: "Terrain information"
        headerDivider: true
        width: Math.min(540, Overlay.overlay.width - 40)
        height: Math.min(540, Overlay.overlay.height - 40)
        onClosed: flow.closeTerrainForm()

        ColumnLayout {
            anchors.fill: parent
            spacing: 10

            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: availableWidth
                clip: true

                TerrainFields {
                    id: fields
                    width: parent.width
                }
            }

            ErrorBanner {
                message: flow.formError
                fontSize: Theme.textSm
            }

            RowLayout {
                Layout.fillWidth: true
                Item { Layout.fillWidth: true }
                ConsoleButton { text: "Cancel"; variant: "subtle"; onClicked: editor.close() }
                ConsoleButton {
                    objectName: "saveTerrainForm"
                    text: "Save"
                    primary: true
                    onClicked: if (flow.saveTerrain(fields.values())) editor.close()
                }
            }
        }
    }

    Connections {
        target: flow
        function onFormRequested() {
            fields.load("Terrain", "difficult", "")
            editor.open()
        }
    }
}
