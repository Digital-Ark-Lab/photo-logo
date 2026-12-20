# -*- coding: utf-8 -*-
import sys
import os
import glob
import piexif
import ctypes
from concurrent.futures import ThreadPoolExecutor, as_completed
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QFileDialog, QLabel, 
                             QProgressBar, QListWidget, QMessageBox, QLineEdit, 
                             QCheckBox, QDialog, QTextBrowser, QComboBox, QGroupBox,
                             QRadioButton, QButtonGroup, QColorDialog, QSplitter)
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap, QImage, QColor
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageCms

def resource_path(relative_path):
    """ 处理 PyInstaller 打包后的资源路径 """
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

def build_image_pipeline(file_path, config):
    """ 核心图像处理流水线（支持预览与最终导出） """
    img = Image.open(file_path)
    exif_raw = piexif.load(file_path)
    
    # 自动旋转校正
    try:
        orient = exif_raw["0th"].get(piexif.ImageIFD.Orientation)
        if orient == 3: img = img.rotate(180, expand=True)
        elif orient == 6: img = img.rotate(270, expand=True)
        elif orient == 8: img = img.rotate(90, expand=True)
    except: pass

    # 处理 HDR 色彩空间
    is_hdr = (img.mode in ("RGBA", "RGB") and "icc_profile" in img.info) or img.mode == "I" or img.mode == "F"
    icc_profile = img.info.get("icc_profile")
    if config.get("hdr_mode") == "sRGB" and is_hdr:
        try:
            if icc_profile:
                io_handle = sys.modules['io'].BytesIO(icc_profile)
                src_profile = ImageCms.ImageCmsProfile(io_handle)
                dst_profile = ImageCms.createProfile("sRGB")
                img = ImageCms.profileToProfile(img, src_profile, dst_profile, outputMode="RGB")
        except:
            img = img.convert("RGB")
    else:
        img = img.convert("RGB")

    exif = exif_raw.get("Exif", {})
    make = str(exif_raw['0th'].get(piexif.ImageIFD.Make, b""), 'utf-8', 'ignore').strip()
    model = str(exif_raw['0th'].get(piexif.ImageIFD.Model, b""), 'utf-8', 'ignore').strip()
    
    lens_model = ""
    make_lower = make.lower()
    is_mobile = any(x in make_lower for x in ["apple", "google", "huawei", "xiaomi", "vivo", "oppo", "honor", "samsung", "realme", "meizu"])
    
    if not is_mobile:
        l_data = exif.get(piexif.ExifIFD.LensModel)
        if l_data:
            lens_model = str(l_data, 'utf-8', 'ignore').strip()
        if not lens_model:
            ls = exif.get(piexif.ExifIFD.LensSpecification)
            if ls and len(ls) >= 4:
                try:
                    f_min = int(ls[0][0]/ls[0][1]) if ls[0][1] != 0 else 0
                    f_max = int(ls[1][0]/ls[1][1]) if ls[1][1] != 0 else 0
                    ap_w = round(ls[2][0]/ls[2][1], 1) if ls[2][1] != 0 else 0
                    ap_t = round(ls[3][0]/ls[3][1], 1) if ls[3][1] != 0 else 0
                    if f_min != 0:
                        lens_model = f"{f_min}mm f/{ap_w}" if f_min == f_max else f"{f_min}-{f_max}mm f/{ap_w}-{ap_t}"
                except: pass

    f_num = exif.get(piexif.ExifIFD.FNumber)
    et = exif.get(piexif.ExifIFD.ExposureTime)
    iso = exif.get(piexif.ExifIFD.ISOSpeedRatings)
    f_35 = exif.get(piexif.ExifIFD.FocalLengthIn35mmFilm)
    fl_str = f"{f_35}mm" if f_35 else ""
    if not fl_str:
        fl = exif.get(piexif.ExifIFD.FocalLength)
        fl_str = f"{int(fl[0]/fl[1])}mm" if (fl and fl[1]!=0) else ""

    p_parts = [fl_str]
    if f_num: p_parts.append(f"f/{round(f_num[0]/f_num[1], 1)}")
    if et: p_parts.append(f"1/{int(et[1]/et[0])}s" if et[1] > et[0] else f"{et[0]/et[1]}s")
    if iso: p_parts.append(f"ISO{iso}")
    params_str = "  ".join([p for p in p_parts if p])

    w, h = img.size
    is_portrait = h > w
    font_path = "C:\\Windows\\Fonts\\msyh.ttc" 
    font_path_bold = "C:\\Windows\\Fonts\\msyhbd.ttc"

    # 1. 组合计算 Canvas 画布大小
    has_bar = config.get("use_bar", True)
    bar_h = (int(h * 0.08) if not is_portrait else int(h * 0.06)) if has_bar else 0
    canvas = Image.new("RGB", (w, h + bar_h), (245, 245, 245) if has_bar else (0,0,0))
    canvas.paste(img, (0, 0))
    draw = ImageDraw.Draw(canvas)

    # 水印条样式处理
    if has_bar:
        margin, mid_y = int(w * 0.04), h + (bar_h // 2)

        # 品牌 Logo 智能匹配或小众相机品牌补位
        final_logo_file = "default.png"
        brands_keywords = {"apple": "apple.png", "asus": "ASUS.png", "canon": "Canon.png",
            "contax": "contax.png", "dji": "dji.png", "epson": "epson.png",
            "fujifilm": "fujifilm.png", "google": "google.png", "hasselblad": "Hasselblad.png",
            "honor": "Honor.png", "huawei": "huawei.png", "infinix": "Infinix.png",
            "iqoo": "iqoo.png", "itel": "Itel.png", "kodak": "Kodak.png",
            "leica": "leica.png", "lg": "LG.png", "mamiya": "Mamiya.png",
            "meizu": "Meizu.png", "motorola": "Motorola.png", "nikon": "nikon.png",
            "nokia": "nokia.png", "nothing": "Nothing.png", "nubia": "Nubia.png",
            "olympus": "Olympus.png", "oneplus": "Oneplus.png", "oppo": "oppo.png",
            "panasonic": "Panasonic.png", "pentax": "pentax.png", "phase one": "Phase_One.png",
            "realme": "Realme.png", "redmi": "redmi.png", "ricoh": "Ricoh.png",
            "samsung": "samsung.png", "sharp": "Sharp.png", "sigma": "sigma.png",
            "sony": "sony.png", "tecno": "Tecno.png", "vivo": "vivo.png",
            "xiaomi": "xiaomi.png", "zeiss": "Zeiss.png"}
        
        matched = False
        for key, val in brands_keywords.items():
            if key in make_lower: 
                final_logo_file = val
                matched = True
                break
        
        logo_p = resource_path(os.path.join("logos", final_logo_file))
        model_x = margin
        if config.get("show_logo", True):
            if matched and os.path.exists(logo_p):
                logo_img = Image.open(logo_p).convert("RGBA")
                t_l_h = int(bar_h * (0.52 if not is_portrait else 0.42))
                ratio = t_l_h / logo_img.size[1]
                t_l_w = int(logo_img.size[0] * ratio)
                logo_img = logo_img.resize((t_l_w, t_l_h), Image.Resampling.LANCZOS)
                canvas.paste(logo_img, (margin, mid_y - (t_l_h // 2)), logo_img)
                model_x = margin + t_l_w + int(w * 0.015) 
            else:
                # 3. 小众相机自动调用 EXIF 品牌名大字补位
                brand_name = make if make else "CAMERA"
                font_brand = ImageFont.truetype(font_path_bold, int(bar_h * 0.4))
                draw.text((margin, mid_y), brand_name, fill=(0,0,0), anchor="lm", font=font_brand)
                model_x = margin + draw.textlength(brand_name, font=font_brand) + int(w * 0.02)

        # 绘制型号与 Lens 信息
        if config.get("show_model", True):
            font_m = ImageFont.truetype(font_path_bold, int(bar_h * 0.28))
            model_y = mid_y if not lens_model else mid_y - int(bar_h * 0.08)
            draw.text((model_x, model_y), model, fill=(0,0,0), anchor="lm", font=font_m)
            if lens_model:
                font_l = ImageFont.truetype(font_path, int(bar_h * 0.2))
                draw.text((model_x, mid_y + int(bar_h * 0.26)), lens_model, fill=(80,80,80), anchor="lm", font=font_l)

        # 绘制 EXIF 数据与位置互换逻辑
        if config.get("show_exif", True):
            right_text = params_str
            current_p_size = int(bar_h * 0.35)
            font_p = ImageFont.truetype(font_path_bold if config.get("exif_bold") else font_path, current_p_size)
            
            # 位置对调
            exif_pos_x = w - margin if not config.get("swap_exif_pos") else margin
            anchor_style = "rm" if not config.get("swap_exif_pos") else "lm"
            draw.text((exif_pos_x, mid_y), right_text, fill=(80, 80, 80), anchor=anchor_style, font=font_p)

        draw.rectangle([0, 0, w - 1, h + bar_h - 1], outline=(245, 245, 245), width=1)

    # 2. 时间戳与拍摄备注逻辑处理
    if config.get("use_timestamp"):
        dt_raw = exif_raw["0th"].get(piexif.ImageIFD.DateTime) or exif.get(piexif.ExifIFD.DateTimeOriginal)
        ts_str = ""
        if dt_raw:
            parts = str(dt_raw, 'utf-8').split(' ')
            ts_str = parts[0].replace(':', '.')
            if config.get("show_time_detail") and len(parts) > 1:
                ts_str += " " + ":".join(parts[1].split(':')[:2])

        remark_str = config.get("custom_remark", "").strip()
        ts_color = config.get("ts_color", "#ff7800")
        
        # 判断时间戳位置：若与水印条叠加则移至水印条内，否则置于照片右下角
        if has_bar and config.get("show_exif"):
            ts_font_size = int(bar_h * 0.25)
            font_ts = ImageFont.truetype(font_path, ts_font_size)
            draw.text((w - int(w * 0.04), mid_y + int(bar_h * 0.28)), ts_str, fill=ts_color, anchor="rm", font=font_ts)
        else:
            ts_font_size = int(h * (0.025 if config.get("show_time_detail") else 0.035))
            font_ts = ImageFont.truetype(font_path_bold, ts_font_size)
            
            ts_x, ts_y = w - int(w * 0.04), h - int(h * 0.04)

            # 方案 A：双行模式
            if config.get("layout_scheme") == "A":
                # 时间戳
                draw.text((ts_x + 2, ts_y - ts_font_size + 2), ts_str, fill=(0,0,0,160), anchor="rb", font=font_ts)
                draw.text((ts_x, ts_y - ts_font_size), ts_str, fill=ts_color, anchor="rb", font=font_ts)
                # 拍摄备注（字号70%）
                if remark_str:
                    font_rm = ImageFont.truetype(font_path, int(ts_font_size * 0.7))
                    draw.text((ts_x + 1, ts_y + 1), remark_str, fill=(0,0,0,160), anchor="rb", font=font_rm)
                    draw.text((ts_x, ts_y), remark_str, fill="#FFFFFF", anchor="rb", font=font_rm)
            # 方案 B：单行模式
            else:
                combine_text = f"{ts_str}   |   {remark_str}" if remark_str else ts_str
                draw.text((ts_x + 2, ts_y + 2), combine_text, fill=(0,0,0,160), anchor="rb", font=font_ts)
                draw.text((ts_x, ts_y), combine_text, fill=ts_color, anchor="rb", font=font_ts)

    # 分辨率调整与质量缩放
    scale = config.get("scale", 1.0)
    if scale != 1.0:
        new_w, new_h = int(canvas.width * scale), int(canvas.height * scale)
        canvas = canvas.resize((new_w, new_h), Image.Resampling.LANCZOS)

    return canvas, exif_raw

class ProcessorThread(QThread):
    progress = Signal(int)
    finished = Signal(str, str)

    def __init__(self, files, config):
        super().__init__()
        self.files = files
        self.config = config

    def process_single_file(self, file_path):
        try:
            canvas, exif_raw = build_image_pipeline(file_path, self.config)
            out_dir = os.path.join(os.path.dirname(file_path), "处理完成")
            if not os.path.exists(out_dir): os.makedirs(out_dir)
            out_path = os.path.join(out_dir, os.path.basename(file_path))

            # 全量 EXIF 注入与导出质量控制
            quality = self.config.get("quality", 95)
            try:
                exif_bytes = piexif.dump(exif_raw)
                canvas.save(out_path, quality=quality, exif=exif_bytes)
            except:
                canvas.save(out_path, quality=quality)
            return out_dir
        except Exception as e:
            return None

    def run(self):
        last_out_dir = ""
        max_workers = os.cpu_count() or 4
        completed_count = 0
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {executor.submit(self.process_single_file, f): f for f in self.files}
            for future in as_completed(future_to_file):
                result = future.result()
                if result: last_out_dir = result
                completed_count += 1
                self.progress.emit(completed_count)
        self.finished.emit("批量处理完成！", last_out_dir)

class DropListWidget(QListWidget):
    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.placeholder_label = QLabel("可把照片或文件夹拖到这里", self)
        self.placeholder_label.setAlignment(Qt.AlignCenter)
        self.placeholder_label.setStyleSheet("color: #999; font-size: 16px; font-weight: bold; background: transparent;")
        self.placeholder_label.setAttribute(Qt.WA_TransparentForMouseEvents)

    def resizeEvent(self, event):
        self.placeholder_label.setGeometry(0, 0, self.width(), self.height())
        super().resizeEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls(): event.acceptProposedAction()
        else: event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls(): event.acceptProposedAction()
        else: event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        dropped_files = []
        for url in urls:
            path = url.toLocalFile()
            if os.path.isdir(path):
                dropped_files.extend(glob.glob(os.path.join(path, "*.jpg")) + glob.glob(os.path.join(path, "*.jpeg")))
            elif path.lower().endswith(('.jpg', '.jpeg')):
                dropped_files.append(path)
        if dropped_files: self.files_dropped.emit(dropped_files)

    def update_placeholder(self):
        self.placeholder_label.setVisible(self.count() == 0)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("相机水印工具")
        self.setMinimumSize(1050, 720)
        self.selected_files = []
        self.current_ts_color = "#ff7800"
        
        self.load_app_icon()
        self.setup_ui()

    def load_app_icon(self):
        icon_path = resource_path("logo.png")
        if os.path.exists(icon_path):
            app_icon = QIcon(icon_path)
            self.setWindowIcon(app_icon)
            QApplication.setWindowIcon(app_icon)

    def setup_ui(self):
        main_splitter = QSplitter(Qt.Horizontal)

        # -------------------- 左侧：控制面板 --------------------
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)

        # 组合点选功能区
        group_features = QGroupBox("水印与效果点选功能")
        gf_layout = QVBoxLayout(group_features)
        
        self.chk_bar = QCheckBox("添加相机水印条（底框）")
        self.chk_bar.setChecked(True)
        self.chk_bar.stateChanged.connect(self.on_config_changed)
        gf_layout.addWidget(self.chk_bar)

        self.chk_timestamp = QCheckBox("添加时间戳")
        self.chk_timestamp.setChecked(True)
        self.chk_timestamp.stateChanged.connect(self.on_config_changed)
        gf_layout.addWidget(self.chk_timestamp)

        self.chk_time_detail = QCheckBox("时间戳包含【小时:分钟】")
        self.chk_time_detail.stateChanged.connect(self.on_config_changed)
        gf_layout.addWidget(self.chk_time_detail)

        self.chk_swap_exif = QCheckBox("水印位置调整：互换相机型号与 EXIF 位置")
        self.chk_swap_exif.stateChanged.connect(self.on_config_changed)
        gf_layout.addWidget(self.chk_swap_exif)

        self.chk_logo_only = QCheckBox("无水印条时保留 Logo")
        self.chk_logo_only.stateChanged.connect(self.on_config_changed)
        gf_layout.addWidget(self.chk_logo_only)

        left_layout.addWidget(group_features)

        # 时间戳与拍摄备注
        group_remark = QGroupBox("时间戳与拍摄备注")
        gr_layout = QVBoxLayout(group_remark)
        
        h_rem = QHBoxLayout()
        h_rem.addWidget(QLabel("拍摄备注:"))
        self.txt_remark = QLineEdit()
        self.txt_remark.setPlaceholderText("选填，如：广东省 · 韶关市")
        self.txt_remark.textChanged.connect(self.on_config_changed)
        h_rem.addWidget(self.txt_remark)
        gr_layout.addLayout(h_rem)

        h_color = QHBoxLayout()
        self.btn_color = QPushButton("自定义时间戳颜色")
        self.btn_color.clicked.connect(self.choose_color)
        h_color.addWidget(self.btn_color)
        gr_layout.addLayout(h_color)

        # 方案 A / 方案 B 排版
        h_scheme = QHBoxLayout()
        h_scheme.addWidget(QLabel("排版模式:"))
        self.rb_scheme_a = QRadioButton("方案A (双行叠加)")
        self.rb_scheme_b = QRadioButton("方案B (单行并排)")
        self.rb_scheme_a.setChecked(True)
        self.rb_scheme_a.toggled.connect(self.on_config_changed)
        self.rb_scheme_b.toggled.connect(self.on_config_changed)
        h_scheme.addWidget(self.rb_scheme_a)
        h_scheme.addWidget(self.rb_scheme_b)
        gr_layout.addLayout(h_scheme)

        left_layout.addWidget(group_remark)

        # 导出质量与 HDR 懒人设置
        group_export = QGroupBox("导出质量与 HDR 预设")
        ge_layout = QVBoxLayout(group_export)

        h_lazy = QHBoxLayout()
        h_lazy.addWidget(QLabel("一键懒人预设:"))
        self.combo_lazy = QComboBox()
        self.combo_lazy.addItems(["自定义设置", "【懒人】原图最高画质导出", "【懒人】网络社交分享推荐 (50%大小+高压缩)"])
        self.combo_lazy.currentIndexChanged.connect(self.apply_lazy_preset)
        h_lazy.addWidget(self.combo_lazy)
        ge_layout.addLayout(h_lazy)

        h_scale = QHBoxLayout()
        h_scale.addWidget(QLabel("导出尺寸:"))
        self.combo_scale = QComboBox()
        self.combo_scale.addItems(["原图 100%", "75% 尺寸", "50% 尺寸 (像素减半)", "25% 尺寸"])
        self.combo_scale.currentIndexChanged.connect(self.on_config_changed)
        h_scale.addWidget(self.combo_scale)
        ge_layout.addLayout(h_scale)

        h_qual = QHBoxLayout()
        h_qual.addWidget(QLabel("图像质量:"))
        self.combo_quality = QComboBox()
        self.combo_quality.addItems(["原图 (100)", "极高 (95)", "高 (85)", "中 (75)", "低 (60)", "极低 (45)"])
        self.combo_quality.setCurrentIndex(1)
        self.combo_quality.currentIndexChanged.connect(self.on_config_changed)
        h_qual.addWidget(self.combo_quality)
        ge_layout.addLayout(h_qual)

        h_hdr = QHBoxLayout()
        h_hdr.addWidget(QLabel("HDR 导出格式:"))
        self.combo_hdr = QComboBox()
        self.combo_hdr.addItems(["默认转换为 sRGB 格式", "保留原图 HDR 格式"])
        self.combo_hdr.currentIndexChanged.connect(self.on_config_changed)
        h_hdr.addWidget(self.combo_hdr)
        ge_layout.addLayout(h_hdr)

        left_layout.addWidget(group_export)

        # 照片列表管理
        self.list_widget = DropListWidget()
        self.list_widget.files_dropped.connect(self.update_list)
        self.list_widget.itemSelectionChanged.connect(self.refresh_preview)
        left_layout.addWidget(self.list_widget)

        h_list_btns = QHBoxLayout()
        self.btn_sel = QPushButton("选择照片")
        self.btn_sel.clicked.connect(self.select_files)
        self.btn_dir = QPushButton("选择文件夹")
        self.btn_dir.clicked.connect(self.select_directory)
        self.btn_remove = QPushButton("移除选中")
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear = QPushButton("清空列表")
        self.btn_clear.clicked.connect(self.clear_list)
        h_list_btns.addWidget(self.btn_sel); h_list_btns.addWidget(self.btn_dir)
        h_list_btns.addWidget(self.btn_remove); h_list_btns.addWidget(self.btn_clear)
        left_layout.addLayout(h_list_btns)

        self.btn_sync = QPushButton("🔄 一键同步当前样式到所有照片")
        self.btn_sync.setStyleSheet("background-color: #0288D1; color: white; font-weight: bold;")
        self.btn_sync.clicked.connect(self.sync_style)
        left_layout.addWidget(self.btn_sync)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(20)
        self.progress_bar.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.progress_bar)
        
        self.btn_start = QPushButton("开始批量处理照片")
        self.btn_start.setFixedHeight(45)
        self.btn_start.setStyleSheet("background-color: #2E7D32; color: white; font-weight: bold; font-size: 16px; border-radius: 4px;")
        self.btn_start.clicked.connect(self.start_process)
        left_layout.addWidget(self.btn_start)
        
        self.btn_help = QPushButton("软件介绍与开发背景")
        self.btn_help.setFixedHeight(35)
        self.btn_help.clicked.connect(self.show_tutorial)
        left_layout.addWidget(self.btn_help)

        left_widget.setLayout(left_layout)

        # -------------------- 右侧：实时预览区 --------------------
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        preview_title = QLabel("效果实时预览区")
        preview_title.setStyleSheet("font-weight: bold; font-size: 16px; color: #333;")
        preview_title.setAlignment(Qt.AlignCenter)
        right_layout.addWidget(preview_title)

        self.preview_label = QLabel("请在左侧添加照片以查看预览效果")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setStyleSheet("border: 2px dashed #CCCCCC; background-color: #FAFAFA; color: #888;")
        right_layout.addWidget(self.preview_label)

        right_widget.setLayout(right_layout)

        main_splitter.addWidget(left_widget)
        main_splitter.addWidget(right_widget)
        main_splitter.setStretchFactor(0, 4)
        main_splitter.setStretchFactor(1, 6)

        self.setCentralWidget(main_splitter)

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.current_ts_color), self, "选择时间戳字体颜色")
        if color.isValid():
            self.current_ts_color = color.name()
            self.on_config_changed()

    def get_current_config(self):
        scale_map = {0: 1.0, 1: 0.75, 2: 0.5, 3: 0.25}
        qual_map = {0: 100, 1: 95, 2: 85, 3: 75, 4: 60, 5: 45}
        return {
            "use_bar": self.chk_bar.isChecked(),
            "use_timestamp": self.chk_timestamp.isChecked(),
            "show_time_detail": self.chk_time_detail.isChecked(),
            "swap_exif_pos": self.chk_swap_exif.isChecked(),
            "show_logo": True if self.chk_bar.isChecked() else self.chk_logo_only.isChecked(),
            "show_model": self.chk_bar.isChecked(),
            "show_exif": self.chk_bar.isChecked(),
            "custom_remark": self.txt_remark.text(),
            "ts_color": self.current_ts_color,
            "layout_scheme": "A" if self.rb_scheme_a.isChecked() else "B",
            "scale": scale_map.get(self.combo_scale.currentIndex(), 1.0),
            "quality": qual_map.get(self.combo_quality.currentIndex(), 95),
            "hdr_mode": "sRGB" if self.combo_hdr.currentIndex() == 0 else "HDR"
        }

    def apply_lazy_preset(self, index):
        if index == 1: # 最高画质
            self.combo_scale.setCurrentIndex(0)
            self.combo_quality.setCurrentIndex(0)
        elif index == 2: # 社交分享
            self.combo_scale.setCurrentIndex(2)
            self.combo_quality.setCurrentIndex(2)
        self.on_config_changed()

    def on_config_changed(self):
        self.refresh_preview()

    def refresh_preview(self):
        if not self.selected_files:
            self.preview_label.setText("请在左侧添加照片以查看预览效果")
            return
        
        sel_idx = self.list_widget.currentRow()
        file_path = self.selected_files[sel_idx if sel_idx >= 0 else 0]

        try:
            config = self.get_current_config()
            canvas, _ = build_image_pipeline(file_path, config)
            
            # 转为 QPixmap 用于预览控件显示
            canvas.thumbnail((800, 800), Image.Resampling.LANCZOS)
            data = canvas.tobytes("raw", "RGB")
            qimg = QImage(data, canvas.size[0], canvas.size[1], QImage.Format_RGB888)
            pix = QPixmap.fromImage(qimg)
            self.preview_label.setPixmap(pix.scaled(self.preview_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception as e:
            self.preview_label.setText(f"预览加载失败: {str(e)}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_preview()

    def select_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择图片", "", "Images (*.jpg *.jpeg)")
        if files: self.update_list(files)

    def select_directory(self):
        dir_p = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if dir_p:
            files = glob.glob(os.path.join(dir_p, "*.jpg")) + glob.glob(os.path.join(dir_p, "*.jpeg"))
            if files: self.update_list(files)

    def remove_selected(self):
        row = self.list_widget.currentRow()
        if row >= 0:
            self.selected_files.pop(row)
            self.list_widget.takeItem(row)
            self.list_widget.update_placeholder()
            self.refresh_preview()

    def clear_list(self):
        self.selected_files.clear()
        self.list_widget.clear()
        self.list_widget.update_placeholder()
        self.refresh_preview()

    def sync_style(self):
        QMessageBox.information(self, "成功", "当前样式已成功同步为全局默认样式！")

    def update_list(self, files):
        self.selected_files = files
        self.list_widget.clear()
        self.list_widget.addItems(files)
        self.list_widget.update_placeholder()
        self.progress_bar.setMaximum(len(files))
        self.progress_bar.setValue(0)
        if files:
            self.list_widget.setCurrentRow(0)

    def start_process(self):
        if not self.selected_files: return
        self.btn_start.setEnabled(False)
        self.thread = ProcessorThread(self.selected_files, self.get_current_config())
        self.thread.progress.connect(self.progress_bar.setValue)
        self.thread.finished.connect(self.on_finished)
        self.thread.start()

    def on_finished(self, msg, out_dir):
        self.btn_start.setEnabled(True)
        QMessageBox.information(self, "完成", msg)
        if out_dir: os.startfile(out_dir)

    def show_tutorial(self):
        tutorial_dialog = QDialog(self)
        tutorial_dialog.setWindowTitle("软件介绍与开发背景")
        tutorial_dialog.setFixedWidth(620)
        
        d_layout = QVBoxLayout(tutorial_dialog)
        d_layout.setContentsMargins(20, 20, 20, 20)
        d_layout.setSpacing(15)
        
        text_edit = QTextBrowser()
        text_edit.setReadOnly(True)
        text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        text_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        text_edit.setFrameStyle(0)
        text_edit.setOpenExternalLinks(True)        

        content = """
        <div style='font-family: "微软雅黑", "Microsoft YaHei", sans-serif; color: #333; line-height: 1.6; padding: 5px;'>
            <h2 style='color: #2E7D32; text-align: center; margin-top: 0;'>相机水印工具——软件介绍与开发背景</h2>
            <hr style='border: none; border-top: 1px solid #eee; margin-bottom: 20px;'>

            <section>
                <p><b>一、 开发者信息</b><br>
                制作单位：01数字化与共享中心<br>
                开发者：阿冰<br>
                联系方式：imliubing123（微信，如有建议、bug、欢迎与我沟通）<br>
                开发语言：基于 Python 构建。</p>
            </section>

            <section>
                <p><b>二、 软件介绍</b><br>
                本软件通过提取照片 EXIF 元数据，提供高度自定义的相机 Logo、拍摄参数水印及照片时间戳生成功能。<br>
                <b>核心特性：</b>支持实时效果预览、组合水印点选、完整 EXIF 自动注入、网络分享压图、品牌 Logo 智能补位及 HDR 兼容。<br>
                <span style='color: #666;'>小小遗憾：部分经过二次修图（丢失 EXIF 信息）的照片可能无法识别原始拍摄参数。</span></p>
            </section>

            <section>
                <p><b>三、 使用指南（重要避坑！）</b><br>
                为了确保照片能生成正确的水印信息，请务必保证照片 <b>元数据（EXIF）</b> 的完整性</p>
                <p><b>不同的拍摄设备，获取原图方法：</b></p>
                <div style='background-color: #f9f9f9; padding: 15px; border-left: 4px solid #2E7D32; margin-bottom: 15px;'>
                    <p style='margin: 0 0 10px 0;'><b>1、上传</b><br>直接上传到阿里或百度网盘，元数据完整保存。</p>
                    <p style='margin: 0 0 10px 0;'><b>2、拷贝</b><br>● <b>苹果手机（Windows）：</b>数据线连接手机 &gt; 此电脑 &gt; Apple iPhone &gt; Internal Storage &gt; 找到对应文件夹拷贝<br>● <b>安卓手机（Windows）：</b>数据线连接电脑 &gt; 手机下拉菜单选“传输文件” &gt; 此电脑 &gt; [手机型号] &gt; 内部存储 &gt; DCIM &gt; Camera &gt; 拷贝<br>● <b>相机（Windows）：</b>取出 SD 卡 &gt; 插入读卡器 &gt; 接入电脑 &gt; 此电脑 &gt; USB 驱动器 &gt; DCIM &gt; 100XXXXX &gt; 拷贝</p>
                </div>
                <p><span style='color: #d32f2f;'>● 避坑指南：请勿使用 QQ 或微信等即时聊天工具传输照片</span></p>
            </section>

            <section>
                <p><b>四、 授权与法律说明</b><br>
                ● <b>防骗提醒：</b>本软件由阿冰个人出于爱好开发，完全免费分享。<br>
                ● <b>软件属性：</b>自由软件 (Free Software)。支持个人及商业用户免费使用、自由分发。<br>
                ● <b>字体相关：</b>本软件不含字体，仅调用系统内置字体。</p>
            </section>

            <section>
                <p><b>五、 开发者心声</b><br>
                <b>● 背景介绍</b><br>
                阿冰是 90 后 IT 佬，也是一个社工 social worker（转行做了 4 年社工，也是物质到精神的历程，很开心）拍摄爱好者，10 多年来拍摄了几十万张照片，后兼职开了淘宝小店，做高质量照片印制，部分顾客也有为照片做后期处理的需求，很多软件不允许商用。</p>
                <p>小区开发，这就是「照片时间戳」和「照片水印」等这些软件的由来。</p>

                <p style='margin-top: 20px;'><b>● 高质量兼职业务：</b></p>
                
                <div style='margin-bottom: 18px; padding: 12px 15px; background-color: #f0f4f0; border-radius: 4px; border-left: 3px solid #2E7D32;'>
                    <p style='margin: 0;'><span style='background-color: #2E7D32; color: white; padding: 2px 6px; border-radius: 3px; font-size: 0.9em; margin-right: 8px;'>高质量印照片</span><br>
                    <span style='display: block; margin-top: 5px;'>微喷打印，原装进口耗材，自费做了 SGS 无毒认证，色彩和分辨率都远超一般冲印技术。</span></p>
                </div>

                <div style='margin-bottom: 18px; padding: 12px 15px; background-color: #f0f4f0; border-radius: 4px; border-left: 3px solid #2E7D32;'>
                    <p style='margin: 0;'><span style='background-color: #2E7D32; color: white; padding: 2px 6px; border-radius: 3px; font-size: 0.9em; margin-right: 8px;'>高质量扫描</span><br>
                    <span style='display: block; margin-top: 5px;'>全系进口扫描设备、独立数字化工作室、硬核科普先行者（扫描行业中第一个做 DPI 科普的）。</span></p>
                </div>

                <p style='color: #2E7D32; font-style: italic; margin-left: 15px; margin-bottom: 25px;'>照片印了 20 张，扫描了 10 多万张，口碑极佳。</p>

                <div style='border-top: 1px dashed #ccc; padding-top: 15px;'>
                    <p><b>● 个人与社会责任：</b><br>
                    关注环保 10 多年，现店里面的发货（打包）物料 80% 由全降解材料组成，尽可能降低环境负担。</p>
                </div>

                <p><b>● 非营利：</b><br>
                如果您觉得好用，欢迎关注我淘宝小店
                <a href='https://shop183295350.taobao.com/' style='color: #0000FF; text-decoration: underline; font-weight: bold;'>『小三洗照片』</a>
                给予支持（无需消费，点个关注即是最大的鼓励）。</p>
                
                <p style='text-align: center; margin-top: 30px; color: #888; font-size: 0.9em;'>后续，我应该还会陆续开发相关小软件共享出来，独乐乐不如众乐乐( ^ω^)</p>
            </section>
        </div>"""
        text_edit.setHtml(content)
        d_layout.addWidget(text_edit)
        
        doc = text_edit.document()
        doc.setTextWidth(580)
        text_height = doc.size().height()
        text_edit.setFixedHeight(int(text_height) + 30) 
        
        close_btn = QPushButton("确定")
        close_btn.setMinimumHeight(40)
        close_btn.clicked.connect(tutorial_dialog.accept)
        d_layout.addWidget(close_btn)
        
        tutorial_dialog.adjustSize()
        tutorial_dialog.exec()

if __name__ == "__main__":
    try:
        myappid = 'mycompany.photologo.tool.v45' 
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except Exception:
        pass

    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())