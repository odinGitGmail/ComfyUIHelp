<div align="center">
  <h1>ComfyUIHelp</h1>
  <p>
    <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg"></a>
    <a href="changelog.md"><img alt="Version" src="https://img.shields.io/badge/version-2.0-blue.svg"></a>
    <a href="https://github.com/comfyanonymous/ComfyUI"><img alt="ComfyUI" src="https://img.shields.io/badge/ComfyUI-Desktop-00b894.svg"></a>
    <a href="https://www.python.org/"><img alt="Python" src="https://img.shields.io/badge/Python-%3E%3D3.10-3776AB.svg"></a>
    <a href="https://gitee.com/odinsam/comfy-uihelp"><img alt="Gitee" src="https://img.shields.io/badge/Gitee-comfy--uihelp-C71D23.svg"></a>
  </p>
  <p>
    <a href="README.en.md">English</a> ·
    <a href="readme.md">中文</a>
  </p>
  <p>
    面向 <b>ComfyUI</b> 的本地 Windows 工具：用短名管理模型，分享工作流时再还原原文件名。<br>
    同时管理 <code>custom_nodes</code> 节点包、这份安装的 pip 包，以及 Comfy Desktop 的稳定版。
  </p>
  <p>
    <b>版本：</b> 2.0 ·
    <b>系统：</b> Windows x64 ·
    <b>主仓库：</b> <a href="https://gitee.com/odinsam/comfy-uihelp">Gitee</a>
  </p>
</div>

## 功能

| 能力 | 说明 |
|------|------|
| 改名入库 | 从下载目录按原名剪切到内部 `models`，或剪切到一条外部模型库，并写入映射 |
| 内部模型移到外部 | 与改名入库同一页。0KB 文件不列出 |
| 修改映射 | 改记录；勾选后可批量删除，并可同时删除模型文件 |
| 缺少模型 | 打开工作流后查内部和外部库，勾选候选写回；公开直链用浏览器打开 |
| 模型搜索下载 | 按完整文件名严格匹配公开直链 |
| 分享工作流 | 把短名还原成原名，另存到分享目录，不覆盖原文件 |
| 节点包 | 查看、启用、更新 `custom_nodes`。搜索只列出带 `NODE_CLASS_MAPPINGS` 或 `comfy_entrypoint` 的仓库 |
| Python 包 | 只用这份 ComfyUI 的 `.venv`。`torch`、`torchvision`、`torchaudio` 不能在这里改 |
| 启动 ComfyUI | 运行设置里 `Comfy Desktop.exe` 所在目录下的这个程序 |
| 检查稳定版 | 只比较 `vX.Y.Z`。发现新版本可检出该标签并安装依赖 |
| 语言 | English、简体中文、繁體中文。默认简体中文 |

模型路径规则见 [外部模型库](docs/external-models.md)。更新记录见 [changelog.md](changelog.md)。

## 安装

到 [发行版](https://gitee.com/odinsam/comfy-uihelp/releases) 下载 `ComfyUIHelp-2.0-win.zip`。

1. 解压
2. 双击 `ComfyUIHelp.exe`
3. 首次填写下载目录和 models 目录。其余路径可以留空

源码：

```bash
pip install -r requirements.txt
python src/main.py
```

Python 3.10+。已在 3.11 上用过。

## 路径

| 项 | 要求 |
|----|------|
| 下载目录 | 必填。剪切时按原名在这里找文件 |
| models 目录 | 必填。例如 `…/ComfyUI/models`。程序据此找到代码根目录、`custom_nodes` 和工作流目录 |
| ComfyUI 目录 | 可空。必须是 `Comfy Desktop.exe` 所在目录。浏览只能选这个程序 |
| 分享工作流目录 | 可空。留空时点分享会提示先设置 |
| output 路径 | 可空。填写后写入 Comfy Desktop，重启桌面版后生效 |

`settings.json`、`name_map.json`、`local.json`、`extensions.json`、`packages.json` 在程序旁边生成，不提交到 Git。`share/` 里的分享结果也不推送。

## 许可证

MIT
