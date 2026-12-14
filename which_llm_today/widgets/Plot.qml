import QtQuick

Canvas {
    id: graph
    property var lines: []
    property var colors: []
    property var days: []
    property color ink: "#b4c5cc"
    property bool compact: false
    property bool centered: true
    property int cursor: -1
    readonly property real inset: compact ? 2 : 54
    readonly property real span: width - inset - (compact ? 3 : 26)
    property bool trim: false
    readonly property int first: {
        if (!trim) return 0
        let index = 0
        while (index < days.length - 7 && lines.every(line => line[index] == null)) ++index
        return index
    }
    readonly property int count: days.length - first
    readonly property bool hasGaps: lines.some(line =>
        line.some(v => v != null) && line.slice(first).some(v => v == null))
    onFirstChanged: requestPaint()
    onLinesChanged: requestPaint()
    onColorsChanged: requestPaint()
    onDaysChanged: requestPaint()
    onCursorChanged: requestPaint()
    onCenteredChanged: requestPaint()
    onInkChanged: requestPaint()
    onPaint: {
        const c = getContext("2d")
        c.reset()
        const values = [].concat(...lines).filter(v => typeof v === "number")
        if (!values.length || count < 2) {
            if (!compact) {
                c.fillStyle = ink
                c.font = "13px sans-serif"
                c.textAlign = "center"
                c.fillText("No measurements for these models", width/2, height/2)
            }
            return
        }
        const min = Math.min(...values), max = Math.max(...values)
        const range = Math.max(1, Math.ceil(Math.max(Math.abs(min), Math.abs(max))))
        const low = centered ? -range : Math.floor(min) - (min===max ? 1 : 0)
        const high = centered ? range : Math.ceil(max) + (min===max ? 1 : 0)
        const top = compact ? 2 : 12, bottom = height-(compact ? 2 : 28)
        const x = i => inset + (i-first) * span / (count-1)
        const y = v => bottom - (v-low)*(bottom-top)/(high-low)
        if (!compact) {
            c.font = "11px sans-serif"
            c.strokeStyle = ink
            c.fillStyle = ink
            c.lineWidth = 1
            for (let i=0; i<=4; i++) {
                let v = low + i*(high-low)/4
                c.globalAlpha = v===0 ? .5 : .14
                c.beginPath()
                c.moveTo(inset,y(v))
                c.lineTo(x(days.length-1),y(v))
                c.stroke()
                c.globalAlpha = .95
                c.textAlign = "right"
                c.fillText(String(+Number(v).toFixed(2)),inset-9,y(v)+4)
                const j = first + Math.round(i*(count-1)/4)
                c.textAlign = "center"
                c.fillText(days[j].slice(5).replace("-", "/"), x(j),height-6)
            }
            if (cursor >= 0) {
                c.globalAlpha = .45
                c.beginPath()
                c.moveTo(x(cursor),top)
                c.lineTo(x(cursor),bottom)
                c.stroke()
            }
        }
        c.globalAlpha = 1
        c.lineJoin = "round"
        c.lineCap = "round"
        lines.forEach((line,k) => {
            c.strokeStyle = colors[k%colors.length]
            c.fillStyle = c.strokeStyle
            const points = []
            line.forEach((v,i) => { if (v != null) points.push(i) })
            if (!points.length) return

            // Dashed guides never add values to the series or to hover results.
            c.globalAlpha = compact ? .6 : .46
            c.lineWidth = compact ? 1 : 1.5
            c.setLineDash(compact ? [1,3] : [4,5])
            c.beginPath()
            const last = points[points.length-1]
            c.moveTo(x(first),y(line[points[0]]))
            points.forEach((i,j) => {
                if (j && i === points[j-1]+1) c.moveTo(x(i),y(line[i]))
                else c.lineTo(x(i),y(line[i]))
            })
            c.lineTo(x(days.length-1),y(line[last]))
            c.stroke()
            c.setLineDash([])
            c.globalAlpha = 1
            c.lineWidth = compact ? 1.45 : 2.2
            c.beginPath()
            points.forEach(i => {
                if (i && line[i-1] != null) c.lineTo(x(i),y(line[i]))
                else c.moveTo(x(i),y(line[i]))
            })
            c.stroke()
            points.forEach(i => {
                if (i !== cursor && line[i-1] != null && line[i+1] != null) return
                const v = line[i]
                c.beginPath()
                c.arc(x(i),y(v),compact ? 1.65 : i===cursor ? 4 : 2.9,0,2*Math.PI)
                c.fill()
            })
        })
    }
    MouseArea {
        anchors.fill: parent
        enabled: !graph.compact
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onPositionChanged: mouse => graph.cursor = graph.first + Math.max(0,Math.min(graph.count-1,
            Math.round((mouse.x-graph.inset)*(graph.count-1)/graph.span)))
        onExited: graph.cursor = -1
    }
}
