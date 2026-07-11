# 文件助手

Windows 本地文件收藏、备注与快速打开工具，包含桌面主界面和常驻浮窗。

## 启动

- 双击 `启动文件助手桌面版.bat`：启动桌面主界面和浮窗。
- 双击 `启动好看浮窗.bat`：只启动浮窗。
- 双击 `启动文件助手Web版.bat`：只启动本地 Web 服务。

## 环境

- Python 3.10+
- `pywebview`
- `Pillow`

```powershell
python -m pip install pywebview pillow
```

收藏路径、备注内容、窗口位置和 WebView 缓存属于本机运行数据，已通过 `.gitignore` 排除，不会上传到远端。
