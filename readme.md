# ComfyUIHelp

<p align="center">
  <a href="https://gitee.com/odinsam/comfy-uihelp/stargazers"><img src="https://gitee.com/odinsam/comfy-uihelp/badge/star.svg?theme=gvp" alt="star"/></a>
  <a href="https://gitee.com/odinsam/comfy-uihelp/members"><img src="https://gitee.com/odinsam/comfy-uihelp/badge/fork.svg?theme=gvp" alt="fork"/></a>
  <a href="https://gitee.com/odinsam/comfy-uihelp/releases"><img src="https://gitee.com/odinsam/comfy-uihelp/badge/release.svg?skin=reversed" alt="release"/></a>
  &nbsp;
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6"/>
  <a href="https://gitee.com/odinsam/comfy-uihelp/releases"><img src="https://img.shields.io/badge/Platform-Windows%20x64-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge" alt="MIT"/></a>
</p>

面向 [ComfyUI](https://github.com/comfyanonymous/ComfyUI) 用户的本地小工具：用短名/好记名管理模型文件，分享工作流时再自动还原成原文件名。

> 本仓库以 **Gitee 为主仓库**，会同步镜像到 GitHub（镜像地址确定后补充链接）。

## 能做什么

| 功能 | 说明 |
|------|------|
| 改名入库 | 按 `models` 下全部分类（checkpoints、loras、vae…）登记原名与修改名；确定后从下载目录剪切到对应目录，并写入映射 |
| 路径改名 | 修改名可写成 `xxx/xxx/name.safetensors`，目标文件夹不存在会自动创建 |
| 分享工作流 | 选择本地工作流 JSON，按映射把短名（含路径）还原为原名，**另存**到分享目录，不覆盖原文件 |
| 首次设置 | 无配置文件时启动即引导填写目录 |

## 下载（推荐）

到仓库 **[发行版 / Releases](https://gitee.com/odinsam/comfy-uihelp/releases)** 下载 Windows 包：

- 附件名类似：`ComfyUIHelp-x.x.x-win.zip`
- 发行说明示例见：[`docs/gitee-release-v0.1.5.md`](docs/gitee-release-v0.1.5.md)

使用步骤：

1. 解压 zip  
2. 双击 `ComfyUIHelp.exe`  
3. 首次运行填写：下载目录、ComfyUI 目录、分享工作流目录  

> 配置会生成在 exe 同目录的 `settings.json`，属于本机文件，不要提交到 Git。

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
- **ComfyUI 目录**：用于定位 `models/`，以及工作流目录 `user/default/workflows`  
- **分享工作流目录**：分享另存的目标目录  

### 改名入库

1. 选择模型类型（来自 `ComfyUI/models` 子目录）  
2. 将文件拖入表格（**只读取文件名**，不会立刻移动文件）  
3. 编辑「修改名」（可含相对路径）  
4. 可切换多个类型分别登记，点一次「确定」会处理**全部类型**的条目  

### 分享工作流

1. 菜单「分享 → 选择分享工作流…」（默认打开 `user/default/workflows`）  
2. 主界面展示工作流内容  
3. 点击「分享」：还原原名 → 另存到分享目录 → 自动打开该目录  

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

- `settings.json`：设置  
- `name_map.json`：原名 ↔ 修改名映射  

## 更新日志

见 [changelog.md](changelog.md)。

## License

[MIT](LICENSE) © odinsam
