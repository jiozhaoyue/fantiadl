<#
.SYNOPSIS
    Fantiadl 全平台 Windows 一键全局安装与配置脚本
.DESCRIPTION
    自动检测 Python 环境，安装/升级依赖，并将 fantiadl 注册至系统全局 PATH。
#>

[CmdletBinding()]
param(
    [switch]$ForceVirtualEnv,
    [string]$CustomPythonPath
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host "`n[Fantiadl Installer] $Message" -ForegroundColor Cyan
}

function Write-Success {
    param([string]$Message)
    Write-Host "[+] $Message" -ForegroundColor Green
}

function Write-WarnMsg {
    param([string]$Message)
    Write-Host "[!] $Message" -ForegroundColor Yellow
}

function Write-ErrMsg {
    param([string]$Message)
    Write-Host "[-] $Message" -ForegroundColor Red
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir

Write-Step "检测系统 Python 运行环境..."

# 1. 查找 Python 解释器
$PythonCmd = $null
if ($CustomPythonPath -and (Test-Path $CustomPythonPath)) {
    $PythonCmd = $CustomPythonPath
} else {
    $candidates = @("python", "python3", "py")
    foreach ($cand in $candidates) {
        try {
            $ver = & $cand --version 2>&1
            if ($LASTEXITCODE -eq 0) {
                $PythonCmd = $cand
                break
            }
        } catch {}
    }
}

if (-not $PythonCmd) {
    Write-ErrMsg "未检测到 Python 运行环境！"
    Write-Host "请先从 https://www.python.org/ 或通过 winget 安装 Python：" -ForegroundColor Yellow
    Write-Host "  winget install Python.Python.3.12" -ForegroundColor Gray
    exit 1
}

$pyVersion = (& $PythonCmd --version 2>&1)
Write-Success "找到 Python 解释器: $PythonCmd ($pyVersion)"

# 2. 检查 pipx / pip
$hasPipx = $false
try {
    $null = & pipx --version 2>&1
    if ($LASTEXITCODE -eq 0) {
        $hasPipx = $true
    }
} catch {}

Set-Location $ProjectRoot

# 3. 安装到全局
if ($hasPipx -and -not $ForceVirtualEnv) {
    Write-Step "检测到 pipx，推荐使用独立隔离沙箱全局安装..."
    & pipx install --editable . --force
    if ($LASTEXITCODE -ne 0) {
        Write-WarnMsg "pipx 安装失败，回退到 pip 全局安装..."
        $hasPipx = $false
    } else {
        Write-Success "pipx 安装完成！"
    }
}

if (-not $hasPipx) {
    Write-Step "正在通过 pip 安装 fantiadl 到当前用户全局环境..."
    & $PythonCmd -m pip install --upgrade pip
    & $PythonCmd -m pip install -e .

    if ($LASTEXITCODE -ne 0) {
        Write-ErrMsg "pip 安装依赖失败，请检查网络或权限。"
        exit 1
    }
    Write-Success "pip 安装完成！"
}

# 4. 检查全局命令可用性与 PATH 检测
Write-Step "验证 fantiadl 全局命令..."

$fantiadlCmd = Get-Command "fantiadl" -ErrorAction SilentlyContinue
if (-not $fantiadlCmd) {
    # 尝试找到 Python Scripts 目录
    $scriptsPath = (& $PythonCmd -c "import sysconfig; print(sysconfig.get_path('scripts'))" 2>&1)
    if ($scriptsPath -and (Test-Path (Join-Path $scriptsPath "fantiadl.exe"))) {
        Write-WarnMsg "fantiadl.exe 已生成在: $scriptsPath"
        Write-WarnMsg "但该目录未包含在当前环境变量 PATH 中。"
        
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        if ($userPath -notlike "*$scriptsPath*") {
            Write-Step "正在将 $scriptsPath 自动追加到当前用户的 PATH 环境变量..."
            [Environment]::SetEnvironmentVariable("Path", "$userPath;$scriptsPath", "User")
            $env:Path = "$env:Path;$scriptsPath"
            Write-Success "已成功将 Scripts 目录添加至用户 PATH！(部分终端可能需要重启后生效)"
        }
    }
}

try {
    $checkVer = & fantiadl --version 2>&1
    Write-Success "安装成功！全局命令可用: fantiadl (版本: $checkVer)"
} catch {
    Write-WarnMsg "已完成安装，如果当前窗口无法直接输入 'fantiadl'，请重启终端或命令行窗口。"
}

Write-Host "`n========================================================" -ForegroundColor Cyan
Write-Host "常用命令示例:" -ForegroundColor White
Write-Host "  fantiadl --help" -ForegroundColor Gray
Write-Host '  fantiadl -c "YOUR_COOKIE" https://fantia.jp/posts/XXXX' -ForegroundColor Gray
Write-Host "========================================================`n" -ForegroundColor Cyan
