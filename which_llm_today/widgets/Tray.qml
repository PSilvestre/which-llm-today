pragma ComponentBehavior: Bound
import QtQuick

Rectangle {
    id: window
    width: 524
    height: 680
    color: "#10191f"
    signal request(var args)
    signal result(string output, bool ok)
    signal refresh()
    signal reopened()
    signal openMethod()
    readonly property string summary: client.summary
    onResult: (output, ok) => client.finish(output, ok)
    onRefresh: client.run("refresh")
    onReopened: client.run("show")
    ReportController {
        id: client
        onRequest: args => window.request(args)
    }
    Text {
        x: 16; y: 18
        font.pixelSize: 13
        color: "#b6c6cf"
        text: client.details
    }
    Rectangle {
        anchors.right: parent.right
        anchors.rightMargin: 16
        y: 10; width: 90; height: 30; radius: 8
        color: refreshButton.containsMouse ? "#293d42" : "#202f36"
        Text {
            anchors.centerIn: parent
            font.pixelSize: 13
            color: "#87e3cf"
            text: client.busy ? "Checking…" : "Refresh"
        }
        MouseArea {
            id: refreshButton
            anchors.fill: parent
            hoverEnabled: true
            enabled: !client.busy
            cursorShape: Qt.PointingHandCursor
            onClicked: window.refresh()
        }
    }
    Flickable {
        id: scroll
        anchors.fill: parent
        anchors.topMargin: 52
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        clip: true
        contentWidth: width
        contentHeight: panel.height + 16
        boundsBehavior: Flickable.StopAtBounds
        Loader {
            id: panel
            width: scroll.width
            active: !!client.report
            sourceComponent: PulsePanel {
                report: client.report
                colors: client.paletteLines
                busy: client.busy
                onAction: (verb, value) => client.run(verb, value)
                onMethod: window.openMethod()
                onPageChanged: scroll.contentY = 0
            }
        }
    }
}
