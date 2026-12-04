"""Install and verify the CarSim workflow on a licensed Windows workstation."""

import argparse
import asyncio
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from urllib.request import urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from core import APP, Engine, EXPORTS, IMPORTS, WorkflowError, inside, read_json, sha256, write_json
from workflow import matlab_parameters


REPO = APP.parent
INSTALLER_URL = (
    "https://github.com/matlab/agentic-toolkit-installer/releases/latest/download/"
    "agentic-toolkit-installer.exe"
)
OFFICIAL_SKILLS = ("matlab-debug-code", "building-simulink-models", "simulating-simulink-models")
SOLVER_DIR = Path("Programs/solvers/Matlab84+")
ABS_TITLE = re.compile(r"^#FullDataName [^\r\n]*\x60Ext\. ABS: Split Mu\x60", re.M)
CAR_TOOLS = {"carsim_info", "initialize_workspace", "search_datasets", "read_dataset",
             "prepare_closed_loop", "execute_closed_loop", "run_closed_loop_workflow",
             "experiment_status", "audit_original_database", "validate_experiment",
             "rollback_parameters"}


class SetupProblem(RuntimeError):
    pass


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("matlab-root", "carsim-program", "carsim-database", "workspace",
                 "abs-base", "abs-model", "official-installer"):
        parser.add_argument("--" + name, type=Path)
    for name in ("data-only", "configure-only", "non-interactive", "start-carsim-license-manager"):
        parser.add_argument("--" + name, action="store_true")
    return parser.parse_args()


def programs_and_databases():
    for drive in ("C:/", "D:/", "E:/"):
        for prefix in ("CarSim", "CarSim2021", "CarSim2021.0", "CarSim_2021.0"):
            root = Path(drive) / prefix
            for folder in (root, root / "2021", root / "anzhuang", root / "Data"):
                yield folder
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "PUBLIC"):
        if value := os.environ.get(variable):
            for pattern in ("CarSim*", "Mechanical Simulation/CarSim*",
                            "Mechanical Simulation Corporation/CarSim*", "Documents/CarSim*"):
                yield from Path(value).glob(pattern)


def matlab_roots():
    if executable := shutil.which("matlab"):
        yield Path(executable).resolve().parent.parent
    for drive in ("C:/", "D:/", "E:/"):
        yield Path(drive) / "Program Files/MATLAB/R2025b"
    if os.name == "nt":
        import winreg

        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\MathWorks\MATLAB\25.2") as key:
                    yield Path(winreg.QueryValueEx(key, "MATLABROOT")[0])
            except OSError:
                continue


def choose_path(explicit, configured, guesses, valid, label, flag, non_interactive):
    if explicit is not None:
        choices = [explicit.expanduser().resolve()]
        if not valid(choices[0]):
            raise SetupProblem(f"{flag} 指定的{label}无效：{choices[0]}")
        return choices[0]
    if configured and valid(configured):
        return configured.resolve()
    choices = sorted({p.resolve() for p in guesses if valid(p)})
    if len(choices) == 1:
        return choices[0]
    suggestions = "\n".join(f"  {index}. {item}" for index, item in enumerate(choices, 1))
    prompt = f"请选择{label}。粘贴完整文件夹路径"
    if suggestions:
        prompt += f"或输入编号。\n{suggestions}"
    if not non_interactive and sys.stdin.isatty():
        answer = input(prompt + "\n> ").strip().strip('"')
        if answer.isdecimal() and 1 <= int(answer) <= len(choices):
            return choices[int(answer) - 1]
        if answer and valid(path := Path(answer).expanduser()):
            return path.resolve()
    raise SetupProblem(f"{prompt}\n请让 Codex 用 {flag} 指定路径后重新运行部署。")


def existing_path(config, key):
    if value := config.get(key):
        return (APP / Path(value).expanduser()).resolve()
    return None


def matlab_server(config_file):
    if not config_file.is_file():
        return None
    servers = tomllib.loads(config_file.read_text(encoding="utf-8-sig")).get("mcp_servers", {})
    candidates = []
    for name, entry in servers.items():
        command = entry.get("command", "")
        if Path(command).stem.lower() == "matlab-mcp-server" and entry.get("enabled", True):
            if Path(command).is_file() or shutil.which(command):
                candidates.append(name)
    if "matlab" in candidates:
        return "matlab"
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        raise SetupProblem("发现多个 MATLAB MCP，请保留启用的标准 matlab 配置，或先在 Codex 中处理重复项。")
    if "matlab" in servers:
        raise SetupProblem("Codex 已有名为 matlab 的配置，但其官方 MATLAB MCP 程序不可用。请在 Codex 修复该配置后重试。")
    return None


