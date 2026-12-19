<div align="center">

# RankSight

**A vision-based tactical console for rank-and-flank tabletop wargame match videos.**

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#setup--cross-machine-portability)
[![Qt Quick](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt%20Quick-41CD52?logo=qt&logoColor=white)](#interface-preview)
[![Vision Stack](https://img.shields.io/badge/Vision-SAM3%20%2B%20EdgeTAM%20%2B%20DINOv2-FF6F00)](#core-workflow--capabilities)
[![Rules](https://img.shields.io/badge/Rules-Kings%20of%20War%204E-6C5CE7)](#core-workflow--capabilities)

**[English](#english)** · **[中文](#中文)** · **[Interface Preview](#interface-preview)** · **[Quick Start](#quick-start)** · **[Repository Layout](#repository-layout)**

<br />

<img src="docs/assets/preview-live-hud.png" alt="RankSight Live Match Console" width="96%" />

*Live Match Console (Dark Theme) — real-time masks, fitted trays, smart-avoidance unit badges, floating stat HUD, radial tactical menu (`Distance` / `LOS` / `Move`), and compact two-column `Live Units` roster.*

</div>

---

## Interface Preview

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/preview-live-los.png" alt="Live 1-to-Many LOS" />
      <br />
      <strong>1-to-Many Live Line of Sight</strong><br />
      <sub>4-arrow facing picker, front-arc rays, visible sightlines (green) &amp; blocked targets (red) in a 40 px slim bar.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/preview-live-move.png" alt="Live Move Reachable Footprint" />
      <br />
      <strong>Live Move Reachable Footprint</strong><br />
      <sub>Analytical SAT ray-cast solver with translucent footprint union &amp; 60 fps vector hover ghost tray / witness path.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/preview-replay.png" alt="Historical Board Replay" />
      <br />
      <strong>Step-Based Historical Board Replay</strong><br />
      <sub>Settled Move/Rotate steps with start-pose ghosts, trajectory arrows &amp; faction-colored timeline slider while Live keeps running.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/preview-registration.png" alt="First-Frame Registration" />
      <br />
      <strong>First-Frame Registration &amp; Dual Army Lists</strong><br />
      <sub>SAM3 click prompting + manual shapes, Mantic Companion PDF import, automatic FAQ base sizing &amp; terrain annotation.</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>More views — Light Theme &amp; Full Unit Info Drawer</strong></summary>
<br />
<p align="center">
  <img src="docs/assets/preview-light-info.png" alt="RankSight Light Theme and Unit Information Drawer" width="92%" />
  <br />
  <sub>Instant <code>Light</code> / <code>Dark</code> theme toggle and full Kings of War stat strip, special rules, options, and editable live status (Engaged / Wavering).</sub>
</p>
</details>

---

## System Pipeline

```mermaid
flowchart LR
    A["1. Table Calibration<br/>LSD + Homography"] --> B["2. First-Frame Registration<br/>SAM3 + Dual Army PDFs + Terrain"]
    B --> C["3. Continuous Live Tracking<br/>EdgeTAM + Static-Unit Memory Freeze<br/>+ Tray Core Guard"]
    C --> D["4. Identity Recovery<br/>SAM3 Text + DINOv2 CLS<br/>+ Isolated Manual Correct"]
    C --> E["5. Async Tray Fitting<br/>Directional Chamfer Beam<br/>(Adaptive CPU Worker)"]
    E --> F["6. Tactical Console<br/>Distance · LOS · Move<br/>SQLite History & Replay"]
```

---

## English

### Overview

**RankSight** is a desktop tactical console prototype for augmenting rank-and-flank tabletop wargame match videos. Built around a **PySide6 / Qt Quick** console (`MatchApplication` headless core + English UI), it handles table calibration and perspective rectification, first-frame unit segmentation and army-list binding, long-horizon video mask propagation, known-dimension tray fitting, Kings of War 4th Edition geometry queries, automatic and manual identity recovery, and step-based historical board replay.

### Core Workflow & Capabilities

| Stage | Capabilities |
| --- | --- |
| **1. Calibration & Rectification** | Automatic LSD table-corner detection with manual 4-point correction, physical table dimension confirmation (`72 × 48 in` test default), and planar homography rectification. |
| **2. First-Frame Registration** | **SAM3** point prompting plus manual rectangle / 4-corner polygon masks and SAM3 click-prompted terrain polygons; `Import list A` / `Import list B` parses Mantic Companion PDFs or JSON catalogs (defaulting List A to [units.video_estimate.json](inputs/units.video_estimate.json)), infers FAQ standard base sizes, assigns one ID per army-list entry (`A1`, `A2`, … or `B1`, `B2`, …) and rejects duplicate assignments, optionally marks initial fronts (`F`), commits references once (`S` / `Start video`), and reloads completed archives via `Load registration` or `--registration`. |
| **3. Tracking & Adaptive Trays** | Propagates registered masks with **EdgeTAM**, using static-unit temporal memory freezing (pausing memory writes for stationary units to suppress long-horizon drift) and a fixed-footprint tray-core guard by default in Live. An independent CPU `TrayWorker` fits known-dimension trays asynchronously (`adaptive` mode: stable reuse → local → full directional Chamfer Beam search requiring `>80%` mask fill and `≥0.50` mask–tray IoU; temporarily un-fitted tracked units display dashed retained trays with instance IDs). `Masks`, `Trays` (`T`), `Labels`, `Terrain`, and `Overlays` (`O`) control display visibility only. |
| **4. Failure & Identity Recovery** | Continuous mask loss past threshold (default `10 s` in [application/config.py](application/config.py)) triggers one automatic search per newly failed unit (SAM3 text proposals + DINOv2-small CLS retrieval with 2D-aligned fallback; trial gates: cosine `≥ 0.70`, margin `≥ 0.10`, strict `< 0.20` overlap tolerance + trimmed prompts, no Missing competition conflicts). Unresolved units surface in the A/B review list for `Correct`, `No` (one retry), or isolated manual recovery via the red `Correct` action preserving original IDs. |
| **5. Live Tactical Queries** | Radial unit menu for **Distance** (in-canvas measurement label), **1-to-Many LOS** (4-arrow facing picker, visible sightlines, critical-interval occlusion), **Move** (analytical SAT ray-cast + spatial-angular frontier scheduler for Advance / At the Double / Back / Sidestep / Change facing / Halt with 60 fps vector hover preview; Charge deferred), and **Info** profile inspection/editing. Queries report tray provenance and review warnings. All terrain contributes to Move sampling. Other Yielding units trigger a warning about potentially underestimated reach. Supports non-blocking `Recalibrate` (fixed-camera assumption) and `Debug` snapshot export. |
| **6. Settled History & Replay** | Continuous SQLite logging (`history.sqlite3`) anchored in source video pixels with metric rule evaluations. Confirms same-ID motion between settled poses (longest valid suffix with ≥3 samples spanning ≥5 s, max gap 3 s and pairwise limits of 10 mm / 5°, Move `>30 mm` with estimated turn, else Rotate `>30°`), preserving anchors across occlusion and recovery. Read-only `Replay` displays each step's own observation time and board state while live video, tracking, and recording continue uninterrupted. |
| **7. Roadmap** | Registration retains manual `F` front marks. What-if sandboxing is implemented and has passed CPU and PySide6 offscreen checks. Native desktop verification is pending. The independent Audience Window remains planned in [TODO.md](TODO.md). |

### Setup & Cross-Machine Portability

- **Environment**: Python `≥ 3.12` (verified on Windows, Python `3.13.16`). A CUDA or ROCm GPU is strongly recommended (largest-VRAM GPU selected automatically; CPU fallback via `--device cpu`).
- **Memory footprint**: On CUDA/HIP, EdgeTAM uses FP16 autocast only inside `memory_attention` and `spatial_perceiver`, keeping remaining weights and session storage in FP32. With SAM3 + EdgeTAM + automatic recovery (SAM3/DINOv2), steady VRAM is `~5.4–6.6 GiB` (`~8 GiB` peak RAM). **12 GB+ VRAM / 16 GB+ RAM** is recommended; on **8 GB GPUs**, set `AUTO_RECOVERY_ENABLED = False` in [application/config.py](application/config.py) if OOM occurs (manual recovery remains available).

#### 1. Install GPU-Compatible PyTorch First

> [!IMPORTANT]
> On Windows with a GPU, install matching `torch==2.13.0` and `torchvision==0.28.0` wheels **before** running `pip install -r requirements.txt` (otherwise PyPI pulls CPU-only `+cpu` builds). For AMD GPUs, install the corresponding ROCm builds; for CPU-only use, skip this step and pass `--device cpu`.

```powershell
# Example environment
conda create -n RankSight python=3.13 -y
conda activate RankSight

# NVIDIA example (CUDA 13.0-compatible driver)
python -m pip install torch==2.13.0 torchvision==0.28.0 --index-url https://download.pytorch.org/whl/cu130
```

#### 2. Install Core & Qt Dependencies

> [!NOTE]
> Keep the exact `transformers==5.18.0` pin in [requirements.txt](requirements.txt); EdgeTAM acceleration, bounded session pruning, and SAM3 feature caching rely on this version's internals.

```powershell
python -m pip install -r requirements.txt

# Optional GPU check (expected e.g. 2.13.0+cu130 True / +rocm... True)
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

#### 3. Prepare Model Weights & Tracker Assets

All loaders default to `local_files_only=True` and never auto-download during startup. Pre-fetch assets once:

```powershell
# 1) EdgeTAM checkpoint (outputs/model_cache) & timm==1.0.30 (outputs/tracking_dependencies)
python -m tools.setup_tracking --backend edgetam

# 2) SAM3 weights (required, gated HF repo — request access at https://huggingface.co/facebook/sam3 first)
hf auth login
hf download facebook/sam3

# 3) DINOv2 weights (recommended for automatic recovery; optional for manual-only use)
hf download facebook/dinov2-small
```

- **Offline / custom SAM3 path**: `hf download` caches to `%USERPROFILE%\.cache\huggingface\hub` (or `$HF_HOME\hub`). To use a copied snapshot folder from another machine, pass `--segmentor <local_dir>`.

### Quick Start

`python -m frontend.qt`, `python -m frontend`, and `python -m tools.sam3_registration` all launch the Qt desktop console (the legacy OpenCV client has been retired):

```powershell
# 1) 5-minute clip tracked in Git
python -m frontend.qt inputs/Ja5-2RIOBXU_02-30-00_02-35-00.mp4

# 2) Full match video (5.9 GB, gitignored; source metadata in inputs/Ja5-2RIOBXU_full.source.json)
python -m frontend.qt inputs/Ja5-2RIOBXU_full.mp4 --start 3600

# 3) Reload a completed registration archive (jumps to saved frame, locks registration, starts fresh history)
python -m frontend.qt inputs/Ja5-2RIOBXU_full.mp4 --registration outputs/sam3_registration/<archive_dir>
```

> **Quick try tip**: List A preloads [units.video_estimate.json](inputs/units.video_estimate.json). Click `Import list A` / `Import list B` during registration to test real Mantic Companion PDFs in [inputs/army_lists/us_masters_2026](inputs/army_lists/us_masters_2026) (or [units.example.json](inputs/units.example.json)).

### Offline Batch Processing & Read-Only Playback

Reuse a completed registration and its matching video to generate a portable 1 Hz offline result, then inspect it in the same Qt console with zero model loading:

```powershell
python -m application.offline inputs/match.mp4 --registration outputs/registration/frame_example --output-dir outputs/offline_300 --seconds 300
python -m frontend.qt inputs/match.mp4 --offline outputs/offline_300
```

In read-only **Timeline** mode, press **Space** to play/pause, pick **0.5×–4×**, or press **←/→** to jump ±5 s; opening **History** pauses the timeline and switches to discrete settled event steps. Use `python -m application.offline_rebuild SOURCE_ARCHIVE VIDEO NEW_DIRECTORY` to re-derive settled history and filtered trays offline ([format & timing details](application/README.md#offline-results)).

---

## 中文

### 项目简介

**RankSight** 是面向方阵战棋（Rank-and-Flank）对局录像的视觉增强战术控制台原型。系统以无窗口核心 [MatchApplication](application/README.md) 搭配 **PySide6 / Qt Quick** 桌面端（英文界面），实现战场桌面标定与透视拉正、首帧单位分割与双军表绑定、长时视频实例追踪、已知尺寸托盘矩形拟合、Kings of War 第四版几何查询、自动／人工身份恢复，以及按动作切步的历史数字棋盘回放。

### 核心流程与当前能力

1. **桌面标定与透视拉正**
   - 首帧自动 LSD 检测桌角（支持手动四点矫正）→ 确认桌面物理长宽（默认预填 `72 × 48 in` 测试值）→ Homography 平面拉正。
2. **首帧单位注册、地形与双军表导入**
   - 结合 **SAM3** 正负点提示分割、手绘矩形／四点凸四边形，以及未锁定注册态下的地形多边形／SAM3 点选标注。
   - 侧栏 `Import list A` / `Import list B` 导入 Mantic Companion PDF 军表或单方 JSON 目录（默认 A 栏预载 [ABC 测试目录](inputs/units.video_estimate.json)），自动按 FAQ 标准底座表与备注推导尺寸、按选兵行依次编号（`A1`、`A2`…／`B1`、`B2`…），支持 `F` 标记初始正面。
   - 每张军表卡只能绑定一个 mask。将已绑定的卡指派给新 mask 会直接替换迁入并使原 mask 恢复未分配；未上场的卡可留空。旧归档保留原 ID。通过 `--units` 指定的无分方普通类型目录仍可重复分配。
   - 草稿常驻内存，`S` 或首次 `Start video` 仅提交一次 reference 并锁定注册；支持 `Load registration` 或 `--registration` 复用已完成归档。
3. **长时视频追踪与自适应托盘拟合**
   - **SAM3** 完成首帧注册，交由 **EdgeTAM** 持续传播。Live 默认启用静止单位原位冻结（单位静止时暂停写入时序记忆以抑制长时漂移）与固定底座防串占机制，详见 [追踪说明](components/tracking/README.md) 与 [追踪配置](application/config.py)。
   - 独立 CPU 线程运行 `adaptive` 托盘拟合：静止复用 → 局部搜索 → 完整[方向 Chamfer Beam 搜索](components/boundary_detection/tray/README.md#逐级回退)（统一验收门槛：矩形填充率 `> 80%` 且 mask–托盘 IoU `≥ 0.50`）。短暂拟合失败的在追单位以虚线保留上次接纳框并标出 ID。`Masks` / `Trays`（`T`）/ `Labels` / `Terrain` / `Overlays`（`O`）仅控制叠加显示。
4. **追踪失败与身份恢复（EdgeTAM）**
   - 持续无有效 mask 达阈值（默认 `10 s`）后进入内部 Missing，后台对每个新失败实例执行一次自动搜索（SAM3 文本候选 + DINOv2-small CLS 检索，必要时对同池做 2D 转正补查；试运行门槛：余弦 `≥ 0.70`、分差 `≥ 0.10`、逐邻体与并集重叠严格 `< 0.20` 并裁剪写回提示、无 Missing 竞争冲突）。
   - 未自动接回的目标列入右侧 A／B 审核栏，可 `Correct` 确认、`No` 发起新搜索，或由单位菜单红色 `Correct` 进入保留原 ID 的隔离手动补标。
5. **直播战术查询与辅助流程**
   - 点选单位弹出浮动数据卡与右侧半环菜单，支持 **Distance**（连线标注最近距）、**一对多 LOS**（四箭头指定临时正面、可见绿框与连线、红框遮挡与临界区间判定）、**Move**（解析移动分离轴 SAT 射线 + 空间-朝向半开格调度，覆盖 Advance / At the Double / Back / Sidestep / Change facing / Halt，带 60 fps 矢量悬停幽灵框与路径证人；Charge 延期）及 **Info** 完整属性查看与状态编辑，各查询保留托盘来源和待审提示。Move 对所有地形按凸片细分采样，其他单位带 Yielding 时提示可能低估范围。规则范围见 [game_rules](components/game_rules/README.md)。
   - 支持播放期间不停源的 `Recalibrate`（固定相机假设）、`Debug` 诊断快照导出，以及 `Live Units` 紧凑双列名单与两步 Remove／Restore。
6. **停稳历史记录与步进棋盘回放**
   - 由 [GameData](components/game_data.py) 与 [MatchApplication](application/README.md) 以原视频像素为基准持续写盘 `history.sqlite3`（规则与位移在毫米平面计算）。
   - 同一实例在起终点停稳间确认动作（最长有效后缀覆盖 ≥ 5 源秒且含 ≥ 3 个不同帧、相邻间隔 ≤ 3 s、任意两姿态相差 ≤ 10 mm／5°，净位移 `> 30 mm` 记 Move 并附估计转角，否则净转角 `> 30°` 记 Rotate），遮挡、缺失与同 ID 恢复保留锚点。只读 `Replay` 按停稳起点排步并显示每步截图的真实观测时刻，后台直播、追踪与记录不中断。
7. **待开发项**
   - 保留注册手动 `F` 正面标记；What-if 推演已实现并通过 CPU 与 PySide6 离屏检查，原生桌面交互待核对。点顶栏 Audience 或加 `--audience` 打开独立只读观众窗口。`AudienceWindow.qml` 跟随主窗模式并复用 `UnitBriefCard.qml`。按 `F11` 或双击切换全屏，`Esc` 退出全屏，详见[观众窗口](frontend/qt/README.md#观众窗口)。

### 环境配置与跨机迁移

- **硬件与系统**：Python `≥ 3.12`（开发环境为 Windows + Python `3.13.16`）；推荐使用 CUDA / ROCm 独立 GPU（默认自动选择显存最大的 GPU，也可用 `--device cpu` 回退）。
- **显存参考**：CUDA/HIP 下 EdgeTAM 仅在 `memory_attention` 和 `spatial_perceiver` 内启用 FP16 自动混合精度，其余保持 FP32。默认全开（SAM3 + EdgeTAM + 自动恢复 SAM3/DINOv2）稳态约占 `5.4–6.6 GB` 显存、峰值内存约 `8 GB`，推荐 **12 GB+ 显存 / 16 GB+ 内存**；**8 GB 显存**若出现 OOM，可在 [application/config.py](application/config.py) 中设 `AUTO_RECOVERY_ENABLED = False`（保留手动恢复）。

```powershell
# 1. 创建环境并先安装与显卡匹配的 PyTorch（NVIDIA CUDA 13.0 示例；AMD 请选对应 ROCm 构建）
conda create -n RankSight python=3.13 -y
conda activate RankSight
python -m pip install torch==2.13.0 torchvision==0.28.0 --index-url https://download.pytorch.org/whl/cu130

# 2. 安装核心依赖与 Qt（请保持 requirements.txt 中 transformers==5.18.0 精确版本）
python -m pip install -r requirements.txt
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"

# 3. 预下载本地权重（启动时默认 local_files_only=True，不自动联网下载）
python -m tools.setup_tracking --backend edgetam
hf auth login
hf download facebook/sam3          # 必需，受限模型，需先在 HF 申请授权；也可 --segmentor <本地目录>
hf download facebook/dinov2-small  # 推荐，用于自动恢复；缺失时自动降级为仅手动恢复
```

### 快速启动与常用参数

桌面端统一由 Qt 启动（`python -m frontend.qt`、`python -m frontend` 与 `python -m tools.sam3_registration` 等价；OpenCV 客户端已退役）：

```powershell
# 1) 仓库自带 5 分钟测试片段
python -m frontend.qt inputs/Ja5-2RIOBXU_02-30-00_02-35-00.mp4

# 2) 完整对局录像（5.9 GB，未入 Git，来源见 inputs/Ja5-2RIOBXU_full.source.json）
python -m frontend.qt inputs/Ja5-2RIOBXU_full.mp4 --start 3600

# 3) 载入已完成注册存档（自动定位存档帧并锁定注册，新建本次输出与历史）
python -m frontend.qt inputs/Ja5-2RIOBXU_full.mp4 --registration outputs/sam3_registration/<存档目录>
```

> **快速试用**：注册页默认载入 [units.video_estimate.json](inputs/units.video_estimate.json)，点侧栏 `Import list A` / `Import list B` 可直接体验 [inputs/army_lists/us_masters_2026](inputs/army_lists/us_masters_2026) 中的真实 PDF 军表。未激活 Conda 时可在命令前加 `conda run --no-capture-output -n RankSight`。

| 常用参数 | 说明 |
| --- | --- |
| `--start <sec>` / `--seconds <sec>` | 起始秒数与播放时长；省略 `--seconds` 默认播到视频末尾 |
| `--registration <dir\|prompts.json>` | 载入已完成注册存档并定位到存档帧 |
| `--audience` | 启动时打开 RankSight - Audience，支持直播和离线查看 |
| `--offline <dir>` | 只读打开离线 1 Hz 批处理归档（Timeline + History，不加载模型） |
| `--device <cuda:0\|cpu>` | 指定 PyTorch 推理设备（默认选显存最大的 GPU） |
| `--segmentor <id\|path>` | 首帧注册用 SAM3 模型 ID 或本地快照目录（默认 `facebook/sam3`） |
| `--inference-fps <hz>` | 追踪推理频率上限（默认 1.0 Hz） |
| `--profile` | 导出同步计时与运行配置日志到 `outputs/tracking_comparison/` |

完整参数与默认值见 [启动参数](frontend/README.md#启动参数默认值)。

---

## Repository Layout

```text
application/                无窗口比赛核心（MatchApplication、MatchSession、串行模型队列、异步托盘与历史）
frontend/
  qt/                       Qt Quick 桌面客户端（注册、Live 控制台、恢复、重标定、地形、Replay、Debug）
  arguments.py              视频命令行参数定义
  shared/layers.py          规则几何查询叠加层
components/
  game_data.py              本局共享状态与观测快照
  history.py                后台 SQLite 历史写盘与索引查询
  motion_history.py         起终点停稳动作与回放选帧
  replay.py                 历史索引与步进场景重建
  recalibration.py          桌角、mask 与标注跨标定坐标迁移
  registration/             军表 PDF 解析、单位目录、绑定与 reference 导出
  boundary_detection/       LSD 桌角检测与托盘拟合（tray/）
  homography/               俯视拉正与坐标变换
  sam3/                     SAM3 自动恢复分割与初始注册／地形点选视频接口
  tracking/                 EdgeTAM 视频传播与自动／手动恢复
  dinov2/                   冻结 DINOv2 特征提取与候选匹配
  game_rules/               独立 KoW4 距离、LOS 与采样移动规则计算
  image_io/                 支持 Unicode 路径的图像读写
  video_io/                 本地视频解码与时间戳读取
tools/                      依赖安装与辅助命令行脚本
docs/assets/                README 实机界面预览截图
experiments/                实验总索引与各课题 REPORT.md（原始数据在 Git 忽略的 data/ 下）
inputs/                     示例视频片段、测试图片与真实军表 PDF（大录像已忽略）
outputs/                    运行输出、模型缓存与隔离依赖（已忽略）
```

> 算法组件不导入 `frontend/` 或 `tools/`，可直接从 `components/` 调用。LSD 配置见 [config.toml](components/boundary_detection/config.toml)，物理尺寸统一采用 mm / in。
