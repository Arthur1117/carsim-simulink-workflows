# 从零部署 CarSim 与 MATLAB/Simulink

## 开始前

- 安装并激活 CarSim 2021.0、MATLAB R2025b 和 Simulink。使用 Windows x64。 [MATLAB 和 Simulink 安装指南](https://www.mathworks.com/help/install/ug/install-products-with-internet-connection.html) · [CarSim 官方客户支持](https://www.carsim.com/contactus/support.php)
- 将本仓库解压或克隆到长期保留的文件夹。第一次建立 CarSim 数据库副本时，请预留至少与数据库实际大小相当的空间。
- Python 3.12 x64 可由脚本通过 Windows Package Manager 安装。没有此工具时，先安装 [官方 Python 3.12 x64](https://www.python.org/downloads/windows/)。

## 让 Codex 部署

用 Codex 打开仓库文件夹，发送「请按 AGENTS.md 一键部署，并运行两秒 ABS 联仿验收」。也可在仓库根目录运行 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Deploy.ps1`。脚本会安装或复用官方 MATLAB MCP Server、MATLAB Agentic Toolkit 和 Simulink Agentic Toolkit，安装 CarSim MCP 和联仿 Skill，再验证连接与 ABS 闭环。初次安装官方工具需要网络连接。 [MathWorks 官方统一安装器](https://github.com/matlab/agentic-toolkit-installer#download-the-installer)

脚本找不到软件时，可以从资源管理器复制对应文件夹的完整路径。交给 Codex 或在命令后指定匹配的选项。

| 选项 | 路径指向哪里 |
| --- | --- |
| `-MatlabRoot` | 含 `bin/matlab.exe` 和 `toolbox/simulink` 的 MATLAB R2025b 目录 |
| `-CarSimProgram` | 含 `Programs/solvers` 的 CarSim 2021 安装目录 |
| `-CarSimDatabase` | 含 `Runs` 的授权 CarSim 数据库目录 |
| `-Workspace` | 用于数据库副本和结果的独立目录，默认 `mcp/local-workspace` |
| `-PythonExe` | 已安装的 Python 3.12 x64 的 `python.exe` |
| `-OfficialInstaller` | 已从 MathWorks 下载的 `agentic-toolkit-installer.exe` |

如已有同名 `carsim2021` 指向旧目录，脚本会提示冲突。先确认哪个部署应继续使用，再在 Codex 设置中处理旧条目。现有 Skill 与仓库版本不同时，备份并移走旧的 `carsim-2021-simulink` 目录后重试。

同时使用 Claude Code 或 GitHub Copilot 时，MathWorks 安装器的配置步骤可能要求你手动选择代理。选择 **OpenAI Codex** 和 **用户级配置**，启用 **MATLAB Agentic Toolkit** 和 **Simulink Agentic Toolkit** 后继续部署。

## 补齐首次仿真输入

- **找不到 ABS 展开参数。** 在 CarSim Browser 打开所选数据库中的 `Ext. ABS: Split Mu`，执行 **Generate Files for this Run**。生成 `Results` 下的 `Run_all.par` 后重试。有多个不同的匹配时，通过 `-AbsBase` 指定所选文件。脚本校验工况名和输入输出通道。
- **找不到示例模型或示例版本不同。** 脚本使用数据库中自带的 `Extensions/Simulink/abs_CS9.mdl` 生成模型副本。该模板不可用时，按 [ABS 示例](../examples/abs/README.md) 准备已配置好的模型，并通过 `-AbsModel` 提供其 `.slx` 文件。
- **等待 MATLAB 会话共享。** 打开 MATLAB R2025b，在命令窗口运行 `shareMATLABSession()`，再运行原部署命令。已打开的 MATLAB 会话和已配置好的官方工具会直接复用。
- **求解器报告 CarSim 授权不可用。** 打开 CarSim，确认能通过自己的许可运行案例，再重试。使用已配置的 CarSim 2021 本地 `Programs/cslm.exe` 时，可加 `-StartCarSimLicenseManager` 让本项目在验收期间启动该程序。
- **先前已建立的副本缺少刚生成的 ABS 文件。** 用 `-Workspace` 选择一个新目录再运行，旧实验可以继续在原目录查阅。

只安装工具并检查 CarSim MCP 启动时，在部署命令末尾加 `-ConfigureOnly`。只安装及验收 CarSim 数据工具时，加 `-DataOnly`。安装后的详细配置参见 [MCP 说明](../mcp/README.md)。

## 验收结果

完整部署应输出 **联仿验收通过** 和实验目录。打开 `validation.json` 查看 `integrationPassed`，查看 `native_echo.par` 确认此次验收请求的空载簧载质量 `M_SU=1150 kg`，并查看输入输出 CSV 和原生求解器日志。重启 Codex 后，新开对话调用 `$carsim-2021-simulink`。