def has_other_agents():
    user = Path.home()
    return (any(shutil.which(command) for command in ("claude", "copilot", "gh-copilot", "code", "code-insiders"))
            or any((user / path).exists() for path in (".claude", ".copilot", ".vscode", ".vscode-insiders")))


def official_setup(home, matlab_root, installer_path, state, non_interactive=False):
    config_file = home / "config.toml"
    current = matlab_server(config_file)
    if current and all((home / "skills" / name / "SKILL.md").is_file() for name in OFFICIAL_SKILLS):
        print("已发现官方 MATLAB MCP 和所需的 MATLAB/Simulink Skills，继续使用现有安装。")
        return current
    installer = installer_path or state / "agentic-toolkit-installer.exe"
    if installer_path and not installer.is_file():
        raise SetupProblem(f"找不到指定的 MathWorks 安装器：{installer}")
    if not installer.is_file():
        print("正在从 MathWorks 官方发布页下载 Agentic Toolkit Installer。")
        partial = installer.with_suffix(".download")
        with urlopen(INSTALLER_URL, timeout=60) as response, partial.open("wb") as output:
            shutil.copyfileobj(response, output)
        os.replace(partial, installer)
    print("正在安装 MATLAB MCP Server 和 MATLAB/Simulink Agentic Toolkit。")
    subprocess.run([str(installer), "install", "--non-interactive", "--skip-configure",
                    "--matlab-root", str(matlab_root)], check=True)
    configure = [str(installer), "configure"]
    if has_other_agents():
        # The official noninteractive mode configures every detected agent.
        print("请在 MathWorks 安装器中仅选择 OpenAI Codex，并使用用户级配置。")
        if non_interactive or not sys.stdin.isatty():
            quoted_path = str(installer).replace("'", "''")
            raise SetupProblem(f"在 PowerShell 运行 & '{quoted_path}' configure，选择 OpenAI Codex 后重新部署。")
    else:
        configure.append("--non-interactive")
    configure += ["--scope", "user", "--toolkit", "matlab-agentic-toolkit",
                  "--toolkit", "simulink-agentic-toolkit", "--skill-group",
                  "matlab-data-import-and-analysis", "--skill-group", "simulink-simulation"]
    subprocess.run(configure, check=True)
    current = matlab_server(config_file)
    if not current or not all((home / "skills" / name / "SKILL.md").is_file() for name in OFFICIAL_SKILLS):
        raise SetupProblem("官方安装器尚未在当前 Codex 用户目录注册全部工具。运行官方安装器的 configure，选择 OpenAI Codex 和用户级配置，再重试。")
    return current


