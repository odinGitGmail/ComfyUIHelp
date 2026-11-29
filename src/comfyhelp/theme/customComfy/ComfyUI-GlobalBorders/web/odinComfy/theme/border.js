import { app } from "../../../../scripts/app.js";
import { cssColor, myTheme } from "./theme.js";

const STYLE_ID = "odin-comfy-border";

function ensureStyle(id) {
    let style = document.getElementById(id);
    if (!style) {
        style = document.createElement("style");
        style.id = id;
        document.head.appendChild(style);
    }
    return style;
}

function installVueBorders() {
    const defaultBorderColor = cssColor(myTheme.defaultBorderColor, "#3a506b");
    const selectedBorderColor = cssColor(myTheme.selectedBorderColor, "#00e5ff");
    const borderWidth = Math.min(8, Math.max(1, Number(myTheme.borderWidth) || 3));

    // 未选中：用圆角描边，圆角和官方选中层一致（15px）。outline 不跟节点圆角。
    // 选中、运行中的节点仍走官方描边层，这里不覆盖。
    ensureStyle(STYLE_ID).textContent = `
.lg-node:not(.outline-foreground):not(.outline-primary) {
    outline: none !important;
}
.lg-node:not(.outline-foreground):not(.outline-primary)::after {
    content: "";
    position: absolute;
    box-sizing: border-box;
    inset: -${borderWidth}px;
    border: ${borderWidth}px solid ${defaultBorderColor};
    border-radius: 15px;
    pointer-events: none;
    z-index: 1;
}
.lg-node.outline-foreground {
    outline: none !important;
}
[data-testid="node-state-outline-overlay"].border-foreground {
    border-color: ${selectedBorderColor} !important;
}
`;
}

function traceRoundRect(ctx, x, y, w, h, radius) {
    const r = Math.min(radius, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
}

function installCanvasBorders() {
    const canvasProto = globalThis.LGraphCanvas?.prototype;
    if (!canvasProto?.drawNode || canvasProto.drawNode.__globalBorders) return;

    const originalDrawNode = canvasProto.drawNode;
    const defaultBorderColor = cssColor(myTheme.defaultBorderColor, "#3a506b");
    const selectedBorderColor = cssColor(myTheme.selectedBorderColor, "#00e5ff");
    const borderWidth = Math.min(8, Math.max(1, Number(myTheme.borderWidth) || 3));

    function drawNode(node, ctx) {
        originalDrawNode.apply(this, arguments);
        // Vue 节点模式下画布不再画节点，描边交给上面的样式。
        if (globalThis.LiteGraph?.vueNodesMode) return;

        const selected = this.selected_nodes && this.selected_nodes[node.id];
        const titleHeight = globalThis.LiteGraph?.NODE_TITLE_HEIGHT || 0;
        ctx.save();
        ctx.strokeStyle = selected ? selectedBorderColor : defaultBorderColor;
        ctx.lineWidth = borderWidth;
        // drawNode 调用前画布已经平移到节点位置，这里用节点局部坐标。
        traceRoundRect(ctx, -2, -(titleHeight + 2), node.size[0] + 4, node.size[1] + titleHeight + 4, 8);
        ctx.stroke();
        ctx.restore();
    }

    drawNode.__globalBorders = true;
    canvasProto.drawNode = drawNode;
}

app.registerExtension({
    name: "OdinComfy.Border",
    async setup() {
        installVueBorders();
        installCanvasBorders();
    }
});
