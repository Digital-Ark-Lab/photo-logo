# 软件介绍

本软件通过提取照片 EXIF 元数据，用于相机品牌 Logo 及拍摄参数水印的自动生成。
<img width="971" height="713" alt="image" src="https://github.com/user-attachments/assets/d9605579-b00e-4759-9b10-284f15c40b97" />


## 核心特性

- **品牌 Logo 智能匹配**：根据 EXIF 自动匹配并添加对应相机品牌 Logo。
- **自动旋转校正**：根据照片方向信息自动摆正画面。
- **横竖版优化布局**：根据横版/竖版照片自动优化水印排版。
- **多线程高速处理**：支持批量照片快速生成水印。

## 小小遗憾

部分经过二次修图（丢失 EXIF 信息）的照片，可能无法识别原始拍摄参数。

## 使用指南（重要避坑！）

为了确保照片能生成正确的水印信息，请务必保证照片**元数据（EXIF）**的完整性。

## 下载与使用

请点击下方链接前往 Releases 页面下载最新版本软件：

👉 [下载 photo-logo v1.0.0](https://github.com/Digital-Ark-Lab/photo-logo/releases/tag/v1.0.0)
```