def register_carsim(home, config_file):
    settings = home / "config.toml"
    source = REPO / "skills/carsim-2021-simulink"
    destination = home / "skills/carsim-2021-simulink"
    expected = {"command": str(Path(sys.executable)), "args": [str(APP / "server.py"), "--config", str(config_file)],
                "cwd": str(APP), "env_vars": ["WINDIR", "MW_MCP_SERVER_MATLAB_SESSION_CONNECTION_DETAILS"],
                "startup_timeout_sec": 60, "tool_timeout_sec": 900}
    before = settings.read_bytes() if settings.exists() else b""
    parsed = tomllib.loads(before.decode("utf-8-sig"))
    current = parsed.get("mcp_servers", {}).get("carsim2021")
    if current is not None:
        same_entry = (
            current.get("enabled", True) and
            all(current.get(key) == expected[key] for key in ("command", "args")) and
            CAR_TOOLS <= set(current.get("enabled_tools", CAR_TOOLS)) and
            not CAR_TOOLS.intersection(current.get("disabled_tools", []))
        )
        if not same_entry:
            raise SetupProblem("Codex 已有指向其他位置或已停用的 carsim2021。请保留现有部署，或在 Codex 设置中移除该条目后重新运行此仓库的部署。")
    if destination.exists():
        for src in source.rglob("*"):
            local = destination / src.relative_to(source)
            if src.is_file() and local.exists() and src.read_text(encoding="utf-8-sig") != local.read_text(encoding="utf-8-sig"):
                raise SetupProblem(f"检测到现有 CarSim Skill 与本仓库版本不同。请先备份并移走 {destination}，再重试。")
    if current is None:
        header = "\n\n[mcp_servers.carsim2021]\n"
        table = "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in expected.items())
        proposed = before.decode("utf-8-sig") + header + table
        checked = tomllib.loads(proposed)
        if checked["mcp_servers"].pop("carsim2021") != expected:
            raise SetupProblem("无法生成有效的 carsim2021 注册配置。")
        if not checked["mcp_servers"] and "mcp_servers" not in parsed:
            del checked["mcp_servers"]
        if checked != parsed:
            raise SetupProblem("注册会影响现有 Codex 配置，已停止。")
        home.mkdir(parents=True, exist_ok=True)
        if before:
            backups = home / "backups" / "carsim-simulink-workflows"
            backups.mkdir(parents=True, exist_ok=True)
            backup_file = backups / ("config-before-" + hashlib.sha256(before).hexdigest()[:12] + ".toml")
            if not backup_file.exists():
                backup_file.write_bytes(before)
        with tempfile.NamedTemporaryFile(dir=home, suffix=".toml", delete=False) as staging:
            try:
                staging.write(proposed.encode("utf-8"))
                staging.close()
                if (settings.read_bytes() if settings.exists() else b"") != before:
                    raise SetupProblem("Codex 配置刚被其他进程修改，请重试。")
                os.replace(staging.name, settings)
            finally:
                Path(staging.name).unlink(missing_ok=True)
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
            copy = Path(staging) / source.name
            shutil.copytree(source, copy)
            copy.rename(destination)
    else:
        for src in source.rglob("*"):
            local = destination / src.relative_to(source)
            if src.is_file() and not local.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, local)
    return expected


def check_abs_base(file):
    text = file.read_text(encoding="latin-1")
    return (bool(ABS_TITLE.search(text)) and
            not re.search(r"[A-Za-z]:[\\/]|(?m:^PARSFILE[ \t]+\S)", text) and
            re.findall(r"^IMPORT[ \t]+(\S+)", text, re.M) == IMPORTS and
            re.findall(r"^EXPORT[ \t]+(\S+)", text, re.M) == EXPORTS)


def find_abs_base(database, explicit, old_config):
    if explicit or old_config.get("abs_base"):
        path = explicit or Path(old_config["abs_base"])
        path = inside(database / path, database)
        if path.is_file() and check_abs_base(path):
            if not explicit and sha256(path) != old_config.get("abs_base_sha256"):
                raise SetupProblem("先前绑定的 ABS 参数文件已变化。核对后用 -AbsBase 明确指定该文件。")
            return path
        raise SetupProblem("指定的 ABS 参数文件不符合 Split-Mu 工况、展开参数或通道要求。")
    matches = {}
    for file in sorted((database / "Results").rglob("Run_all.par")):
        path = inside(file, database)
        if check_abs_base(path):
            matches.setdefault(sha256(path), path)
    if len(matches) == 1:
        return next(iter(matches.values()))
    if matches:
        paths = "\n".join(f"  {p}" for p in matches.values())
        raise SetupProblem(f"找到多个不同的 Split-Mu ABS 参数文件。请让 Codex 用 -AbsBase 指定：\n{paths}")
    raise SetupProblem("未找到可用的 ABS 展开参数。在 CarSim 打开 Ext. ABS: Split Mu，选择 Generate Files for this Run，生成 Results 下的 Run_all.par 后重试。详情见 examples/abs/README.md。")


