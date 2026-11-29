import { app } from "../../../../scripts/app.js";
import { myTheme } from "../theme/theme.js";

const COLOR_MENU_LABELS = ["无色", "红色", "蓝色", "No color", "Red", "Blue"];

function normalizeHex(value) {
    const text = String(value || "").trim();
    const match = text.match(/^#?([\da-f]{3}|[\da-f]{6})$/i);
    if (!match) return "";
    let body = match[1];
    if (body.length === 3) body = body.split("").map((char) => char + char).join("");
    return `#${body.toLowerCase()}`;
}

function groupFromEvent(event) {
    const canvas = app.canvas;
    if (!canvas?.graph?.getGroupOnPos || !canvas.convertEventToCanvasOffset) return null;
    const pos = canvas.convertEventToCanvasOffset(event);
    const x = Array.isArray(pos) ? pos[0] : pos?.x;
    const y = Array.isArray(pos) ? pos[1] : pos?.y;
    if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
    return canvas.graph.getGroupOnPos(x, y) || null;
}

function applyGroupColor(group, hex) {
    const canvas = app.canvas;
    const groups = new Set();
    if (group) groups.add(group);
    for (const item of canvas?.selectedItems || []) {
        if (item && typeof item.recomputeInsideNodes === "function" && typeof item.setColorOption === "function") {
            groups.add(item);
        }
    }
    for (const item of groups) item.setColorOption({ groupcolor: hex });
    group?.graph?.change?.();
    canvas?.setDirty?.(true, true);
}

function looksLikeColorMenu(menu) {
    const text = menu.innerText || "";
    let hits = 0;
    for (const label of COLOR_MENU_LABELS) {
        if (text.includes(label)) hits += 1;
    }
    return hits >= 2;
}

function closeOpenMenus() {
    document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true }));
}

function ensureColorSwatchStyle() {
    if (document.getElementById("odin-group-color-style")) return;
    const style = document.createElement("style");
    style.id = "odin-group-color-style";
    style.textContent = [
        ".custom-group-color-row input[type='color']{width:14px;height:14px;padding:0;border:none;background:transparent;flex:none;cursor:pointer;}",
        ".custom-group-color-row input[type='color']::-webkit-color-swatch-wrapper{padding:0;}",
        ".custom-group-color-row input[type='color']::-webkit-color-swatch{border:1px solid rgba(255,255,255,.35);border-radius:999px;}",
        ".custom-group-color-row input[type='color']::-moz-color-swatch{border:1px solid rgba(255,255,255,.35);border-radius:999px;}",
    ].join("");
    document.head.appendChild(style);
}

function buildCustomColorRow(getGroup) {
    ensureColorSwatchStyle();
    const row = document.createElement("div");
    row.className = "custom-group-color-row";
    row.style.cssText = "display:flex;align-items:center;gap:8px;margin-top:4px;padding:6px 10px 8px;border-top:1px solid rgba(255,255,255,.12);";

    const picker = document.createElement("input");
    picker.type = "color";
    picker.value = "#666666";
    picker.title = "打开调色板";
    picker.setAttribute("aria-label", "打开调色板");

    const input = document.createElement("input");
    input.type = "text";
    input.placeholder = "自定义 #RRGGBB，回车生效";
    input.setAttribute("aria-label", "自定义分组颜色");
    input.spellcheck = false;
    input.style.cssText = "width:100%;min-width:0;border:none;outline:none;background:transparent;color:inherit;font:inherit;";

    const paintSwatch = () => {
        const hex = normalizeHex(input.value);
        if (hex) picker.value = hex;
    };
    const keepOpen = (event) => event.stopPropagation();
    const useColor = (hex, close) => {
        const group = getGroup();
        if (!hex || !group) {
            input.style.boxShadow = "inset 0 -1px 0 #f66";
            return;
        }
        input.style.boxShadow = "";
        input.value = hex;
        picker.value = hex;
        applyGroupColor(group, hex);
        if (close) closeOpenMenus();
    };

    input.addEventListener("input", paintSwatch);
    input.addEventListener("pointerdown", keepOpen);
    input.addEventListener("mousedown", keepOpen);
    input.addEventListener("click", keepOpen);
    input.addEventListener("keydown", (event) => {
        event.stopPropagation();
        if (event.key !== "Enter") return;
        event.preventDefault();
        useColor(normalizeHex(input.value), true);
    });

    picker.addEventListener("pointerdown", keepOpen);
    picker.addEventListener("mousedown", keepOpen);
    picker.addEventListener("click", keepOpen);
    picker.addEventListener("input", () => useColor(picker.value, false));
    picker.addEventListener("change", () => useColor(picker.value, true));

    row.append(picker, input);
    setTimeout(() => input.focus(), 0);
    return row;
}

function installGroupCustomColor() {
    let targetGroup = null;

    document.addEventListener("contextmenu", (event) => {
        targetGroup = groupFromEvent(event);
    }, true);

    const groupMenuIsOpen = () => {
        for (const menu of document.querySelectorAll("[role='menu']")) {
            if ((menu.innerText || "").includes("Fit Group To Nodes")) return true;
        }
        return false;
    };

    const observer = new MutationObserver(() => {
        if (!targetGroup || !groupMenuIsOpen()) return;
        for (const menu of document.querySelectorAll("[role='menu']")) {
            if (!looksLikeColorMenu(menu) || menu.querySelector(".custom-group-color-row")) continue;
            menu.appendChild(buildCustomColorRow(() => targetGroup));
        }
    });
    observer.observe(document.body, { childList: true, subtree: true });
}

app.registerExtension({
    name: "OdinComfy.GroupContextMenu",
    async setup() {
        // 分组自定义色由用户输入。引用 myTheme 是为了和主题配置走同一个入口。
        if (!myTheme) return;
        installGroupCustomColor();
    }
});
