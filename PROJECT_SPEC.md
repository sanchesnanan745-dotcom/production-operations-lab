# 生产运作与控制教学实验平台项目规格

## 1. 产品目标

《生产运作与控制教学实验平台》是一个面向本科《生产运作与控制》课程的本地教学实验系统。系统以“USB 桌面小风扇”为预置案例，帮助学生按业务流程完成需求预测、生产计划、物料需求、产能分析、库存策略、综合决策和实验报告。

核心教学目标：

1. 理解预测需求如何影响生产计划；
2. 理解生产计划如何影响物料需求和产能负荷；
3. 区分 BOM 与工艺路线分别解决的问题；
4. 区分毛需求、净需求、EOQ、安全库存和订货点；
5. 理解成本、交付、库存和产能之间的权衡关系。

## 2. 完整业务流程

1. 创建或选择实验方案；
2. 阅读 USB 桌面小风扇案例概览；
3. 录入或调整历史销量，选择预测方法并生成需求预测；
4. 基于预测需求制定主生产计划；
5. 根据 BOM 展开物料毛需求，结合库存和在途订单计算净需求；
6. 根据工艺路线与工作中心能力分析产能负荷；
7. 基于需求、提前期、成本参数计算库存策略；
8. 在成本、交付、库存、产能约束之间进行综合决策；
9. 生成实验报告，记录关键参数、计算结果和决策说明。

## 3. 页面地图

首页

实验管理：

- 开始新实验
- 我的实验

当前实验：

- 1 案例概览
- 2 需求预测
- 3 生产计划
- 4 物料需求
- 5 产能分析
- 6 库存策略
- 7 综合决策
- 8 实验报告

其他：

- 基础数据
- 帮助中心

当没有选中实验方案时，当前实验相关页面仍可打开，但必须提示“请先创建或选择一个实验方案”。

## 4. 核心对象

- Scenario：实验方案。保存学生创建的实验上下文、案例名称、当前状态和更新时间。
- Case：教学案例。当前预置案例为 USB 桌面小风扇。
- Product：产品。案例主产品为 USB 桌面小风扇。
- BOM：物料清单。描述生产一个成品需要哪些部件和数量。
- Routing：工艺路线。描述产品或部件经过哪些工序、工作中心、标准工时和准备时间。
- WorkCenter：工作中心。描述每日可用工时、效率和能力约束。
- Forecast：需求预测结果。由历史需求和预测方法生成。
- ProductionPlan：生产计划。描述每期计划产量。
- MaterialRequirement：物料需求。包括毛需求、预计可用库存和净需求。
- InventoryPolicy：库存策略。包括 EOQ、安全库存、订货点和补货批量。
- Decision：综合决策。记录学生最终选择及成本、交付、库存、产能表现。
- Report：实验报告。汇总输入、输出、图表和反思。

## 5. 模块状态

- `not_started`：模块尚未开始。
- `draft`：模块已有草稿输入或临时计算，但尚未确认。
- `completed`：模块已确认正式结果。
- `stale`：上游正式结果发生变化，导致本模块结果需要重新计算或确认。
- `risk`：模块结果存在明显风险，例如缺料、超产能、库存过高或交付不足。

## 6. 上游变化导致下游结果失效的规则

正式结果变更必须触发下游模块状态更新：

- 需求预测变更后：生产计划、物料需求、产能分析、库存策略、综合决策、实验报告标记为 `stale`。
- 生产计划变更后：物料需求、产能分析、库存策略、综合决策、实验报告标记为 `stale`。
- BOM 或库存基础数据变更后：物料需求、库存策略、综合决策、实验报告标记为 `stale`。
- 工艺路线或工作中心能力变更后：产能分析、综合决策、实验报告标记为 `stale`。
- 库存策略变更后：综合决策、实验报告标记为 `stale`。
- 综合决策变更后：实验报告标记为 `stale`。

页面允许查看 `stale` 数据，但必须清楚提示学生该结果依赖的上游数据已变化。

## 7. 正式值和模拟值必须分离

系统必须区分正式值和模拟值：

- 正式值：学生点击确认或保存为正式结果后进入数据库，参与下游模块计算和报告。
- 模拟值：用于课堂试算、敏感性分析、临时图表展示，不直接覆盖正式值。

