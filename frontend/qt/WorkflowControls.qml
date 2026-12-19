import MatchTheme 1.0
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: controls
    property bool sidebarOpen: true
    signal sidebarRequested()
    required property var uiState
    required property QtObject capabilities
    property bool replayDetailsOpen: false
    readonly property bool recalibrating: capabilities.recalibrate
    onRecalibratingChanged: if (recalibrating) {
        length.text = uiState.boardWidth
        depth.text = uiState.boardDepth
    }
    onVisibleChanged: if (!visible) {
        moreMenu.close()
        offlineSpeed.popup.close()
        offlineSlider.finishScrub()
    }
    readonly property var replayInfo: (flow.state && flow.state.replayInfo) ? flow.state.replayInfo : ({})
    readonly property bool offlineScrubbing: offlineSlider.scrubbing
    readonly property bool offlineSpeedPopupOpen: offlineSpeed.popup.visible
    Layout.fillWidth: true
    spacing: 8

    readonly property var modeStyle: Theme.modeStyle(capabilities.kind, true)

    Rectangle {
        Layout.fillWidth: true
        implicitHeight: barContent.implicitHeight + 14
        radius: Theme.radiusLg
        color: Theme.bgSurface
        border.color: controls.capabilities.live ? Theme.border : controls.modeStyle.border
        clip: true

        Rectangle {
            visible: !controls.capabilities.live
            width: 3
            height: parent.height
            anchors.left: parent.left
            color: controls.modeStyle.dot
        }

        ColumnLayout {
            id: barContent
            anchors.fill: parent
            anchors.leftMargin: !controls.capabilities.live ? 15 : 12
            anchors.rightMargin: 12
            anchors.topMargin: 7
            anchors.bottomMargin: 7
            spacing: 7

            // Live unified toolbar (display layers on the left, match actions on the right)
            RowLayout {
                visible: controls.capabilities.live
                Layout.fillWidth: true
                spacing: controls.width < 900 ? 4 : 8

                ConsoleButton {
                    iconKind: "select"
                    text: "Select"
                    implicitHeight: 32
                    primary: ui.console.tool === "select"
                    onClicked: ui.doneTool()
                }

                Rectangle {
                    Layout.preferredWidth: 1
                    Layout.preferredHeight: 20
                    color: Theme.border
                }

                OverlayToggles {
                    uiState: controls.uiState
                    prefix: "live"
                }

                Item { Layout.fillWidth: true }

                RowLayout {
                    visible: !controls.uiState.offline
                    spacing: 6

                    ConsoleButton {
                        text: controls.width < 940 ? "Unit info" : "Unit information"
                        implicitHeight: 32
                        variant: Boolean(flow.state && flow.state.profileOpen) ? "default" : "subtle"
                        active: Boolean(flow.state && flow.state.profileOpen)
                        enabled: ui.console.selected
                        tooltipText: ui.console.selected
                                     ? ("View profile and edit rule attributes for " + ui.console.unitId)
                                     : "Select a unit on the board first"
                        onClicked: {
                            if (!flow.state.profileOpen) flow.open("profile")
                            else if (!controls.sidebarOpen) controls.sidebarRequested()
                            else flow.closeProfile()
                        }
                    }
                    ConsoleButton {
                        text: "Recover units"
                        visible: controls.uiState.canRecover
                        implicitHeight: 32
                        variant: "subtle"
                        onClicked: flow.open("recover")
                    }
                    ConsoleButton {
                        text: "Recalibrate"
                        implicitHeight: 32
                        variant: "subtle"
                        onClicked: flow.open("recalibrate")
                    }
                    ConsoleButton {
                        id: moreButton
                        objectName: "liveMoreMenu"
                        iconKind: "more"
                        text: ""
                        implicitWidth: 34
                        implicitHeight: 32
                        leftPadding: 0
                        rightPadding: 0
                        variant: "subtle"
                        active: moreMenu.visible
                        tooltipText: "More tools"
                        onClicked: moreMenu.popup(moreButton, moreButton.width - moreMenu.width, moreButton.height + 4)

                        Menu {
                            id: moreMenu
                            width: 172
                            padding: 4
                            background: Rectangle {
                                radius: Theme.radiusSm
                                color: Theme.bgElevated
                                border.color: Theme.borderStrong
                                border.width: 1
                            }
                            delegate: MenuItem {
                                id: mItem
                                implicitHeight: 32
                                contentItem: Text {
                                    leftPadding: 8
                                    rightPadding: 8
                                    text: mItem.text
                                    color: mItem.enabled
                                           ? (mItem.highlighted ? Theme.selection : Theme.ink)
                                           : Theme.inkMuted
                                    font.family: Theme.fontBody
                                    font.pixelSize: Theme.textSm
                                    verticalAlignment: Text.AlignVCenter
                                }
                                background: Rectangle {
                                    radius: Theme.radiusXs
                                    color: mItem.highlighted ? Theme.accentSoft : "transparent"
                                }
                            }
                            Action {
                                objectName: "liveDebugAction"
                                text: "Debug snapshot"
                                enabled: !controls.uiState.pendingPlay
                                onTriggered: flow.open("debug")
                            }
                        }
                    }
                }
            }

            // Sub-workflow contextual bars (Recovery / Recalibrate / Replay / Debug)
            RowLayout {
                visible: !controls.capabilities.live
                Layout.fillWidth: true
                spacing: 8

                Flow {
                    Layout.fillWidth: true
                    Layout.preferredWidth: 0
                    spacing: 8

                    ConsoleButton {
                        visible: controls.capabilities.debug
                        text: "Save snapshot"
                        primary: true
                        implicitHeight: 32
                        onClicked: flow.action("saveDebug")
                    }
                    OverlayToggles {
                        visible: controls.capabilities.debug
                        uiState: controls.uiState
                        prefix: "debug"
                    }

                    Text {
                        visible: controls.capabilities.whatIf
                        text: controls.uiState.sandbox?.source || ""
                        id: sandboxSource
                        Accessible.name: text
                        HoverHandler { id: sourceHover }
                        ConsoleToolTip {
                            host: sandboxSource
                            showing: sourceHover.hovered
                            text: "Drag a tray to move it. Rotate with a corner handle. Hold Shift to snap to 15°. Changes stay in this sandbox."
                        }
                        color: Theme.inkSecondary
                        font.pixelSize: Theme.textSm
                        font.weight: Font.DemiBold
                        height: 32
                        verticalAlignment: Text.AlignVCenter
                    }
                    OverlayToggles {
                        visible: controls.capabilities.whatIf
                        prefix: "whatIf"
                        showMasksPill: false
                        uiState: controls.uiState
                    }

                    // Replay header title & action delta (no button border)
                    RowLayout {
                        visible: controls.capabilities.replay
                        // The navigation buttons follow this slot, not the step's text width.
                        width: 360
                        height: 32
                        spacing: 8

                        Text {
                            text: controls.replayInfo.stepText || "Replay"
                            color: Theme.ink
                            font.family: Theme.fontDisplay
                            font.pixelSize: Theme.textLg
                            font.weight: Font.DemiBold
                        }

                        Rectangle {
                            visible: (controls.replayInfo.stepLabel || "").length > 0
                            implicitWidth: stepKindTxt.implicitWidth + 14
                            implicitHeight: 22
                            radius: height / 2
                            color: Theme.modeReplaySoft
                            Text {
                                id: stepKindTxt
                                anchors.centerIn: parent
                                text: controls.replayInfo.stepLabel || ""
                                color: Theme.modeReplay
                                font.pixelSize: Theme.textXs
                                font.weight: Font.DemiBold
                            }
                        }

                        Rectangle {
                            visible: (controls.replayInfo.stepUnit || "").length > 0
                            implicitWidth: stepUnitRow.implicitWidth + 14
                            implicitHeight: 22
                            radius: height / 2
                            color: controls.replayInfo.stepSide === "B" ? Theme.sideBSoft
                                   : controls.replayInfo.stepSide === "A" ? Theme.sideASoft
                                   : Theme.bgSubtle
                            RowLayout {
                                id: stepUnitRow
                                anchors.centerIn: parent
                                spacing: 5
                                Rectangle {
                                    width: 7; height: 7; radius: 4
                                    color: controls.replayInfo.stepSide === "B" ? Theme.sideB
                                           : controls.replayInfo.stepSide === "A" ? Theme.sideA
                                           : Theme.inkMuted
                                }
                                Text {
                                    text: controls.replayInfo.stepUnit || ""
                                    color: Theme.ink
                                    font.pixelSize: Theme.textXs
                                    font.weight: Font.DemiBold
                                }
                            }
                        }

                        Text {
                            objectName: "replayStepDelta"
                            readonly property string summary: controls.replayInfo.stepSummary || ""
                            visible: summary.length > 0
                            text: summary.split(" · ")[0]
                            Layout.fillWidth: true
                            Layout.minimumWidth: implicitWidth
                            color: Theme.modeReplay
                            HoverHandler { id: deltaHover }
                            id: deltaLabel
                            Accessible.name: summary
                            ConsoleToolTip { host: deltaLabel; showing: deltaHover.hovered; delay: 300; text: deltaLabel.summary }
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textSm
                            font.weight: Font.DemiBold
                        }
                    }

                    Row {
                        visible: controls.capabilities.replay
                        spacing: 8
                        ConsoleButton {
                            text: "Previous"
                            shortcut: "A"
                            implicitHeight: 32
                            enabled: flow.state.step > 0
                            onClicked: flow.action("previous")
                        }
                        ConsoleButton {
                            text: "Next"
                            shortcut: "D"
                            implicitHeight: 32
                            enabled: flow.state.step + 1 < flow.state.steps
                            onClicked: flow.action("next")
                        }
                        ConsoleButton {
                            text: "Refresh"
                            variant: "subtle"
                            implicitHeight: 32
                            onClicked: flow.action("refresh")
                        }
                    }
                    OverlayToggles {
                        visible: controls.capabilities.replay
                        uiState: controls.uiState
                        prefix: "replay"
                        showMasksPill: false
                        showTerrainPill: false
                    }

                    // Recovery controls (aligned with Registration tools)
                    ConsoleButton {
                        objectName: "recoveryPoints"
                        text: "Points"
                        implicitHeight: 32
                        visible: controls.capabilities.recovery
                        active: controls.capabilities.recoveryTool === "Points"
                        enabled: controls.capabilities.canAct
                        tooltipText: "Left click + / right click − points to segment the candidate."
                        onClicked: flow.setRecoveryTool("Points")
                    }
                    ConsoleButton {
                        objectName: "recoveryRectangle"
                        text: "Rectangle"
                        implicitHeight: 32
                        visible: controls.capabilities.recovery
                        active: controls.capabilities.recoveryTool === "Rectangle"
                        enabled: controls.capabilities.canAct
                        tooltipText: "Drag with the left mouse button to draw the recovery candidate."
                        onClicked: flow.setRecoveryTool("Rectangle")
                    }
                    ConsoleButton {
                        objectName: "recoveryQuad"
                        text: "Four corners"
                        implicitHeight: 32
                        visible: controls.capabilities.recovery
                        active: controls.capabilities.recoveryTool === "Quad"
                        enabled: controls.capabilities.canAct
                        tooltipText: "Click four corners to draw the recovery candidate."
                        onClicked: flow.setRecoveryTool("Quad")
                    }
                    ConsoleButton {
                        objectName: "confirmRecoveryTarget"
                        text: "Confirm " + (flow.state.targetUnitId || "")
                        primary: true
                        implicitHeight: 32
                        visible: controls.capabilities.recovery && Boolean(flow.state.canConfirmTarget)
                        enabled: controls.capabilities.canAct
                        property var pressInfo: ({})
                        onPressed: pressInfo = flow.recoveryPress("confirm", flow.state.targetUnitId)
                        onClicked: flow.releaseRecovery(pressInfo)
                    }
                    ConsoleButton {
                        text: "Correct"
                        primary: true
                        implicitHeight: 32
                        visible: controls.capabilities.recovery && flow.state.review
                        enabled: controls.capabilities.canAct
                        property var pressInfo: ({})
                        onPressed: pressInfo = flow.recoveryPress("correct", flow.state.reviewUnitId)
                        onClicked: flow.releaseRecovery(pressInfo)
                    }
                    ConsoleButton {
                        text: "No / Search again"
                        implicitHeight: 32
                        visible: controls.capabilities.recovery && flow.state.review
                        enabled: controls.capabilities.canAct
                        property var pressInfo: ({})
                        onPressed: pressInfo = flow.recoveryPress("reject", flow.state.reviewUnitId)
                        onClicked: flow.releaseRecovery(pressInfo)
                    }
                    ConsoleButton {
                        text: "Clear / Retry"
                        variant: "subtle"
                        implicitHeight: 32
                        visible: controls.capabilities.recovery
                        enabled: controls.capabilities.canAct
                        onClicked: flow.action("clear")
                    }
                    OverlayToggles {
                        visible: controls.capabilities.recovery
                        uiState: controls.uiState
                        prefix: "recovery"
                    }
                    Rectangle {
                        visible: controls.capabilities.recovery
                        implicitWidth: recCandTxt.implicitWidth + 16
                        implicitHeight: 32
                        radius: Theme.radiusSm
                        color: controls.modeStyle.fill
                        Text {
                            id: recCandTxt
                            anchors.centerIn: parent
                            text: "Candidate · " + flow.state.candidateTime
                            color: controls.modeStyle.ink
                            font.family: Theme.fontMono
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                    }

                    // Recalibrate inline inputs
                    RowLayout {
                        visible: controls.capabilities.recalibrate
                        spacing: 8

                        Rectangle {
                            implicitWidth: calCntTxt.implicitWidth + 14
                            implicitHeight: 32
                            radius: Theme.radiusSm
                            color: controls.modeStyle.fill
                            Text {
                                id: calCntTxt
                                anchors.centerIn: parent
                                text: "Corners " + flow.state.pointCount + " / 4"
                                color: controls.modeStyle.ink
                                font.family: Theme.fontMono
                                font.pixelSize: Theme.textXs
                                font.weight: Font.DemiBold
                            }
                        }
                        Text { text: "L × W (in)"; color: Theme.inkSecondary; font.pixelSize: Theme.textSm }
                        ConsoleTextField {
                            highlightOnHover: true
                            id: length
                            objectName: "recalibrateLength"
                            text: controls.uiState.boardWidth
                            Layout.preferredWidth: 68
                            implicitHeight: 32
                            selectByMouse: true
                        }
                        Text { text: "×"; color: Theme.inkMuted }
                        ConsoleTextField {
                            highlightOnHover: true
                            id: depth
                            objectName: "recalibrateDepth"
                            text: controls.uiState.boardDepth
                            Layout.preferredWidth: 68
                            implicitHeight: 32
                            selectByMouse: true
                        }
                        ConsoleButton {
                            text: "Apply"
                            primary: true
                            implicitHeight: 32
                            enabled: flow.state.pointCount === 4 && !flow.state.calibrationPending
                            onClicked: flow.applyCalibration(length.text, depth.text)
                        }
                    }
                }

                ConsoleButton {
                    objectName: "sandboxUndo"
                    visible: controls.capabilities.whatIf
                    enabled: Boolean(controls.uiState.sandbox?.canUndo)
                    iconKind: "undo"
                    text: "Undo"
                    shortcut: "Ctrl+Z"
                    implicitHeight: 32
                    onClicked: ui.sandboxEdit("undo", "")
                }
                ConsoleButton {
                    objectName: "sandboxReset"
                    visible: controls.capabilities.whatIf
                    enabled: Boolean(controls.uiState.sandbox?.dirty)
                    iconKind: "reset"
                    text: "Reset sandbox"
                    implicitHeight: 32
                    onClicked: ui.sandboxEdit("reset", "")
                }

                // Expandable technical telemetry toggle in Replay
                Button {
                    id: detailsToggle
                    hoverEnabled: true
                    visible: controls.capabilities.replay
                    implicitHeight: 32
                    leftPadding: 10
                    rightPadding: 10
                    onClicked: controls.replayDetailsOpen = !controls.replayDetailsOpen
                    Accessible.name: controls.replayDetailsOpen ? "Hide step timestamps and unavailable list"
                                                                : "Show step timestamps, calibration and unavailable units"
                    ConsoleToolTip { host: detailsToggle; showing: detailsToggle.hovered; text: detailsToggle.Accessible.name }
                    background: Rectangle {
                        radius: Theme.radiusMd
                        color: controls.replayDetailsOpen ? Theme.modeReplaySoft
                               : (controls.replayInfo.unavailableCount || 0) > 0 ? Theme.warningSoft
                               : (detailsToggle.hovered ? Theme.bgElevated : Theme.bgSubtle)
                        border.color: controls.replayDetailsOpen ? Theme.modeReplayBorder
                                      : (controls.replayInfo.unavailableCount || 0) > 0 ? Theme.warningBorder
                                      : Theme.border
                    }
                    contentItem: RowLayout {
                        spacing: 6
                        Rectangle {
                            visible: (controls.replayInfo.unavailableCount || 0) > 0
                            width: 7; height: 7; radius: 4
                            color: Theme.warning
                        }
                        Text {
                            text: (controls.replayInfo.unavailableCount || 0) > 0
                                  ? (controls.replayInfo.unavailableCount + " unavailable")
                                  : "Details"
                            color: (controls.replayInfo.unavailableCount || 0) > 0
                                   ? Theme.warning : Theme.inkSecondary
                            font.pixelSize: Theme.textXs
                            font.weight: Font.DemiBold
                        }
                        Text {
                            text: controls.replayDetailsOpen ? "▴" : "▾"
                            color: Theme.inkMuted
                            font.pixelSize: Theme.textXs
                        }
                    }
                }

                ConsoleButton {
                    text: controls.uiState.offline ? "Back to Timeline" : "Back to Live"
                    objectName: "backToLive"
                    shortcut: controls.capabilities.whatIf ? "" : "Esc"
                    implicitHeight: 32
                    enabled: controls.capabilities.canAct
                    onClicked: flow.action("cancel")
                }
            }

            ColumnLayout {
                visible: controls.capabilities.offlineTimeline
                Layout.fillWidth: true
                spacing: 2

                RowLayout {
                    Layout.fillWidth: true
                    ConsoleButton {
                        objectName: "offlinePlayback"
                        text: controls.uiState.offlinePlaying ? "Pause" : "Play"
                        tooltipText: "Play / pause (Space)"
                        Layout.preferredWidth: 64
                        implicitHeight: 32
                        focusPolicy: Qt.NoFocus
                        onClicked: ui.toggleOfflinePlayback()
                    }
                    ConsoleButton {
                        text: "-5s"
                        tooltipText: "Skip back 5 seconds (←)"
                        variant: "subtle"
                        implicitHeight: 32
                        focusPolicy: Qt.NoFocus
                        onClicked: ui.stepOffline(-5)
                    }
                    ConsoleButton {
                        text: "+5s"
                        tooltipText: "Skip forward 5 seconds (→)"
                        variant: "subtle"
                        implicitHeight: 32
                        focusPolicy: Qt.NoFocus
                        onClicked: ui.stepOffline(5)
                    }
                    ConsoleComboBox {
                        id: offlineSpeed
                        readonly property var speeds: controls.uiState.offlineSpeeds
                        objectName: "offlineSpeed"
                        Component.onCompleted: {
                            model = speeds.map(speed => speed + "×")
                            currentIndex = Qt.binding(() => speeds.indexOf(controls.uiState.offlineSpeed))
                        }
                        Layout.preferredWidth: 74
                        focusPolicy: Qt.NoFocus
                        popup.focus: true
                        Accessible.name: "Playback speed"
                        onActivated: index => ui.setOfflineSpeed(speeds[index])
                    }
                    Text {
                        id: offlineTime
                        text: offlineSlider.value.toFixed(2) + "s"
                        color: Theme.ink
                        font.family: Theme.fontMono
                        horizontalAlignment: Text.AlignRight
                        Layout.preferredWidth: Math.ceil(offlineTimeWidth.advanceWidth)
                        TextMetrics {
                            id: offlineTimeWidth
                            font: offlineTime.font
                            text: offlineSlider.to.toFixed(2) + "s"
                        }
                    }
                    Slider {
                        id: offlineSlider
                        objectName: "offlineTimeline"
                        property bool scrubbing: false
                        property bool resumeAfterScrub: false
                        Layout.fillWidth: true
                        focusPolicy: Qt.NoFocus
                        from: 0
                        to: controls.uiState.offlineDuration || 1
                        function finishScrub() {
                            if (!scrubbing) return
                            const endValue = value
                            scrubbing = false
                            ui.finishOfflineScrub(endValue, resumeAfterScrub)
                        }
                        onMoved: if (visible) ui.seekOffline(value)
                        onPressedChanged: {
                            if (pressed) {
                                resumeAfterScrub = controls.uiState.offlinePlaying
                                scrubbing = true
                                if (resumeAfterScrub)
                                    ui.pauseOfflinePlayback()
                            } else finishScrub()
                        }
                        Binding {
                            target: offlineSlider
                            property: "value"
                            value: ui.telemetry.offlinePosition || 0
                            when: !offlineSlider.scrubbing
                            restoreMode: Binding.RestoreNone
                        }
                    }
                    Text {
                        text: (controls.uiState.offlineDuration || 0) + "s"
                        color: Theme.inkSecondary
                    }
                }
                Text {
                    Layout.fillWidth: true
                    text: ui.telemetry.offlineObservation || ""
                    color: Theme.inkSecondary
                    elide: Text.ElideRight
                }
            }

            // Replay discrete step timeline slider (P02)
            RowLayout {
                id: replayTimelineRow
                visible: controls.capabilities.replay && flow.state.steps > 0
                Layout.fillWidth: true
                spacing: 10

                readonly property int stepCount: flow.state.steps || 0
                readonly property int maxStep: Math.max(0, stepCount - 1)
                readonly property var timelineList: flow.replaySteps || []
                property int previewStep: flow.state.step || 0

                function formatStepTip(idx) {
                    if (idx < 0 || idx >= timelineList.length) return "Step " + idx
                    const s = timelineList[idx]
                    const who = s.unit ? (s.unit + " ") : ""
                    const detail = s.summary ? (" · " + s.summary) : ""
                    return "Step " + s.index + " · " + who + s.label + detail + " · " + s.time
                }

                Text {
                    text: "0 · " + (controls.replayInfo.firstTime || "0.0s")
                    color: Theme.inkMuted
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                }

                Item {
                    Layout.fillWidth: true
                    implicitHeight: 28

                    Slider {
                        id: replaySlider
                        objectName: "replaySlider"
                        anchors.fill: parent
                        from: 0
                        to: Math.max(1, replayTimelineRow.maxStep)
                        stepSize: 1
                        snapMode: Slider.SnapAlways
                        enabled: replayTimelineRow.stepCount > 1
                        live: true

                        Binding {
                            target: replaySlider
                            property: "value"
                            value: replayTimelineRow.stepCount > 1 ? (flow.state.step || 0) : 0
                            when: !replaySlider.pressed
                        }

                        onMoved: {
                            if (!visible) return
                            const nextStep = Math.round(value)
                            replayTimelineRow.previewStep = nextStep
                            if (nextStep !== flow.state.step) {
                                flow.selectReplayStep(nextStep)
                            }
                        }

                        HoverHandler {
                            id: sliderHover
                            onPointChanged: {
                                if (!replaySlider.pressed && replayTimelineRow.maxStep > 0 && replaySlider.availableWidth > 0) {
                                    const frac = Math.max(0, Math.min(1, (point.position.x - replaySlider.leftPadding) / replaySlider.availableWidth))
                                    replayTimelineRow.previewStep = Math.round(frac * replayTimelineRow.maxStep)
                                }
                            }
                        }

                        background: Item {
                            x: replaySlider.leftPadding
                            y: replaySlider.topPadding + replaySlider.availableHeight / 2 - 4
                            width: replaySlider.availableWidth
                            height: 8

                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width
                                height: 6
                                radius: 3
                                color: Theme.bgTrack
                                border.color: Theme.borderSoft
                            }

                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: replayTimelineRow.stepCount > 1 ? (replaySlider.visualPosition * parent.width) : 0
                                height: 6
                                radius: 3
                                color: Theme.modeReplayDot
                            }

                            // Discrete step markers along the track
                            Repeater {
                                model: (replayTimelineRow.stepCount > 1 && replayTimelineRow.stepCount <= 80)
                                       ? replayTimelineRow.timelineList : []
                                delegate: Rectangle {
                                    required property var modelData
                                    readonly property real pos: replayTimelineRow.maxStep > 0 ? (modelData.index / replayTimelineRow.maxStep) : 0
                                    x: Math.round(pos * parent.width - width / 2)
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: modelData.index === flow.state.step ? 6 : 4
                                    height: modelData.index === flow.state.step ? 12 : 8
                                    radius: 2
                                    color: modelData.index === 0 ? Theme.inkSecondary
                                           : modelData.side === "A" ? Theme.sideA
                                           : modelData.side === "B" ? Theme.sideB
                                           : Theme.modeReplay
                                    opacity: modelData.index <= flow.state.step ? 0.95 : 0.45
                                }
                            }
                        }

                        handle: Rectangle {
                            x: replaySlider.leftPadding + (replayTimelineRow.stepCount > 1 ? replaySlider.visualPosition * (replaySlider.availableWidth - width) : 0)
                            y: replaySlider.topPadding + replaySlider.availableHeight / 2 - height / 2
                            width: replaySlider.pressed ? 18 : 16
                            height: replaySlider.pressed ? 18 : 16
                            radius: width / 2
                            color: replaySlider.enabled
                                   ? (replaySlider.pressed ? Theme.selection : Theme.modeReplay)
                                   : Theme.borderStrong
                            border.width: 2
                            border.color: Theme.bgHeader

                            Rectangle {
                                anchors.centerIn: parent
                                width: 5; height: 5; radius: 2.5
                                color: Theme.bgHeader
                            }
                        }

                        Accessible.name: "Replay step"
                        ConsoleToolTip {
                            host: replaySlider
                            showing: (sliderHover.hovered || replaySlider.pressed) && replayTimelineRow.stepCount > 0
                            text: replayTimelineRow.formatStepTip(replaySlider.pressed ? Math.round(replaySlider.value) : replayTimelineRow.previewStep)
                        }
                    }
                }

                Text {
                    text: replayTimelineRow.stepCount > 1
                          ? (replayTimelineRow.maxStep + " · " + (controls.replayInfo.lastTime || "—"))
                          : "Initial snapshot only"
                    color: Theme.inkMuted
                    font.family: Theme.fontMono
                    font.pixelSize: Theme.textXs
                }
            }

            // Secondary guidance (non-replay) or collapsible replay telemetry row
            RowLayout {
                visible: !controls.capabilities.live && !controls.capabilities.whatIf && (
                    !controls.capabilities.replay
                    || controls.replayDetailsOpen
                    || (controls.replayInfo.error || "").length > 0
                    || (controls.replayInfo.backgroundNote || "").length > 0
                )
                Layout.fillWidth: true
                spacing: 10

                Text {
                    visible: !controls.capabilities.replay
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: Theme.inkSecondary
                    font.pixelSize: Theme.textXs
                    text: {
                        if (controls.capabilities.recalibrate) return "Click four corners directly on the continuous raw video; right click undoes. Playback continues."
                        if (controls.capabilities.recovery) {
                            const hint = controls.capabilities.recoveryTool === "Rectangle"
                                         ? "Drag a rectangle over the unit, then click or drag its ID."
                                         : controls.capabilities.recoveryTool === "Quad"
                                         ? ("Click 4 corners (" + ((flow.state.quadVertices || []).length) + "/4 · Right-click removes vertex), then click or drag its ID.")
                                         : "Left: + point · Right: − point, then click or drag an ID."
                            return hint + (flow.state.note ? (" · " + flow.state.note) : "")
                        }
                        return flow.state.note || ""
                    }
                }

                Flow {
                    visible: controls.capabilities.replay
                    Layout.fillWidth: true
                    spacing: 12

                    Text {
                        visible: controls.replayDetailsOpen
                        text: "End " + (controls.replayInfo.endTime || "—")
                              + " · Obs " + (controls.replayInfo.observedTime || "—")
                              + " · Rec " + (controls.replayInfo.recordedTime || "—")
                              + " · Calib " + (controls.replayInfo.calibrationVersion || "—")
                              + (controls.replayInfo.boardDimensions ? " · " + controls.replayInfo.boardDimensions : "")
                        color: Theme.inkMuted
                        font.family: Theme.fontMono
                        font.pixelSize: Theme.textXs
                    }
                    Text {
                        visible: controls.replayDetailsOpen && (controls.replayInfo.unavailable || "").length > 0
                        text: "No position: " + (controls.replayInfo.unavailable || "")
                        color: Theme.warning
                        font.pixelSize: Theme.textXs
                    }
                    Text {
                        visible: (controls.replayInfo.backgroundNote || "").length > 0 || (controls.replayInfo.error || "").length > 0
                        text: (controls.replayInfo.error || controls.replayInfo.backgroundNote || "")
                        color: (controls.replayInfo.error || "").length > 0 ? Theme.dangerText : Theme.warning
                        font.pixelSize: Theme.textXs
                    }
                }
            }
        }
    }
}
