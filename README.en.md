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
    A local <b>Windows</b> tool for <b>ComfyUI</b>: keep models under short names,
    and restore the original filenames when a workflow is shared.<br>
    It also manages <code>custom_nodes</code>, the install’s pip packages, and Comfy Desktop stable releases.
  </p>
  <p>
    <b>Version:</b> 2.0 ·
    <b>OS:</b> Windows x64 ·
    <b>Primary repo:</b> <a href="https://gitee.com/odinsam/comfy-uihelp">Gitee</a>
  </p>
</div>

## Features

| Item | What it does |
|------|----------------|
| Rename into the library | Cut a download into internal `models`, or into one external library, and record the mapping |
| Move internal models out | Same page as rename. 0KB files are skipped |
| Edit mappings | Change records. Checked rows can be deleted, with or without the model file |
| Missing models | After opening a workflow, search internal and external folders and write a chosen match back |
| Search downloads | Match a full filename against public direct links |
| Share a workflow | Restore original names and save a copy. The source file is left as it is |
| Node packs | List, enable, and update `custom_nodes`. Search shows only repos whose `__init__.py` has `NODE_CLASS_MAPPINGS` or `comfy_entrypoint` |
| Python packages | Uses this ComfyUI `.venv` only. `torch`, `torchvision`, and `torchaudio` stay pinned |
| Start ComfyUI | Runs `Comfy Desktop.exe` from the folder set in Settings |
| Stable updates | Compares `vX.Y.Z` tags. A newer tag can be checked out and its requirements installed |
| Language | English, 简体中文, 繁體中文. Default is 简体中文 |

Path rules: [external model libraries](docs/external-models.md). History: [changelog.md](changelog.md).

## Install

Download `ComfyUIHelp-2.0-win.zip` from [Releases](https://gitee.com/odinsam/comfy-uihelp/releases).

1. Unzip
2. Run `ComfyUIHelp.exe`
3. On first launch, set the download folder and the models folder. The other paths can stay empty

From source:

```bash
pip install -r requirements.txt
python src/main.py
```

Python 3.10+. Checked on 3.11.

## Paths

| Path | Required |
|------|----------|
| Download folder | Yes. Files are found here by their original name |
| models folder | Yes. For example `…/ComfyUI/models`. The code root, `custom_nodes`, and workflows folder are derived from it |
| ComfyUI folder | No. Must be the folder that contains `Comfy Desktop.exe`. Browse can only select that program |
| Shared workflows | No. Share asks you to set it when it is empty |
| output path | No. When set, it is written into Comfy Desktop and applies after that app restarts |

`settings.json`, `name_map.json`, `local.json`, `extensions.json`, and `packages.json` are created beside the program and are not committed. Files under `share/` are not pushed either.

## License

MIT
