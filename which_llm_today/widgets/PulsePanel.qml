pragma ComponentBehavior: Bound
import QtQuick

Column {
    id: panel
    required property var report
    required property var colors
    property color ink: "#e7eef2"
    property color subtle: "#becaca"
    property color accent: "#91dad3"
    property bool busy: false
    signal action(string verb, string model)
    signal method()
    spacing: 10

    property int page: 0
    property int selected: 0
    property bool choosing: false
    property bool explaining: false
    property bool picking: false
    onPageChanged: { choosing = false; picking = false }
    readonly property var feed: report.sources[selected]
    readonly property var models: report.models
    readonly property bool overview: page === 0
    readonly property bool radar: page === 1 && feed.key === "radar"
    readonly property bool managing: page === 2
    readonly property string mode: report.view
    readonly property bool quality: mode === "q"
    readonly property bool higher: mode.includes("q")
    readonly property bool comparing: overview && !quality
    readonly property int leader: models.findIndex(m => m.name === report.lead)
    readonly property bool showDate: comparing && (mode === "c" || mode === "t") && cursor < 0
    readonly property int step: report.penalties.indexOf(report.penalty)
    readonly property string metric: report.unit ?? "Result"
    readonly property bool study: report.fixedStudy === true
    readonly property var dates: overview ? report.days : feed.days
    readonly property var lines: overview ? models.map(m => m.line) : feed.lines
    readonly property int cursor: plot.cursor
    readonly property int samples: dates.filter((d,i) => lines.some(line => line[i] != null)).length
    readonly property var objectives: ["q","c","t"]
    function toggle(key) {
        const next = objectives.filter(k => mode.includes(k) !== (k === key)).join("")
        if (next) action("view", next)
    }
    function seriesColor(i) { return i < 0 ? subtle : colors[i % colors.length] }
    function task(v, kind) {
        if (v == null) return "—"
        if (kind==="c") return "$"+v.toFixed(v<.1?4:2)
        if (kind==="t") return report.relative ? v.toFixed(2)+"×" : v.toFixed(1)+"m"
        return v.toFixed(v>0 && v<.1?4:2)
    }
    function tint(c,a) { return Qt.rgba(c.r,c.g,c.b,a) }
    function signed(v) { return (v>0?"+":"") + v.toFixed(2) }
    function value(v) { return v == null ? "—" : String(+v.toFixed(2)) + (feed.unit==="index"?"":" "+feed.unit) }

    component Label: Text {
        color: panel.ink
        font.pixelSize: 13
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component Chip: Rectangle {
        id: chip
        required property string caption
        property bool chosen: false
        property bool alignStart: false
        signal clicked()
        width: captionText.implicitWidth + 22
        height: 31
        radius: 9
        opacity: enabled ? 1 : .45
        color: panel.tint(chosen ? panel.accent : panel.ink, chosen ? .18 : hit.containsMouse ? .12 : .055)
        Label {
            id: captionText
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            horizontalAlignment: chip.alignStart ? Text.AlignLeft : Text.AlignHCenter
            color: chip.chosen ? panel.accent : panel.ink
            font.weight: chip.chosen ? Font.DemiBold : Font.Normal
            text: chip.caption
        }
        MouseArea {
            id: hit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: chip.clicked()
        }
    }
    Row {
        width: parent.width
        Repeater {
            model: ["Overview","Sources","Models"]
            Item {
                id: tab
                required property int index
                required property string modelData
                width: (panel.width-110)/3
                height: 32
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: tab.modelData
                    color: panel.page === tab.index ? panel.accent : panel.subtle
                    font.weight: panel.page === tab.index ? Font.DemiBold : Font.Normal
                }
                Rectangle {
                    width: parent.width
                    anchors.bottom: parent.bottom
                    height: panel.page === tab.index ? 2 : 1
                    color: panel.page === tab.index ? panel.accent : panel.tint(panel.subtle,.18)
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: panel.page = tab.index
                }
            }
        }
        Chip {
            objectName: "workloadMenu"
            width: 110
            chosen: panel.picking
            caption: panel.report.workloads[panel.report.workload] + (panel.picking ? "   ▴" : "   ▾")
            onClicked: { panel.picking = !panel.picking; panel.choosing = false }
        }
    }
    Grid {
        columns: 3
        visible: panel.picking
        width: parent.width
        spacing: 6
        Repeater {
            model: Object.keys(panel.report.workloads)
            Chip {
                required property string modelData
                width: (panel.width-12)/3
                chosen: panel.report.workload===modelData
                caption: panel.report.workloads[modelData]
                enabled: !panel.busy
                onClicked: { panel.picking = false; panel.action("workload",modelData) }
            }
        }
    }
    Row {
        width: parent.width
        visible: panel.overview
        Label {
            width: parent.width - leadDetail.implicitWidth - 8
            font.pixelSize: 21
            font.weight: Font.DemiBold
            color: panel.seriesColor(panel.leader)
            text: panel.report.lead || "No current pick"
        }
        Label {
            id: leadDetail
            anchors.verticalCenter: parent.verticalCenter
            color: panel.subtle
            text: panel.report.gap == null ? panel.report.ranked + " ranked" :
                (panel.report.close ? "Close call  ·  " : "") + panel.report.gap.toFixed(2) +
                (panel.higher ? " pt lead" : "% lower")
        }
    }
    Row {
        visible: panel.overview
        width: parent.width
        spacing: 6
        Repeater {
            model: panel.objectives
            Chip {
                required property string modelData
                width: (panel.width-12)/3
                chosen: panel.mode.includes(modelData)
                caption: (chosen ? "✓  " : "") + panel.report.views[modelData]
                enabled: !panel.busy
                onClicked: panel.toggle(modelData)
            }
        }
    }
    Chip {
        visible: panel.page === 1
        width: parent.width
        chosen: panel.choosing
        caption: panel.feed.label + "   ·   " + (panel.feed.enabled ? panel.feed.role : "Disabled") +
            (panel.choosing ? "    ▴" : "    ▾")
        onClicked: { panel.choosing = !panel.choosing; panel.picking = false }
    }
    Grid {
        width: parent.width
        visible: panel.choosing
        columns: 2
        spacing: 4
        Repeater {
            model: panel.report.sources
            Chip {
                required property int index
                required property var modelData
                width: (parent.width-4)/2
                height: 26
                alignStart: true
                caption: modelData.label + "   " + (!modelData.enabled ? "Off" : modelData.role) + (modelData.error ? "  !" : "")
                chosen: panel.selected === index
                onClicked: { panel.selected = index; panel.choosing = false }
            }
        }
    }
    Rectangle {
        visible: !panel.managing && !panel.choosing
        width: parent.width
        height: 246
        radius: 12
        color: panel.tint(panel.ink,.045)
        Label {
            x: 14; y: 12
            width: parent.width - stamp.width - 38
            font.weight: Font.DemiBold
            text: (panel.report.demo ? "Demo  ·  " : "") + (panel.overview ? panel.metric : panel.radar ? "High · min/task" : panel.feed.label + " · " + panel.feed.unit)
        }
        Label {
            id: stamp
            anchors.right: parent.right
            anchors.rightMargin: 14
            y: 12
            color: panel.cursor < 0 ? panel.subtle : panel.accent
            text: panel.cursor >= 0 ? panel.dates[panel.cursor] || "" :
                plot.hasGaps ? (panel.samples === 1 ? "1 day" : plot.count + " days") + "  ·  dashed = no data" : plot.count + " days"
        }
        Plot {
            id: plot
            anchors.fill: parent
            anchors.margins: 10
            anchors.topMargin: 38
            colors: panel.colors
            days: panel.dates
            lines: panel.lines
            ink: panel.subtle
            trim: panel.overview
            centered: false
        }
    }
    Column {
        visible: panel.radar && !panel.choosing
        width: parent.width
        spacing: 6
        Repeater {
            model: panel.radar ? [-1, ...panel.models.map((m,i) => i).filter(i => panel.feed.dates[i])] : []
            Row {
                id: comparison
                required property int modelData
                readonly property bool header: modelData < 0
                readonly property string day: header ? "" : panel.cursor < 0 ? panel.feed.dates[modelData] : panel.dates[panel.cursor]
                readonly property var results: panel.feed.efforts?.[modelData]?.[day]
                width: panel.width
                height: header ? 20 : 36
                Label {
                    width: parent.width - 306
                    height: parent.height
                    text: comparison.header ? "Model · UTC" : panel.models[comparison.modelData].name + "\n" + comparison.day
                    color: comparison.header ? panel.subtle : panel.seriesColor(comparison.modelData)
                }
                Repeater {
                    model: ["Medium", "High", "XHigh"]
                    Label {
                        required property string modelData
                        readonly property var result: comparison.results?.[modelData]
                        width: 102
                        height: comparison.height
                        horizontalAlignment: Text.AlignRight
                        color: modelData === "High" ? panel.accent : comparison.header ? panel.subtle : panel.ink
                        font.weight: modelData === "High" ? Font.DemiBold : Font.Normal
                        text: comparison.header ? modelData : result ? result.score.toFixed(1) + " · " + result.minutes.toFixed(1) + "m" : "—"
                    }
                }
            }
        }
    }
    Row {
        width: parent.width
        visible: !panel.managing && !panel.choosing && !panel.radar
        Repeater {
            model: panel.comparing ? ["MODEL","QUALITY","COST","TIME",panel.cursor >= 0 ? "CHART" : panel.showDate ? "AS OF" : panel.higher ? "SCORE" : "RESULT"] :
                panel.overview ? ["MODEL",panel.study ? "SCORE %" : "ARENA /10",panel.study ? "COST" : "LIVE Δ",panel.cursor >= 0 ? "CHART" : "SCORE"] : ["MODEL","LATEST","CHART",panel.feed.role==="Workload"?"MINUTES":"QUALITY Δ"]
            Label {
                required property string modelData
                required property int index
                width: panel.comparing ? (index===0 ? parent.width-312 : 78) : (index===0 ? parent.width-252 : 84)
                horizontalAlignment: index ? Text.AlignRight : Text.AlignLeft
                font.pixelSize: 11
                font.letterSpacing: .8
                color: panel.subtle
                text: modelData
            }
        }
    }
    ListView {
        id: scores
        visible: !panel.managing && !panel.choosing && !panel.radar
        width: parent.width
        height: Math.min(5,panel.models.length)*32
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: panel.models
        delegate: Row {
            id: score
            required property var modelData
            required property int index
            readonly property var point: panel.lines[index]?.[panel.cursor<0 ? panel.dates.length-1 : panel.cursor]
            readonly property var part: modelData.parts[panel.feed.key]
            width: scores.width
            height: 32
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 9; height: 9; radius: 5
                color: panel.seriesColor(score.index)
            }
            Label {
                width: parent.width-(panel.comparing ? 321 : 261)
                height: 32
                text: "  "+score.modelData.name + (panel.overview && panel.higher && score.modelData.coldStart ? "  ·  1 date" : "")
                font.weight: score.modelData.name===panel.report.lead ? Font.DemiBold : Font.Normal
            }
            Label {
                width: panel.comparing ? 78 : 84; height: 32
                horizontalAlignment: Text.AlignRight
                text: panel.comparing ? panel.task(score.modelData.score,"q") : panel.overview ? panel.task(score.modelData.base,"q") : (panel.feed.dates[score.index]?.slice(5) || "—")
                color: panel.subtle
            }
            Label {
                width: panel.comparing ? 78 : 84; height: 32
                horizontalAlignment: Text.AlignRight
                text: panel.comparing ? panel.task(score.modelData.cost,"c") : panel.overview ? panel.study ? panel.task(score.modelData.cost,"c") : (score.modelData.parts.live == null ? "—" : panel.signed(score.modelData.parts.live)) :
                      panel.value(panel.cursor<0 ? panel.feed.values[score.index] : score.point)
            }
            Label {
                visible: panel.comparing
                width: 78; height: 32
                horizontalAlignment: Text.AlignRight
                text: panel.task(panel.report.relative ? score.modelData.relativeTime : score.modelData.minutes,"t")
            }
            Label {
                width: panel.comparing ? 78 : 84; height: 32
                horizontalAlignment: Text.AlignRight
                font.weight: Font.DemiBold
                text: panel.showDate ? (score.modelData.observed?.slice(5) || "—") : panel.comparing ? panel.task(panel.cursor<0 ? score.modelData.value : score.point,panel.mode) : panel.overview ? panel.task(panel.cursor < 0 ? score.modelData.score : score.point,"q") :
                      panel.feed.role==="Workload" ? panel.task(panel.feed.minutes[score.index],"t") : panel.feed.key==="arena" && score.modelData.base != null ? "Base" : score.part == null ? "—" : panel.signed(score.part)
                color: score.modelData.name===panel.report.lead ? panel.seriesColor(score.index) : panel.ink
            }
        }
    }
    Row {
        width: parent.width
        visible: panel.overview
        spacing: 6
        Label {
            width: parent.width - 92
            height: 30
            font.pixelSize: 12
            color: panel.subtle
            text: panel.report.confidence + "   ·   " + (panel.report.asOf || "No data") +
                  "   ·   " + panel.report.ranked + "/" + panel.models.length + " ranked"
        }
        Chip {
            width: 86
            height: 30
            caption: panel.explaining ? "Less   ▴" : "Why?  ▾"
            onClicked: panel.explaining = !panel.explaining
        }
    }
    Label {
        visible: panel.overview && (panel.comparing || panel.study)
        width: parent.width
        font.pixelSize: 12
        color: panel.subtle
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
        text: panel.report.demo ? "Simulated tasks" : panel.report.evidence
    }
    Label {
        visible: panel.overview && (panel.explaining || !panel.report.lead)
        width: parent.width
        wrapMode: Text.WordWrap
        font.pixelSize: 12
        elide: Text.ElideNone
        text: panel.report.why + (!panel.higher || !panel.report.lead ? "" :
            (Object.keys(panel.report.sensitivity).length ? "\n" + (panel.report.sensitive ? "Pick changes when weights vary." : "Same pick across tested weights.") : "") +
            (panel.study ? "" : "\nArena · published intervals ÷ 10") +
            panel.models.filter(m => m.interval).map(m => "\n" + m.name + "   " + m.interval[0].toFixed(1) + "–" +
                m.interval[1].toFixed(1) + "   ·   " + m.sessions + " sessions").join(""))
    }
    Label {
        visible: panel.page === 1 && !panel.choosing
        width: parent.width
        color: panel.subtle
        wrapMode: Text.WordWrap
        lineHeight: 1.18
        font.pixelSize: 12
        elide: Text.ElideNone
        text: panel.feed.credit + "   ·   " + (panel.feed.key==="arena" ? panel.report.qualityLabel : panel.feed.note) + (!panel.feed.enabled ? "\nDisabled" : panel.feed.error ? "\nRefresh failed · " + panel.feed.error + " · showing cache" :
              !panel.feed.last ? "\nNo observations for these models" : "")
    }
    Row {
        visible: !panel.managing && !panel.choosing
        width: parent.width
        spacing: 6
        Chip {
            visible: !panel.overview
            caption: panel.feed.key === "margin" ? "Source: MarginLab (marginlab.ai) ↗" : "Visit source  ↗"
            onClicked: Qt.openUrlExternally(panel.feed.url)
        }
        Chip {
            visible: !panel.overview
            enabled: !panel.busy
            caption: panel.feed.enabled ? "Disable" : "Enable"
            onClicked: panel.action(panel.feed.enabled ? "disable" : "enable",panel.feed.key)
        }
        Label {
            visible: panel.overview
            height: 31
            width: parent.width - methodButton.width - (panel.higher && panel.comparing ? 86 : 6)
            color: panel.subtle
            font.pixelSize: 12
            text: panel.quality ? panel.report.qualityLabel + (panel.models.some(m => m.corroborated) ? " + LiveNerf" : "") :
                !panel.higher ? "Lower wins" :
                "Penalty per doubling   " + panel.report.penalty + " pt"
        }
        Repeater {
            model: panel.comparing && panel.higher ? [-1,1] : []
            Chip {
                required property int modelData
                width: 34
                caption: modelData === 1 ? "+" : "−"
                enabled: !panel.busy && panel.report.penalties[panel.step+modelData] != null
                onClicked: panel.action("penalty", String(panel.report.penalties[panel.step+modelData]))
            }
        }
        Chip { id: methodButton; caption: "Method  ↗"; onClicked: panel.method() }
    }
    Column {
        visible: panel.managing
        width: parent.width
        spacing: 9
        Label { text: "Tracking  ·  "+panel.models.length; font.weight: Font.DemiBold }
        ListView {
            id: tracked
            width: parent.width
            height: 34*Math.min(5,panel.models.length)
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            model: panel.models
            delegate: Row {
                id: entry
                required property var modelData
                required property int index
                width: tracked.width
                height: 34
                Label {
                    width: parent.width - 42
                    height: 31
                    text: entry.modelData.name + (entry.modelData.value == null ? "    ·    Unranked" : "    ·    "+entry.modelData.observed)
                }
                Chip {
                    width: 40
                    caption: "×"
                    enabled: !panel.busy && panel.models.length>1
                    onClicked: panel.action("remove",entry.modelData.name)
                }
            }
        }
        Rectangle {
            width: parent.width
            height: 36
            color: panel.tint(panel.ink,.05)
            radius: 9
            border.width: 1
            border.color: panel.tint(panel.accent, search.activeFocus ? .85 : .25)
            TextInput {
                id: search
                anchors.fill: parent
                anchors.margins: 9
                maximumLength: 100
                font.pixelSize: 14
                verticalAlignment: TextInput.AlignVCenter
                color: panel.ink
                clip: true
                selectByMouse: true
                onTextChanged: choices.positionViewAtBeginning()
                Label { visible: !search.text; color: panel.subtle; text: "Search models or enter an exact future model name" }
            }
        }
        ListView {
            id: choices
            width: parent.width
            height: 238
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: {
                const names = panel.models.map(m => m.name)
                const q = search.text.trim()
                const hits = panel.report.catalog.filter(n => !names.includes(n) && n.toLowerCase().includes(q.toLowerCase()))
                if (q && !names.includes(q) && !hits.length) hits.push(q)
                return hits
            }
            delegate: Item {
                required property string modelData
                width: choices.width
                height: 34
                Chip {
                    width: parent.width
                    caption: "+    " + parent.modelData
                    alignStart: true
                    enabled: !panel.busy
                    onClicked: {
                        panel.action("add",parent.modelData)
                        search.clear()
                    }
                }
            }
        }
        Label {
            width: parent.width
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
            color: panel.subtle
            text: "Scroll to browse. Select + to track or × to remove. Each selected objective needs a matching measurement."
        }
        Chip { caption: "Restore defaults"; enabled: !panel.busy; onClicked: panel.action("reset","") }
    }
}
