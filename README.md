# Machine Use Agent (MUA)

**让 AI 不只聊天，也不只会操作浏览器，而是能安全地操作任意机器。**

MUA（Machine Use Agent，机器操作代理）是一个分层、安全优先的 Agent 框架：把 **感知 → 规划 → 安全闸门 → 执行 → 校验** 做成统一、可插拔的闭环，可接入桌面（macOS / Windows）、Web、手机（ADB / Appium）、机器人（ROS2）等任意机器接口。

> 🌐 项目主页：**https://eust-w.github.io/machine-use-agent/**
>
> 设计文档见 [docs/design.md](docs/design.md) · 公众号介绍见 [docs/wechat-article.md](docs/wechat-article.md)

## 为什么是 MUA

CUA（Computer Use Agent）让模型能点网页、看屏幕；MUA 把范围再推进一步：**机器是多样的**。浏览器只是其中一种，桌面软件、手机 App、工控界面、机器人都是「机器」。MUA 用统一动作空间 + 可替换后端把这些都抽象成同一个闭环，并把**安全控制**作为第一等公民，而不是事后补丁。

| | 传统 RPA | CUA | MUA |
|---|---|---|---|
| 适用对象 | 固定流程软件 | 浏览器 / 桌面 | 电脑 / 手机 / 机器人 / 任意设备 |
| 决策方式 | 预设脚本 | LLM + 视觉 | LLM + 视觉 + 结构化界面 |
| 抗界面变化 | 差 | 较强 | 强（校验 + 重规划） |
| 安全控制 | 依赖流程 | 多数缺失 | 内置风险闸门 + 人工确认 + 审计 |

## 核心特性

- **统一动作 DSL**：`click` / `type` / `open_url` / `read_screen` / `shell` / `done`... 一套 schema 覆盖所有后端。
- **可插拔三层**：`Perception`（感知）、`Planner`（规划）、`Executor`（执行），按需替换。
- **安全闸门（Guardrail）**：每个动作执行前必经 `SafetyGate` 检查 —— shell 默认禁用、危险命令模式拦截、URL scheme/域名白名单、敏感关键词人工确认、风险分级。
- **可审计**：所有动作、安全判定、执行结果写入 JSONL 审计日志。
- **OpenAI 兼容 LLM Planner**：支持 DeepSeek、Qwen、GPT 等任意兼容接口，返回严格 JSON 动作。
- **零依赖离线 Demo + 测试**：不需要真实机器就能跑通闭环和护栏。

## 快速开始

```bash
git clone https://github.com/eust-w/machine-use-agent.git
cd machine-use-agent

# 离线 Demo（不触碰真实系统）
python3 -m mua.demo

# 运行测试
python3 -m pytest -q
```

Demo 会展示两条链路：

1. **正常任务**：`open_url` → `read_screen` → `done`
2. **安全拦截**：危险 shell 被拒、`javascript:` URL 被拒、输入密码触发人工确认（默认拒绝）

### 接入真实 LLM

```python
import os
from mua import AgentLoop
from mua.planner import LLMPlanner
from mua.perception import SimulatedPerception  # 换成真实感知后端
from mua.executor import GuardedExecutor, DryRunExecutor  # 换成真实执行后端
from mua.safety import SafetyGate, SafetyPolicy

os.environ["MUA_LLM_BASE_URL"] = "https://api.deepseek.com/v1"
os.environ["MUA_LLM_API_KEY"] = "sk-..."
os.environ["MUA_MODEL"] = "deepseek-chat"

loop = AgentLoop(
    perception=...,
    planner=LLMPlanner(),
    executor=GuardedExecutor(..., SafetyGate(SafetyPolicy())),
)
run = loop.run("帮我打开官网，找到招聘页面并总结岗位")
print(run.status, run.reason)
```

### 接入真实桌面（可选）

```bash
pip install ".[desktop]"
```

`mua/backends.py` 提供了 `PyAutoGUIExecutor` 与 `DesktopPerception` 作为参考适配器；Web / 手机 / 机器人按同样接口实现即可。

## 项目结构

```
machine-use-agent/
├── mua/
│   ├── schema.py       # Action / Observation / StepRecord / TaskRun
│   ├── perception.py   # 感知层接口 + 模拟感知
│   ├── planner.py      # 规划层：ScriptedPlanner / LLMPlanner
│   ├── safety.py       # SafetyPolicy / SafetyGate
│   ├── executor.py     # GuardedExecutor / DryRunExecutor / AuditLogger
│   ├── loop.py         # 主循环：perceive → plan → guard → execute
│   ├── backends.py     # 可选：PyAutoGUI 桌面后端
│   └── demo.py         # 离线演示
├── tests/              # 安全门 + 主循环测试
└── docs/               # 架构设计 + 公众号文章
```

## 安全声明

MUA 的定位是**受控自动化**。默认策略偏保守：shell 关闭、敏感操作需人工确认、所有动作留痕。请只在你有授权的机器和账号上使用本框架，不要用它绕过任何安全控制或访问控制。

## License

[MIT](LICENSE)
