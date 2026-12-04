# Deploying this repository

When a user asks to deploy CarSim and MATLAB/Simulink for Codex, use the root `Deploy.ps1` script. First read [the deployment guide](docs/deployment.md). On Windows, run from the repository root with PowerShell.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\Deploy.ps1 -NonInteractive
```

Use the full deployment by default. Keep the repository in a stable location because Codex references its installed server by absolute path. Allow the setup to finish and inspect the result. If the script reports an ambiguous or missing software path, specify only the right option and resume with the same repository and workspace. Use the user's own licensed installation. If the stock ABS inputs are missing, explain the exact CarSim or MATLAB step from the deployment guide, then resume once the prerequisite is available.

Treat setup, MCP connectivity and native simulation as separate checks. Report complete co-simulation only when the script prints `联仿验收通过` and the experiment's `validation.json` reports `integrationPassed: true`. Report the result folder. Tell the user to restart Codex and use `$carsim-2021-simulink` in a new conversation to load the registered tools and Skill.
