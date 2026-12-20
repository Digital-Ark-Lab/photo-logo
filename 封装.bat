@echo off
:: 使用 ANSI 编码保存此文件，防止中文乱码

set APP_NAME=相机水印工具
set MAIN_FILE=main.py
set ICON_ICO=logo1.ico
set ICON_PNG=logo.png

echo 正在开始封装 [%APP_NAME%] ...

python -m PyInstaller --noconfirm --onefile --windowed ^
    --add-data "%ICON_PNG%;." ^
    --add-data "logos;logos" ^
    --icon="%ICON_ICO%" ^
    --name "%APP_NAME%" ^
    "%MAIN_FILE%"

echo 打包完成！
pause