"""界面语言。原文是简体中文，缺翻译时仍显示原文。"""

from __future__ import annotations

LANG_ZH_CN = "zh-CN"
LANG_EN = "en"
LANG_ZH_TW = "zh-TW"

# 下拉框用各自的文字，不随当前语言改名，避免找不到自己的语言。
LANGUAGE_CHOICES: tuple[tuple[str, str], ...] = (
    (LANG_ZH_CN, "简体中文"),
    (LANG_EN, "English"),
    (LANG_ZH_TW, "繁體中文"),
)

_current = LANG_ZH_CN

_EN: dict[str, str] = {
    "文件": "File",
    "打开": "Open",
    "工作流…": "Workflow…",
    "设置…": "Settings…",
    "模型": "Models",
    "改名入库": "Rename and import",
    "内部模型移到外部": "Move internal models out",
    "修改映射…": "Edit mappings…",
    "模型搜索下载…": "Search and download models…",
    "检查 ComfyUI 更新": "Check ComfyUI update",
    "扩展": "Extensions",
    "插件管理": "Plugin manager",
    "Python包管理": "Python packages",
    "comfy自定制": "Comfy customization",
    "导入": "Import",
    "导出": "Export",
    "设置": "Settings",
    "工作流": "Workflows",
    "分享": "Share",
    "帮助": "Help",
    "关于": "About",
    "操作日志": "Operation log",
    "复杂操作会记在这里": "Detailed operations are recorded here",
    "剪切到：": "Cut to:",
    "删除选中行": "Delete selected rows",
    "清空列表": "Clear list",
    "确定": "OK",
    "取消": "Cancel",
    "未加载工作流": "No workflow loaded",
    "重新选择…": "Choose again…",
    "下方为已加载的工作流内容。可检查缺少模型，或分享时按映射还原原名另存。": (
        "The loaded workflow is shown below. You can check for missing models, "
        "or share a copy with mapped names restored."
    ),
    "检查缺少模型": "Check missing models",
    "忽略": "Ignore",
    "原名": "Original name",
    "修改名": "New name",
    "已加载：": "Loaded: ",
    "下载": "Downloads",
    "未设置": "not set",
    "外部库": "External libraries",
    "映射条目": "Mappings",
    "提示": "Notice",
    "还没有外部库。请先在设置里添加，并选定结构。": "No external library yet. Add one in Settings and choose its layout.",
    "内部迁移只能剪切到外部库。请先在设置里添加外部库。": (
        "Internal models can only be cut into an external library. Add one in Settings first."
    ),
    "原名和修改名都以官方类型名开头，例如 checkpoints/pony/xxx.safetensors。表里已按内部文件填好。旧目录名会改写到现用目录。": (
        "Original and new names start with an official type, for example checkpoints/pony/xxx.safetensors. "
        "Rows are filled from internal files. An old folder name is rewritten to the current folder."
    ),
    "comfyHelp 的修改名必须是 架构名/官方类型名/后续路径，例如 SDXL/checkpoints/pony/xxx.safetensors。类型那一段写旧目录名时会改写到现用目录。": (
        "For comfyHelp, the new name must be architecture/official-type/rest, "
        "for example SDXL/checkpoints/pony/xxx.safetensors. An old type folder name is rewritten to the current one."
    ),
    "拖入只读取文件名。修改名以官方类型名开头，例如 checkpoints/pony/xxx.safetensors。文件进入内部 models 的该类型目录。旧目录名会改写到现用目录。": (
        "Dropping a file only reads its name. The new name starts with an official type, "
        "for example checkpoints/pony/xxx.safetensors. The file goes into that type folder under internal models. "
        "An old folder name is rewritten to the current folder."
    ),
    "官方结构：修改名以官方类型名开头，例如 checkpoints/pony/xxx.safetensors。文件进入外部库根上的该类型目录。": (
        "Official layout: the new name starts with an official type, for example checkpoints/pony/xxx.safetensors. "
        "The file goes into that type folder on the external library root."
    ),
    "comfyHelp：修改名从库根写起，必须是 架构名/官方类型名/后续路径，例如 SDXL/checkpoints/pony/xxx.safetensors。shared/类型/文件名 用于共享目录。旧目录名写在类型那一段时，会改写到现用目录。": (
        "comfyHelp: the new name starts at the library root and must be architecture/official-type/rest, "
        "for example SDXL/checkpoints/pony/xxx.safetensors. shared/type/filename is for the shared folder. "
        "An old type folder name is rewritten to the current one."
    ),
    "ComfyUIHelp {version}\n用短名管理模型，检查缺少的模型，分享工作流时还原原文件名。": (
        "ComfyUIHelp {version}\nRename models, check missing models, and share workflows."
    ),
    "请先在设置中配置 models 目录": "Set the models folder in Settings first",
    "未从 folder_paths.py 读到模型目录，请检查 models 目录": "No model folders were read from folder_paths.py. Check the models folder.",
    "首次运行设置": "First-run setup",
    "常规": "General",
    "路径管理": "Paths",
    "个性化配置": "Appearance",
    "开机启动": "Start with Windows",
    "勾选后登录 Windows 时启动本工具。取消则不再自动启动。": (
        "When checked, this tool starts when you sign in to Windows. Uncheck to stop that."
    ),
    "语言": "Language",
    "界面语言。点确定后主窗口立即切换。已经打开的其他窗口要重新打开。": (
        "Interface language. The main window switches when you click OK. Windows that are already open need to be opened again."
    ),
    "下载目录": "Download folder",
    "models 目录": "models folder",
    "ComfyUI 目录": "ComfyUI folder",
    "分享工作流目录": "Shared workflows folder",
    "output 路径": "output path",
    "浏览…": "Browse…",
    "选择目录": "Choose folder",
    "选择 models 目录": "Choose models folder",
    "选择 ComfyUI 目录": "Choose ComfyUI folder",
    "选择 output 目录": "Choose output folder",
    "添加外部库…": "Add external library…",
    "从列表移除": "Remove from list",
    "外部模型库": "External libraries",
    "每条外部库添加时选定结构，确定后路径和结构不能再改。ComfyUI 自己的下载仍进内部 models。ComfyUI 目录、分享工作流目录和 output 路径可以留空。ComfyUI 目录必须是 Comfy Desktop.exe 所在目录。浏览只能选择这个程序，保存的是它所在的目录。output 路径填写后会写入 Comfy Desktop 的输出目录，重启桌面版后生效。": (
        "Each external library chooses a layout when added. The path and layout cannot be changed later. "
        "ComfyUI's own downloads still go to internal models. The ComfyUI folder, shared workflows folder, and output path can be left empty. "
        "The ComfyUI folder must contain Comfy Desktop.exe. Browse can only select that program, and the folder it is in is saved. "
        "If the output path is set, it is written to Comfy Desktop and applies after you restart the desktop app."
    ),
    "选择 Comfy Desktop.exe": "Choose Comfy Desktop.exe",
    "只能选择 Comfy Desktop.exe。": "You can only choose Comfy Desktop.exe.",
    "这些颜色写入主题脚本。custom_nodes 里已经有 ComfyUI-GlobalBorders 时，确定会把该目录覆盖过去。还没有时不新建，用菜单「扩展 → comfy自定制 → 导入」。覆盖后要重启 ComfyUI。": (
        "These colors are written to the theme script. If custom_nodes already has ComfyUI-GlobalBorders, "
        "OK overwrites that folder. If it does not, nothing is created; use Extensions → Comfy customization → Import. "
        "Restart ComfyUI after an overwrite."
    ),
    "边框": "Border",
    "文本": "Text",
    "组": "Group",
    "默认边框颜色": "Default border color",
    "选中边框颜色": "Selected border color",
    "选中时标题背景": "Selected title background",
    "选中时标题文字": "Selected title text",
    "未选中时节点内文字": "Node text when not selected",
    "分组标题": "Group title",
    "官方": "Official",
    "请填写下载目录和 models 目录。分享工作流目录和 output 路径可以留空。": "Fill in the download folder and the models folder. The shared workflows folder and output path can be left empty.",
    "请填写下载目录和 models 目录。ComfyUI 目录、分享工作流目录和 output 路径可以留空。": "Fill in the download folder and the models folder. The ComfyUI folder, shared workflows folder, and output path can be left empty.",
    "ComfyUI 目录必须是 Comfy Desktop.exe 所在目录。": "The ComfyUI folder must be the folder that contains Comfy Desktop.exe.",
    "启动 ComfyUI": "Start ComfyUI",
    "已安装": "Installed",
    "安装新扩展": "Install extensions",
    "搜索安装": "Search and install",
    "刷新列表": "Refresh",
    "检查更新": "Check for updates",
    "一键更新": "Update all",
    "搜索": "Search",
    "安装": "Install",
    "批量安装": "Batch install",
    "复制名字": "Copy name",
    "启用": "Enabled",
    "插件名": "Plugin",
    "远端地址": "Remote",
    "当前分支": "Branch",
    "版本 ID": "Version ID",
    "更新日期": "Updated",
    "最新": "Latest",
    "切换版本": "Switch version",
    "卸载": "Uninstall",
    "简介": "Summary",
    "版本": "Version",
    "状态": "Status",
    "包名": "Package",
    "当前版本": "Installed",
    "当前日期": "Installed date",
    "最新版本": "Latest",
    "最新日期": "Latest date",
    "更新": "Update",
    "节点目录：": "Node folder: ",
    "解释器：": "Interpreter: ",
    "搜索已安装插件…": "Filter installed plugins…",
    "筛选已安装的包…": "Filter installed packages…",
    "在 GitHub 上搜索仓库名、说明或作者。只列出节点包，输入超过 1 个字母即开始": "Search GitHub by name, description, or author. Only node packs are listed. Typing more than one letter starts the search.",
    "GitHub 仓库地址，例如 https://github.com/owner/repo": "GitHub repository URL, for example https://github.com/owner/repo",
    "包名，例如 numba 或 numba==0.60.0": "Package name, for example numba or numba==0.60.0",
    "位置": "Location",
    "类型": "Type",
    "保存": "Save",
    "关闭": "Close",
    "删除选中": "Delete selected",
    "修改映射": "Edit mappings",
    "模型搜索下载": "Search and download models",
    "外部 · ": "External · ",
    "内部": "Internal",
    "切换": "Switch",
    "确定导入": "Import",
    "复制全部": "Copy all",
}

