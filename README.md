# CarSim × Simulink 联合仿真工作流

这套 Skills 和工具面向已有 CarSim / MATLAB / Simulink 安装的研究和教学项目。你可以用自己的车辆、控制器和工况，从最小闭环开始，逐步完成实验、验证和交付。

## 一键部署

适用环境为 Windows x64、已授权的 CarSim 2021.0、MATLAB R2025b 和 Simulink。请先安装并激活仿真软件。若尚未安装，请按 [MathWorks 官方安装指南](https://www.mathworks.com/help/install/ug/install-products-with-internet-connection.html) 下载 MATLAB 和 Simulink，并通过 [CarSim 官方客户支持](https://www.carsim.com/contactus/support.php) 获取你有权使用的 CarSim 2021 安装包。

1. 下载或克隆本仓库，解压到准备长期保留的本地文件夹。在 Codex 里打开该文件夹。
2. 把下面这句话发送给 Codex。

   > 请按 AGENTS.md 为我一键部署本仓库的 CarSim + MATLAB/Simulink 环境，并完成两秒 ABS 联仿验收。只有缺少安装位置、厂商授权或本机示例数据时再询问我。

3. 部署入口是 `Deploy.ps1`。它会检测软件，必要时安装 Python 3.12，通过 MathWorks 官方安装器配置 MATLAB MCP Server 和 MATLAB/Simulink Skills，并注册本仓库的 CarSim MCP 和 CarSim/Simulink 联仿 Skill。它随后会核对两个 MCP、准备本机 ABS 示例并检查原生求解结果。
4. 看到 **联仿验收通过** 和结果目录后，重启 Codex 并新开对话。调用 `$carsim-2021-simulink`，即可从你的车辆、控制器或工况开始。

也可在仓库根目录打开 PowerShell，运行 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Deploy.ps1`。如果下载的 ZIP 导致 Windows 拦截该脚本，先核对脚本内容，再对 `Deploy.ps1` 使用 `Unblock-File -LiteralPath .\Deploy.ps1` 后重试。需要手动选路径或补齐示例时，参照 [部署指南](docs/deployment.md)。只查 CarSim 数据时在部署命令末尾加 `-DataOnly`。

## 用于自己的项目

1. 在新对话中调用 `$carsim-2021-simulink`，提供自己的车辆来源、控制目标、工况、软件版本和交付位置。可先填 [项目起步模板](docs/project-start.md)。
2. 先保留独立可检查的 Simulink 控制器和信号接口，再接入本机 CarSim 原生求解器。用小闭环核对模型、单位、通道顺序、有效参数与求解器日志，随后扩展到完整工况。
3. 按项目需求交付运行入口、结果及复核记录。CPAR、图形与回放按各自的验收方法检查。

[Skill 与参考资料](skills/carsim-2021-simulink/SKILL.md) · [FOISMC 应用案例](examples/foismc/README.md)

## 可选 MCP 工具

本仓库提供可安装的 CarSim 适配服务。[安装与工具说明](mcp/README.md)

| 组件 | 作用 |
| --- | --- |
| CarSim MCP 数据工具 | 检查本机安装、建立并核对数据库副本、搜索和读取车辆、工况及其他数据集 |
| CarSim MCP 闭环示例 | 使用已审查的 Split-Mu ABS 输入与模型演示准备、执行、核验和回滚 |
| MathWorks 官方 MATLAB MCP | 连接 MATLAB 并调用 MATLAB 代码和脚本 |

自定义项目可以走 Skill 的通用路线，按自身模型审查参数、通道和运行入口。要让某个新项目也能通过同一个 MCP 工具一键执行，需要为该项目另外实现并验证运行配置。ABS 只用于演示现成的闭环入口。

[第三方来源、固定提交及本项目新增内容](THIRD_PARTY.md) · [MIT 许可证](LICENSE)
