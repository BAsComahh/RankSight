# 战场边界检测

Qt 的首帧标定和 B08 使用 `table.detect_table(image, config=DEFAULT_CONFIG)`。LSD 几何流程由 `pipeline.compute_boundary` 提供；首帧结果由操作者确认，失败时可手动输入四角。托盘模块复用 LSD、短线合并与交点计算，按同帧 mask 和已知尺寸拟合局部矩形。[托盘拟合](tray/README.md)

2026-12-09 退役独立桌角、LSD 诊断、Canny 和托盘图像工具。

## 配置

编辑 [config.toml](config.toml)，修改后重新启动。每项均有中文注释，`true` 开启、`false` 关闭。

```toml
[steps]
detection = true          # LSD 检测；关闭后没有候选线段
merge = true              # 短边拟合
length_filter = true      # 拟合完成后，再筛掉短候选线
search_region = true      # 限制各侧最长边的候选区域

[merge_checks]
source_length = false     # 允许短线段先参与拟合

[geometry]
min_line_length_pct = 39.0625
merge_min_length_pct = 3.90625
merge_distance_pct = 1.171875
merge_gap_pct = 9.765625
connection_distance_pct = 3.90625

[border_selection]
region_pct = 30.0         # 各侧靠边 30%；50 为各自半边
```

组件参数由 `config.BoundaryParameters` 定义，配置文件中的 `steps` 和 `merge_checks` 控制流程。

## 流程与开关

0. 原图。
1. 灰度与可选高斯模糊。
2. 原始 LSD 线段。
3. 检查允许参与拟合的源线段：可选长度门槛与横／竖方向。
4. 共线短边拟合，默认重复到没有新合并。每次重新核对全部原始证据，原始线段也保留在候选池。
5. 最终长度筛选，默认开启。
6. 横／竖方向筛选。
7. 遍历全部候选，在上下左右各自区域中直接选最长线段；等长时选更靠近画面边界的一条。候选线段中点按配置限于各侧靠边的 30% 区域，不再进行内收组合搜索，也不以闭合作为选边停止条件。
8. 严格闭合检查：四个相邻接点均连接，每边使用不同端点，形成非退化凸四边形。
9. 延长线补全：只要最后选出了四条边，就延长相邻边求四角，不要求已有接点。相邻边平行、退化或交点无法形成凸四边形时失败。结果记录推算角点和严格闭合状态。

某侧没有合格候选时返回缺边结果，不会跨区域找边。补全只检查几何条件，仍可能产生狭长或位置不正确的框，需人工观察。

在 `[steps]` 中设置对应步骤为 `false`。关闭上游时，依赖其结果的后续步骤会跳过。关闭闭合检查时仍可用最后四边延长求交，所有角会标记为推算角。

区域限制按线段中点判断。关闭 `search_region` 后，横线仍按中点分到上／下半边，竖线分到左／右半边。

`[merge_checks]` 可分别开关 `source_length`、`axis`、`angle`、`distance`、`gap` 和 `coverage`。源方向约束和最终方向筛选分别控制。

## 参数

几何长度统一为**图像短边百分比**：`5` 表示 5%，不是 0.05 或 5 px。入口用 `percent / 100 × min(height, width)` 换算一次，底层算法和输出角点仍使用原图坐标。横竖共用同一长度尺度，不改变欧氏角度。长度默认值从 TOML 的 `[geometry]` 读取；下表对应当前配置，在 `table4.png` 的短边 512 px 上保留此前调参的像素门槛。

角度仍为度、覆盖率仍为 `[0,1]`，模糊核仍为栅格参数。归一化不保证不同分辨率下 LSD 生成完全相同的线段。

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `blur_size` | 5 | 正奇数；1 关闭模糊 |
| `refine` | std | LSD 内部细化：none／std／adv |
| `merge_min_length_pct` | 3.90625 | 源线段长度百分比；512 px 短边时为 20 px，默认不启用 |
| `merge_angle` | 6 | 原始线段之间的合并方向差容差 |
| `merge_distance_pct` | 1.171875 | 到拟合直线的最大偏离百分比；512 px 时为 6 px |
| `merge_gap_pct` | 9.765625 | 沿拟合线方向的最大空隙百分比，允许 0；512 px 时为 50 px |
| `merge_min_coverage` | 0.5 | 原始观测对拟合跨度的最小覆盖率，重叠部分只算一次 |
| `min_line_length_pct` | 39.0625 | 进入选边前的最短长度百分比；512 px 时为 200 px |
| `angle_tolerance` | 15 | 横／竖方向容差 |
| `connection_distance_pct` | 3.90625 | 端点与交点连接容差百分比；512 px 时为 20 px |
| `border_region_pct` | 30 | 各侧靠边候选区域百分比，范围 (0, 50]；上下按图高、左右按图宽 |

例如 `merge_gap_pct = 5` 表示短边 512 px 时容许 25.6 px 的间隙，短边 1024 px 时容许 51.2 px。

## 输出与接口

`detect_table` 返回带 TL／TR／BR／BL 标签的原图像素四角及四条边，同时报告推算角点和是否需要手动校正。`compute_boundary` 保留原始线段、合并诊断、选边、闭合与补全几何数据。图像由共享 [image_io](../image_io/README.md) 读取。
