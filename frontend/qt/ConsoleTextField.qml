import MatchTheme 1.0
import QtQuick
import QtQuick.Controls

TextField {
    id: field
    property color fieldBackground: Theme.bgTrack
    property color unfocusedBorder: Theme.border
    property bool highlightOnHover: false
    property bool emphasizeFocus: true
    readonly property bool focusEmphasized: activeFocus && emphasizeFocus

    color: Theme.ink
    placeholderTextColor: Theme.inkMuted
    selectionColor: Theme.accentSoft
    selectedTextColor: Theme.ink
    font.family: Theme.fontBody
    font.pixelSize: Theme.textSm
    leftPadding: 10
    rightPadding: 10
    background: Rectangle {
        radius: Theme.radiusSm
        color: field.fieldBackground
        border.width: field.focusEmphasized ? 1.5 : 1
        border.color: field.focusEmphasized ? Theme.selection
                      : (field.highlightOnHover && field.hovered ? Theme.borderStrong : field.unfocusedBorder)
    }
}
