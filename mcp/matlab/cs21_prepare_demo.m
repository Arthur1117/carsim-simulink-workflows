function cs21_prepare_demo(template,program,output)
% Build a disposable, instrumented copy of the CarSim 2021 ABS example.

assert(strcmp(version('-release'),'2025b') && strcmp(computer('arch'),'win64'), ...
    'CarSim2021:Version','ABS preparation requires MATLAB R2025b on Windows x64.');
assert(license('test','Simulink'),'CarSim2021:License','A Simulink license is required.');
assert(~isfile(output),'CarSim2021:OutputExists','Choose a fresh output path.');
[~,model] = fileparts(template);
assert(strcmp(model,'abs_CS9'),'CarSim2021:Template','Expected the vendor abs_CS9.mdl example.');
solverFolder = fullfile(program,'Programs','solvers','Matlab84+');
addpath(solverFolder);
load_system(fullfile(solverFolder,'Solver_SF.slx'));
load_system(template);
solver = find_system(model,'SearchDepth',1,'ReferenceBlock','Solver_SF/CarSim S-Function');
assert(isscalar(solver),'CarSim2021:SolverBlock','Expected one linked CarSim solver block.');
set_param(solver{1},'SIMFILE','simfile.sim','Run_RTs','off', ...
    'vs_state_ind','Run','StopMode_ind','External');

ports = get_param(solver{1},'PortHandles');
assert(isscalar(ports.Inport) && isscalar(ports.Outport), ...
    'CarSim2021:PortCount','Expected one vector input port and one vector output port.');
inputLine = get_param(ports.Inport,'Line');
outputLine = get_param(ports.Outport,'Line');
assert(inputLine~=-1 && outputLine~=-1,'CarSim2021:Disconnected','Expected the original closed-loop signals.');
inputSource = get_param(inputLine,'SrcPortHandle');
assert(isscalar(inputSource) && inputSource~=-1,'CarSim2021:InputSource','Cannot locate the brake signal source.');

addLogger(model,inputSource,'cs21_imports',[5 135 95 165]);
addLogger(model,ports.Outport,'cs21_exports',[245 75 335 105]);
save_system(model,output);
end

function addLogger(model,source,variable,position)
logger = add_block('simulink/Sinks/To Workspace',[model '/' variable], ...
    'Position',position,'VariableName',variable,'SaveFormat','Timeseries', ...
    'SampleTime','-1','MaxDataPoints','inf','Decimation','1');
ports = get_param(logger,'PortHandles');
add_line(model,source,ports.Inport,'autorouting','on');
assert(get_param(ports.Inport,'Line')~=-1,'CarSim2021:Logging','Signal logger is disconnected.');
end
