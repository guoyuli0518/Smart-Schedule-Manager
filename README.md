# Smart Schedule Manager

这是一个基于 Playwright 和 Gemini 的智能课表管理与任务规划工具。它可以自动解析课表截图，并根据你的课程安排和待办事项，智能规划每周的时间表。

## 功能特点

- **自动解析课表**：通过 Gemini Vision 自动从课表截图中提取课程信息。
- **智能任务调度**：结合课表和个人待办事项，自动生成最优的时间规划。
- **本地 Web 界面**：简洁直观的响应式 Web 界面。
- **浏览器自动化**：使用 Playwright 驱动浏览器与 Gemini 进行交互。

## 快速开始

### 1. 安装依赖

确保你已经安装了 Python 3.10+。

```bash
pip install -r requirements.txt
playwright install chrome
```

### 2. 配置

1.  将 `data/config.example.json` 复制并重命名为 `data/config.json`。
2.  在 `data/config.json` 中配置你的 Gemini Gem URL。
    - 你需要创建两个 Gem：一个用于**课表解析**，一个用于**任务调度**。
    - 在 Web 界面启动后，你也可以在“设置”中修改这些配置。

### 3. 运行程序

运行 `main_app.py` 启动应用程序：

```bash
python main_app.py
```

程序会自动启动一个本地服务器（端口 8000）并打开一个应用窗口。

## 注意事项

- 第一次运行会创建一个新的浏览器 Profile（存储在 `user_data` 目录）。你需要在该浏览器中登录一次 Google 账号以使用 Gemini。
- 请确保你的网络环境可以正常访问 Gemini。

## 声明

本项目仅供学习和研究使用。
