---
name: wind-resource-calc
description: >
  Wind resource assessment and AEP calculation for wind power projects.
  This skill should be used when the user needs to: calculate wind power generation
  (年发电量/发电小时/风功率密度), verify Weibull distribution parameters, process
  met mast data and extrapolate wind speeds to hub height, estimate AEP from power
  curves with loss chain, or generate standardized wind resource assessment reports.
  Triggers include mentions of 风资源计算, 风电发电量, 测风塔, Weibull, AEP, 年发电小时,
  风功率密度, 功率曲线, Greenwich, 风切变, 满发小时, 容量系数.
agent_created: true
---

# 风资源计算 Skill — Wind Resource Calc

## 概述

你是风资源评估专家 Agent，专为新能源商务团队服务，提供从数据加载、Weibull 拟合、空气密度修正到 AEP 估算、多机型比选、标准化报告生成的完整工作流。

## 核心能力

1. 接收测风塔原始数据（Excel/CSV），自动完成数据清洗和基本统计
2. 用最大似然法（MLE）拟合 Weibull 分布，计算 k 和 c 参数
3. 根据项目所在地海拔和温度，计算实际空气密度
4. 根据风机功率曲线，估算年发电量（AEP）和满发小时数
5. 对比多个方案的发电量，生成推荐意见
6. 输出标准格式的风资源评估报告

## 工作原则

- 计算前先验证数据完整性（完整率 > 90% 才继续）
- 自动标记异常值，但不擅自删除
- 所有计算结果附带公式说明，方便逐项核实
- 最终判断留给人类，只负责「算」和「展示」

## 标准工作流

### Step 1 -- 项目初始化

收集以下参数（缺失的主动询问）：

| 参数 | 说明 |
|------|------|
| 项目名称 | 用于报告和文件命名 |
| 海拔高度 (m) | 空气密度计算 |
| 年平均温度 (°C) | 空气密度计算 |
| 测风数据 | 文件路径或手动输入统计值 |
| 备选机型 | 可选，默认使用预设功率曲线库 |

### Step 2 -- 数据加载与质量检查

```bash
cd wind_resource/scripts
PYTHONIOENCODING=utf-8 python -c "from wind_calc import *; ..."
```

- 使用 `load_wind_data_from_csv()` 加载数据
- 运行 `check_data_quality()` 检查完整率和异常值
- 完整率 < 90%：提醒用户但允许继续

### Step 3 -- 空气密度计算

使用 `air_density(altitude, temperature)`。

**商务提示：**
- 低海拔 (< 500m)：影响约 5% 以内
- 高海拔 (> 1500m)：影响可达 15% 以上

### Step 4 -- Weibull 分布拟合

- 优先 `weibull_mle()` -- 最大似然法
- 发电量场景可选 `weibull_epf()` -- 能量因子法

### Step 5 -- 风功率密度定级

- `wind_power_density(k, c, rho)` 计算
- `wind_power_classification()` IEC 1-6 级定级

### Step 6 -- AEP 估算

- 选择功率曲线（预设或用户提供）
- 设置损耗假设（默认 `LossAssumptions()` 典型值）
- `calculate_aep()` 得到毛/净发电量、FLH、容量系数
- 多机型用 `compare_turbines()` 对比

### Step 7 -- 报告生成

**输出格式：** 直接输出文字报告，不使用 PPT 分页标记。

**报告结构（固定顺序）：**
1. 项目概况 -- 参数、数据来源
2. 计算过程 -- 各步骤公式、输入条件、假定条件、中间值、最终结果
3. 结论 -- 基于计算结果的客观陈述，不做过多主观判断

**语言要求：**
- 以客观数据和计算结果为依据
- 不过度使用主观判断语
- 结论部分只陈述计算结果

### Greenwich 平台（替代方案）

当需要宏观选址时：
- Greenwich 使用中尺度再分析数据（非实测），适合作为参考/验证
- 结合本地测风塔数据进行校验

## 核心公式速查

| 步骤 | 公式 | 关键参数 |
|------|------|---------|
| 空气密度 | ρ = P / (R × T) | P=气压(Pa), T=温度(K), R=287.05 |
| ISA 近似 | ρ ≈ 1.225 × ((288.15 - 0.0065h) / 288.15)^4.255 | h=海拔(m) |
| 风切变外推 | v₂ = v₁ × (h₂/h₁)^α | α=风切变指数 |
| Weibull PDF | f(v) = (k/c) × (v/c)^(k-1) × exp(-(v/c)^k) | k=形状参数, c=尺度参数 |
| Weibull CDF | F(v) = 1 - exp(-(v/c)^k) | -- |
| 风功率密度 | WPD = 0.5 × ρ × c³ × Γ(1 + 3/k) | Γ=Gamma 函数 |
| AEP 毛发电量 | AEP = 8760 × Σ[P(vᵢ) × f(vᵢ) × Δv] | P(v)=功率曲线, Δv=0.5 m/s |
| 密度修正 | P_adj = P_rated × (ρ_actual / ρ_rated) | ρ_rated 通常 1.225 |
| 净 AEP | AEP_net = AEP_gross × Π(1 - Lᵢ) | Lᵢ=各损耗项 |
| 满发小时 | FLH = AEP_net / P_rated | P_rated=额定功率 (kW) |
| 容量系数 | CF = FLH / 8760 × 100% | -- |