实现要求：

- 正式业务数据必须保存到 SQLite；
- `st.session_state` 只保存当前页面状态、当前方案 ID、临时输入和导航信息；
- 模拟结果可以临时保存在 `st.session_state`，但保存为正式值时必须写入数据库；
- 后续表设计应使用字段或独立表明确区分 `official` 与 `simulation`。

## 8. 所有关键计算公式

### 需求预测

简单移动平均：

```text
Forecast_t = (Demand_{t-1} + Demand_{t-2} + ... + Demand_{t-n}) / n
```

加权移动平均：

```text
Forecast_t = sum(Weight_i * Demand_{t-i})
```

指数平滑：

```text
Forecast_t = alpha * Demand_{t-1} + (1 - alpha) * Forecast_{t-1}
```

预测误差：

```text
Error_t = Demand_t - Forecast_t
MAD = average(abs(Error_t))
MSE = average(Error_t^2)
MAPE = average(abs(Error_t / Demand_t)) * 100%
```

### 生产计划

预计期末库存：

```text
EndingInventory_t = BeginningInventory_t + PlannedProduction_t - ForecastDemand_t
```

可承诺量：

```text
ATP = AvailableInventory + ScheduledReceipts - CustomerOrders
```

### 物料需求

BOM 展开：

```text
GrossRequirement_component = ParentPlannedOrderRelease * QuantityPerParent
```

净需求：

```text
NetRequirement_t = max(0, GrossRequirement_t + SafetyStock - ProjectedAvailable_t - ScheduledReceipts_t)
```

计划订单接收：

```text
PlannedOrderReceipt_t = lot_size(NetRequirement_t)
```

计划订单下达：

```text
PlannedOrderRelease_t = PlannedOrderReceipt_{t + LeadTime}
```

### 产能分析

负荷工时：

```text
LoadHours = PlannedQuantity * StandardRunTime + SetupTime
```

可用能力：

```text
AvailableCapacity = WorkHoursPerDay * WorkDays * Efficiency
```

负荷率：

```text
Utilization = LoadHours / AvailableCapacity
```

### 库存策略

经济订货批量：

```text
EOQ = sqrt((2 * AnnualDemand * OrderingCost) / HoldingCostPerUnitPerYear)
```

安全库存：

```text
SafetyStock = z * sigma_demand_during_lead_time
```

订货点：

```text
ReorderPoint = AverageDemandDuringLeadTime + SafetyStock
```

总库存相关成本：

```text
TotalCost = OrderingCost * AnnualDemand / OrderQuantity + HoldingCost * OrderQuantity / 2
```

### 综合决策

总成本可由生产成本、采购成本、订货成本、持有成本、缺货成本、加班成本和延期交付成本组成：

```text
TotalDecisionCost = ProductionCost + PurchaseCost + OrderingCost + HoldingCost + ShortageCost + OvertimeCost + DelayCost
```

服务水平：

```text
ServiceLevel = OnTimeFulfilledDemand / TotalDemand
```

## 9. USB 桌面小风扇案例基础说明

案例产品为 USB 桌面小风扇，面向夏季促销场景。产品由风扇外壳、电机、扇叶、USB 线、电路板、开关、包装盒等部件组成。

教学假设：

- 产品需求具有季节性和促销波动；
- 部分关键部件有采购提前期；
- 装配和测试工序共享有限产能；
- 学生需要在库存成本、缺货风险、交付表现和产能负荷之间做取舍；
- 后续开发会提供预置历史需求、BOM、工艺路线、库存和成本参数。

## 10. 后续开发轮次说明

第一轮：完成项目骨架、数据库基础、导航、统一布局和基础测试。

第二轮：完成案例基础数据、数据库种子、实验方案创建和选择的完整交互。

第三轮：完成需求预测模块，包括数据录入、预测方法、误差分析和正式结果保存。

第四轮：完成生产计划和物料需求模块，包括 BOM 展开和 MRP 基础逻辑。

第五轮：完成产能分析和库存策略模块，包括工艺路线、工作中心负荷、EOQ、安全库存和订货点。

第六轮：完成综合决策、实验报告、图表汇总和 Excel 导出。
