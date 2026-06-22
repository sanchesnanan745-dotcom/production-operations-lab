# 生产运作与控制教学实验平台

## Windows 一键启动

最简单的方式是直接双击项目根目录中的：

```text
双击启动教学实验平台.bat
```

首次运行时脚本会自动创建 `.venv` 虚拟环境并安装依赖；安装完成后会自动打开：

```text
http://localhost:8501
```

使用时请保留启动窗口。关闭该窗口后，本地网页服务会停止。

本项目是面向本科《生产运作与控制》课程的本地教学实验系统。系统围绕“USB桌面小风扇”案例，引导学生完成案例概览、需求预测、生产计划、物料需求、产能分析、库存策略、综合决策和实验报告。

项目仅在本地运行，不包含登录、云部署和权限系统。正式业务数据保存在 SQLite 数据库中。

## 环境要求

- Windows 10/11
- Python 3.11 或更高兼容版本
- 推荐使用虚拟环境 `.venv`

主要依赖：

- Streamlit
- SQLite（Python 标准库 `sqlite3`）
- pandas
- numpy
- Plotly
- openpyxl
- pytest

## Windows 安装步骤

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果本机默认 Python 已经满足版本要求，也可以使用：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 启动命令

方式一：使用脚本启动。

```powershell
.\run_app.bat
```

方式二：手动启动。

```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run app.py
```

默认本地地址：

```text
http://localhost:8501
```

如果 Streamlit 同时显示 Local URL、Network URL 或 External URL，请优先使用 Local URL。External URL 可能受校园网、防火墙或 Windows 网络配置影响，不能访问不代表应用启动失败。

## 重置数据库

数据库文件位于：

```text
data/production_operations_lab.db
```

重置会删除所有本地实验方案和正式结果。使用脚本重置：

```powershell
.\reset_database.bat
```

脚本会要求输入 `RESET` 二次确认。删除后再次启动应用会自动初始化数据库和预置案例。

## 数据备份

备份时关闭应用，然后复制以下文件即可：

```text
data/production_operations_lab.db
```

恢复时将备份文件复制回 `data/` 目录并保持文件名不变。

## 运行测试

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest
```

也可以在当前环境中直接运行：

```powershell
py -m pytest
```

## 项目目录说明

```text
app.py                         Streamlit入口和多页面导航
requirements.txt               Python依赖
PROJECT_SPEC.md                项目业务规则说明
README.md                      使用说明
run_app.bat                    Windows启动脚本
reset_database.bat             Windows数据库重置脚本

data/                          SQLite数据库目录
src/
  config.py                    全局配置、模块顺序和依赖关系
  db.py                        SQLite连接和事务上下文
  schema.py                    数据库表结构
  seed.py                      数据库初始化和迁移
  case_data.py                 USB风扇预置案例数据
  repositories/                数据访问仓储
  services/                    业务计算和正式提交逻辑
  ui/                          页面布局、组件和样式
  utils/                       JSON、校验、格式化工具
views/                         Streamlit页面
tests/                         pytest测试
```

## 核心业务流程

1. 创建或选择实验方案；
2. 阅读案例概览；
3. 基于历史需求运行预测方法并提交正式预测；
4. 基于预测制定生产计划；
5. 根据 BOM 展开物料毛需求、损耗需求和净需求；
6. 根据工艺路线和工作中心能力分析产能负荷；
7. 对关键物料计算 EOQ、安全库存、订货点和补货方案；
8. 汇总交付、物料、产能、库存和成本，完成综合决策；
9. 生成实验报告并导出数据。

## 已实现功能

- Streamlit `st.Page` 与 `st.navigation` 多页面导航；
- SQLite幂等初始化、外键开启、事务提交/回滚；
- USB桌面小风扇预置案例；
- 实验方案创建、复制、重命名、软删除；
- 模块状态、版本、正式结果和下游失效机制；
- 需求预测：移动平均、加权移动平均、指数平滑、线性趋势和误差指标；
- 生产计划：推荐生产量、预设方案、自定义方案、成本和缺货风险；
- 物料需求：BOM递归展开、毛需求、损耗需求、净需求和敏感性分析；
- 产能分析：工艺路线、工作中心负荷、瓶颈识别和调整方案；
- 库存策略：EOQ、安全库存、订货点、补货方案和缺口冲突校验；
- 综合决策：结果总览、冲突识别、风险列表、参数影响链；
- 方案对比：2到4个方案关键指标对比和推荐方案；
- 实验报告：章节编辑、完成度检查、HTML报告、Excel导出；
- 统一格式化工具和实验页面底部操作区。

## 当前限制

- 本系统为单机教学实验工具，不支持多用户协同。
- 报告HTML第一版以结构化文字和表格为主，图表嵌入仍可继续增强。
- 方案对比采用规则排序推荐，不是复杂优化模型。
- 重置数据库会删除本地实验数据，重置前请先备份数据库文件。
- 页面中部分“完成并继续”操作需要使用模块内正式提交按钮，以保证必要校验被执行。

## 常见问题

### External URL 打不开怎么办？

请使用 Local URL：

```text
http://localhost:8501
```

External URL 受网络环境影响，本地教学使用不依赖它。

### 启动后没有数据？

确认 `data/production_operations_lab.db` 是否存在。应用启动时会自动初始化数据库。如果数据库损坏，可以先备份旧文件，再使用 `reset_database.bat` 重置。

### 如何导出PDF？

进入“实验报告”页面，下载结构化 HTML 报告，用浏览器打开后选择“打印”，再选择“另存为 PDF”。

### 测试产生很多 test_*.db 怎么办？

这些是 pytest 运行时生成的临时数据库，已在 `.gitignore` 中忽略。发布或分发项目时只需保留代码文件和正式数据库。

### PowerShell提示 profile.ps1 语言模式问题怎么办？

这是本机 PowerShell 配置问题，不是项目代码错误。可直接使用 `run_app.bat` 启动应用。
