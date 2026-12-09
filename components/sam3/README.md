# SAM3 文本候选与视频注册

输入单张图片，以 `miniature` 为默认文字提示，输出实例 mask、框和置信度。组件与 tool 均独立运行，不调用桌角检测或 Homography。

2026-12-09 退役独立图片分割与点选注册工具。文本分割组件为自动恢复生成候选；视频首帧注册保留自己的点提示流程。

## Python 接口

```python
from components.sam3 import Sam3Segmenter

segmenter = Sam3Segmenter()
result = segmenter.segment("inputs/test.png", "miniature")
masks = result["masks"]    # bool, (N, H, W)，原图坐标
boxes = result["boxes"]    # float32, (N, 4)，x1/y1/x2/y2 像素坐标
scores = result["scores"]  # float32, (N,)
```

处理多张图片时复用模型，避免反复加载：

```python
first = segmenter.segment("inputs/test.png", "miniature", threshold=0.5)
second = segmenter.segment("inputs/test2.png", "miniature", threshold=0.5)
```

模型在首次 `segment` 时加载，之后复用。图片也可传入 uint8 的 OpenCV BGR、BGRA 或灰度数组；返回的 `image` 为 BGR 数组。Python 接口不保存文件或弹窗。

`threshold` 是实例分数阈值，默认 0.5；像素 mask 阈值固定为 0.5。暂不添加面积筛选、DINO 分类、追踪或跨帧 ID；图上的编号仅用于对应本张图的 mask。结果是候选分割，仍可能漏检或把杂物选入。

## 视频点击注册与 reference 素材

正式工具 `tools/sam3_registration.py` 已切换为视频点击注册。原视频 demo 的实现移入 [video/](video/README.md)，demo 目录已移除。

```powershell
conda run --no-capture-output -n sam3-demo python -m tools.sam3_registration inputs/Ja5-2RIOBXU_02-30-00_02-35-00.mp4 --seconds 30 --inference-fps 2
```

在 Qt Registration 中左键／右键添加正负点，也可用 Rectangle 或 Four corners 手绘。首次开始播放会保存并锁定注册，后续流程保持源播放与追踪。`R` 重置，`S` 确认完成并保存。视频原速前进，单个后台线程按设定上限运行模型。`--tracker cutie|edgetam` 可将最终首帧 mask 交给候选后端，见 [tracking](../tracking/README.md)。

标注期间只在内存中保留草稿，完成注册时一次性保存匹配的完整帧、叠加图、各对象的全图二值 mask、裁剪图、透明背景切图及 `instances.json`。素材接口为 `components.registration.extract_references(frame, prediction, source=...)`，工作流也提供 `Registration.extract_references()`。详情和数据格式见 [registration](../registration/README.md)，模型会话见 [video/README.md](video/README.md)。

可用 `--units inputs/units.example.json` 导入类型表，或在视频注册侧栏使用 `Import list A`／`Import list B`。目录只提供 type；点击或拖放 type 到 mask 后自动生成实例编号，每个 type 独立计数，`B` 可重复绑定当前 type。属性保留在导出元数据中；未指定类型的 mask 会阻止保存。模型在程序启动时立即后台加载，窗口显示加载状态。草稿中被撤回的编号可以复用；最终确认后锁定点和类型标注，重复保存不生成副本。完整操作与模块导航见 [前端指南](../../frontend/README.md)。
