import QtQuick
import Quickshell
import Quickshell.Io
import qs.Common
import qs.Widgets
import qs.Modules.Plugins
import qs.DCommon.Widgets
import "./which_llm_today/widgets" as UI

PluginComponent {
    id: root
    popoutWidth: 524
    readonly property string executable: decodeURIComponent(Qt.resolvedUrl(".venv/bin/which-llm-today").toString().replace(/^file:\/\//, ""))
    readonly property var paletteLines: Theme.isLightMode ?
        ["#087869","#af4c05","#6e4dbc","#135f9b","#ad3570","#566a16"] : client.paletteLines
    readonly property string shortName: client.pick.replace(/^Claude /, "").replace(/^GPT-(\S+) (.+)$/, "$2 $1")
    UI.ReportController {
        id: client
        onRequest: args => {
            job.command = [root.executable].concat(args)
            job.running = true
        }
    }
    Process {
        id: job
        stdout: StdioCollector { id: output }
        onExited: (code, status) => client.finish(output.text, code === 0)
    }
    Component.onCompleted: client.run("show")
    onInteractionActiveChanged: if (interactionActive) client.run("show")
    pillRightClickAction: () => client.run("refresh")
    horizontalBarPill: Component {
        Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6
            Item {
                anchors.verticalCenter: parent.verticalCenter
                width: 45
                height: 19
                UI.Plot {
                    anchors.fill: parent
                    centered: false
                    trim: true
                    compact: true
                    days: client.report?.days ?? []
                    lines: client.report?.models.map(m => m.line) ?? []
                    colors: root.paletteLines
                }
                DTooltipHost {
                    target: parent
                    text: client.summary + "\nClick for sources and models"
                    multiline: true
                }
            }
            StyledText {
                anchors.verticalCenter: parent.verticalCenter
                text: client.failed ? "Check data" : !client.report ? "Loading…" : !client.pick ? "No pick" :
                      (client.mode === "q" ? "" : client.mode.toUpperCase()+"  ") + root.shortName + (client.report?.close ? " ≈" : "")
                width: Math.min(implicitWidth,143)
                elide: Text.ElideRight
                font.pixelSize: root.textSize
                font.weight: Font.Medium
                color: client.leadIndex < 0 ? Theme.onSurfaceVariant : root.paletteLines[client.leadIndex%root.paletteLines.length]
            }
        }
    }
    verticalBarPill: horizontalBarPill
    popoutContent: Component {
        PopoutComponent {
            headerText: "Which LLM Today?"
            detailsText: client.details
            headerActions: Component {
                DRefreshButton {
                    busy: client.busy
                    tooltipText: "Refresh all sources"
                    onClicked: client.run("refresh")
                }
            }
            Loader {
                width: parent.width
                active: !!client.report
                height: item ? item.implicitHeight : 0
                sourceComponent: UI.PulsePanel {
                    report: client.report
                    colors: root.paletteLines
                    ink: Theme.onSurface
                    subtle: Theme.onSurfaceVariant
                    accent: Theme.primary
                    busy: client.busy
                    onAction: (verb, name) => client.run(verb, name)
                    onMethod: Qt.openUrlExternally(Qt.resolvedUrl("which_llm_today/METHOD.md"))
                }
            }
        }
    }
}