def choose_abs_model(args, config, matlab_root, engine_paths, state):
    supplied = args.abs_model or existing_path(config, "abs_model")
    if supplied:
        if not supplied.is_file() or supplied.suffix.lower() != ".slx":
            raise SetupProblem("请用 -AbsModel 指定已按 examples/abs/README.md 准备的 .slx 文件。")
        if not args.abs_model and sha256(supplied) != config.get("model_sha256"):
            raise SetupProblem("已绑定的 ABS 模型文件发生变化，核对后使用 -AbsModel 明确指定。")
        return supplied.resolve()
    database, program = engine_paths
    template = database / "Extensions/Simulink/abs_CS9.mdl"
    if not template.is_file():
        raise SetupProblem("数据库缺少 Extensions/Simulink/abs_CS9.mdl。请按 examples/abs/README.md 准备模型，再用 -AbsModel 指定。")
    with tempfile.TemporaryDirectory(dir=state) as folder:
        prepared = Path(folder) / "cs21_abs_smoke.slx"
        quote = lambda p: "'" + str(p).replace("'", "''") + "'"
        code = (f"addpath({quote(APP / 'matlab')}); "
                f"cs21_prepare_demo({quote(template)},{quote(program)},{quote(prepared)});")
        print("正在从本机授权的 ABS 示例生成联仿模型副本。")
        subprocess.run([str(matlab_root / "bin/matlab.exe"), "-batch", code], check=True, cwd=folder)
        if not prepared.is_file():
            raise SetupProblem("MATLAB 未生成 ABS 模型副本。请检查 MATLAB 安装和 Simulink 授权。")
        assets = state / "abs"
        assets.mkdir(exist_ok=True)
        output = assets / f"cs21_abs_smoke_{sha256(prepared)[:12]}.slx"
        os.replace(prepared, output)
    return output


async def call(session, name, arguments=None):
    result = await session.call_tool(name, arguments or {})
    content = "\n".join(item.text for item in result.content if item.type == "text")
    if result.isError or content.lstrip().lower().startswith("matlab error:"):
        raise SetupProblem(content)
    return result.structuredContent, content


async def check_matlab(config_file, server):
    async with asyncio.timeout(14):
        async with stdio_client(matlab_parameters(config_file, server)) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                if not {"evaluate_matlab_code", "run_matlab_file", "model_read"} <= names:
                    raise SetupProblem("MATLAB MCP 缺少 Simulink 工具。请在官方安装器启用 Simulink Agentic Toolkit。")
                _, message = await call(session, "evaluate_matlab_code", {"code":
                    "assert(license('test','Simulink') && ~isempty(ver('simulink'))); "
                    "assert(strcmp(version('-release'),'2025b') && strcmp(computer('arch'),'win64')); "
                    "disp('CARSIM_DEPLOY_MATLAB_OK');"})
                if "CARSIM_DEPLOY_MATLAB_OK" not in message:
                    raise SetupProblem(message or "MATLAB 会话检查没有完成。")


def fault_text(error):
    if isinstance(error, BaseExceptionGroup):
        return "\n".join(fault_text(item) for item in error.exceptions)
    return str(error) or type(error).__name__


def ensure_matlab_session(home, server, binary):
    settings = home / "config.toml"
    try:
        asyncio.run(check_matlab(settings, server))
        return
    except Exception as error:
        last = fault_text(error)
    process = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MATLAB.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, errors="replace", check=False)
    running = any(row and row[0].lower() == "matlab.exe" for row in csv.reader(process.stdout.splitlines()))
    if not running and process.returncode == 0:
        print("正在启动可见的 MATLAB 会话并请求共享。")
        subprocess.Popen([str(binary), "-r", "shareMATLABSession()"])
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            time.sleep(3)
            try:
                asyncio.run(check_matlab(settings, server))
                return
            except Exception as error:
                last = fault_text(error)
    raise SetupProblem("请在 MATLAB R2025b 的命令窗口输入 shareMATLABSession()，确认 Simulink 授权可用，再重新运行部署。\n"
                       f"MATLAB MCP 返回：{last}")


async def run_carsim(registration, data_only, configure_only):
    parameters = StdioServerParameters(command=registration["command"], args=registration["args"],
                                      cwd=registration["cwd"], env=os.environ.copy())
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            if names != CAR_TOOLS:
                raise SetupProblem("CarSim MCP 注册成功，但工具列表与仓库版本不符。")
            await call(session, "carsim_info")
            if configure_only:
                return
            print("正在初始化并校验数据库副本。第一次复制可能需要几分钟。")
            await call(session, "initialize_workspace")
            await call(session, "search_datasets", {"query": "ABS", "limit": 3})
            if data_only:
                return
            print("正在运行 2 秒 Split-Mu ABS 联仿和原生参数回读。")
            payload, text = await call(session, "run_closed_loop_workflow",
                                       {"label": "deployment", "stop_time": 2.0, "overrides": {"M_SU": 1150}})
            result = payload or json.loads(text)
            if not result.get("integrationPassed"):
                raise SetupProblem(f"ABS 联仿未通过集成检查：{result}")
            return result


