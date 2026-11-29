# 外部模型库与映射

ComfyUI 默认把模型放在安装目录的 `models` 里。模型一多，安装目录会变得很大。ComfyUIHelp 可以另建外部模型库：文件由你决定放在内部还是某一条外部库，工具负责剪切、建目录、写映射，并维护 `extra_model_paths.yaml` 里属于本工具的那一段。

## 两种结构

设置里可以添加多条外部库。每条在添加时选定结构，确认前会提示一旦确定不能再改。从列表移除只删记录，不删磁盘文件。同一路径再添加时，必须沿用原来的结构。这些记录在工具目录的 `local.json`，不在 `settings.json`。

**官方**

外部根目录就是另一套 `models`。类型目录直接放在根上，例如 `D:\Models\official\checkpoints`。修改名以官方类型名开头，例如 `checkpoints/pony/xxx.safetensors`。

**comfyHelp**

第一段是架构名，第二段必须是官方类型名，后面才是工作流里会出现的相对路径：

```text
SDXL\checkpoints\pony\xxx.safetensors
Flux\diffusion_models\xxx.safetensors
shared\upscale_models\4x.pth
```

`SDXL\pony\checkpoints\...` 会标红，不建目录，整批不入库。Pony、Illustrious、NoobAI 放在类型目录里面，例如 `SDXL\checkpoints\pony\`，不要放在架构名和类型名中间。

架构名不写死。`SDXL`、`Flux`、`SD3` 都可以，只要第一段不是官方类型名，也不是 `shared`。`shared` 只作为第一段，用来放放大、面部修复这类不按代际拆开的文件。`shared` 下面不建立整套官方目录。

官方类型名来自你设置的那份 ComfyUI 的 `folder_paths.py`，启动时写入 `local.json`。`configs`、`custom_nodes`、`datasets` 不算。键下面如果还有旧目录名，入库时写在类型那一段会改写成现用目录。例如当前这份 ComfyUI 里，`unet` 改到 `diffusion_models`，`clip` 改到 `text_encoders`，`t2i_adapter` 改到 `controlnet`。对方的版本若只有 `unet`，就仍使用 `unet`。已经躺在旧目录里的文件不会自动搬走。

内部 `models` 里若有自建目录，名字又出现在 comfyHelp 路径中，并且不是 `shared` 的第二段，会标红并写明原因。`shared` 的第二段可以是官方类型，也可以是内部已经建好的文件夹，例如 `shared\facerestore_models\...`。内部还没有这个文件夹时，先在内部建好再重试。

## 建议的 comfyHelp 目录

```text
D:\Models\help\
├── SD15\
│   ├── checkpoints\
│   ├── vae\
│   ├── loras\
│   ├── controlnet\
│   ├── text_encoders\
│   └── embeddings\
├── SDXL\
│   ├── checkpoints\
│   │   ├── base\
│   │   └── pony\
│   ├── loras\
│   ├── vae\
│   ├── text_encoders\
│   └── controlnet\
├── Flux\
│   ├── diffusion_models\
│   ├── text_encoders\
│   ├── vae\
│   └── loras\
└── shared\
    ├── upscale_models\
    └── facerestore_models\
```

embedding 和 clip_vision 按代际放在各自架构下，不要放进 `shared`。Flux 的 `ae.safetensors` 留在 `Flux\vae`。

程序会在架构目录下补上当前 `folder_paths.py` 里的现用类型目录。ComfyUI 升级多了新类型时，已有架构目录会补上这个新目录。`shared` 不补整套。

## 内部模型移到外部

ComfyUI 自己的下载仍进内部 `models`。菜单「模型 → 内部模型移到外部」打开同一张改名表，剪切目标只保留外部库。大小为 0KB 的文件不列出。

表里的原名是该类型在内部的相对路径，包含旧目录里的文件。官方库的修改名默认与原名相同。comfyHelp 要把修改名写成 `架构名/官方类型名/原相对路径`。确认后从内部剪切到所选外部库，并更新 yaml。

## extra_model_paths.yaml

设置里填的是 models 目录。程序只改由此推出的 ComfyUI 根目录下这个文件里、`comfyuihelp begin` / `comfyuihelp end` 标记之间的内容，其余配置保持不动。路径分隔符按系统书写。添加、移除外部库，建立目录，以及外部入库成功后都会重写这一段。内容有变化时，右侧日志会提示重启 ComfyUI。

comfyHelp 的同一个键可以有多行，分别指向各架构下的该类型，以及 `shared` 下的该类型。自建目录只在它作为 `shared` 的第二段并且目录已经存在时单独挂一条。不挂 `SDXL\pony\checkpoints` 这种不标准路径，也不挂外部库里的旧目录 `unet`、`clip`、`t2i_adapter`。

## 映射里记的是哪一段

磁盘路径和 `name_map.json` 里的修改名不是同一整串。映射只保留类型目录后面的相对路径，这才是工作流里的名字。

| 你填写的修改名 | 映射中的修改名 | 磁盘位置 |
|----------------|----------------|----------|
| `SDXL/checkpoints/pony/xxx.safetensors` | `pony/xxx.safetensors` | `外部库\SDXL\checkpoints\pony\xxx.safetensors` |
| `SDXL/unet/xxx.safetensors` | `xxx.safetensors` | 改写后进入 `外部库\SDXL\diffusion_models\` |
| `shared/upscale_models/esrgan/4x.pth` | `esrgan/4x.pth` | `外部库\shared\upscale_models\esrgan\4x.pth` |

外部记录还会记下是哪一条外部库，删除文件时按这条库和当时的磁盘路径查找。

## 改名入库

拖入文件只读取文件名。一次确定，全部条目去同一个位置。

有任何一条路径不通过时，修改名标红，本次不剪切、不写映射。右侧日志会写明原因。全部通过后才询问确认。

| 情况 | 含义 | 你可以做什么 |
|------|------|----------------|
| 映射里已有同类型、同原名 | 这个下载文件以前装过 | 只能勾选忽略 |
| 目标文件已经存在 | 新路径和已有文件撞了 | 改路径，或勾选忽略 |

忽略的文件留在原处。旧目录名被改写时，日志会写明文件将放入哪个现用目录。

## 检查缺少模型

打开工作流后点「检查缺少模型」。工作流里的名字仍是类型目录内的相对路径，例如 `pony\xxx.safetensors`。

内部会查看 `folder_paths.py` 里这个类型挂着的每个目录。外部只查看 yaml 会挂上的位置：官方库的 `库\类型\`，comfyHelp 的 `库\架构\类型\` 和 `shared\类型\`。任一处有同一条相对路径，就不算缺少。候选会标明来自内部还是哪条外部库。写回工作流时仍只写相对路径。

## 修改映射

菜单「模型 → 修改映射…」。

最左列勾选后可以批量删除。位置列是「内部」或某一条外部库。类型、原名、修改名可以编辑。

点删除时会询问是否同时删除模型：

- **是**：按记录的位置删除模型文件。文件已经不在时跳过，映射记录仍然删除。
- **否**：只删除映射记录。
- **取消**：不做任何事。

需要删记录的典型情况：映射还在，但模型文件已经被手动删掉。删掉映射后，同类型同原名才可以重新剪切。
