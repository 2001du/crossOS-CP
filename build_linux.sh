#!/bin/bash
# CrossOS Copy - Linux 打包脚本

echo "正在安装依赖..."
pip install pyperclip pyautogui pyinstaller

echo "正在打包..."
pyinstaller --onefile \
    --name CrossOS \
    --distpath dist \
    --workpath build \
    --specpath . \
    --hidden-import=tkinter \
    --hidden-import=tkinter.scrolledtext \
    --hidden-import=tkinter.font \
    --hidden-import=pyperclip \
    --hidden-import=pyautogui \
    --collect-all=tkinter \
    --collect-all=pyperclip \
    client.py

echo "正在清理临时文件..."
rm -rf build CrossOS.spec

echo "打包完成！"
echo "可执行文件位置: dist/CrossOS"
