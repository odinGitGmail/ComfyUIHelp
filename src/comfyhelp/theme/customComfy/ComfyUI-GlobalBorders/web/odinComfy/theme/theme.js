// 节点与分组的颜色都在这里改。其它脚本只引用这个文件。

export function cssColor(value, fallback) {
    return /^#[0-9a-fA-F]{3,8}$/.test(value) ? value : fallback;
}

export const myTheme = {
    // 【默认边框颜色】
    // 赛博极光: "#3a506b" (深灰蓝)
    // 黑金酒红: "#8a2be2" (暗紫色)
    // 暗夜极简: "#333333" (深灰色)
    defaultBorderColor: "#3a506b",

    // 【选中边框颜色】
    // 赛博极光: "#00e5ff" (亮青色)
    // 黑金酒红: "#ff4500" (亮橘红)
    // 暗夜极简: "#ffffff" (纯白色)
    selectedBorderColor: "#00e5ff",

    // 【选中时标题背景】与选中边框同色系，比边框暗一档
    // 边框 #00e5ff 对应这一档 #00a5b8
    selectedTitleColor: "#00a5b8",

    // 【选中时标题文字】
    selectedTitleTextColor: "#000000",

    // 【边框粗细】推荐 2 或 3
    borderWidth: 3,

    // 【未选中时节点内文字】标题、参数名、端口名等继承色。原先约 #a0a0a0
    nodeTextColor: "#ececec",

    // 【分组标题】深色分组上的标题。要比分组底色亮很多
    groupTitleColor: "#ffffff"
};
