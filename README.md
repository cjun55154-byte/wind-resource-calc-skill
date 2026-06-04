# 风资源计算 WorkBuddy Skill

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

风电项目风资源评估与年发电量 (AEP) 计算。适用于 WorkBuddy AI 助手平台。

## 适用场景

- 测风塔数据分析与质量检查
- Weibull 分布参数拟合（MLE / EPF）
- 空气密度计算（ISA 标准大气模型）
- 风功率密度与 IEC 等级分类
- 年发电量 (AEP) 逐 bin 计算
- 多机型方案对比与推荐
- 标准化风资源评估报告生成

## 安装

### 用户级安装（所有项目可用）

```bash
git clone https://github.com/YOUR_USERNAME/wind-resource-calc.git
cp -r wind-resource-calc ~/.workbuddy/skills/
```

### 项目级安装（仅当前项目）

```bash
cp -r wind-resource-calc your-project/.workbuddy/skills/
```

## 使用方式

在 WorkBuddy 对话中输入以下任一触发词即可自动激活：

- "风资源评估" / "风电项目" / "测风数据" / "Weibull"
- "发电量计算" / "AEP计算" / "机型比选"
- "wind resource" / "wind farm"

### 快速示例

```
评估一个云南高原风电项目：
- 海拔：1800 m
- 年均温度：12 °C
- 平均风速：7.2 m/s
```

## 计算能力

| 模块 | 算法 | 输出 |
|------|------|------|
| 空气密度 | ISA 标准大气模型 | ρ, P, 相对标准密度, 发电量影响 |
| Weibull | MLE 最大似然法 / EPF 能量因子法 | k, c, 平均风速, Epf |
| 风功率密度 | 0.5ρc³Γ(1+3/k) | WPD (W/m²), IEC 分级 |
| AEP | 逐 bin 积分 + 密度修正 + 折减链 | 毛/净发电量, FLH, 容量系数 |
| 机型比选 | 多机型 AEP 并行计算 | FLH 排序, 年发电量对比 |

## 预设功率曲线

| 键名 | 机型 | 额定功率 |
|------|------|---------|
| EN156-3.0 | 远景 EN-156 | 3.0 MW |
| GW155-3.0 | 金风 GW155 | 3.0 MW |
| EN171-4.2 | 远景 EN-171 | 4.2 MW |
| GW171-3.6 | 金风 GW171 | 3.6 MW |

## 文件结构

```
wind-resource-calc/
├── SKILL.md              # WorkBuddy Skill 定义
├── README.md             # 项目说明
├── scripts/
│   ├── wind_calc.py      # 核心计算模块
│   └── verify_wind_resource.py  # 逐步验证脚本
└── references/
    └── methodology.md    # 公式参考与速查表
```

## 依赖

- Python 3.9+
- 无第三方依赖（仅标准库 math, csv）

## 许可

MIT License
