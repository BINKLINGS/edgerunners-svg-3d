# Edgerunners Neon SVG 3D Live Wallpaper

> **Gemini 4 Neon 用 SVG 1:1 还原《赛博朋克：边缘行者》10 层真景深动态壁纸**

一个以纯矢量 **SVG** 为核心、按真实空间深度拆分为 10 个独立图层的《赛博朋克：边缘行者》（*Cyberpunk: Edgerunners*）大卫 & 露西窗前夜景互动场景，并附带 **527 KB（0.51 MB）单文件原生 Windows 动态壁纸宿主程序** `EdgerunnersWallpaper.exe`。

---

## 快速上手

### 1. 直接作为 Windows 动态壁纸运行（推荐，开箱即用）
1. 下载或克隆本仓库，直接双击运行 [`wallpaper/app/EdgerunnersWallpaper.exe`](wallpaper/app/EdgerunnersWallpaper.exe)（单文件 527 KB，无额外 DLL 或 `.NET` 运行时依赖；系统需已安装 Windows 10/11 自带或标准的 Microsoft Edge WebView2 Runtime）。
2. 程序会自动将互动场景嵌入桌面图标层之后，并在系统托盘生成控制图标，支持：
   - 开启 / 关闭壁纸显示（也支持命令行参数 `--toggle`、`--on`、`--off`）
   - 鼠标 3D 景深视差开关 & 景深强度切换：`柔和` / `标准` / `增强`
   - 烟雾飘动与露西发丝微动开关
   - 开机自启动 & 一键重新附着桌面层级
   - 在浏览器中打开完整互动预览版
3. 可选快捷方式：运行 [`wallpaper/install_shortcuts.ps1`](wallpaper/install_shortcuts.ps1) 创建开始菜单快捷方式（含一键开关快捷方式）及开机自启；运行 [`wallpaper/uninstall_shortcuts.ps1`](wallpaper/uninstall_shortcuts.ps1) 可卸载。

### 2. 在浏览器中直接预览
直接用任意现代浏览器打开根目录的 [`index.html`](index.html)（单文件离线可用，无外部 CDN 依赖），即可体验鼠标跟随视差、深度滑块、自动微漂移与实时烟雾/发丝动画；纯矢量画面也可直接打开 [`scene.svg`](scene.svg)。

---

## 核心特性

- **10 层物理锚定真景深结构**：从最远端夜之城天际线（`layer-city-far` / `deepmid` / `mid` / `near`）、玻璃反光层、窗框与抱枕、**完整重绘大卫遮挡部位的露西身体层（`layer-lucy`）**、沙发扶手、前景大卫层到桌上酒瓶前景道具层，随鼠标平滑产生真实视差位移。
- **动态细节**：露西香烟青烟（`lh_smoke_glow` / `lh_smoke_core` / `lh_smoke_branch`）与挑染发丝（`lh_color_lock_*`）随时间和光标微风实时摆动。
- **高精度面部还原**：`face_patches.json` 内置经 `RealESRGAN_x4plus_anime_6B` + 低频色彩锁定 + 亚像素抗锯齿处理的 1:1 坐标对齐面部补丁（无噪点、无锯齿、零色偏）。
- **极致轻量的原生桌面宿主**：[`wallpaper/native/main.cpp`](wallpaper/native/main.cpp) 基于纯 Win32 C++ + 静态链接 WebView2Loader + 内置 zlib inflate 解压（[`wallpaper/native/inflate.h`](wallpaper/native/inflate.h)）将整套资源压缩编入单个 527 KB `.exe`。

---

## 目录结构

```text
.
├── scene.svg                     # 组装完成的 1:1 矢量主场景（1024x576 viewBox）
├── index.html                    # 独立浏览器互动版（含 HUD 控制栏，无外部依赖）
├── parts/                        # 模块化 7 大 SVG 部件源码
│   ├── city_left.svg
│   ├── city_right.svg
│   ├── room_props.svg
│   ├── lucy_body.svg
│   ├── lucy_head.svg
│   ├── david_body.svg
│   └── david_head.svg
├── face_patches.json             # 预生成的无损 WebP 4x 高清面部补丁
├── assemble_master.py            # 将 parts/*.svg + face_patches.json 无损组装为 scene.svg 与 index.html
├── build_face_patches.py         # （可选）从原画重新生成 face_patches.json（需自行提供原图与 ESRGAN 权重）
├── wallpaper/
│   ├── app/EdgerunnersWallpaper.exe  # 单文件原生 Win32 动态壁纸可执行程序（527 KB）
│   ├── native/                   # Win32 C++ 原生宿主源码（main.cpp, inflate.h, resource.rc）
│   ├── wallpaper.html            # 针对桌面的裁剪与超采样视差适配版 HTML
│   ├── build_wallpaper.py        # 生成图标 app.ico、wallpaper.html 与 embedded_assets.h
│   ├── build_native.ps1          # 使用 MSVC + Windows SDK + WebView2 编译单文件 EXE
│   ├── install_shortcuts.ps1     # 创建开始菜单快捷方式与自启动
│   └── uninstall_shortcuts.ps1   # 清理快捷方式与自启动
└── video/                        # 展示视频渲染脚本（HTML5 舞台 + 纯 NumPy 配乐 + CDP/FFmpeg 导出）
    ├── build_stage.py
    ├── gen_audio.py
    └── render_video.mjs
```

---

## 从源码重新构建

### 重新组装 SVG 与浏览器预览页面
只需 Python 3：
```bash
python assemble_master.py
```

### 重新编译原生单文件 EXE（Windows）
前置条件：Python 3、Visual Studio 2022（MSVC x64 C++ 工具链）以及本地 NuGet 缓存中的 `Microsoft.Web.WebView2` 原生 SDK。
```powershell
powershell -ExecutionPolicy Bypass -File .\wallpaper\build_native.ps1
```

---

## 版权与免责声明

本项目为针对动画《赛博朋克：边缘行者》（*Cyberpunk: Edgerunners*，CD PROJEKT RED / Studio Trigger）的粉丝向非商业技术重构练习，仅作学习与技术交流用途；原作角色与视觉版权归原版权方所有。仓库中不包含大体积模型权重、本地历史备份与参考原图。
