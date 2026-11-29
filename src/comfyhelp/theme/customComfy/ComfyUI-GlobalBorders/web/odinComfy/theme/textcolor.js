import { app } from "../../../../scripts/app.js";
import { cssColor, myTheme } from "./theme.js";

const STYLE_ID = "odin-comfy-textcolor";

function ensureStyle(id) {
    let style = document.getElementById(id);
    if (!style) {
        style = document.createElement("style");
        style.id = id;
        document.head.appendChild(style);
    }
    return style;
}

function installNodeText() {
    const nodeTextColor = cssColor(myTheme.nodeTextColor, "#ececec");
    const selectedTitleTextColor = cssColor(myTheme.selectedTitleTextColor, "#000000");

    ensureStyle(STYLE_ID).textContent = `
.lg-node:not(.outline-foreground):not(.outline-primary) {
    color: ${nodeTextColor} !important;
}
.lg-node:not(.outline-foreground) .text-node-foreground,
.lg-node:not(.outline-foreground) .text-muted-foreground {
    color: ${nodeTextColor} !important;
}
.lg-node.outline-foreground .lg-node-header {
    color: ${selectedTitleTextColor} !important;
}
.lg-node.outline-foreground [data-testid="node-title"] {
    color: ${selectedTitleTextColor} !important;
}
`;
}

function parseCssColor(value) {
    if (typeof value !== "string") return null;
    const hex = value.trim().match(/^#([\da-f]{3}|[\da-f]{6})$/i);
    if (!hex) return null;
    let body = hex[1];
    if (body.length === 3) body = body.split("").map((char) => char + char).join("");
    const rgb = Number.parseInt(body, 16);
    return [(rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255];
}

function isDarkColor(value) {
    const rgb = parseCssColor(value);
    if (!rgb) return true;
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2] < 150;
}

function installGroupTitles() {
    const groupProto = globalThis.LGraphGroup?.prototype;
    if (!groupProto?.draw || groupProto.draw.__groupTitle) return;

    const originalDraw = groupProto.draw;
    const groupTitleColor = cssColor(myTheme.groupTitleColor, "#ffffff");

    function draw(canvas, ctx) {
        const groupColor = this.color || globalThis.LGraphGroup.defaultColour;
        const brightenTitle = isDarkColor(groupColor);
        const originalFillText = ctx.fillText;
        if (brightenTitle) {
            ctx.fillText = function () {
                ctx.fillStyle = groupTitleColor;
                return originalFillText.apply(this, arguments);
            };
        }
        try {
            return originalDraw.apply(this, arguments);
        } finally {
            ctx.fillText = originalFillText;
        }
    }

    draw.__groupTitle = true;
    groupProto.draw = draw;
}

app.registerExtension({
    name: "OdinComfy.TextColor",
    async setup() {
        installNodeText();
        installGroupTitles();
    }
});
