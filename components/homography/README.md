# Homography 组件

`components/homography` 使用 TL、TR、BR、BL 四角，把桌面映射到俯视矩形，并提供坐标的正反转换。支持带 TL/TR/BR/BL 键的角点字典，也支持按上述顺序排列的 `(4, 2)` 数组；不会自动交换角点顺序。

```python
from components.homography import warp_table, transform_points

image = "inputs/table4.png"
corners = [[116, 128], [616, 130], [627, 365], [104, 364]]  # TL, TR, BR, BL
calibration = warp_table(image, corners, output_size=(1200, 800))
rectified = calibration["image"]
table_pixels = transform_points([[400, 200], [500, 300]], calibration["matrix"])
original_pixels = transform_points(table_pixels, calibration["inverse_matrix"])
```

输入图像可为路径或 OpenCV 的 uint8 BGR、BGRA、灰度数组。函数调用不保存文件、不打开窗口。点转换支持单个 `[x, y]`、多个点及空点列表，不裁剪到桌面范围内。

## 结构

```text
components/homography/
  __init__.py   对外导出标定与映射接口
  geometry.py   标定矩阵、尺寸估算、坐标转换
  image.py      图像读取与透视拉正
```

组件依赖 OpenCV 和 NumPy，调用者提供角点。独立标定、点选和单位投影工具于 2026-12-09 退役。

## 接口

- `compute_homography(corners, output_size=None, *, board_size=None)`：只计算标定，不处理图像。
- `warp_table(image, corners, output_size=None, *, board_size=None)`：计算标定并拉正图像，结果增加 `image` 字段。
- `transform_points(points, matrix)`：用指定矩阵变换坐标。
- `order_corners(points)`：四个无序点 → TL／TR／BR／BL 字典。先用凸包建立环序，再在四种旋转对应中选择与归一化包围框四角最贴合的一组；保留原始像素精度，不要求角点分布在图像四个象限。重复、共线或非凸四点报错。角名按画面方向推断，接近菱形时仍需人工确认。视频前端的手动桌角使用此接口。

标定结果包含 `matrix`（原图 → 俯视像素）、`inverse_matrix`（反向）、`source_corners`、`target_corners`、`output_size`、`output_size_estimated`，以及可选的实际桌面映射。

目标角点为 `(0,0)`、`(width-1,0)`、`(width-1,height-1)`、`(0,height-1)`。不指定 `output_size` 时，由对边中较长一侧的像素长度估算尺寸；此模式适合预览，不能据此确定真实桌面长宽比。重复／共线、交叉或其他非凸角点会报错。

## 实际桌面坐标

`board_size=(宽, 高)` 使用调用者选定的统一单位；例如 `(72, 48)` 可表示 72 × 48 英寸，也可传厘米尺寸。工具不自动采用固定实际尺寸。

```python
calibration = warp_table(image, corners, board_size=(72, 48))
board_points = transform_points([[400, 200]], calibration["image_to_board"])
image_points = transform_points(board_points, calibration["board_to_image"])
```

提供实际尺寸时，增加 `image_to_board`／`board_to_image` 矩阵，分别映射到实际单位与原图像素；未提供时这两个字段及 `board_size` 为 `None`。实际桌面原点为 TL，x 沿上边向右，y 沿左边向下。

自动输出尺寸会遵循给定的实际宽高比。若同时指定 `output_size` 和 `board_size`，像素尺寸以显式输入为准；选取相同宽高比可避免预览被拉伸。实际单位映射与预览像素映射分别保存。
