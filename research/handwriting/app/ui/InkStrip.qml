// One written row, drawn from its own strokes (the helper's `strip` reply): a cutting of the page,
// not a transcription. Optional ochre washes sit under the ink. Tapping a written word reports it.
import QtQuick 2.15

Item {
    id: s
    property var strip: null            // { bbox, words:[{i,text,n,bbox}], strokes:[{tool,color,w,pts:[x,y,...]}] }
    property var wash: []               // boxes in page units, drawn under the ink
    property real pad: 14
    property color ink: "#000000"
    property color washColor: "#ecd193"
    property real weight: 1.0           // stroke thickness multiplier
    signal wordTapped(var word)

    readonly property var bb: strip && strip.bbox ? strip.bbox : null
    property real maxScale: 1.25        // one size for every cutting, so handwriting keeps its own proportions
    readonly property real k: bb ? Math.min(maxScale, width / (bb[2] - bb[0] + 2 * pad), height / (bb[3] - bb[1] + 2 * pad)) : 1
    // left-aligned and vertically centred inside the item
    readonly property real ox: bb ? -(bb[0] - pad) * k : 0
    readonly property real oy: bb ? (height - (bb[3] - bb[1] + 2 * pad) * k) / 2 - (bb[1] - pad) * k : 0
    readonly property real inkWidth: bb ? (bb[2] - bb[0] + 2 * pad) * k : 0

    onStripChanged: canvas.requestPaint()
    onWashChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d");
            ctx.reset();
            if (!s.bb) return;
            ctx.save();
            ctx.translate(s.ox, s.oy);
            ctx.scale(s.k, s.k);
            ctx.fillStyle = s.washColor;
            for (var i = 0; i < s.wash.length; i++) {
                var w = s.wash[i];
                ctx.fillRect(w[0] - 8, w[1] - 2, w[2] - w[0] + 16, w[3] - w[1] + 8);
            }
            ctx.lineCap = "round";
            ctx.lineJoin = "round";
            var st = s.strip.strokes || [];
            for (var j = 0; j < st.length; j++) {
                var t = st[j], p = t.pts;
                if (!p || p.length < 2 || t.tool === 6 || t.tool === 8) continue;     // erasers leave no ink
                var hi = t.tool === 5 || t.tool === 18;                                // highlighter
                ctx.globalAlpha = hi ? 0.45 : 1.0;
                ctx.strokeStyle = hi ? s.washColor : s.ink;
                ctx.lineWidth = Math.max(1.4 / s.k, t.w * s.weight * (hi ? 6 : 1.1));
                ctx.beginPath();
                ctx.moveTo(p[0], p[1]);
                if (p.length === 2) ctx.lineTo(p[0] + 0.5, p[1]);                    // a dot
                for (var q = 2; q < p.length; q += 2) ctx.lineTo(p[q], p[q + 1]);
                ctx.stroke();
            }
            ctx.restore();
        }
    }

    // A tap names the written word under it, in page units, with a little slack around each box.
    function wordAt(x, y) {
        if (!bb || !strip.words) return null;
        var px = (x - ox) / k, py = (y - oy) / k, best = null, bd = 1e9;
        for (var i = 0; i < strip.words.length; i++) {
            var w = strip.words[i], b = w.bbox;
            var dx = px < b[0] ? b[0] - px : (px > b[2] ? px - b[2] : 0);
            var dy = py < b[1] ? b[1] - py : (py > b[3] ? py - b[3] : 0);
            var d = dx + dy;
            if (d < bd) { bd = d; best = w; }
        }
        return bd <= 24 ? best : null;
    }
    MouseArea {
        anchors.fill: parent
        onClicked: (mouse) => { var w = s.wordAt(mouse.x, mouse.y); if (w) s.wordTapped(w); }
    }
}
