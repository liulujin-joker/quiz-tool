# 打包与分发

目标：给别人一个文件夹，双击就能用，不装 Python。

## 一、构建

```powershell
cd quiz-tool
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller quiz-tool.spec --noconfirm --clean
```

产物在 `dist\刷题\`：

```
刷题\
  刷题.exe          ← 双击这个
  _internal\        ← 依赖与前端资源，别删
```

## 二、为什么是「一个文件夹」而不是单文件 exe

单文件每次启动要解压 100MB 到临时目录，首启 3–6 秒，且杀软误报率明显更高。
一个文件夹启动只需 0.5 秒，也方便对方排查。要单文件就改 `quiz-tool.spec`：
把 `EXE(...)` 的 `exclude_binaries=False` 并删掉 `COLLECT`。

## 三、数据落点

打包版把题库放在 **exe 旁边** 的 `data\`：

```
刷题\刷题.exe
刷题\data\quiz.db      ← 题库、外观设置
刷题\data\media\       ← 题目里的图片
刷题\data\fonts\       ← 导入的字体
```

所以整个 `刷题\` 文件夹可以直接复制给别人；卸载就是删文件夹，不留系统残留。
换机器只要带走 `data\` 即可。

## 四、分发

```powershell
Compress-Archive -Path dist\刷题\* -DestinationPath dist\题库刷题-v1.0-win64.zip
```

压缩包内附 `使用说明.txt`（构建脚本会自动写入）。

## 五、签名与杀软

未签名的 exe 首次运行会弹 SmartScreen「未知发布者」，让对方点「更多信息 → 仍要运行」。
要彻底消除需要代码签名证书（约 ¥1000/年），自用分发没必要。

## 六、开发版与打包版的差异

| | 开发版 | 打包版 |
|---|---|---|
| 启动 | `python -m app.desktop` | `刷题.exe` |
| 静态资源 | `app/static` | `_internal/app/static` |
| 数据目录 | 项目根 `data/` | exe 同级 `data/` |
| 端口 | 8766，占用则顺延 | 同左 |
| 日志 | `data/desktop.log` | 同左 |
