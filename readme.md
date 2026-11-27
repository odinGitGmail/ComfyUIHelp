# ComfyUIHelp

ComfyUI 模型/资源改名映射与工作流分享工具。

## 目录说明

| 路径 | 说明 |
|------|------|
| `src/` | 源码 |
| `publish/win/` | Windows 发布 zip（一份即可，不区分 ARM/AMD） |
| `settings.json` | 首次运行设置后生成（不入库） |
| `name_map.json` | 运行后生成的原名↔改名映射（不入库） |

## 功能

1. **改名入库**：按 `ComfyUI/models` 下子目录分类，拖入仅取文件名，编辑改名（可含相对路径），确定后从下载目录剪切到对应目录，并写入映射。
2. **分享工作流**：选择工作流 JSON（对话框默认打开 `user/default/workflows`），按映射把改名还原为原名，另存到分享目录（不覆盖原文件），并打开分享目录。

## 运行（开发）

```bash
pip install -r requirements.txt
python src/main.py
```

首次运行若没有 `settings.json`，会先弹出设置窗口；取消则退出程序。

## 打包（Windows）

```powershell
.\publish.ps1
```

或：

```bash
pip install -r requirements.txt pyinstaller
python tools/publish_win.py
```

产物：`publish/win/ComfyUIHelp-<版本>-win.zip`。

## 设置项

- 下载目录
- ComfyUI 目录
- 分享工作流目录

工作流读取默认目录固定为：`{ComfyUI}/user/default/workflows`。