def main():
    args = arguments()
    if os.name != "nt":
        raise SetupProblem("需要 Windows x64。")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    config_file = APP / "config.local.json"
    previous = read_json(config_file) if config_file.is_file() else {}
    config = {**read_json(APP / "config.example.json"), **previous}
    state = APP / ".state" / "deploy"
    state.mkdir(parents=True, exist_ok=True)
    common = list(programs_and_databases())
    program = choose_path(args.carsim_program, existing_path(previous, "carsim_program"), common,
                          lambda p: (p / SOLVER_DIR / "vs_sf.mexw64").is_file() and
                          (p / "Programs/solvers/carsim_64.dll").is_file(),
                          "CarSim 安装目录（包含 Programs）", "-CarSimProgram", args.non_interactive)
    database = choose_path(args.carsim_database, existing_path(previous, "original_database"),
                           [program.parent / "Data", *common], lambda p: (p / "Runs").is_dir(),
                           "CarSim 数据库目录（包含 Runs）", "-CarSimDatabase", args.non_interactive)
    workspace = (args.workspace or existing_path(config, "workspace")).expanduser().resolve()
    if workspace == database or workspace.is_relative_to(database) or database.is_relative_to(workspace):
        raise SetupProblem("工作目录必须与 CarSim 源数据库分开。请用 -Workspace 指定独立目录。")
    if workspace == existing_path(previous, "workspace") and (workspace / ".state/database").exists():
        if database != existing_path(previous, "original_database"):
            raise SetupProblem("现有数据库副本属于另一个源库。请用 -Workspace 指定新的工作目录。")
    print(f"CarSim 安装：{program}\n源数据库：{database}\n工作目录：{workspace}")
    config.update(carsim_program=str(program), original_database=str(database), workspace=str(workspace))
    if args.start_carsim_license_manager:
        if not (program / "Programs/cslm.exe").is_file():
            raise SetupProblem("该 CarSim 安装里没有 Programs/cslm.exe。请通过 CarSim 自带的授权界面启动可用的许可。")
        config["start_license_manager"] = True
    if not args.data_only:
        root = choose_path(args.matlab_root, existing_path(previous, "matlab_root"), matlab_roots(),
                           lambda p: (p / "bin/matlab.exe").is_file() and (p / "toolbox/simulink").is_dir(),
                           "MATLAB R2025b 根目录（包含 bin 和 toolbox/simulink）", "-MatlabRoot", args.non_interactive)
        server = official_setup(home, root, args.official_installer, state, args.non_interactive)
        config.update(codex_config=str(home / "config.toml"), matlab_server_name=server, matlab_root=str(root))
    write_json(config_file, config)
    registration = register_carsim(home, config_file)
    if not args.data_only and not args.configure_only:
        # Resolve inputs before cloning so newly generated vendor data is included on the first clone.
        base = find_abs_base(database, args.abs_base, previous)
        marker = workspace / ".state/database/.clone-ready.json"
        if marker.is_file():
            copied = workspace / ".state/database" / base.relative_to(database)
            if not copied.is_file() or sha256(copied) != sha256(base):
                raise SetupProblem("现有数据库副本未包含当前 ABS 参数。用 -Workspace 指定一个新的工作目录后重试。")
        model = choose_abs_model(args, previous, root, (database, program), state)
        config.update(abs_base=base.relative_to(database).as_posix(), abs_base_sha256=sha256(base),
                      abs_model=str(model), model_sha256=sha256(model))
        write_json(config_file, config)
        ensure_matlab_session(home, server, root / "bin/matlab.exe")
        print("已连接 MATLAB R2025b 的共享会话，并确认可用的 Simulink 工具和授权。")
    result = asyncio.run(run_carsim(registration, args.data_only, args.configure_only))
    if result:
        print(f"联仿验收通过。结果：{result['folder']}")
    elif args.configure_only:
        print("工具已注册且 CarSim MCP 已响应。此次未复制数据库或运行联仿。")
    else:
        print("CarSim 数据工具验收通过。")
    print("重启 Codex 并新开对话，使用 $carsim-2021-simulink 开始项目。")


if __name__ == "__main__":
    try:
        main()
    except (SetupProblem, WorkflowError, OSError, ValueError, subprocess.SubprocessError, ExceptionGroup) as error:
        print(f"部署尚未完成。\n{fault_text(error)}\n解决提示中的问题后，重新运行相同命令。", file=sys.stderr)
        sys.exit(2)
