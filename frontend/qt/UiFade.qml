import QtQuick

// Enter only. Hidden controls release their input area immediately.
QtObject {
    id: parentItem
    required property Item target
    readonly property bool shown: target.visible
    readonly property NumberAnimation fade: NumberAnimation {
        target: parentItem.target
        property: "opacity"
        from: 0
        to: 1
        duration: 140
        easing.type: Easing.OutCubic
    }
    onShownChanged: if (shown) fade.restart()
}
