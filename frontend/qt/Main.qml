import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1180
    height: 820
    minimumWidth: 820
    minimumHeight: 640
    visible: true

    readonly property var s: ui.uiState
    QtObject {
        id: modes
        objectName: "windowModes"
        readonly property bool table: window.s.stage === "table"
        readonly property bool playbackStage: window.s.stage === "playback" || window.s.stage === "recalibrate"
        readonly property bool registration: !table && !playbackStage
        readonly property string kind: flow.state.kind || "live"
        readonly property bool live: playbackStage && kind === "live"
        readonly property bool replay: kind === "replay"
        readonly property bool whatIf: !window.s.offline && kind === "what_if"
        readonly property bool whatIfKeys: keys && whatIf && !liveConsole.detailsOpen
        readonly property string removeId: window.activeFocusItem?.sandboxRemoveId || ui.console.unitId || ""
        readonly property bool whatIfQueryKeys: whatIfKeys && ui.console.canQuery
        readonly property bool recovery: kind === "recovery"
        readonly property bool debug: kind === "debug"
        readonly property bool recalibrate: kind === "recalibrate"
        readonly property bool terrain: registration && kind === "terrain"
        readonly property string drawing: window.s.mode
        readonly property string recoveryTool: flow.state.tool
        readonly property bool terrainPrompt: flow.state.terrainTool === "Click prompt"
        readonly property bool editingUnits: window.s.editable && !terrain
        readonly property bool replacing: window.s.replacingBound && ["Rectangle", "Quad", "Points"].includes(drawing)
        readonly property bool canUndo: table ? window.s.tableMode === "manual" && window.s.cornerCount > 0
                                              : window.s.editable && window.s.undo
        readonly property bool readyToEdit: window.s.editable && window.s.ready
        readonly property bool canStart: registration && window.s.ready && !window.s.registrationFinishing
        readonly property bool canUndoTerrain: window.s.editable && window.s.terrainCount > 0
        readonly property bool canReset: !table && !window.s.offline
        readonly property bool canAct: !flow.state.busy
        readonly property bool recoveryRect: playbackStage && recovery && recoveryTool === "Rectangle" && canAct
        readonly property bool recoveryQuad: playbackStage && recovery && recoveryTool === "Quad" && canAct
        readonly property bool liveLayers: !playbackStage || live || whatIf || recovery || debug
        readonly property bool offlineTimeline: window.s.offline && live
        readonly property bool modalOpen: resetDialog.visible || armyFile.visible || registrationFile.visible
                                          || terrainDialogs.formOpen || workflowControls.offlineSpeedPopupOpen
        readonly property bool textInput: window.activeFocusItem instanceof TextInput || window.activeFocusItem instanceof TextEdit
        readonly property bool keys: !modalOpen && !textInput
        readonly property bool finishKeys: keys && (!terrain || terrainPrompt)
        readonly property bool offlineKeys: keys && offlineTimeline && !workflowControls.offlineScrubbing
        readonly property bool queryKeys: (keys && live && ui.console.canQuery) || whatIfQueryKeys
        readonly property bool replayKeys: keys && replay
    }
    readonly property bool tableDimensions: modes.table && s.tableMode === "dimensions"
    readonly property bool liveProfileOpen: modes.live && Boolean(flow.state.profileOpen)
    readonly property bool liveUnitsOpen: !s.offline && modes.live && !flow.state.profileOpen && ui.uncertainty.totalCount > 0
    readonly property bool hasSidebar: modes.registration || modes.recovery || liveProfileOpen || liveUnitsOpen || modes.whatIf
    readonly property bool hasToolbar: modes.registration || modes.playbackStage
    property bool sidebarManual: false
    property bool toolbarManual: false
    property bool sidebarChoice: true
    property bool toolbarChoice: true
    property bool editorRequested: false
    readonly property bool sidebarOpen: hasSidebar && (editorRequested || (sidebarManual ? sidebarChoice : width >= 1000))
    readonly property bool toolbarOpen: hasToolbar && (toolbarManual ? toolbarChoice : width >= 1000)
    readonly property bool liveSideOpen: sidebarOpen && (liveProfileOpen || liveUnitsOpen || modes.whatIf)
    readonly property bool terrainEditor: modes.terrain || Boolean(flow.state.terrainInfoOpen)
    function showSidebar() { editorRequested = true }
    onLiveProfileOpenChanged: editorRequested = liveProfileOpen
    onTerrainEditorChanged: editorRequested = terrainEditor
    function releaseHiddenFocus() {
        if (activeFocusItem && !activeFocusItem.visible) contentItem.forceActiveFocus()
    }
    onSidebarOpenChanged: if (!sidebarOpen) Qt.callLater(releaseHiddenFocus)
    onToolbarOpenChanged: if (!toolbarOpen) Qt.callLater(releaseHiddenFocus)
    readonly property int sideGap: 16
    readonly property real liveSideWidth: window.width < 1000 ? 276 : 300
    readonly property bool liveConsoleNeeded: (modes.live || modes.whatIf) && (
        ui.console.tool !== "select" || (ui.console.selected && !ui.console.canQuery)
    )
    property var tableWidthDraft: null
    property var tableDepthDraft: null
    onTableDimensionsChanged: {
        if (!tableDimensions) {
            tableWidthDraft = null
            tableDepthDraft = null
        }
    }

    readonly property var badgeStyle: Theme.modeStyle(modes.table ? "table" : modes.terrain ? "terrain"
                                                     : !modes.playbackStage ? "register" : modes.kind)

    readonly property string modeTitle: s.offline ? (modes.replay ? "History" : "Timeline") : badgeStyle.title
    title: "RankSight · " + modeTitle
    color: Theme.bgCanvas
    font.family: Theme.fontBody
    font.pixelSize: Theme.textMd
    AudienceWindow { id: audienceWindow }
    onClosing: {
        ui.setAudienceOpen(false)
        audienceWindow.hide()
        ui.close()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Compact 52px top header bar with subtle 2px mode accent stripe
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 52
            color: Theme.bgHeader

            Rectangle {
                anchors.top: parent.top
                width: parent.width
                height: 2
                color: window.badgeStyle.dot
                Behavior on color { ColorAnimation { duration: 140; easing.type: Easing.OutCubic } }
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                anchors.topMargin: 2
                spacing: window.width < 1000 ? 5 : 10

                Rectangle {
                    implicitWidth: badgeRow.implicitWidth + 16
                    implicitHeight: 26
                    radius: height / 2
                    color: window.badgeStyle.fill
                    border.color: window.badgeStyle.border
                    RowLayout {
                        id: badgeRow
                        anchors.centerIn: parent
                        spacing: 6
                        ConsoleIcon {
                            visible: modes.recovery
                            kind: "recovery"
                            ink: window.badgeStyle.ink
                        }
                        Rectangle {
                            visible: !modes.recovery
                            width: 7; height: 7; radius: 4
                            color: window.badgeStyle.dot
                        }
                        Text {
                            text: s.offline ? window.modeTitle.toUpperCase() : window.badgeStyle.text
                            color: window.badgeStyle.ink
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                            font.letterSpacing: 0.8
                        }
                    }
                }

                Text {
                    // Consume only the space left by actions, including Cancel + Esc.
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.preferredWidth: 0
                    textFormat: Text.PlainText
                    text: modes.registration && window.width < 1000 ? ""
                          : modes.playbackStage && s.offline && !modes.replay
                          ? "Offline result" : window.badgeStyle.subtitle
                    color: Theme.ink
                    font.family: Theme.fontDisplay
                    font.pixelSize: window.width < 980 ? Theme.textLg : Theme.textXl
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }

                ConsoleButton {
                    objectName: "toggleAudience"
                    readonly property bool compact: window.width < 1000
                    text: compact ? "" : "Audience"
                    iconKind: "audience"
                    variant: "ghost"
                    active: ui.audienceOpen
                    implicitHeight: 30
                    implicitWidth: compact ? 30 : implicitContentWidth + 20
                    leftPadding: compact ? 0 : 10
                    rightPadding: leftPadding
                    tooltipText: active ? "Hide audience window" : "Show audience window"
                    Accessible.name: tooltipText
                    onClicked: ui.toggleAudience()
                }

                component LayoutToggle: ConsoleButton {
                    implicitWidth: 30
                    implicitHeight: 30
                    leftPadding: 0
                    rightPadding: 0
                    variant: "ghost"
                    Accessible.name: tooltipText
                }
                LayoutToggle {
                    objectName: "toggleToolbar"
                    visible: window.hasToolbar
                    iconKind: "toolbar"
                    tooltipText: window.toolbarOpen ? "Collapse secondary toolbar" : "Expand secondary toolbar"
                    onClicked: {
                        window.toolbarChoice = !window.toolbarOpen
                        window.toolbarManual = true
                    }
                }
                LayoutToggle {
                    objectName: "toggleSidebar"
                    visible: window.hasSidebar
                    iconKind: "sidebar"
                    tooltipText: window.sidebarOpen ? "Collapse sidebar" : "Expand sidebar"
                    onClicked: {
                        window.sidebarChoice = !window.sidebarOpen
                        window.sidebarManual = true
                        window.editorRequested = false
                    }
                }
                ConsoleButton {
                    objectName: "themeToggle"
                    iconKind: Theme.dark ? "sun" : "moon"
                    implicitWidth: 30
                    leftPadding: 0
                    rightPadding: 0
                    Accessible.name: tooltipText
                    variant: "ghost"
                    implicitHeight: 30
                    tooltipText: Theme.dark ? "Switch to the light theme" : "Switch to the dark theme"
                    onClicked: appearance.toggle()
                }

                SegmentedBar {
                    visible: modes.playbackStage
                    selectedKey: modes.kind
                    objectName: "workflowModes"
                    enabled: modes.canAct && !modes.debug
                    disabledKey: !s.ready || s.pendingPlay || !(modes.live || modes.replay) ? "what_if" : ""
                    segments: s.offline ? [{ key: "live", label: "Timeline" }, { key: "replay", label: "History" }]
                                        : [{ key: "live", label: "Live" }, { key: "replay", label: "Replay" },
                                           { key: "what_if", label: "What-if" }]
                    onActivated: key => {
                        if (key === modes.kind) return
                        if (key === "live") flow.action("cancel")
                        else flow.open(key)
                    }
                }

                ConsoleButton {
                    objectName: "loadRegistration"
                    text: "Load registration"
                    variant: "subtle"
                    visible: !modes.playbackStage
                    enabled: !s.locked
                    onClicked: registrationFile.open()
                }
                ConsoleButton {
                    iconKind: "undo"
                    text: "Undo"
                    variant: "subtle"
                    visible: !modes.playbackStage
                    enabled: modes.canUndo
                    onClicked: ui.undo()
                }
                Rectangle {
                    visible: modes.canReset
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: 22
                    Layout.leftMargin: 4
                    Layout.rightMargin: 4
                    color: Theme.border
                }
                ConsoleButton {
                    objectName: "resetMatch"
                    iconKind: "reset"
                    text: "Reset"
                    variant: "dangerSubtle"
                    visible: modes.canReset
                    tooltipText: modes.playbackStage ? "End this match and start a new registration" : "Clear drafts and start a new registration"
                    onClicked: resetDialog.open()
                }
                ConsoleButton {
                    objectName: "saveRegistration"
                    text: "Save"
                    shortcut: "S"
                    visible: modes.registration && !s.locked && !s.registrationFinishing
                    enabled: modes.readyToEdit
                    onClicked: ui.finish()
                }
                Rectangle {
                    objectName: "registrationSaved"
                    visible: modes.registration && s.locked && !s.registrationFinishing
                    implicitWidth: savedText.implicitWidth + 18
                    implicitHeight: 24
                    radius: height / 2
                    color: Theme.successSoft
                    Text {
                        id: savedText
                        anchors.centerIn: parent
                        text: "Saved"
                        color: Theme.success
                        font.pixelSize: Theme.textSm
                        font.weight: Font.DemiBold
                    }
                }
                ConsoleButton {
                    objectName: "cancelRegistrationFinish"
                    text: "Cancel"
                    shortcut: "Esc"
                    visible: s.registrationFinishing
                    onClicked: flow.action("cancel")
                }
                ConsoleButton {
                    objectName: "startPlayback"
                    text: s.pendingPlay ? "Starting…" : "Start video"
                    primary: true
                    visible: modes.registration
                    enabled: modes.canStart
                    onClicked: ui.start()
                }
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: Theme.border
            }
        }

        // Workspace body
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 10
            spacing: 8

            // Registration toolbar (single compact dark card)
            Rectangle {
                id: registrationToolbar
                UiFade { target: registrationToolbar }
                visible: window.toolbarOpen && modes.registration && !modes.terrain
                Layout.fillWidth: true
                implicitHeight: regFlow.implicitHeight + 14
                radius: Theme.radiusLg
                color: Theme.bgSurface
                border.color: Theme.border

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    anchors.topMargin: 7
                    anchors.bottomMargin: 7
                    spacing: 8

                    Flow {
                        id: regFlow
                        Layout.fillWidth: true
                        spacing: 7

                        SegmentedBar {
                            variant: "registration"
                            selectedKey: modes.drawing
                            enabled: s.editable
                            segments: [{ key: "Points", label: "Points" }, { key: "Assign", label: "Assign" }]
                            onActivated: key => ui.setMode(key)
                        }

                        ConsoleButton {
                            text: "New mask"
                            shortcut: "N"
                            implicitHeight: 32
                            variant: "subtle"
                            enabled: modes.readyToEdit
                            onClicked: ui.newObject()
                        }
                        ConsoleButton {
                            text: "Rectangle"
                            implicitHeight: 32
                            active: modes.drawing === "Rectangle"
                            enabled: modes.readyToEdit
                            tooltipText: "Drag with the left mouse button to draw a mask."
                            onClicked: ui.setMode("Rectangle")
                        }
                        ConsoleButton {
                            text: "Four corners"
                            implicitHeight: 32
                            active: modes.drawing === "Quad"
                            enabled: modes.readyToEdit
                            tooltipText: "Click four corners to draw a mask."
                            onClicked: ui.setMode("Quad")
                        }
                        ConsoleButton {
                            text: "Front"
                            shortcut: "F"
                            implicitHeight: 32
                            active: modes.drawing === "Front"
                            enabled: s.canFront
                            onClicked: ui.setMode("Front")
                        }

                        Rectangle { width: 1; height: 22; color: Theme.borderSoft }

                        ConsoleButton {
                            objectName: "openTerrain"
                            text: s.terrainCount > 0 ? ("Terrain (" + s.terrainCount + ")") : "Terrain"
                            implicitHeight: 32
                            variant: "subtle"
                            enabled: s.editable
                            tooltipText: "Draw terrain polygons before starting playback."
                            onClicked: flow.open("terrain")
                        }
                        ConsoleButton {
                            objectName: "undoTerrain"
                            text: "Undo terrain"
                            implicitHeight: 32
                            variant: "subtle"
                            iconKind: "undo"
                            enabled: modes.canUndoTerrain
                            tooltipText: s.terrainCount > 0
                                         ? "Remove the most recently saved terrain polygon"
                                         : "No saved terrain polygons to remove"
                            onClicked: terrainDialogs.openUndoConfirm()
                        }

                        OverlayToggles {
                            uiState: s
                            prefix: "reg"
                        }
                    }

                    Text {
                        visible: window.width >= 1040
                        Layout.maximumWidth: window.width >= 1240 ? window.width - 1090 : 300
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        HoverHandler { id: guideHover }
                        id: regGuide
                        Accessible.name: text
                        ConsoleToolTip { host: regGuide; showing: guideHover.hovered && regGuide.truncated; text: regGuide.text }
                        color: modes.replacing
                               ? Theme.warning : Theme.inkMuted
                        font.pixelSize: Theme.textXs
                        font.weight: modes.replacing
                                     ? Font.DemiBold : Font.Normal
                        text: modes.drawing === "Front" ? "Click the front edge of the selected tray."
                              : modes.drawing === "Assign" ? "Click a mask to assign type, or click a terrain for Info."
                              : modes.drawing === "Rectangle" ? (s.replacingBound
                                    ? "Replacing " + s.selectedLabel + " · Drag to redraw · N for new mask."
                                    : "Drag to draw Mask " + s.selected + " · Ctrl+Z to undo.")
                              : modes.drawing === "Quad" ? (s.replacingBound
                                    ? "Replacing " + s.selectedLabel + " · " + s.manualVertices.length + "/4 corners · N for new mask."
                                    : "Mask " + s.selected + " · " + s.manualVertices.length + "/4 corners · Right-click removes vertex.")
                              : s.replacingBound ? "Editing " + s.selectedLabel + " · N starts a new unit."
                              : "Left: + point · Right: − point · Assign type to advance."
                    }
                }
            }

            // Registration terrain toolbar
            Rectangle {
                id: terrainToolbar
                UiFade { target: terrainToolbar }
                visible: window.toolbarOpen && modes.terrain
                Layout.fillWidth: true
                implicitHeight: regTerrainCol.implicitHeight + 14
                radius: Theme.radiusLg
                color: Theme.bgSurface
                border.color: Theme.modeTerrainBorder
                clip: true

                Rectangle {
                    width: 3
                    height: parent.height
                    anchors.left: parent.left
                    color: Theme.modeTerrainDot
                }

                ColumnLayout {
                    id: regTerrainCol
                    anchors.fill: parent
                    anchors.leftMargin: 15
                    anchors.rightMargin: 12
                    anchors.topMargin: 7
                    anchors.bottomMargin: 7
                    spacing: 7

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Flow {
                            Layout.fillWidth: true
                            spacing: 8

                            ConsoleButton {
                                objectName: "terrainPolygonTool"
                                text: "Polygon"
                                implicitHeight: 32
                                active: !modes.terrainPrompt
                                onClicked: flow.setTerrainTool("Polygon")
                            }
                            ConsoleButton {
                                objectName: "terrainClickPromptTool"
                                text: "Click prompt"
                                implicitHeight: 32
                                active: modes.terrainPrompt
                                enabled: flow.state.canUseTerrainSam
                                tooltipText: flow.state.terrainSamHint
                                onClicked: flow.setTerrainTool("Click prompt")
                            }

                            Rectangle {
                                implicitWidth: regTerCntTxt.implicitWidth + 16
                                implicitHeight: 32
                                radius: Theme.radiusSm
                                color: Theme.modeTerrainSoft
                                Text {
                                    id: regTerCntTxt
                                    anchors.centerIn: parent
                                    text: !modes.terrainPrompt ? "Vertices · " + flow.state.pointCount
                                          : "Points · " + flow.state.terrainPromptCount
                                    color: Theme.modeTerrain
                                    font.family: Theme.fontMono
                                    font.pixelSize: Theme.textXs
                                    font.weight: Font.DemiBold
                                }
                            }
                            ConsoleButton {
                                objectName: "saveTerrainPolygon"
                                text: !modes.terrainPrompt ? "Save polygon" : "Finish"
                                primary: true
                                implicitHeight: 32
                                enabled: flow.state.canFinishTerrain
                                onClicked: flow.finishTerrain()
                            }
                            ConsoleButton {
                                objectName: "clearTerrainPrompt"
                                text: "Clear"
                                implicitHeight: 32
                                visible: modes.terrainPrompt
                                enabled: flow.state.terrainPromptCount > 0
                                onClicked: flow.clearTerrainPrompt()
                            }
                            ConsoleButton {
                                text: s.terrainCount > 0 ? ("Undo terrain (" + s.terrainCount + ")") : "Undo terrain"
                                implicitHeight: 32
                                variant: "subtle"
                                iconKind: "undo"
                                enabled: modes.canUndoTerrain
                                tooltipText: s.terrainCount > 0
                                             ? "Remove the most recently saved terrain polygon"
                                             : "No saved terrain polygons to remove"
                                onClicked: terrainDialogs.openUndoConfirm()
                            }

                            Rectangle { width: 1; height: 22; color: Theme.borderSoft }

                            OverlayToggles {
                                uiState: s
                                prefix: "ter"
                            }
                        }

                        ConsoleButton {
                            objectName: "exitTerrain"
                            text: "Done"
                            shortcut: "Esc"
                            implicitHeight: 32
                            onClicked: flow.action("cancel")
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        color: Theme.inkSecondary
                        font.pixelSize: Theme.textXs
                        text: flow.state.terrainNote + (!modes.terrainPrompt && !flow.state.canUseTerrainSam
                              ? " " + flow.state.terrainSamHint : "")
                    }
                }
            }

            // Live / Auxiliary workflow controls
            WorkflowControls {
                id: workflowControls
                UiFade { target: workflowControls }
                enabled: visible
                sidebarOpen: window.sidebarOpen
                onSidebarRequested: window.showSidebar()
                capabilities: modes
                visible: window.toolbarOpen && modes.playbackStage
                uiState: s
            }

            // Main stage + right panel
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: modes.registration ? window.sideGap : 10

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 8

                    // Deep matte video/board stage (Live sidebars dock over right letterbox before shifting the board)
                    Rectangle {
                        id: stageBox
                        Row {
                            visible: modes.recovery
                            enabled: false
                            z: 3
                            x: 8
                            y: 1
                            spacing: 5
                            Repeater {
                                model: modes.recovery ? Math.max(0, Math.floor((stageBox.width - 16) / 15)) : 0
                                Rectangle { width: 10; height: 3; color: Theme.modeRecoveryDot }
                            }
                        }
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        color: Theme.bgStage
                        radius: Theme.radiusLg
                        border.width: modes.whatIf ? 0 : 1
                        border.color: (modes.terrain || (modes.playbackStage && !modes.live)) ? window.badgeStyle.border : Theme.border
                        clip: true

                        readonly property real imgAspect: (ui.video.imageWidth > 0 && ui.video.imageHeight > 0) ? (ui.video.imageWidth / ui.video.imageHeight) : (16.0 / 9.0)
                        readonly property real innerW: Math.max(1, width - 2)
                        readonly property real innerH: Math.max(1, height - 2)
                        readonly property real natW: Math.min(innerW, innerH * imgAspect)
                        readonly property real natX: (width - natW) / 2
                        readonly property real sideReserve: window.liveSideOpen ? (window.liveSideWidth + window.sideGap) : 0
                        readonly property real availW: Math.max(120, innerW - sideReserve)
                        // Keep one stage rectangle. PreserveAspectFit owns Live letterboxing;
                        // surface still follows the painted image for pointer coordinates.
                        readonly property real fitW: modes.whatIf || window.liveSideOpen ? Math.floor(availW) : Math.min(availW, innerH * imgAspect)
                        readonly property real fitH: modes.whatIf || window.liveSideOpen ? Math.floor(innerH) : fitW / imgAspect
                        function syncSandboxSize() {
                            if (modes.whatIf && fitW > 0 && fitH > 0) ui.setViewportSize(fitW, fitH)
                        }
                        onFitWChanged: if (modes.whatIf) Qt.callLater(syncSandboxSize)
                        onFitHChanged: if (modes.whatIf) Qt.callLater(syncSandboxSize)
                        Connections {
                            target: modes
                            function onWhatIfChanged() { Qt.callLater(stageBox.syncSandboxSize) }
                        }
                        readonly property real boardX: modes.whatIf || window.liveSideOpen
                            ? (modes.whatIf ? 1 : Math.max(1, Math.min(natX, 1 + availW - natW) - (fitW - natW) / 2))
                            : (width - fitW) / 2
                        readonly property real boardY: (height - fitH) / 2

                        Image {
                            id: board
                            objectName: "boardImage"
                            x: stageBox.boardX
                            y: stageBox.boardY
                            width: stageBox.fitW
                            height: stageBox.fitH
                            source: "image://match/" + ui.video.imageRevision
                            fillMode: Image.PreserveAspectFit
                            smooth: true
                            asynchronous: false
                            cache: false
                        }

                        Image {
                            id: boardOverlay
                            objectName: "boardOverlay"
                            anchors.fill: board
                            visible: Boolean(s.anyOverlay) && Boolean(ui.overlay.hasOverlay) && modes.liveLayers
                            source: "image://match/overlay/" + (ui.overlay.overlayRevision || 0)
                            fillMode: Image.PreserveAspectFit
                            smooth: true
                            asynchronous: false
                            cache: false
                        }

                        Image {
                            id: boardInteractive
                            anchors.fill: board
                            visible: Boolean(ui.interactive.hasInteractive) && (!modes.playbackStage || !modes.replay)
                            source: "image://match/interactive/" + (ui.interactive.interactiveRevision || 0)
                            fillMode: Image.PreserveAspectFit
                            smooth: true
                            asynchronous: false
                            cache: false
                        }

                        Item {
                            id: surface
                            objectName: "boardSurface"
                            width: board.paintedWidth
                            height: board.paintedHeight
                            anchors.centerIn: board
                            readonly property real scaleX: width / ui.video.imageWidth
                            readonly property real scaleY: height / ui.video.imageHeight
                            function imageRevision() { return Number(board.source.toString().split("/").pop()) }
                            // Let all mode and image bindings settle before publishing a viewport.
                            function syncLiveSize() {
                                if (!modes.whatIf && width > 0 && height > 0) ui.setViewportSize(width, height)
                            }
                            onWidthChanged: Qt.callLater(syncLiveSize)
                            onHeightChanged: Qt.callLater(syncLiveSize)
                            Component.onCompleted: Qt.callLater(syncLiveSize)

                            HoverHandler {
                                id: moveHover
                                enabled: !telestration.drawing && modes.live && ui.console.tool === "move"
                                         && ui.console.query.status === "estimated"
                                onPointChanged: if (hovered && enabled)
                                    ui.hoverMove(point.position.x / surface.scaleX, point.position.y / surface.scaleY)
                                onHoveredChanged: {
                                    if (hovered && enabled)
                                        ui.hoverMove(point.position.x / surface.scaleX, point.position.y / surface.scaleY)
                                    else if (enabled)
                                        ui.clearMoveHover()
                                }
                                onEnabledChanged: {
                                    if (!enabled) ui.clearMoveHover()
                                    else if (boardPointer.containsMouse)
                                        ui.hoverMove(boardPointer.mouseX / surface.scaleX, boardPointer.mouseY / surface.scaleY)
                                }
                            }

                            MouseArea {
                                id: boardPointer
                                // Keep the stationary pointer available across waiting ticks.
                                hoverEnabled: modes.whatIf || ui.console.tool === "move"
                                property bool sandboxPress: false
                                function sandboxEvent(phase, mouse) {
                                    ui.sandboxPointer(phase, mouse.x / surface.scaleX, mouse.y / surface.scaleY,
                                                      Boolean(mouse.modifiers & Qt.ShiftModifier))
                                }
                                onPositionChanged: mouse => {
                                    if (modes.whatIf) sandboxEvent("move", mouse)
                                }
                                onExited: if (modes.whatIf && !pressed) ui.clearMoveHover()
                                objectName: "boardPointer"
                                property bool rectGesture: false
                                property bool rectForRecovery: false
                                // The stage can move in a layout without changing its local size.
                                readonly property rect paintedArea: {
                                    let left = 0, top = 0
                                    for (let item = surface; item && item !== window.contentItem; item = item.parent) {
                                        left += item.x
                                        top += item.y
                                    }
                                    return Qt.rect(left, top, surface.width, surface.height)
                                }
                                function cancelRectangle() {
                                    if (!rectGesture) return
                                    rectGesture = false
                                    rectForRecovery = false
                                    skipNextClick = true
                                }
                                onPaintedAreaChanged: {
                                    cancelRectangle()
                                    telestration.cancelStroke()
                                }
                                Connections {
                                    target: window
                                    function onSidebarOpenChanged() { boardPointer.cancelRectangle() }
                                    function onToolbarOpenChanged() { boardPointer.cancelRectangle() }
                                }
                                property bool skipNextClick: false
                                property real startX: 0
                                property real startY: 0
                                property int startRevision: 0
                                readonly property real dragX: Math.max(0, Math.min(width, mouseX))
                                readonly property real dragY: Math.max(0, Math.min(height, mouseY))
                                anchors.fill: parent
                                acceptedButtons: Qt.LeftButton | Qt.RightButton
                                enabled: !telestration.drawing && board.status === Image.Ready && !modes.debug
                                         && (modes.playbackStage || !s.locked || modes.table)
                                cursorShape: modes.whatIf ? (ui.console.dragging ? Qt.ClosedHandCursor
                                             : ui.console.cursor === "rotate" ? Qt.CrossCursor
                                             : ui.console.cursor === "translate" ? Qt.OpenHandCursor
                                             : ui.console.cursor === "move" || ui.console.cursor === "inspect"
                                               ? Qt.PointingHandCursor : Qt.ArrowCursor)
                                             : (modes.playbackStage && modes.recovery) ? Qt.CrossCursor
                                             : modes.playbackStage ? Qt.PointingHandCursor
                                             : (modes.table || modes.terrain || modes.drawing !== "Assign") ? Qt.CrossCursor : Qt.PointingHandCursor
                                onPressed: mouse => {
                                    surface.forceActiveFocus()
                                    sandboxPress = modes.whatIf
                                    if (sandboxPress) {
                                        skipNextClick = true
                                        if (mouse.button === Qt.LeftButton) sandboxEvent("press", mouse)
                                        return
                                    }
                                    const regRect = modes.editingUnits && modes.drawing === "Rectangle"
                                    rectForRecovery = modes.recoveryRect
                                    rectGesture = (regRect || rectForRecovery) && mouse.button === Qt.LeftButton
                                    skipNextClick = false
                                    startX = mouse.x
                                    startY = mouse.y
                                    startRevision = surface.imageRevision()
                                }
                                onReleased: mouse => {
                                    if (sandboxPress) {
                                        sandboxPress = false
                                        if (!modes.whatIf) return
                                        if (mouse.button === Qt.LeftButton) sandboxEvent("release", mouse)
                                        else ui.escapeLive()
                                        return
                                    }
                                    if (rectGesture && mouse.button === Qt.LeftButton) {
                                        const forRec = rectForRecovery
                                        rectGesture = false
                                        rectForRecovery = false
                                        skipNextClick = true
                                        if (Math.abs(dragX - startX) >= 3 && Math.abs(dragY - startY) >= 3) {
                                            if (forRec) {
                                                flow.drawRecoveryRectangle(startX / surface.scaleX, startY / surface.scaleY,
                                                                           dragX / surface.scaleX, dragY / surface.scaleY)
                                            } else {
                                                ui.drawMaskRectangle(startX / surface.scaleX, startY / surface.scaleY,
                                                                     dragX / surface.scaleX, dragY / surface.scaleY, startRevision)
                                            }
                                        }
                                    }
                                }
                                onCanceled: {
                                    if (sandboxPress) ui.sandboxPointer("cancel", 0, 0, false)
                                    sandboxPress = false
                                    rectGesture = false
                                    rectForRecovery = false
                                    skipNextClick = false
                                }
                                onClicked: mouse => {
                                    if (modes.whatIf || skipNextClick) {
                                        skipNextClick = false
                                        return
                                    }
                                    skipNextClick = false
                                    ui.click(mouse.x / surface.scaleX, mouse.y / surface.scaleY,
                                             mouse.button === Qt.LeftButton, surface.imageRevision(),
                                             s.editable && modes.drawing === "Assign" ? boardBadges.hitIndex(mouse.x, mouse.y, false) : -1)
                                }

                                Rectangle {
                                    objectName: "manualRectPreview"
                                    visible: ((modes.editingUnits && modes.drawing === "Rectangle") || modes.recoveryRect)
                                             && boardPointer.rectGesture && (boardPointer.pressedButtons & Qt.LeftButton) !== 0
                                    x: Math.min(boardPointer.startX, boardPointer.dragX)
                                    y: Math.min(boardPointer.startY, boardPointer.dragY)
                                    width: Math.abs(boardPointer.startX - boardPointer.dragX)
                                    height: Math.abs(boardPointer.startY - boardPointer.dragY)
                                    color: boardPointer.rectForRecovery
                                           ? Qt.rgba(Theme.warning.r, Theme.warning.g, Theme.warning.b, 0.18)
                                           : Qt.rgba(Theme.selection.r, Theme.selection.g, Theme.selection.b, 0.16)
                                    border.color: boardPointer.rectForRecovery ? Theme.warning : Theme.selection
                                    border.width: 2
                                    z: 2
                                }
                            }

                            Repeater {
                                model: (modes.editingUnits && modes.drawing === "Quad") ? s.manualVertices
                                     : modes.recoveryQuad ? (flow.state.quadVertices || [])
                                     : []
                                Rectangle {
                                    required property var modelData
                                    x: modelData[0] * surface.scaleX - width / 2
                                    y: modelData[1] * surface.scaleY - height / 2
                                    width: 9
                                    height: 9
                                    radius: width / 2
                                    color: modes.recoveryQuad ? Theme.warning : Theme.selection
                                    border.color: Theme.bgTrack
                                    z: 2
                                }
                            }

                            DropArea {
                                anchors.fill: parent
                                keys: ["unit-recovery"]
                                enabled: modes.recovery
                                onEntered: drag => flow.hoverRecovery(drag.x / surface.scaleX, drag.y / surface.scaleY)
                                onPositionChanged: drag => flow.hoverRecovery(drag.x / surface.scaleX, drag.y / surface.scaleY)
                                onExited: flow.clearRecoveryHover()
                                onDropped: drop => {
                                    flow.dropUnit(drop.source.pressInfo, drop.x / surface.scaleX, drop.y / surface.scaleY)
                                    drop.acceptProposedAction()
                                }
                            }

                            DropArea {
                                anchors.fill: parent
                                keys: ["unit-type"]
                                enabled: modes.editingUnits && board.status === Image.Ready
                                function hoverTypeAt(x, y) {
                                    ui.hoverType(x / surface.scaleX, y / surface.scaleY, surface.imageRevision(),
                                                 boardBadges.hitIndex(x, y, true))
                                }
                                onEntered: drag => hoverTypeAt(drag.x, drag.y)
                                onPositionChanged: drag => hoverTypeAt(drag.x, drag.y)
                                onExited: ui.clearHover()
                                onDropped: drop => {
                                    ui.dropType(drop.source.typeId, drop.x / surface.scaleX, drop.y / surface.scaleY,
                                                surface.imageRevision(), drop.source.entryId, boardBadges.hitIndex(drop.x, drop.y, true))
                                    drop.acceptProposedAction()
                                }
                            }

                            // Crisp vector rounded-pill unit & terrain badges (never intercept clicks)
                            BoardBadges {
                                id: boardBadges
                                objectName: "boardBadges"
                                suppressHover: telestration.drawing
                                hud: unitHud
                                readoutBounds: distanceReadout.bounds
                                anchors.fill: parent
                                z: 1
                                visible: Boolean(s.labels) && !modes.table && (modes.liveLayers || modes.replay)
                                badges: ui.badges
                                hoverObjectId: s.editable ? (s.hoverObjectId || -1) : -1
                                selectedUnitId: modes.recovery ? s.recoveryBadgeId : (modes.live || modes.whatIf) ? (ui.console.unitId || "") : ""
                                targetUnitId: (modes.live || modes.whatIf) ? (ui.console.targetId || "") : ""
                                selectedTerrainId: modes.registration ? (flow.state.selectedTerrainId || "") : ""
                            }
                        }

                        TelestrationLayer {
                            objectName: "telestrationLayer"
                            anchors.fill: surface
                            interactive: true
                            visible: telestration.allowed && (telestration.drawing || telestration.hasAnyStrokes)
                            z: telestration.drawing ? 3.5 : 1.5
                        }

                        TerrainHud {
                            id: terrainHud
                            sidebarOpen: window.sidebarOpen
                            onSidebarRequested: window.showSidebar()
                            objectName: "terrainHud"
                            anchors.fill: parent
                            visible: s.terrain && modes.registration && !modes.terrain && Boolean(flow.state.selectedTerrainId)
                            terrainData: flow.state.selectedTerrain || ({})
                            centerX: flow.state.terrainCenterX !== undefined ? flow.state.terrainCenterX : 0.5
                            centerY: flow.state.terrainCenterY !== undefined ? flow.state.terrainCenterY : 0.5
                            cardX: flow.state.terrainCardX !== undefined ? flow.state.terrainCardX : 0.35
                            cardY: flow.state.terrainCardY !== undefined ? flow.state.terrainCardY : 0.5
                            infoOpen: Boolean(flow.state.terrainInfoOpen)
                            z: 2
                            imageRect: Qt.rect(surface.x, surface.y, surface.width, surface.height)
                        }

                        UnitHud {
                            id: unitHud
                            interactive: !telestration.drawing
                            sidebarOpen: window.sidebarOpen
                            onSidebarRequested: window.showSidebar()
                            offline: s.offline
                            whatIf: modes.whatIf
                            facingBottom: liveConsole.visible ? liveConsole.y - 4 : height
                            facingAvoidRect: telestrationDock.visible
                                ? Qt.rect(telestrationDock.x, telestrationDock.y, telestrationDock.width, telestrationDock.height)
                                : Qt.rect(0, 0, 0, 0)
                            canRecover: s.canRecover
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            anchors.rightMargin: stageBox.sideReserve
                            visible: (modes.live || modes.whatIf) && ui.console.selected && !ui.console.dragging
                            viewData: ui.console
                            z: 2
                            imageRect: Qt.rect(surface.x, surface.y, surface.width, surface.height)
                        }

                        DistanceLabel {
                            id: distanceReadout
                            anchors.left: parent.left
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            anchors.rightMargin: stageBox.sideReserve
                            bottomLimit: liveConsole.visible ? liveConsole.y - 6 : height - 6
                            visible: (modes.live || modes.whatIf) && ui.console.query.showDistance
                            query: ui.console.query
                            z: 3
                            imageRect: Qt.rect(surface.x, surface.y, surface.width, surface.height)
                        }

                        LiveConsole {
                            id: liveConsole
                            UiFade { target: liveConsole }
                            visible: window.liveConsoleNeeded
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            anchors.leftMargin: 12
                            anchors.rightMargin: stageBox.sideReserve + 12
                            anchors.bottomMargin: 10
                            z: 6
                            viewData: ui.console
                        }

                        TelestrationDock {
                            id: telestrationDock
                            objectName: "telestrationDock"
                            visible: telestration.allowed
                            x: 12
                            y: (liveConsole.visible ? liveConsole.y - 8 : stageBox.height - 10) - height
                            maximumWidth: stageBox.width - stageBox.sideReserve - 24
                            z: 7
                        }

                        // Subtle shadow under docked Live right panel
                        Rectangle {
                            visible: window.liveSideOpen
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            anchors.topMargin: 11
                            anchors.bottomMargin: 5
                            anchors.rightMargin: 8
                            width: window.liveSideWidth + 3
                            radius: Theme.radiusLg + 1
                            color: Theme.bgShadow
                            z: 4
                        }

                        UnitInfoPanel {
                            id: unitInfoPanel
                            enabled: visible
                            UiFade { target: unitInfoPanel }
                            objectName: "unitInfoPanel"
                            visible: window.sidebarOpen && window.liveProfileOpen
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            anchors.margins: 8
                            width: window.liveSideWidth
                            z: 5
                        }

                        Rectangle {
                            id: virtualPanel
                            enabled: visible
                            UiFade { target: virtualPanel }
                            objectName: "sandboxUnits"
                            visible: window.sidebarOpen && modes.whatIf
                            anchors { top: parent.top; bottom: parent.bottom; right: parent.right; margins: 8 }
                            width: window.liveSideWidth
                            z: 5
                            color: Theme.bgSurface
                            border.color: Theme.modeWhatIfBorder
                            radius: Theme.radiusLg
                            readonly property var rows: s.sandbox?.rows || ({A: [], B: [], removed: []})
                            property bool expanded: false
                            Connections { target: modes; function onWhatIfChanged() { virtualPanel.expanded = false } }
                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 6
                                Text {
                                    text: "Virtual units"
                                    font.family: Theme.fontDisplay
                                    font.pixelSize: Theme.textLg
                                    font.weight: Font.DemiBold
                                    color: Theme.ink
                                }
                                Flickable {
                                    id: unitScroll
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    clip: true
                                    contentHeight: unitList.implicitHeight
                                    boundsBehavior: Flickable.StopAtBounds
                                    ScrollBar.vertical: ScrollBar {}
                                    Column {
                                        id: unitList
                                        width: unitScroll.width - 4
                                        spacing: 8
                                        Row {
                                            width: parent.width
                                            spacing: 6
                                            Repeater {
                                                model: ["A", "B"]
                                                Column {
                                                    id: army
                                                    required property string modelData
                                                    readonly property color tone: modelData === "A" ? Theme.sideA : Theme.sideB
                                                    width: (unitList.width - 6) / 2
                                                    spacing: 3
                                                    Text {
                                                        text: "Side " + army.modelData
                                                        font.pixelSize: Theme.textSm
                                                        font.weight: Font.DemiBold
                                                        color: army.tone
                                                    }
                                                    Repeater {
                                                        model: virtualPanel.rows[army.modelData]
                                                        Rectangle {
                                                            id: virtualUnit
                                                            HoverHandler { id: virtualHover; blocking: false }
                                                            required property var modelData
                                                            width: army.width
                                                            objectName: "virtualUnit_" + modelData.uid
                                                            readonly property bool selected: ui.console.unitId === modelData.uid
                                                            height: 32
                                                            radius: Theme.radiusSm
                                                            color: selected ? Theme.accentSoft : virtualHover.hovered ? Theme.bgHover : Theme.bgSubtle
                                                            border.color: selected ? Theme.accentBorder : Theme.border
                                                            Rectangle {
                                                                x: 2; y: 5
                                                                width: 3; height: parent.height - 10
                                                                radius: 1.5
                                                                color: virtualUnit.selected ? Theme.selection : army.tone
                                                            }
                                                            Column {
                                                                anchors { left: parent.left; right: removeVirtual.left; verticalCenter: parent.verticalCenter; leftMargin: 9 }
                                                                RowLayout {
                                                                    width: parent.width
                                                                    height: 13
                                                                    spacing: 2
                                                                    Text {
                                                                        Layout.fillWidth: true
                                                                        text: virtualUnit.modelData.uid
                                                                        textFormat: Text.PlainText
                                                                        elide: Text.ElideRight
                                                                        font.family: Theme.fontMono
                                                                        font.pixelSize: Theme.textXs
                                                                        font.weight: Font.DemiBold
                                                                        color: virtualUnit.selected ? Theme.selection : Theme.ink
                                                                    }
                                                                    Text {
                                                                        text: !virtualUnit.modelData.positioned ? "No pose" : virtualUnit.modelData.moved ? "Moved" : ""
                                                                        color: Theme.inkSecondary
                                                                        font.pixelSize: Theme.text2xs
                                                                    }
                                                                }
                                                                Text {
                                                                    width: parent.width
                                                                    height: 13
                                                                    text: virtualUnit.modelData.name
                                                                    textFormat: Text.PlainText
                                                                    elide: Text.ElideRight
                                                                    color: Theme.inkSecondary
                                                                    font.pixelSize: Theme.textXs
                                                                }
                                                            }
                                                            MouseArea {
                                                                anchors.fill: parent
                                                                cursorShape: Qt.PointingHandCursor
                                                                enabled: virtualUnit.modelData.positioned
                                                                onClicked: ui.inspectUnit(virtualUnit.modelData.uid)
                                                            }
                                                            Button {
                                                                id: removeVirtual
                                                                hoverEnabled: true
                                                                objectName: "sandboxRemove_" + virtualUnit.modelData.uid
                                                                anchors { right: parent.right; verticalCenter: parent.verticalCenter; rightMargin: 4 }
                                                                width: 26
                                                                height: 26
                                                                focusPolicy: Qt.TabFocus
                                                                readonly property string sandboxRemoveId: virtualUnit.modelData.uid
                                                                activeFocusOnTab: true
                                                                opacity: virtualHover.hovered || ui.console.unitId === sandboxRemoveId || activeFocus ? 1 : 0
                                                                onActiveFocusChanged: {
                                                                    if (!activeFocus) return
                                                                    const top = virtualUnit.mapToItem(unitList, 0, 0).y
                                                                    unitScroll.contentY = Math.max(top + virtualUnit.height - unitScroll.height,
                                                                                                  Math.min(top, unitScroll.contentY))
                                                                }
                                                                Accessible.name: "Remove " + virtualUnit.modelData.uid
                                                                ConsoleToolTip {
                                                                    host: removeVirtual
                                                                    showing: removeVirtual.hovered
                                                                    text: removeVirtual.Accessible.name
                                                                }
                                                                background: Rectangle {
                                                                    color: removeVirtual.hovered ? Theme.dangerSoft : Theme.bgSurface
                                                                    radius: Theme.radiusSm
                                                                    border.width: removeVirtual.visualFocus ? 2 : 1
                                                                    border.color: removeVirtual.visualFocus ? Theme.selection : Theme.border
                                                                    ConsoleIcon {
                                                                        anchors.centerIn: parent
                                                                        kind: "remove"
                                                                        ink: removeVirtual.hovered ? Theme.dangerText : Theme.inkSecondary
                                                                    }
                                                                }
                                                                contentItem: Item {}
                                                                onClicked: ui.sandboxEdit("remove", virtualUnit.modelData.uid)
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        ConsoleButton {
                                            visible: virtualPanel.rows.removed.length > 0
                                            text: (virtualPanel.expanded ? "▾ " : "▸ ") + "Removed (" + virtualPanel.rows.removed.length + ")"
                                            variant: "subtle"
                                            onClicked: virtualPanel.expanded = !virtualPanel.expanded
                                        }
                                        Repeater {
                                            model: virtualPanel.expanded ? virtualPanel.rows.removed : []
                                            Text {
                                                required property var modelData
                                                width: unitList.width
                                                text: modelData.uid + " · " + modelData.name
                                                font.pixelSize: Theme.textSm
                                                color: Theme.inkMuted
                                                elide: Text.ElideRight
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        UncertaintyPanel {
                            id: liveUnitsPanel
                            UiFade { target: liveUnitsPanel }
                            visible: window.sidebarOpen && window.liveUnitsOpen
                            enabled: visible && !s.pendingPlay
                            anchors.top: parent.top
                            anchors.bottom: parent.bottom
                            anchors.right: parent.right
                            anchors.margins: 8
                            width: window.liveSideWidth
                            z: 5
                            viewData: ui.uncertainty
                            selectedUnit: ui.console.unitId
                            onInspectRequested: unitId => ui.inspectUnit(unitId)
                            onRecoverRequested: unitId => flow.open("recover", unitId)
                            onRemoveRequested: (unitId, generation) => ui.removeUnit(unitId, generation)
                            onRestoreRequested: (unitId, generation) => ui.restoreUnit(unitId, generation)
                        }
                    }

                    // Table setup card
                    Rectangle {
                        visible: modes.table
                        Layout.fillWidth: true
                        implicitHeight: tableCardCol.implicitHeight + 24
                        radius: Theme.radiusLg
                        color: Theme.bgSurface
                        border.color: Theme.border

                        ColumnLayout {
                            id: tableCardCol
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 10

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Rectangle {
                                    implicitWidth: stepChip.implicitWidth + 14
                                    implicitHeight: 22
                                    radius: height / 2
                                    color: Theme.bgElevated
                                    Text {
                                        id: stepChip
                                        anchors.centerIn: parent
                                        text: s.tableMode === "dimensions" ? "STEP 2 / 2" : "STEP 1 / 2"
                                        color: Theme.inkSecondary
                                        font.family: Theme.fontMono
                                        font.pixelSize: Theme.textXs
                                        font.weight: Font.DemiBold
                                    }
                                }
                                Text {
                                    text: s.tableMode === "dimensions" ? "Confirm physical table dimensions"
                                          : s.tableMode === "detecting" ? "Finding table corners…"
                                          : s.tableMode === "manual" ? "Mark four table corners · " + s.cornerCount + " / 4"
                                          : "Are the table corners aligned?"
                                    color: Theme.ink
                                    font.family: Theme.fontDisplay
                                    font.pixelSize: Theme.textLg
                                    font.weight: Font.DemiBold
                                    Layout.fillWidth: true
                                }
                                Text {
                                    visible: window.width >= 940
                                    text: s.tableMode === "dimensions" ? "Entered dimensions scale millimetre measurements."
                                          : "Keep TL / TR / BR / BL on the physical table corners."
                                    color: Theme.inkMuted
                                    font.pixelSize: Theme.textXs
                                }
                            }

                            RowLayout {
                                visible: s.tableMode !== "dimensions"
                                spacing: 8
                                ConsoleButton {
                                    objectName: "confirmCorners"
                                    text: "Yes · Continue"
                                    primary: true
                                    enabled: s.canConfirmCorners
                                    onClicked: ui.reviewDimensions()
                                }
                                ConsoleButton {
                                    objectName: "manualCorners"
                                    text: s.tableMode === "manual" ? "Clear" : "Manual correction"
                                    onClicked: ui.manualCorners()
                                }
                                ConsoleButton {
                                    text: "Auto detect"
                                    variant: "subtle"
                                    enabled: s.tableMode !== "detecting"
                                    onClicked: ui.detectCorners()
                                }
                            }

                            RowLayout {
                                visible: s.tableMode === "dimensions"
                                spacing: 10
                                Column {
                                    spacing: 4
                                    Text { text: "Length · TL → TR (in)"; color: Theme.inkSecondary; font.pixelSize: Theme.textXs; font.weight: Font.DemiBold }
                                    ConsoleTextField {
                                        unfocusedBorder: Theme.borderStrong
                                        id: tableWidth
                                        objectName: "tableWidth"
                                        width: 150
                                        height: 34
                                        text: window.tableWidthDraft === null ? s.boardWidth : window.tableWidthDraft
                                        onTextEdited: window.tableWidthDraft = text
                                        selectByMouse: true
                                        onAccepted: ui.confirmTable(tableWidth.text, tableDepth.text)
                                    }
                                }
                                Column {
                                    spacing: 4
                                    Text { text: "Width · TL → BL (in)"; color: Theme.inkSecondary; font.pixelSize: Theme.textXs; font.weight: Font.DemiBold }
                                    ConsoleTextField {
                                        unfocusedBorder: Theme.borderStrong
                                        id: tableDepth
                                        objectName: "tableDepth"
                                        width: 150
                                        height: 34
                                        text: window.tableDepthDraft === null ? s.boardDepth : window.tableDepthDraft
                                        onTextEdited: window.tableDepthDraft = text
                                        selectByMouse: true
                                        onAccepted: ui.confirmTable(tableWidth.text, tableDepth.text)
                                    }
                                }
                                ConsoleButton {
                                    text: "Continue"
                                    primary: true
                                    Layout.alignment: Qt.AlignBottom
                                    onClicked: ui.confirmTable(tableWidth.text, tableDepth.text)
                                }
                                ConsoleButton {
                                    text: "Back"
                                    variant: "subtle"
                                    Layout.alignment: Qt.AlignBottom
                                    onClicked: ui.backToCorners()
                                }
                            }
                        }
                    }
                }

                CatalogPanel {
                    id: catalogPanel
                    enabled: visible
                    objectName: "catalogPanel"
                    UiFade { target: catalogPanel }
                    visible: window.sidebarOpen && modes.registration && !window.terrainEditor
                    Layout.preferredWidth: window.liveSideWidth
                    Layout.fillHeight: true
                    state: s
                    dragLayer: Overlay.overlay
                    onImportRequested: side => { armyFile.side = side; armyFile.open() }
                }

                TerrainPanel {
                    id: terrainPanel
                    enabled: visible
                    UiFade { target: terrainPanel }
                    objectName: "terrainPanel"
                    visible: window.sidebarOpen && modes.registration && window.terrainEditor
                    drawMode: modes.terrain
                    Layout.preferredWidth: window.liveSideWidth
                    Layout.fillHeight: true
                }

                RecoveryPanel {
                    id: recoveryPanel
                    enabled: visible
                    UiFade { target: recoveryPanel }
                    visible: window.sidebarOpen && modes.playbackStage && modes.recovery
                    Layout.preferredWidth: window.liveSideWidth
                    Layout.fillHeight: true
                }
            }
        }

        // Slim bottom telemetry footer
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: statusColumn.implicitHeight + 12
            color: Theme.bgFooter

            Rectangle {
                anchors.top: parent.top
                width: parent.width
                height: 1
                color: Theme.border
            }

            ColumnLayout {
                id: statusColumn
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                anchors.topMargin: 6
                anchors.bottomMargin: 6
                spacing: 4

                RowLayout {
                    id: statusRow
                    Layout.fillWidth: true
                    Layout.minimumHeight: 24
                    spacing: 8

                    Rectangle {
                        width: 7; height: 7; radius: 4
                        color: s.ready ? Theme.success : s.loading ? Theme.inkSecondary : Theme.dangerText
                    }
                    Text {
                        text: s.modelLabel
                        color: s.ready ? Theme.success : s.loading ? Theme.inkSecondary : Theme.dangerText
                        font.pixelSize: Theme.textSm
                        font.weight: Font.DemiBold
                    }
                    ProgressBar {
                        visible: s.loading
                        indeterminate: s.progress < 0
                        value: Math.max(0, s.progress)
                        Layout.preferredWidth: 120
                    }
                    readonly property bool showStatusNote: (ui.telemetry.note || "").length > 0
                        && (!s.offline || ui.telemetry.noticeError || ui.telemetry.note !== ui.telemetry.offlineObservation)
                    Text {
                        visible: statusRow.showStatusNote
                        text: "·"
                        color: Theme.inkMuted
                        font.pixelSize: Theme.textXs
                    }
                    Text {
                        objectName: "statusNote"
                        visible: statusRow.showStatusNote
                        id: statusNote
                        text: ui.telemetry.noteSummary
                        textFormat: Text.PlainText
                        Accessible.name: ui.telemetry.note
                        color: ui.telemetry.noticeError ? Theme.warning : Theme.inkSecondary
                        font.pixelSize: Theme.textXs
                        font.weight: ui.telemetry.noticeError ? Font.DemiBold : Font.Normal
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        ConsoleToolTip {
                            objectName: "statusTooltip"
                            host: statusNote
                            showing: noteHover.containsMouse
                            text: ui.telemetry.note
                        }
                        MouseArea { id: noteHover; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                    }
                    Item {
                        visible: !statusRow.showStatusNote
                        Layout.fillWidth: true
                    }
                    RowLayout {
                        visible: modes.live && ui.console.selected && !window.liveConsoleNeeded
                        spacing: 6
                        Rectangle {
                            width: 6; height: 6; radius: 3
                            color: Theme.selection
                        }
                        Text {
                            text: ui.console.unitId
                            color: Theme.ink
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                        ConsoleButton {
                            objectName: "clearSelectionFooter"
                            text: "Clear"
                            variant: "subtle"
                            implicitHeight: 22
                            leftPadding: 8
                            rightPadding: 8
                            cornerRadius: Theme.radiusSm
                            tooltipText: "Clear selection (Esc)"
                            onClicked: ui.clearSelection()
                        }
                    }
                    Text {
                        objectName: "sourceClock"
                        text: "Src " + ui.telemetry.sourceTime + "s"
                        HoverHandler { id: clockHover }
                        id: clockLabel
                        Accessible.name: text
                        ConsoleToolTip {
                            host: clockLabel
                            showing: clockHover.hovered
                            delay: 350
                            text: (s.offline && (ui.telemetry.offlineObservation || "").length > 0)
                                ? ui.telemetry.offlineObservation
                                : (clockLabel.text + " · Mask " + ui.telemetry.observationTime + "s · Geom " + ui.telemetry.geometryTime + "s")
                        }
                        color: Theme.inkMuted
                        font.family: Theme.fontMono
                        font.pixelSize: Theme.textXs
                    }
                }

                Text {
                    Layout.fillWidth: true
                    visible: ui.telemetry.historyWarning.length > 0
                    text: ui.telemetry.historyWarning
                    color: Theme.warning
                    font.pixelSize: Theme.textXs
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                }
            }
        }
    }

    FileDialog {
        id: registrationFile
        title: "Load registration · select prompts.json"
        currentFolder: s.archivesFolder
        nameFilters: ["Registration (prompts.json)"]
        onAccepted: ui.loadArchive(selectedFile)
    }
    FileDialog {
        id: armyFile
        property string side: "A"
        title: "Import list " + side
        currentFolder: s.inputsFolder
        nameFilters: ["Army lists (*.pdf *.json)", "PDF (*.pdf)", "JSON (*.json)"]
        onAccepted: ui.importList(selectedFile, side)
    }
    ModalDialog {
        id: resetDialog
        closePolicy: telestration.drawing ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
        anchors.centerIn: parent
        title: "Start a new registration?"
        Label {
            // The modal overlay blocks window shortcuts while this dialog is open.
            Shortcut {
                sequence: "Escape"
                autoRepeat: false
                enabled: resetDialog.visible && telestration.drawing
                onActivated: telestration.exitDrawing()
            }
            text: "Current drafts will be cleared. Saved references are kept."
            color: Theme.inkSecondary
            font.pixelSize: Theme.textSm
        }
        footer: Rectangle {
            implicitHeight: 54
            color: "transparent"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 18
                spacing: 8
                Item { Layout.fillWidth: true }
                ConsoleButton {
                    text: "Cancel"
                    variant: "subtle"
                    onClicked: resetDialog.reject()
                }
                ConsoleButton {
                    iconKind: "reset"
                    text: "Reset"
                    variant: "danger"
                    onClicked: resetDialog.accept()
                }
            }
        }
        onAccepted: ui.reset()
    }
    TerrainDialogs {
        id: terrainDialogs
    }
    Shortcut { sequences: [StandardKey.Undo]; enabled: !modes.playbackStage && !s.registrationFinishing && modes.keys; onActivated: ui.undo() }
    Shortcut { sequence: "N"; enabled: modes.editingUnits && modes.keys; onActivated: ui.newObject() }
    Shortcut { sequence: "F"; enabled: s.canFront && !modes.terrain && modes.keys; onActivated: ui.setMode("Front") }
    Shortcut {
        sequence: "S"
        enabled: modes.readyToEdit && modes.finishKeys
        onActivated: ui.finish()
    }
    Shortcut {
        sequence: "Space"
        enabled: modes.canStart && modes.finishKeys
        onActivated: ui.start()
    }
    Shortcut { sequence: "Tab"; enabled: modes.editingUnits && !modes.modalOpen
                 && (!window.activeFocusItem || window.activeFocusItem === window.contentItem || window.activeFocusItem === surface); onActivated: ui.setMode(modes.drawing === "Assign" ? "Points" : "Assign") }
    Shortcut {
        sequence: "R"
        autoRepeat: false
        enabled: modes.canReset && modes.keys && !modes.whatIf
        onActivated: resetDialog.open()
    }
    Shortcut {
        sequence: "T"
        autoRepeat: false
        enabled: !modes.table && modes.keys
        onActivated: ui.setOverlay("trays", !s.trays)
    }
    Shortcut { sequence: "O"; enabled: !modes.table && modes.keys; onActivated: ui.toggleAllOverlays() }
    Shortcut {
        sequence: "Escape"
        enabled: (modes.terrain || s.registrationFinishing) && modes.keys
        onActivated: flow.action("cancel")
    }
    Shortcut {
        sequences: ["Return", "Enter"]
        enabled: modes.terrain && modes.terrainPrompt && flow.state.canFinishTerrain
                 && modes.keys
        onActivated: flow.finishTerrain()
    }
    Shortcut {
        sequence: "Escape"
        enabled: modes.registration && !modes.terrain && !s.registrationFinishing && modes.keys
                 && (Boolean(flow.state.terrainInfoOpen) || Boolean(flow.state.selectedTerrainId))
        onActivated: flow.state.terrainInfoOpen ? flow.closeTerrainInfo() : flow.clearTerrainSelection()
    }
    Shortcut {
        sequences: [StandardKey.Undo]
        enabled: modes.whatIfKeys && Boolean(s.sandbox?.canUndo)
        onActivated: ui.sandboxEdit("undo", "")
    }
    Shortcut {
        sequences: ["Delete", "Backspace"]
        enabled: modes.whatIfKeys && modes.removeId.length > 0
        autoRepeat: false
        onActivated: ui.sandboxEdit("remove", modes.removeId)
    }
    Shortcut { sequence: "D"; enabled: modes.queryKeys; onActivated: ui.liveTool("distance") }
    Shortcut { sequence: "L"; enabled: !s.offline && modes.queryKeys; onActivated: ui.liveTool("los") }
    Shortcut { sequence: "V"; enabled: !s.offline && modes.queryKeys; onActivated: ui.liveTool("move") }
    Shortcut { sequences: ["Left", "A"]; enabled: modes.replayKeys; onActivated: flow.action("previous") }
    Shortcut { sequences: ["Right", "D"]; enabled: modes.replayKeys; onActivated: flow.action("next") }
    Shortcut { sequences: [StandardKey.Undo]; enabled: modes.recoveryQuad && modes.keys; onActivated: flow.undoRecoveryVertex() }
    Shortcut {
        sequence: "Escape"
        enabled: !resetDialog.visible && (telestration.drawing || (modes.playbackStage && modes.keys && !liveConsole.detailsOpen))
        autoRepeat: false
        onActivated: {
            if (telestration.drawing) {
                telestration.exitDrawing()
                return
            }
            if (modes.whatIf)
                ui.escapeLive()
            else if (flow.state.profileOpen)
                flow.closeProfile()
            else if (!liveUnitsPanel.cancelConfirmation())
                ui.escapeLive()
        }
    }
    Shortcut { sequences: ["Q", "Space"]; enabled: !s.offline && modes.live && modes.keys; onActivated: ui.clearSelection() }
    Shortcut { sequence: "Space"; enabled: modes.offlineKeys; onActivated: ui.toggleOfflinePlayback() }
    Shortcut { sequence: "Left"; enabled: modes.offlineKeys; onActivated: ui.stepOffline(-5.0) }
    Shortcut { sequence: "Right"; enabled: modes.offlineKeys; onActivated: ui.stepOffline(5.0) }
    Shortcut { sequence: "Q"; enabled: modes.offlineKeys; onActivated: ui.clearSelection() }
}