_ZH_TW: dict[str, str] = {
    "文件": "檔案",
    "打开": "開啟",
    "工作流…": "工作流…",
    "设置…": "設定…",
    "模型": "模型",
    "改名入库": "改名入庫",
    "内部模型移到外部": "內部模型移到外部",
    "修改映射…": "修改映射…",
    "模型搜索下载…": "模型搜尋下載…",
    "检查 ComfyUI 更新": "檢查 ComfyUI 更新",
    "扩展": "擴充",
    "插件管理": "外掛管理",
    "Python包管理": "Python 套件管理",
    "comfy自定制": "Comfy 自訂",
    "导入": "匯入",
    "导出": "匯出",
    "设置": "設定",
    "工作流": "工作流",
    "分享": "分享",
    "帮助": "說明",
    "关于": "關於",
    "操作日志": "操作日誌",
    "复杂操作会记在这里": "複雜操作會記在這裡",
    "剪切到：": "剪下到：",
    "删除选中行": "刪除選取列",
    "清空列表": "清空清單",
    "确定": "確定",
    "取消": "取消",
    "未加载工作流": "尚未載入工作流",
    "重新选择…": "重新選擇…",
    "下方为已加载的工作流内容。可检查缺少模型，或分享时按映射还原原名另存。": "下方是已載入的工作流內容。可檢查缺少的模型，或分享時依映射還原原名另存。",
    "检查缺少模型": "檢查缺少模型",
    "忽略": "忽略",
    "原名": "原名",
    "修改名": "修改名",
    "已加载：": "已載入：",
    "下载": "下載",
    "未设置": "未設定",
    "外部库": "外部庫",
    "映射条目": "映射項目",
    "提示": "提示",
    "还没有外部库。请先在设置里添加，并选定结构。": "還沒有外部庫。請先在設定裡新增，並選定結構。",
    "内部迁移只能剪切到外部库。请先在设置里添加外部库。": "內部遷移只能剪下到外部庫。請先在設定裡新增外部庫。",
    "原名和修改名都以官方类型名开头，例如 checkpoints/pony/xxx.safetensors。表里已按内部文件填好。旧目录名会改写到现用目录。": "原名和修改名都以官方類型名開頭，例如 checkpoints/pony/xxx.safetensors。表裡已依內部檔案填好。舊目錄名會改寫到現用目錄。",
    "comfyHelp 的修改名必须是 架构名/官方类型名/后续路径，例如 SDXL/checkpoints/pony/xxx.safetensors。类型那一段写旧目录名时会改写到现用目录。": "comfyHelp 的修改名必須是 架構名/官方類型名/後續路徑，例如 SDXL/checkpoints/pony/xxx.safetensors。類型那一段寫舊目錄名時會改寫到現用目錄。",
    "拖入只读取文件名。修改名以官方类型名开头，例如 checkpoints/pony/xxx.safetensors。文件进入内部 models 的该类型目录。旧目录名会改写到现用目录。": "拖入只讀取檔名。修改名以官方類型名開頭，例如 checkpoints/pony/xxx.safetensors。檔案進入內部 models 的該類型目錄。舊目錄名會改寫到現用目錄。",
    "官方结构：修改名以官方类型名开头，例如 checkpoints/pony/xxx.safetensors。文件进入外部库根上的该类型目录。": "官方結構：修改名以官方類型名開頭，例如 checkpoints/pony/xxx.safetensors。檔案進入外部庫根上的該類型目錄。",
    "comfyHelp：修改名从库根写起，必须是 架构名/官方类型名/后续路径，例如 SDXL/checkpoints/pony/xxx.safetensors。shared/类型/文件名 用于共享目录。旧目录名写在类型那一段时，会改写到现用目录。": "comfyHelp：修改名從庫根寫起，必須是 架構名/官方類型名/後續路徑，例如 SDXL/checkpoints/pony/xxx.safetensors。shared/類型/檔名 用於共享目錄。舊目錄名寫在類型那一段時，會改寫到現用目錄。",
    "ComfyUIHelp {version}\n用短名管理模型，检查缺少的模型，分享工作流时还原原文件名。": (
        "ComfyUIHelp {version}\n用短名管理模型，檢查缺少的模型，分享工作流時還原原檔名。"
    ),
    "请先在设置中配置 models 目录": "請先在設定中配置 models 目錄",
    "未从 folder_paths.py 读到模型目录，请检查 models 目录": "未從 folder_paths.py 讀到模型目錄，請檢查 models 目錄",
    "首次运行设置": "初次執行設定",
    "常规": "一般",
    "路径管理": "路徑管理",
    "个性化配置": "個人化設定",
    "开机启动": "開機啟動",
    "勾选后登录 Windows 时启动本工具。取消则不再自动启动。": "勾選後登入 Windows 時啟動本工具。取消則不再自動啟動。",
    "语言": "語言",
    "界面语言。点确定后主窗口立即切换。已经打开的其他窗口要重新打开。": "介面語言。按下確定後主視窗立刻切換。已經開啟的其他視窗要重新開啟。",
    "下载目录": "下載目錄",
    "models 目录": "models 目錄",
    "ComfyUI 目录": "ComfyUI 目錄",
    "分享工作流目录": "分享工作流目錄",
    "output 路径": "output 路徑",
    "浏览…": "瀏覽…",
    "选择目录": "選擇目錄",
    "选择 models 目录": "選擇 models 目錄",
    "选择 ComfyUI 目录": "選擇 ComfyUI 目錄",
    "选择 output 目录": "選擇 output 目錄",
    "添加外部库…": "新增外部庫…",
    "从列表移除": "從清單移除",
    "外部模型库": "外部模型庫",
    "每条外部库添加时选定结构，确定后路径和结构不能再改。ComfyUI 自己的下载仍进内部 models。ComfyUI 目录、分享工作流目录和 output 路径可以留空。ComfyUI 目录必须是 Comfy Desktop.exe 所在目录。浏览只能选择这个程序，保存的是它所在的目录。output 路径填写后会写入 Comfy Desktop 的输出目录，重启桌面版后生效。": "每條外部庫新增時選定結構，確定後路徑和結構不能再改。ComfyUI 自己的下載仍進內部 models。ComfyUI 目錄、分享工作流目錄和 output 路徑可以留空。ComfyUI 目錄必須是 Comfy Desktop.exe 所在目錄。瀏覽只能選擇這個程式，保存的是它所在的目錄。output 路徑填寫後會寫入 Comfy Desktop 的輸出目錄，重新啟動桌面版後生效。",
    "选择 Comfy Desktop.exe": "選擇 Comfy Desktop.exe",
    "只能选择 Comfy Desktop.exe。": "只能選擇 Comfy Desktop.exe。",
    "这些颜色写入主题脚本。custom_nodes 里已经有 ComfyUI-GlobalBorders 时，确定会把该目录覆盖过去。还没有时不新建，用菜单「扩展 → comfy自定制 → 导入」。覆盖后要重启 ComfyUI。": "這些顏色寫入主題腳本。custom_nodes 裡已經有 ComfyUI-GlobalBorders 時，確定會把該目錄覆蓋過去。還沒有時不新建，用選單「擴充 → Comfy 自訂 → 匯入」。覆蓋後要重新啟動 ComfyUI。",
    "边框": "邊框",
    "文本": "文字",
    "组": "群組",
    "默认边框颜色": "預設邊框顏色",
    "选中边框颜色": "選取邊框顏色",
    "选中时标题背景": "選取時標題背景",
    "选中时标题文字": "選取時標題文字",
    "未选中时节点内文字": "未選取時節點內文字",
    "分组标题": "群組標題",
    "官方": "官方",
    "请填写下载目录和 models 目录。分享工作流目录和 output 路径可以留空。": "請填寫下載目錄和 models 目錄。分享工作流目錄和 output 路徑可以留空。",
    "请填写下载目录和 models 目录。ComfyUI 目录、分享工作流目录和 output 路径可以留空。": "請填寫下載目錄和 models 目錄。ComfyUI 目錄、分享工作流目錄和 output 路徑可以留空。",
    "ComfyUI 目录必须是 Comfy Desktop.exe 所在目录。": "ComfyUI 目錄必須是 Comfy Desktop.exe 所在目錄。",
    "启动 ComfyUI": "啟動 ComfyUI",
    "已安装": "已安裝",
    "安装新扩展": "安裝新擴充",
    "搜索安装": "搜尋安裝",
    "刷新列表": "重新整理",
    "检查更新": "檢查更新",
    "一键更新": "一鍵更新",
    "搜索": "搜尋",
    "安装": "安裝",
    "批量安装": "批次安裝",
    "复制名字": "複製名稱",
    "启用": "啟用",
    "插件名": "外掛名稱",
    "远端地址": "遠端位址",
    "当前分支": "目前分支",
    "版本 ID": "版本 ID",
    "更新日期": "更新日期",
    "最新": "最新",
    "切换版本": "切換版本",
    "卸载": "解除安裝",
    "简介": "簡介",
    "版本": "版本",
    "状态": "狀態",
    "包名": "套件名稱",
    "当前版本": "目前版本",
    "当前日期": "目前日期",
    "最新版本": "最新版本",
    "最新日期": "最新日期",
    "更新": "更新",
    "节点目录：": "節點目錄：",
    "解释器：": "解譯器：",
    "搜索已安装插件…": "篩選已安裝外掛…",
    "筛选已安装的包…": "篩選已安裝的套件…",
    "在 GitHub 上搜索仓库名、说明或作者。只列出节点包，输入超过 1 个字母即开始": "在 GitHub 上搜尋倉庫名稱、說明或作者。只列出節點包，輸入超過 1 個字母即開始",
    "GitHub 仓库地址，例如 https://github.com/owner/repo": "GitHub 倉庫位址，例如 https://github.com/owner/repo",
    "包名，例如 numba 或 numba==0.60.0": "套件名稱，例如 numba 或 numba==0.60.0",
    "位置": "位置",
    "类型": "類型",
    "保存": "儲存",
    "关闭": "關閉",
    "删除选中": "刪除選取",
    "修改映射": "修改映射",
    "模型搜索下载": "模型搜尋下載",
    "外部 · ": "外部 · ",
    "内部": "內部",
    "切换": "切換",
    "确定导入": "確定匯入",
    "复制全部": "全部複製",
}


def normalize_language(code: str) -> str:
    text = str(code or "").strip()
    if text in {LANG_ZH_CN, LANG_EN, LANG_ZH_TW}:
        return text
    return LANG_ZH_CN


def set_language(code: str) -> None:
    global _current
    _current = normalize_language(code)


def current_language() -> str:
    return _current


def t(text: str) -> str:
    if _current == LANG_ZH_CN or not text:
        return text
    table = _EN if _current == LANG_EN else _ZH_TW
    return table.get(text, text)
