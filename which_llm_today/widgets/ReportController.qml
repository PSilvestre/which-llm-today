import QtQuick

// Both hosts provide an asynchronous process and return its stdout on exit.
QtObject {
    id: client
    property var report: null
    property bool failed: false
    property bool busy: false
    property bool first: true
    readonly property var paletteLines: ["#74e4cf","#ffb879","#c5a8ff","#83c5ff","#ff9fc7","#d2dc84"]
    readonly property string pick: report?.lead ?? ""
    readonly property int leadIndex: report ? report.models.findIndex(m => m.name === pick) : -1
    readonly property string mode: report?.view ?? "q"
    readonly property string summary: (report?.views[mode] ?? "Quality") + " · " +
        (pick || "No current pick") + (report?.close ? " · close call" : "") + (report ? " · "+report.workloads[report.workload] : "")
    readonly property var online: report?.sources.filter(s => s.enabled && s.checked) ?? []
    readonly property string details: report?.demo ? "SIMULATED DATA · Offline" :
        report?.warnings.length ? report.warnings[0] : failed ? (report ? "Refresh failed · showing cache" : "Could not load the report") :
        !report?.checked ? (busy ? "Loading benchmarks…" : "No feeds checked") :
        "Last check " + new Date(report.checked*1000).toLocaleTimeString(Qt.locale(),"HH:mm") +
        "  ·  " + online.filter(s => !s.error).length + " of " + online.length + " sources reachable"
    signal request(var argumentsList)

    function run(action, value) {
        if (busy) return
        busy = true
        request(["--json", action].concat(value ? ["--", value] : []))
    }
    function finish(output, ok) {
        busy = false
        try {
            if (!ok) throw new Error("Command failed")
            const next = JSON.parse(output)
            if (next.version !== 2) throw new Error("Unsupported report version")
            if (JSON.stringify(next) !== JSON.stringify(report)) report = next
            failed = false
        } catch (error) {
            failed = true
            console.warn("Which LLM Today?", error)
        }
        if (first) {
            first = false
            Qt.callLater(() => client.run("sync"))
        }
    }
    property Timer poll: Timer {
        interval: 60000
        running: true
        repeat: true
        onTriggered: client.run("sync")
    }
}
