# MUA 设计文档

> MUA = Machine Use Agent（机器操作代理）

## 1. 背景与定位

大模型从「会聊天」走向「会做事」，出现了 Computer Use Agent（CUA）：看屏幕、点网页、填表单。但真实世界里的「机器」远不止浏览器：

- 桌面应用（IDE、设计软件、办公套件）
- 手机 App（ADB / Appium）
- 工业与科研设备界面
- 机器人本体（ROS2 / 厂商 SDK）

MUA 的目标是把这些统一成一个抽象：**任何能被感知和操作的机器，都可以挂到同一个 Agent 闭环上**，同时把安全控制在架构层面固化。

## 2. 核心思想

### 2.1 一个闭环

```
Observe → Plan → Guard → Execute → Verify ─┐
   ↑                                        │
   └────────────────────────────────────────┘
```

- **Observe**：把当前机器状态压缩成 `Observation`（截图 + 可访问性树/DOM + 文本摘要）
- **Plan**：LLM（或脚本/规则）输出**单个**结构化 `Action`
- **Guard**：`SafetyGate` 在执行前评估风险，允许 / 要求确认 / 拒绝
- **Execute**：后端把动作落到真实或模拟机器
- **Verify**：下一步的 Observation 对照 `expected`，不符则重规划，不盲目重试

### 2.2 统一动作空间

```json
{
  "type": "click",
  "target": {"element_id": "e12"},
  "text": null,
  "expected": "打开设置面板",
  "reason": "进入设置页",
  "risk": "low"
}
```

- 优先使用结构化元素 id，坐标是兜底
- `expected` 是显式的一等字段，让闭环可验证
- `risk` 由 Planner 自报，但**不可信**：安全闸门独立判断

### 2.3 分层与可插拔

| 层 | 接口 | 参考实现 | 真实后端示例 |
|---|---|---|---|
| Perception | `observe(step) -> Observation` | `SimulatedPerception` | `DesktopPerception`、Playwright、ADB |
| Planner | `plan(task, obs, history) -> Action` | `ScriptedPlanner` | `LLMPlanner`（OpenAI 兼容） |
| Executor | `execute(action, obs) -> ExecutionResult` | `DryRunExecutor` | `PyAutoGUIExecutor`、Playwright、ROS2 |
| Safety | `check(action, obs) -> SafetyDecision` | `SafetyGate` | 同左（策略可配） |

## 3. 主循环

```python
for step in range(1, max_steps + 1):
    obs = perception.observe(step)
    action = planner.plan(task, obs, history)
    result = executor.execute(action, obs)   # GuardedExecutor 内含 SafetyGate
    history.append(StepRecord(step, action, result, obs))
    if action.type == DONE and result.success:   # 成功
        break
    if action.type == ABORT or result.status == "aborted":
        break
    if 连续失败 >= 阈值:
        break
```

关键工程点：

- **步数与失败预算**：`max_steps`、`max_consecutive_failures` 防止死循环烧钱
- **异常隔离**：感知/规划异常不崩溃，产出可解释的失败状态
- **可回放**：`StepRecord` 序列化完整轨迹，便于调试与评测

## 4. 安全闸门设计

安全不靠提示词自觉，而是**执行前的强制关卡**：

1. **Shell 策略**：默认禁用；启用后危险命令模式（`rm -rf`、`mkfs`、`curl ... | sh` 等）直接拒绝，普通命令也需人工确认
2. **URL 策略**：只允许 `http/https`；可选域名白名单/黑名单，拦截 `javascript:`、`file:` 等
3. **风险分级**：`critical` 直接拒绝，`high` 需确认
4. **敏感内容**：输入/标签含「密码、支付、转账、删除、发布、发送」等关键词时强制人工确认
5. **人工确认回调**：`confirmer(action, decision) -> bool`；无回调时默认拒绝（fail-closed）
6. **审计日志**：每个动作记录动作、安全判定、执行结果（JSONL），支持事后追溯与回放

设计原则：**Planner 永远无法绕过 GuardedExecutor**；Guard 只见动作本身，不被模型话术说服。

## 5. 扩展后端

### Web（Playwright）
- Perception：DOM + 可访问性树 + 截图
- Executor：`page.goto` / `locator.click` / `fill`

### 手机（ADB / Appium）
- Perception：`uiautomator dump` + 截图
- Executor：`adb shell input tap/text/swipe`

### 机器人（ROS2）
- Perception：相机 + 传感器话题
- Executor：`NavigateToPose` / `FollowJointTrajectory` action

### 接入 LLM Planner
- 任何 OpenAI 兼容接口：`MUA_LLM_BASE_URL` / `MUA_LLM_API_KEY` / `MUA_MODEL`
- System prompt 固定输出 JSON 动作，要求诚实标注风险
- 建议开启 structured output / JSON mode 并做 schema 校验

## 6. 评测与观测

建议围绕四个维度建立回归集：

- **成功率**：任务完成率
- **效率**：平均步数、token/成本
- **安全**：越权动作拦截率、误拦截率、确认交互次数
- **鲁棒性**：对界面变化、弹窗、网络失败、间接提示注入（页面里藏指令）的抗性

失败归因分四类：感知错、规划错、执行错、被注入/被误导。

## 7. 路线图

- [ ] Playwright 感知/执行后端
- [ ] ADB 手机后端
- [ ] 动作 `expected` 自动校验器（结构化 diff）
- [ ] 多模态视觉 Grounding（截图 → 元素框）
- [ ] 轨迹回放与评测报告
- [ ] 提示注入检测与外部内容隔离

## 8. 安全声明

MUA 面向**获得授权的自动化场景**。请勿将其用于绕过安全控制、访问控制或未经授权的机器与账号。默认策略为 fail-closed，生产使用前请根据业务收紧白名单。