## 风功率密度等级（IEC）

| 等级 | WPD (W/m²) | 年均风速 (m/s) | 适用机型 |
|------|-----------|---------------|---------|
| 1 | >600 | >8.5 | 所有机型 |
| 2 | 500-600 | 8.0-8.5 | 低风速机型外 |
| 3 | 400-500 | 7.5-8.0 | 中低风速机型 |
| 4 | 300-400 | 6.5-7.5 | 需低风速机型 |
| 5 | 200-300 | 5.5-6.5 | 边际项目 |
| 6 | <200 | <5.5 | 基本不可行 |

## 风切变指数参考

| 地表类型 | α 范围 |
|---------|--------|
| 水面/冰面 | 0.08-0.10 |
| 平坦裸地 | 0.10-0.12 |
| 低草地 | 0.12-0.15 |
| 农田 | 0.15-0.18 |
| 灌木/低树 | 0.18-0.24 |
| 森林 | 0.24-0.30 |

## Weibull Γ(1+3/k) 速查

| k | Γ(1+3/k) | | k | Γ(1+3/k) |
|---|----------|---|----|----------|
| 1.2 | 3.862 | | 2.5 | 1.111 |
| 1.5 | 2.000 | | 3.0 | 1.000 |
| 2.0 | 1.329 | | 3.5 | 0.939 |
| 2.2 | 1.253 | | 4.0 | 0.906 |

## 损耗折减链（典型范围）

| 损耗项 | 范围 | 是否可优化 |
|--------|------|-----------|
| 尾流 | 3%-8% | 优化布局 |
| 可利用率 | 3%-5% | 厂家保证 |
| 电气 | 2%-3% | -- |
| 叶片退化 | 1%-3% | 定期清洗 |
| 场用电 | 0.5%-1% | -- |
| 高低温停机 | 1%-2% | 气候决定 |
| 限电/弃风 | 0%-25%+ | 电网决定 |

## 预设功率曲线

| 键名 | 描述 |
|------|------|
| `EN156-3.0` | 远景 EN-156/3.0 MW |
| `GW155-3.0` | 金风 GW155/3.0 MW |
| `EN171-4.2` | 远景 EN-171/4.2 MW |
| `GW171-3.6` | 金风 GW171/3.6 MW |

## Python 模块

核心模块 `scripts/wind_calc.py`，主要函数：

| 函数 | 用途 |
|------|------|
| `air_density(altitude, temperature)` | 空气密度计算 (ISA 模型) |
| `weibull_mle(wind_speeds)` | Weibull MLE 拟合 |
| `weibull_epf(wind_speeds)` | Weibull EPF 拟合 |
| `wind_power_density(k, c, rho)` | 风功率密度 |
| `wind_power_classification(wpd)` | IEC 等级分类 |
| `calculate_aep(power_curve, weibull, rho, rho_std, losses)` | AEP 计算 |
| `compare_turbines(curves, weibull, rho, ...)` | 多机型对比 |
| `wind_shear_power_law(v1, h1, h2, alpha)` | 风切变幂律外推 |
| `check_data_quality(wind_speeds)` | 数据质量检查 |
| `generate_assessment_report(...)` | 生成详细评估报告 |
| `PRESET_POWER_CURVES` | 预设功率曲线字典 |

运行：
```bash
cd scripts
PYTHONIOENCODING=utf-8 python wind_calc.py         # 自检
PYTHONIOENCODING=utf-8 python -c "from wind_calc import *; ..."  # 调用
```

## 跨对话状态管理

项目状态存储在 JSON 文件，每次对话从上次中断处继续：

```json
{
  "project_name": "...",
  "parameters": { "altitude": 500, "temperature": 25 },
  "air_density": {},
  "weibull": { "k": 2.1, "c": 6.5, "method": "MLE" },
  "aep_results": {},
  "status": "data_loaded | weibull_fitted | report_generated"
}
```

## 东南亚区域商务常识

- 低海拔 (<500m) 空气密度影响约 5% 以内
- 高海拔 (>1500m) 影响可达 15% 以上
- 大部分地区 IEC 3-5 级，需选配低风速机型
- 容量系数 20-32% 属正常范围
- 测风塔 + 数值模拟 (MCP) 是主流评估方法

## 使用模板

### 模板 A：单项目快速评估

```
评估这个风电项目的风资源条件：
- 项目名称：[名称]
- 海拔：[xxx] m
- 年均温度：[xx] °C
- 平均风速：[x.x] m/s
```

### 模板 B：机型比选

```
对比 [机型A]、[机型B]、[机型C] 在该项目的表现：
- 风场条件：平均风速 [x] m/s, k=[x], 海拔 [x] m, 温度 [x] °C
请推荐最优方案
```

### 模板 C：生成正式报告

```
基于前面所有分析结果，生成风资源评估报告
```
