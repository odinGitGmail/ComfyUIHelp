<h1 align="center">ComfyUIHelp</h1>

<p align="center">
  <a href="https://gitee.com/odinsam/comfy-uihelp"><img src="https://img.shields.io/badge/Gitee-comfy--uihelp-C71D23?style=for-the-badge&logo=gitee&logoColor=white" alt="Gitee"/></a>
  <a href="https://gitee.com/odinsam/comfy-uihelp/releases"><img src="https://img.shields.io/badge/Release-v0.4.0-1488CC?style=for-the-badge" alt="Release"/></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/PySide6-2CDE71?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6"/>
  <img src="https://img.shields.io/badge/Windows-x64-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Windows"/>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-F7DF1E?style=for-the-badge&logo=opensourceinitiative&logoColor=black" alt="MIT"/></a>
</p>

面向 [ComfyUI](https://github.com/comfyanonymous/ComfyUI) 用户的本地小工具：用短名/好记名管理模型文件，分享工作流时再自动还原成原文件名。

## 版本

当前版本 **0.4.0**（2026-11-28）。更新说明见 [changelog.md](changelog.md)。

> 本仓库以 **Gitee 为主仓库**，会同步镜像到 [GitHub](https://github.com/odinGitGmail/ComfyUIHelp)。

## 能做什么

| 功能 | 说明 |
|------|------|
| 改名入库 | 从下载目录按原名剪切到内部 `models`，或剪切到某一条外部模型库，并写入映射。详见 [外部模型库](docs/external-models.md) |
| 修改映射 | 「文件 → 修改映射」可改记录。勾选后可批量删除，并选择是否同时删除模型文件。详见 [外部模型库](docs/external-models.md#修改映射) |
| 分享工作流 | 选择本地工作流 JSON，按映射把短名（含路径）还原为原名，**另存**到分享目录，不覆盖原文件 |
| 首次设置 | 无配置文件时启动即引导填写目录。外部库可以以后再加 |
| 检查缺少模型 | 打开工作流后检查内部和外部库，模糊匹配勾选写回；免登录公开直链可双击用浏览器打开 |
| 模型搜索下载 | 「文件 → 模型搜索下载」按完整文件名严格匹配公开直链 |
| 扩展管理 | 「文件 → 扩展管理…」查看 `custom_nodes`，从 GitHub 搜索或按地址安装，也可按文本批量安装 |
| 检查 ComfyUI 更新 | 启动时和「文件 → 检查 ComfyUI 更新」只比较稳定版标签。发现新版本可拉取该标签并安装依赖 |

## 下载（推荐）

到仓库 **[发行版 / Releases](https://gitee.com/odinsam/comfy-uihelp/releases)** 下载 Windows 包：

- 当前附件：`ComfyUIHelp-0.4.0-win.zip`
- 发行说明示例见：[`docs/gitee-release-v0.1.5.md`](docs/gitee-release-v0.1.5.md)

使用步骤：

1. 解压 zip  
2. 双击 `ComfyUIHelp.exe`  
3. 首次运行填写：下载目录、models 目录、分享工作流目录。外部模型库可以在设置里稍后添加  

> `settings.json`、`name_map.json`、`local.json` 生成在 exe 同目录，属于本机文件，不要提交到 Git。

当前发布包为 **Windows x64**。

## 源码运行

环境：Python 3.10+（已在 3.11 验证）

```bash
pip install -r requirements.txt
python src/main.py
```

## 使用说明

### 设置项

- **下载目录**：大文件下载位置；「确定」时按**原名**在此查找并剪切  
- **models 目录**：内部模型所在目录，例如 `…/ComfyUI/models`。程序据此推出 ComfyUI 根目录，用来读 `folder_paths.py`、写 `extra_model_paths.yaml`，并定位 `custom_nodes` 与 `user/default/workflows`  
- **分享工作流目录**：分享另存的目标目录  
- **外部模型库**：可添加多条。每条在添加时选定「官方」或「comfyHelp」，确定后不能再改。记录在 `local.json`  

ComfyUI 自己的下载仍进内部 `models`。要挪到外部库时，用菜单「文件 → 内部模型移到外部」：界面与改名入库相同，剪切目标固定为某一条外部库。

窗口右侧是操作日志。路径被改写、建目录、更新 yaml 这类操作会写在这里。表格点击表头按该列排序，再点一次反向。本程序的窗口不响应 Esc 关闭，用按钮或标题栏关闭。系统自带的文件选择框仍由系统处理。

### 改名入库与修改映射

一次确定只剪切到一个位置：内部 `models`，或列表中的某一条外部库。

- **内部、官方外部库**：先选类型，修改名是该类型目录里的相对路径。  
- **comfyHelp**：修改名必须是 `架构名/官方类型名/后续路径`，例如 `SDXL/checkpoints/pony/xxx.safetensors`。`SDXL/pony/checkpoints/...` 会标红。`shared/类型/文件名` 用于共享目录。  

你这套 ComfyUI 若把 `unet` 登记成 `diffusion_models` 的旧目录，路径里写 `unet` 也会剪切到 `diffusion_models`。别人的 ComfyUI 版本不同，以他机器上的 `folder_paths.py` 为准。

同类型、同原名已经在映射里时，视为装过，不能再装一份。目标路径上已有文件时，可以改路径或忽略。映射记错或文件已手动删除时，用「文件 → 修改映射」改正或删除记录。

程序会改写 ComfyUI 根目录里的 `extra_model_paths.yaml`，只动自己的标记段。改完后需要重启 ComfyUI。

目录约定和操作步骤见 [docs/external-models.md](docs/external-models.md)。  

### 打开工作流 / 检查缺少模型

1. 菜单「文件 → 打开 → 工作流…」（默认打开程序所在目录）  
2. 预览 JSON 后点击「检查缺少模型」  
3. 内部 `models` 和外部库里已挂载的类型目录都会查。左侧为缺少项，右侧勾选候选 →「匹配模型」写回相对路径  
4. 未勾选/无候选可检索公开直链，双击用系统浏览器打开  

### 分享工作流

1. 菜单「分享 → 选择分享工作流…」（默认打开 `user/default/workflows`）  
2. 主界面展示工作流内容  
3. 点击「分享」：还原原名 → 另存到分享目录 → 自动打开该目录  

### 扩展管理

「文件 → 扩展管理…」管理 ComfyUI 根目录下的 `custom_nodes`。

- **已安装**：可启用或停用、看远端地址和版本。版本号为黄色表示当前分支落后于远端。可切换版本、卸载，或一键更新这些黄色项。  
- **安装新扩展**：在 GitHub 上搜索。每一行用返回的 `owner/仓库` 对照本地远端地址，显示 Star，并标明已安装或未安装。也可粘贴仓库地址安装。  
- **批量安装**：文本文件每行一个名字。搜索时记下匹配到的地址，确认后按这些地址安装，不再搜索第二次。  
- 点卸载或一键更新时，会先停掉本程序还在进行的 git（包括不小心关掉窗口后仍在克隆的进程）。克隆超时或中断留下的半成品目录，再次安装会先清掉再克隆。已经完整安装的目录不会被清掉。  
- 安装、更新或切换版本之后，要重启 ComfyUI 才会加载。  

### 检查 ComfyUI 更新

启动后会在后台检查，菜单「文件 → 检查 ComfyUI 更新」可以再查一次。只认 `vX.Y.Z` 这种稳定版标签。

有更新时可选「是」「否」或「跳过版本」。选「是」时，若 Comfy Desktop 或这份安装里的 Python 仍在运行，会要求先关闭，程序不会结束这些进程。确认已关闭后，检出该稳定版标签，并用现有的 uv 和 `.venv` 安装 `requirements.txt`。不重新安装 Python，也不改动清单里已经钉住的 torch 版本。结果记在 `local.json` 的 `comfyui_update`。

## 仓库结构

```
ComfyUIHelp/
├── src/              # 源码
├── docs/             # 文档
├── requirements.txt
├── changelog.md      # 更新日志
└── LICENSE
```

本机运行后可能出现（均已 gitignore）：

- `settings.json`：下载目录、models 目录、分享目录，以及由此推出的 ComfyUI 根目录  
- `local.json`：外部库、目录结构、从 `folder_paths.py` 读到的类型目录、ComfyUI 更新记录  
- `name_map.json`：原名 ↔ 修改名映射  
- `extensions.json`：已安装扩展的目录、远端地址和版本，不记录「是否落后于远端」  

## 更新日志

当前 **0.4.0**。完整记录见 [changelog.md](changelog.md)。

## License

[MIT](LICENSE) © odinsam
