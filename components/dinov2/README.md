# DINOv2 实例参考与检索

自动恢复用 `load_references` 读取已完成注册的 `prompts.json`、`instances.json` 和带 alpha 的切图，校验路径与实例／类型标签，跳过空 mask。已加载的切图与向量可按注册及切图指纹复用。候选和初始参考走同一编码预处理。接纳门槛与身份竞争见 [D16](../../待澄清列表.md)。

2026-12-09 退役独立 NPZ 类型特征更新及恢复评估脚本。早期类型均值、特征格式及候选检索实测保留在 [项目思路](../../项目思路.md)。

## 官方依据与本项目选择

- [Meta 官方仓库](https://github.com/facebookresearch/dinov2) 提供通用预训练骨干及特征用途；实例检索使用冻结的视觉骨干。
- [Transformers 官方文档](https://huggingface.co/docs/transformers/model_doc/dinov2#notes) 将输出第 0 个 token 作为整图 CLS 特征，用于分类／检索；其余 token 是局部 patch 特征。本版使用 CLS。
- 加载方式采用官方 `AutoImageProcessor`＋`AutoModel.from_pretrained()`；缩放、中心裁剪和归一化沿用 [small 权重的官方 processor 配置](https://huggingface.co/facebook/dinov2-small/blob/main/preprocessor_config.json)。默认 `facebook/dinov2-small`，输出 384 维向量，本机已有缓存。
- **本项目的处理策略**：先将透明背景合成到官方图像均值颜色上，再补成正方形并留足中心裁剪边距，避免长条单位被默认中心裁剪切掉两端。正式查询图片也应通过同一组件预处理。

这里的 type 是单位表提供的标签，DINOv2 负责视觉编码。向量相似不保证能区分外观相近的 type，后续匹配阈值需要在实际素材上验证。

## Python 接口

- `load_references(reference_dir, image_cache=None)` 返回根目录、PIL RGBA 切图、实例样本清单和跳过原因。
- `DinoV2Extractor.encode(images, batch_size=8)` 编码图像。默认使用本地缓存的模型权重。
- `rank_candidates(unit_ids, reference_features, candidate_features)` 提供余弦矩阵、候选排序、分差与首选竞争诊断。[matching.py](matching.py)
