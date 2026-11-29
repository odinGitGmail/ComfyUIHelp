import { app } from "../../../../scripts/app.js";
import { cssColor, myTheme } from "./theme.js";

const STYLE_ID = "odin-comfy-bgcolor";

function ensureStyle(id) {
    let style = document.getElementById(id);
    if (!style) {
        style = document.createElement("style");
        style.id = id;
        document.head.appendChild(style);
    }
    return style;
}

function installTitleBackground() {
    const selectedTitleColor = cssColor(myTheme.selectedTitleColor, "#00a5b8");

    ensureStyle(STYLE_ID).textContent = `
.lg-node.outline-foreground .lg-node-header {
    background-color: ${selectedTitleColor} !important;
}
`;
}

app.registerExtension({
    name: "OdinComfy.BgColor",
    async setup() {
        installTitleBackground();
    }
});
