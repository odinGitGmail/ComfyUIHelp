# ComfyUIHelp v0.1.5

> 将本文内容复制到 Gitee「创建发行版」的说明里；附件上传本仓库本地生成的 Windows zip。

## 发行版填写建议

| 项 | 建议值 |
|----|--------|
| 标签 | `v0.1.5` |
| 发行标题 | `ComfyUIHelp v0.1.5` |
| 附件 | `publish/win/ComfyUIHelp-0.1.5-win.zip`（需本地先执行 `.\publish.ps1`） |

---

## 发行说明（可直接粘贴）

### 简介

ComfyUIHelp：ComfyUI 模型/资源改名映射与工作流分享工具。

### 下载与使用（Windows）

1. 下载附件 `ComfyUIHelp-0.1.5-win.zip`
2. 解压到任意目录
3. 双击 `ComfyUIHelp.exe`
4. 首次运行会弹出设置，请填写：
   - 下载目录
   - ComfyUI 目录
   - 分享工作流目录
5. 设置会生成 `settings.json`（与 exe 同目录），请勿提交到 Git

### 功能

- **改名入库**：按 `ComfyUI/models` 子目录分类；拖入只取文件名；改名可含子路径；确定后从下载目录剪切到对应目录，并写入 `name_map.json`
- **分享工作流**：从 `user/default/workflows` 选择工作流 → 预览 → 分享；按映射还原原名并另存到分享目录（不覆盖原文件）

### 本版本更新（0.1.5）

- 新增 Windows 一键打包：`publish.ps1` / `tools/publish_win.py`
- 发布包输出到 `publish/win/`（不区分 ARM/AMD，当前机 x64 一份即可）
- 打包后配置文件与 exe 同目录

### 近期相关更新

- **0.1.4**：取消 `bin` 配置目录；无 `settings.json` 时强制首次设置
- **0.1.2 / 0.1.1**：分享预览页与「文件」菜单调整（改名入库 / 设置）

### 开发者运行（源码）

```bash
pip install -r requirements.txt
python src/main.py
```

重新打包：

```powershell
.\publish.ps1
```

### 说明

- zip **不要**推进 Git 仓库，仅作为本发行版附件上传
- 源码以本标签 `v0.1.5` 为准
