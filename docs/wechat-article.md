# 当 AI 开始真正「动手」：聊聊 MUA（Machine Use Agent）

> 大模型已经不满足于聊天。CUA 让它可以看屏幕、点网页；但真实世界里的机器，远不止一个浏览器。

最近圈子里讨论 Computer Use Agent（CUA）的人越来越多：让模型看着截图，移动鼠标、敲键盘、填表单。看起来很酷，但真正落地的时候，问题马上来了——

- 公司的 ERP 是桌面客户端，不是网页；
- 测试机是台安卓手机，要连着 ADB；
- 实验室那台设备只有一个老旧的工控界面；
- 机器人更不用说，人家跑的是 ROS2。

**如果每个场景都要重新写一套 Agent，那这件事就没法规模化。**

所以我最近动手设计并开源了一个新概念：**MUA（Machine Use Agent，机器操作代理）**。它想把「让 AI 操作机器」这件事，抽象成一个统一、可插拔、而且安全可控的闭环。

开源地址：**https://github.com/eust-w/machine-use-agent**

项目主页（含 14 秒演示视频与交互式架构图）：**https://eust-w.github.io/machine-use-agent/**

---

## 01 一句话说清 MUA 是什么

**MUA = 感知 + 决策 + 执行 + 校验 + 安全闸门，运行在任何机器接口之上。**

它和 CUA 最大的区别是「机器的定义更宽」：

| | 传统 RPA | CUA | MUA |
|---|---|---|---|
| 操作对象 | 固定流程软件 | 浏览器 / 桌面 | 电脑 / 手机 / 机器人 / 任意设备 |
| 决策方式 | 预设脚本 | LLM + 视觉 | LLM + 视觉 + 结构化界面 |
| 抗界面变化 | 差 | 较强 | 强（校验 + 重规划） |
| 安全控制 | 依赖流程 | 多数缺失 | 内置闸门 + 人工确认 + 审计 |

CUA 解决的是「模型怎么看网页」，MUA 想解决的是「模型怎么安全地操作任何能操作的机器」。

---

## 02 核心闭环：五步走

MUA 的主循环非常朴素：

```
Observe → Plan → Guard → Execute → Verify ─┐
   ↑                                        │
   └────────────────────────────────────────┘
```

1. **Observe（感知）**
   把当前机器状态压缩成模型能读的 `Observation`：截图 + 可访问性树/DOM + 文本摘要 + 可交互元素列表。

2. **Plan（规划）**
   LLM 每一步只输出**一个**结构化的 `Action`，而不是一大段自然语言：

   ```json
   {
     "type": "click",
     "target": {"element_id": "e12"},
     "expected": "打开设置面板",
     "reason": "进入设置页",
     "risk": "low"
   }
   ```

3. **Guard（安全闸门）**
   每个动作执行前必须过 `SafetyGate`：允许、需要人工确认、或直接拒绝。

4. **Execute（执行）**
   由后端把动作落到真实机器：桌面用 PyAutoGUI / 系统 AX，网页用 Playwright，手机用 ADB，机器人用 ROS2。

5. **Verify（校验）**
   下一步的观测对照上一步的 `expected`：对了就继续，不对就重规划。**不盲目重试**，这是 Agent 和「傻瓜脚本」的分水岭。

---

## 03 为什么安全必须是「架构」而不是「提示词」

做 Agent 最怕的一件事：模型嘴上答应「好的我不会乱来」，转头就把你的文件删了，或者把密码发到了某个页面。

所以在 MUA 里，安全不靠模型自觉，而是一道**执行前的强制关卡**：

- **Shell 默认禁用**；即使开启，`rm -rf`、`mkfs`、`curl ... | sh` 这类危险模式直接拒绝，普通命令也要人工确认；
- **URL 只允许 http/https**，支持域名白名单/黑名单，拦掉 `javascript:`、`file:` 等；
- **敏感操作强制确认**：输入内容或目标标签里出现「密码、支付、转账、删除、发布、发送」等关键词，必须人工点头；
- **Fail-closed**：没有配置确认回调时，默认拒绝，而不是默认放行；
- **全量审计**：每个动作、安全判定、执行结果写入 JSONL 日志，可以完整回放。

一个关键设计原则是：**Planner 永远无法绕过 GuardedExecutor。** `risk` 字段由模型自报，但安全闸门从不信任它，而是独立判断动作本身。

安全不是提示词工程，是架构问题。

---

## 04 已开源的骨架长什么样

仓库不重，核心代码几百行，但把架子搭齐了：

```
mua/
├── schema.py       # Action / Observation / StepRecord / TaskRun
├── perception.py   # 感知层接口 + 模拟感知
├── planner.py      # 规划层：Scripted / LLM（OpenAI 兼容）
├── safety.py       # SafetyPolicy / SafetyGate
├── executor.py     # GuardedExecutor / DryRun / AuditLogger
├── loop.py         # 主循环
├── backends.py     # 可选 PyAutoGUI 桌面后端
└── demo.py         # 离线演示
```

克隆下来不用装任何重依赖就能跑：

```bash
git clone https://github.com/eust-w/machine-use-agent.git
cd machine-use-agent
python3 -m mua.demo
python3 -m pytest -q
```

Demo 会演示两件事：一个正常任务从打开页面到总结完成；以及一批「危险动作」如何被安全闸门一一拦下——危险 shell、`javascript:` 链接、输入密码，全部过不去。

LLM 规划器兼容任何 OpenAI 风格接口，DeepSeek、Qwen、GPT 都能直接接：

```python
os.environ["MUA_LLM_BASE_URL"] = "https://api.deepseek.com/v1"
os.environ["MUA_LLM_API_KEY"] = "sk-..."
os.environ["MUA_MODEL"] = "deepseek-chat"

loop = AgentLoop(
    perception=...,
    planner=LLMPlanner(),
    executor=GuardedExecutor(..., SafetyGate()),
)
run = loop.run("打开官网，找到招聘页面并总结岗位")
```

---

## 05 我对 MUA 的三点判断

**第一，Agent 的竞争力在闭环，不在模型。**
同一个模型，给不给它校验、失败预算、安全闸门，落地效果天差地别。工程结构决定了它能不能从 Demo 走向生产。

**第二，「统一动作空间」比「更多后端」更重要。**
当感知、规划、执行三层解耦，新增一个后端只是实现一个 `Protocol`。今天是桌面和网页，明天是手机和机器人，上层完全不用改。

**第三，安全会成为 Agent 产品的准入证。**
能操作机器的 Agent，意味着能造成真实世界的后果。没有人工确认、没有审计、没有白名单的 Agent，没人敢把它放进生产环境。

---

## 06 接下来

这个仓库目前是最小可运行骨架，后续会补：

- Playwright 感知/执行后端
- ADB 手机后端
- 动作 `expected` 自动校验
- 轨迹回放与评测报告
- 提示注入检测与外部内容隔离

如果你也在做 Computer Use / GUI Agent / 设备自动化，欢迎来 GitHub 一起玩，提 Issue、PR，或者点个 Star 都行：

**https://github.com/eust-w/machine-use-agent**

项目主页：**https://eust-w.github.io/machine-use-agent/**

让 AI 真正动手做事，而且做得安全、可审计、可扩展——这就是 MUA 想做的事。
