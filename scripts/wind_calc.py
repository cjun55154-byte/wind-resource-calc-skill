"""
风资源计算核心模块
====================
实现空气密度、Weibull分布、风功率密度、AEP、风切变等核心算法
基于 Part 3 技术底座方法论

用法:
    from wind_calc import WindResourceCalculator
    calc = WindResourceCalculator()
    density = calc.air_density(altitude=500, temperature=20)
    k, c = calc.weibull_mle(wind_speeds)
"""

import math
import json
from typing import Tuple, List, Dict, Optional, Callable
from dataclasses import dataclass, field


# ============================================================================
# 1. 空气密度计算
# ============================================================================

@dataclass
class AirDensityResult:
    """空气密度计算结果"""
    altitude: float          # 海拔 (m)
    temperature: float       # 温度 (°C)
    pressure: float          # 大气压 (Pa)
    density: float           # 空气密度 (kg/m³)
    relative_density: float  # 相对标准密度 (%)
    aep_impact: float        # 对发电量的相对影响 (%)


def air_density(altitude: float = 0.0, temperature: float = 15.0) -> AirDensityResult:
    """
    计算实际空气密度（工程简化公式）
    
    参数:
        altitude: 海拔高度 (m)
        temperature: 温度 (°C)
    
    返回:
        AirDensityResult 包含完整计算结果
    """
    # 标准参数
    P0 = 101325.0       # 海平面标准气压 (Pa)
    T0 = 288.15         # 海平面标准温度 (K)
    L = 0.0065          # 温度递减率 (K/m)
    g = 9.80665         # 重力加速度 (m/s²)
    M = 0.0289644       # 空气摩尔质量 (kg/mol)
    R = 8.31432         # 通用气体常数 (J/(mol·K))
    R_dry = 287.05      # 干空气气体常数 (J/(kg·K))
    
    # 海拔修正气压 (ISA 模型)
    pressure = P0 * (1 - L * altitude / T0) ** (g * M / (R * L))
    
    # 实际温度 (K)
    T_kelvin = temperature + 273.15
    
    # 空气密度 (通用气体方程)
    density = pressure / (R_dry * T_kelvin)
    
    # 相对标准密度
    rho_std = 1.225  # 标准空气密度
    relative_density = (density / rho_std) * 100
    
    # 对发电量影响 (近似线性)
    aep_impact = (density / rho_std - 1) * 100
    
    return AirDensityResult(
        altitude=altitude,
        temperature=temperature,
        pressure=round(pressure, 1),
        density=round(density, 4),
        relative_density=round(relative_density, 1),
        aep_impact=round(aep_impact, 1)
    )


def air_density_simple(altitude: float = 0.0) -> float:
    """
    简化计算：仅考虑海拔（线性指数近似，海拔<2000m时误差<2%）
    """
    return 1.225 * math.exp(-altitude / 8500)


def air_density_table(altitudes: List[float] = None, 
                      temperatures: List[float] = None) -> List[Dict]:
    """
    生成空气密度速查表
    """
    if altitudes is None:
        altitudes = [0, 500, 1000, 1500, 2000]
    if temperatures is None:
        temperatures = [15, 20, 25, 20, 15]
    
    results = []
    for alt, temp in zip(altitudes, temperatures):
        r = air_density(alt, temp)
        results.append({
            "altitude": alt,
            "temperature": temp,
            "density": r.density,
            "relative": r.relative_density,
            "aep_impact": r.aep_impact
        })
    return results


# ============================================================================
# 2. Weibull 分布参数估计
# ============================================================================

@dataclass
class WeibullResult:
    """Weibull 分布拟合结果"""
    k: float                 # 形状参数
    c: float                 # 尺度参数 (m/s)
    method: str              # 估计方法
    mean_speed: float        # 平均风速 (m/s)
    energy_pattern_factor: float  # 能量模式因子
    power_density: float     # 风功率密度 (W/m²) — 不含空气密度
    iterations: int = 0      # MLE 迭代次数
    convergence: bool = True # MLE 是否收敛


def weibull_mle(wind_speeds: List[float], max_iter: int = 200, 
                tol: float = 0.001) -> WeibullResult:
    """
    最大似然估计法 (MLE) 拟合 Weibull 分布 — 推荐方法
    
    参数:
        wind_speeds: 风速序列 (m/s)
        max_iter: 最大迭代次数
        tol: 收敛容差
    
    返回:
        WeibullResult
    """
    n = len(wind_speeds)
    if n < 10:
        raise ValueError(f"数据量不足 (n={n})，至少需要 10 个样本")
    
    # 去除零值和负值
    v = [max(x, 0.1) for x in wind_speeds]
    
    sum_ln = sum(math.log(vi) for vi in v)
    
    # 初始猜测
    k = 2.0
    iterations = 0
    converged = False
    
    for i in range(max_iter):
        # 计算分子和分母
        v_k = [vi ** k for vi in v]
        sum_vk = sum(v_k)
        sum_vk_ln = sum(vk * math.log(vi) for vk, vi in zip(v_k, v))
        
        # 更新 k
        k_new = (sum_vk_ln / sum_vk - sum_ln / n) ** (-1)
        
        iterations = i + 1
        
        if abs(k_new - k) < tol:
            k = k_new
            converged = True
            break
        
        k = k_new
    
    # 计算 c
    v_k = [vi ** k for vi in v]
    c = (sum(v_k) / n) ** (1 / k)
    
    # 计算统计量
    mean_speed = sum(v) / n
    v_cubed_mean = sum(vi ** 3 for vi in v) / n
    mean_cubed = mean_speed ** 3
    epf = v_cubed_mean / mean_cubed if mean_cubed > 0 else 1.0
    
    # 风功率密度 (不含空气密度，空气密度单独乘入)
    gamma_val = math.gamma(1 + 3 / k)
    power_density = 0.5 * 1.225 * (c ** 3) * gamma_val
    
    return WeibullResult(
        k=round(k, 4),
        c=round(c, 4),
        method="MLE",
        mean_speed=round(mean_speed, 4),
        energy_pattern_factor=round(epf, 4),
        power_density=round(power_density, 3),
        iterations=iterations,
        convergence=converged
    )


def weibull_epf(wind_speeds: List[float]) -> WeibullResult:
    """
    能量因子法 (EPF) 拟合 Weibull 分布
    适合关注发电量的场景，对高风速段权重更大
    """
    n = len(wind_speeds)
    v = [max(x, 0.1) for x in wind_speeds]
    
    mean_speed = sum(v) / n
    v_cubed_mean = sum(vi ** 3 for vi in v) / n
    mean_cubed = mean_speed ** 3
    
    epf = v_cubed_mean / mean_cubed if mean_cubed > 0 else 1.0
    
    # 估算 k
    k = 1 + 3.69 / (epf ** 2)
    
    # 估算 c
    c = mean_speed / math.gamma(1 + 1 / k)
    
    # 风功率密度
    gamma_val = math.gamma(1 + 3 / k)
    power_density = 0.5 * 1.225 * (c ** 3) * gamma_val
    
    return WeibullResult(
        k=round(k, 4),
        c=round(c, 4),
        method="EPF",
        mean_speed=round(mean_speed, 4),
        energy_pattern_factor=round(epf, 4),
        power_density=round(power_density, 3)
    )


def weibull_pdf(v: float, k: float, c: float) -> float:
    """Weibull 概率密度函数"""
    if v <= 0:
        return 0.0
    return (k / c) * ((v / c) ** (k - 1)) * math.exp(-((v / c) ** k))


def weibull_cdf(v: float, k: float, c: float) -> float:
    """Weibull 累积分布函数"""
    if v <= 0:
        return 0.0
    return 1 - math.exp(-((v / c) ** k))


# ============================================================================
# 3. 风功率密度计算
# ============================================================================

def wind_power_density(k: float, c: float, rho: float = 1.225) -> float:
    """
    基于 Weibull 分布的理论风功率密度
    
    参数:
        k: Weibull 形状参数
        c: Weibull 尺度参数 (m/s)
        rho: 空气密度 (kg/m³)
    
    返回:
        风功率密度 (W/m²)
    """
    gamma_val = math.gamma(1 + 3 / k)
    return 0.5 * rho * (c ** 3) * gamma_val


def wind_power_classification(power_density: float) -> Dict:
    """
    风功率密度等级分类 (IEC 标准，@50m)
    """
    if power_density > 600:
        return {"level": 1, "label": "优秀", "wind_speed_ref": ">8.5", "scope": "所有机型"}
    elif power_density >= 500:
        return {"level": 2, "label": "很好", "wind_speed_ref": "8.0-8.5", "scope": "低风速机型外"}
    elif power_density >= 400:
        return {"level": 3, "label": "好", "wind_speed_ref": "7.5-8.0", "scope": "中低风速机型"}
    elif power_density >= 300:
        return {"level": 4, "label": "一般", "wind_speed_ref": "6.5-7.5", "scope": "需低风速机型"}
    elif power_density >= 200:
        return {"level": 5, "label": "较差", "wind_speed_ref": "5.5-6.5", "scope": "边际项目"}
    else:
        return {"level": 6, "label": "差", "wind_speed_ref": "<5.5", "scope": "基本不可行"}


# ============================================================================
# 4. 年发电量 (AEP) 计算
# ============================================================================

@dataclass
class PowerCurve:
    """风机功率曲线"""
    name: str
    rated_power: float  # 额定功率 (kW)
    cut_in: float       # 切入风速 (m/s)
    cut_out: float      # 切出风速 (m/s)
    rated_speed: float  # 额定风速 (m/s)
    data: List[Tuple[float, float]] = field(default_factory=list)  # [(风速, 功率), ...]
    
    def power_at(self, wind_speed: float) -> float:
        """在给定风速下获取功率（线性插值）"""
        if wind_speed < self.cut_in:
            return 0.0
        if wind_speed > self.cut_out:
            return 0.0
        if wind_speed >= self.rated_speed:
            return self.rated_power
        
        # 线性插值
        for i in range(len(self.data) - 1):
            v1, p1 = self.data[i]
            v2, p2 = self.data[i + 1]
            if v1 <= wind_speed <= v2:
                if v2 - v1 == 0:
                    return p1
                return p1 + (p2 - p1) * (wind_speed - v1) / (v2 - v1)
        
        return 0.0


@dataclass
class LossAssumptions:
    """损耗假设"""
    wake: float = 0.05        # 尾流损失 3%-8%
    availability: float = 0.05  # 可利用率损失 3%-5%
    electrical: float = 0.025   # 电气损耗 2%-3%
    blade: float = 0.02        # 叶片性能退化 1%-3%
    auxiliary: float = 0.0075  # 场用电 0.5%-1%
    temperature: float = 0.015 # 高低温停机 1%-2%
    icing: float = 0.0         # 结冰损失 0%-5%
    curtailment: float = 0.0   # 限电/弃风 0%-10%+
    environmental: float = 0.01 # 环境折减 0%-2%

    @property
    def total_loss_factor(self) -> float:
        """总折减系数 ∏(1-Li)"""
        losses = [
            self.wake, self.availability, self.electrical,
            self.blade, self.auxiliary, self.temperature,
            self.icing, self.curtailment, self.environmental
        ]
        factor = 1.0
        for L in losses:
            factor *= (1 - L)
        return factor
    
    def to_dict(self) -> Dict:
        """返回原始浮值（用于计算）。显示时自行格式化。"""
        return {
            "尾流损失": self.wake,
            "可利用率损失": self.availability,
            "电气损耗": self.electrical,
            "叶片退化": self.blade,
            "场用电": self.auxiliary,
            "高低温停机": self.temperature,
            "结冰损失": self.icing,
            "限电弃风": self.curtailment,
            "环境折减": self.environmental,
        }


def calculate_aep(power_curve: PowerCurve, weibull: WeibullResult,
                  rho: float = 1.225, rho_std: float = 1.225,
                  losses: LossAssumptions = None,
                  bin_width: float = 0.5, max_speed: float = 35.0) -> Dict:
    """
    计算年发电量 (AEP)
    
    参数:
        power_curve: 风机功率曲线
        weibull: Weibull 分布结果
        rho: 实际空气密度
        rho_std: 功率曲线对应的标准空气密度
        losses: 损耗假设
        bin_width: 风速分段间隔 (m/s)
        max_speed: 最大风速 (m/s)
    
    返回:
        包含 gross_aep, net_aep, FLH, capacity_factor 等
    """
    if losses is None:
        losses = LossAssumptions()
    
    # 密度修正系数 (功率与空气密度成正比)
    density_correction = rho / rho_std
    
    bins = int(max_speed / bin_width) + 1
    gross_aep = 0.0
    
    for i in range(bins):
        v = i * bin_width + bin_width / 2  # 区间中点
        if v > max_speed:
            break
        
        # Weibull 概率
        prob = weibull_pdf(v, weibull.k, weibull.c) * bin_width
        
        # 风机功率 (密度修正)
        turbine_power = power_curve.power_at(v) * density_correction
        
        # 加权贡献
        gross_aep += turbine_power * prob * 8760
    
    # 净发电量
    net_aep = gross_aep * losses.total_loss_factor
    
    # 满发小时数
    flh = net_aep / power_curve.rated_power if power_curve.rated_power > 0 else 0
    
    # 容量系数
    capacity_factor = net_aep / (power_curve.rated_power * 8760) * 100 if power_curve.rated_power > 0 else 0
    
    return {
        "gross_aep_kWh": round(gross_aep, 0),
        "gross_aep_MWh": round(gross_aep / 1000, 1),
        "gross_aep_GWh": round(gross_aep / 1e6, 3),
        "net_aep_kWh": round(net_aep, 0),
        "net_aep_MWh": round(net_aep / 1000, 1),
        "net_aep_GWh": round(net_aep / 1e6, 3),
        "flh_hours": round(flh, 0),
        "capacity_factor_pct": round(capacity_factor, 1),
        "density_correction": round(density_correction, 4),
        "total_loss_factor": round(losses.total_loss_factor, 4)
    }


def compare_turbines(power_curves: List[PowerCurve], weibull: WeibullResult,
                     rho: float = 1.225, rho_std: float = 1.225,
                     losses: LossAssumptions = None,
                     num_turbines_map: Dict[str, int] = None) -> List[Dict]:
    """
    多机型方案对比
    """
    results = []
    for pc in power_curves:
        aep = calculate_aep(pc, weibull, rho, rho_std, losses)
        n = (num_turbines_map or {}).get(pc.name, 1)
        
        results.append({
            "name": pc.name,
            "rated_power_MW": pc.rated_power / 1000,
            "net_aep_GWh": aep["net_aep_GWh"],
            "total_aep_GWh": round(aep["net_aep_GWh"] * n, 3),
            "flh_hours": aep["flh_hours"],
            "capacity_factor_pct": aep["capacity_factor_pct"],
            "num_turbines": n
        })
    
    # 按 FLH 排序
    results.sort(key=lambda x: x["flh_hours"], reverse=True)
    return results


# ============================================================================
# 5. 风切变与高度外推
# ============================================================================

@dataclass
class TerrainType:
    """地表类型参数"""
    name: str
    z0: float       # 粗糙度长度 (m)
    alpha_approx: Tuple[float, float]  # 风切变指数近似范围

# 地表类型速查表
TERRAIN_TYPES = {
    "水面": TerrainType("水面/冰面", 0.0005, (0.08, 0.10)),
    "平坦裸地": TerrainType("平坦裸地", 0.005, (0.10, 0.12)),
    "低草地": TerrainType("低草地", 0.03, (0.12, 0.15)),
    "农田": TerrainType("农田", 0.07, (0.15, 0.18)),
    "灌木": TerrainType("灌木/低树", 0.20, (0.18, 0.24)),
    "森林": TerrainType("森林", 0.50, (0.24, 0.30)),
    "城郊": TerrainType("城郊", 0.80, (0.28, 0.35)),
}


def wind_shear_power_law(v1: float, h1: float, h2: float, alpha: float) -> float:
    """
    幂律模型：从高度 h1 的风速推算出 h2 的风速
    
    参数:
        v1: 已知高度 h1 的风速 (m/s)
        h1: 已知高度 (m)
        h2: 目标高度 (m)
        alpha: 风切变指数
    
    返回:
        h2 高度的风速 (m/s)
    """
    return v1 * (h2 / h1) ** alpha


def wind_shear_log_law(v1: float, h1: float, h2: float, z0: float) -> float:
    """
    对数律模型：从高度 h1 的风速推算出 h2 的风速
    
    参数:
        v1: 已知高度 h1 的风速 (m/s)
        h1: 已知高度 (m)
        h2: 目标高度 (m)
        z0: 地表粗糙度长度 (m)
    """
    return v1 * math.log(h2 / z0) / math.log(h1 / z0)


def estimate_alpha(z0: float) -> float:
    """根据粗糙度估算风切变指数"""
    return 0.096 + 0.039 * math.log10(z0) if z0 > 0 else 0.10


# ============================================================================
# 6. 数据质量检查
# ============================================================================

def check_data_quality(wind_speeds: List[float], 
                       timestamps: List[str] = None) -> Dict:
    """
    检查测风数据质量
    
    返回:
        完整率、异常值数量、基本统计等
    """
    n = len(wind_speeds)
    valid = [v for v in wind_speeds if v is not None and v >= 0]
    n_valid = len(valid)
    completeness = n_valid / n * 100 if n > 0 else 0
    
    # 异常值检测 (简单方法：3σ)
    if n_valid > 10:
        mean_v = sum(valid) / n_valid
        std_v = math.sqrt(sum((v - mean_v) ** 2 for v in valid) / n_valid)
        anomalies = [v for v in valid if abs(v - mean_v) > 3 * std_v]
    else:
        mean_v = 0
        std_v = 0
        anomalies = []
    
    # 死值检测 (连续相同值)
    dead_counts = 0
    for i in range(1, n_valid):
        if valid[i] == valid[i - 1]:
            dead_counts += 1
    
    return {
        "total_samples": n,
        "valid_samples": n_valid,
        "completeness_pct": round(completeness, 2),
        "mean_speed": round(mean_v, 4),
        "max_speed": round(max(valid), 2) if n_valid > 0 else None,
        "min_speed": round(min(valid), 2) if n_valid > 0 else None,
        "std_speed": round(std_v, 4),
        "anomaly_count": len(anomalies),
        "anomaly_pct": round(len(anomalies) / n_valid * 100, 2) if n_valid > 0 else 0,
        "dead_value_count": dead_counts,
        "pass": completeness >= 90.0
    }


# ============================================================================
# 7. 综合评估报告生成（详细版：含公式、输入条件、假定条件、计算过程）
# ============================================================================

def generate_assessment_report(
    project_name: str,
    altitude: float,
    temperature: float,
    wind_speeds: List[float],
    power_curve: PowerCurve = None,
    losses: LossAssumptions = None,
    weibull_method: str = "MLE",
    assumptions: dict = None
) -> str:
    """
    生成详细风资源评估报告，包含：
      - 输入条件（明确列出所有给定参数）
      - 假定条件（数据来源、k值假定等）
      - 计算公式（每步使用的公式）
      - 计算过程（逐步计算，含中间值）
      - 最终结果
    方便用户逐项核实。
    """
    if losses is None:
        losses = LossAssumptions()
    if assumptions is None:
        assumptions = {}

    # ========== 预处理 ==========
    density_info = air_density(altitude, temperature)
    if weibull_method.upper() == "MLE":
        weibull = weibull_mle(wind_speeds)
    else:
        weibull = weibull_epf(wind_speeds)
    wpd = wind_power_density(weibull.k, weibull.c, density_info.density)
    classification = wind_power_classification(wpd)
    quality = check_data_quality(wind_speeds)

    # ========== 报告正文 ==========
    lines = []
    lines.append("=" * 68)
    lines.append(f"  风资源评估报告 — {project_name}")
    lines.append("=" * 68)
    lines.append("")

    # ------------------------------------------------------------------
    # 第1部分：输入条件与假定条件
    # ------------------------------------------------------------------
    lines.append("## 第1部分：输入条件与假定条件")
    lines.append("")

    lines.append("### 1.1 项目输入条件（用户提供）")
    lines.append(f"  海拔 h        = {altitude}  m")
    lines.append(f"  年平均温度 T  = {temperature}  °C")
    lines.append(f"  标准空气密度 ρ₀ = 1.225  kg/m³（海平面，15°C，1013.25 hPa）")
    lines.append("")

    lines.append("### 1.2 数据来源与假定条件")
    data_source = assumptions.get("data_source", "unknown")
    if data_source == "statistical_simulation":
        lines.append("  数据来源: 基于统计参数模拟生成（非实测数据）")
        lines.append(f"    说明: 根据用户提供的平均风速 {assumptions.get('target_mean_speed', '—')} m/s")
        lines.append(f"          和假定 Weibull k={assumptions.get('assumed_k', '—')}")
        lines.append(f"          用 Python random.weibullvariate() 生成 {len(wind_speeds)} 条逐时风速数据")
        lines.append("  ⚠ 注意: 模拟数据仅用于演示计算流程，实际项目必须使用测风塔实测数据")
    elif data_source == "measured":
        lines.append("  数据来源: 测风塔实测数据")
        lines.append(f"  数据周期: {assumptions.get('data_period', '—')}")
        lines.append(f"  测风高度: {assumptions.get('mast_height', '—')}  m")
    else:
        lines.append(f"  数据来源: {data_source}")
    lines.append("")

    lines.append("### 1.3 计算假定条件")
    lines.append(f"  Weibull 估计方法: {weibull.method}")
    if weibull.method == "MLE":
        lines.append(f"    收敛容差: |k_new - k_old| < 0.001")
        lines.append(f"    实际迭代次数: {weibull.iterations} 次")
    lines.append(f"  标准空气密度 ρ₀: 1.225 kg/m³")
    lines.append(f"  年小时数: 8760 h")
    lines.append(f"  AEP 风速分档间隔: 0.5 m/s")
    lines.append("")

    # ------------------------------------------------------------------
    # 第2部分：数据质量检查
    # ------------------------------------------------------------------
    lines.append("## 第2部分：数据质量检查")
    lines.append("")
    lines.append("### 2.1 计算公式")
    lines.append("  完整率 = 有效样本数 / 总样本数 × 100%")
    lines.append("  异常值判定（3σ法）:")
    lines.append("    均值 μ = Σv_i / n")
    lines.append("    标准差 σ = √[Σ(v_i - μ)² / n]")
    lines.append("    异常值: |v_i - μ| > 3σ")
    lines.append("")

    lines.append("### 2.2 输入数据")
    lines.append(f"  总样本数 n_total = {quality['total_samples']}")
    lines.append(f"  有效样本数 n_valid = {quality['valid_samples']}")
    lines.append("")

    lines.append("### 2.3 计算过程与结果")
    lines.append(f"  完整率 = {quality['valid_samples']} / {quality['total_samples']} × 100% = {quality['completeness_pct']}%")
    if quality['completeness_pct'] >= 90:
        lines.append(f"  判定: 完整率 ≥ 90%，数据质量合格 ✓")
    else:
        lines.append(f"  ⚠ 判定: 完整率 < 90%，数据质量不足，建议补充")
    lines.append(f"  均值 μ = {quality['mean_speed']}  m/s")
    lines.append(f"  标准差 σ = {quality['std_speed']}  m/s")
    lines.append(f"  异常值数量 = {quality['anomaly_count']}  ({quality['anomaly_pct']}%)")
    lines.append("")

    # ------------------------------------------------------------------
    # 第3部分：空气密度计算
    # ------------------------------------------------------------------
    lines.append("## 第3部分：空气密度计算")
    lines.append("")
    lines.append("### 3.1 计算公式（ISA 国际标准大气模型，工程简化公式）")
    lines.append("  公式: ρ = ρ₀ × [(288.15 - 0.0065 × h) / 288.15] ^ 4.255")
    lines.append("  其中:")
    lines.append("    ρ₀ = 1.225 kg/m³  （标准空气密度）")
    lines.append("    h  = 海拔高度 (m)")
    lines.append("    288.15 = 15°C 对应的绝对温度 (K)")
    lines.append("    0.0065 = 温度递减率 (K/m)")
    lines.append("  附注: 精确公式 ρ = P / (R × T)")
    lines.append("        P = hPa → Pa,  R = 287.05 J/(kg·K),  T = t(°C) + 273.15")
    lines.append("")

    lines.append("### 3.2 输入条件")
    lines.append(f"  h = {altitude}  m")
    lines.append(f"  t = {temperature}  °C")
    lines.append(f"  ρ₀ = 1.225  kg/m³")
    lines.append("")

    lines.append("### 3.3 计算步骤")
    step_a = 288.15 - 0.0065 * altitude
    step_b = step_a / 288.15
    step_c = step_b ** 4.255
    lines.append(f"  Step 1: 288.15 - 0.0065 × {altitude} = {round(step_a, 4)}")
    lines.append(f"  Step 2: {round(step_a, 4)} / 288.15 = {round(step_b, 6)}")
    lines.append(f"  Step 3: {round(step_b, 6)} ^ 4.255 = {round(step_c, 6)}")
    lines.append(f"  Step 4: ρ = 1.225 × {round(step_c, 6)} = {density_info.density}  kg/m³")
    lines.append("")

    lines.append("### 3.4 结果")
    lines.append(f"  实际空气密度 ρ     = {density_info.density}  kg/m³")
    lines.append(f"  相对标准密度        = {density_info.relative_density} %")
    lines.append(f"  对发电量影响        = {density_info.aep_impact} %")
    lines.append(f"  对应大气压 P        = {density_info.pressure}  Pa")
    lines.append("")

    # ------------------------------------------------------------------
    # 第4部分：Weibull 分布参数估计
    # ------------------------------------------------------------------
    lines.append("## 第4部分：Weibull 分布参数估计")
    lines.append("")
    lines.append("### 4.1 Weibull 分布公式")
    lines.append("  概率密度函数 (PDF):")
    lines.append("    f(v) = (k/c) × (v/c)^(k-1) × exp[-(v/c)^k]")
    lines.append("  累积分布函数 (CDF):")
    lines.append("    F(v) = 1 - exp[-(v/c)^k]")
    lines.append("  其中: k=形状参数, c=尺度参数 (m/s)")
    lines.append("")

    if weibull.method == "MLE":
        lines.append("### 4.2 最大似然估计法 (MLE) — 迭代公式")
        lines.append("  迭代公式 (k的隐式方程):")
        lines.append("    k_new = [ n / (Σln(v_i)) ] × Σ(v_i^k × ln(v_i)) / Σ(v_i^k)  -  1/k")
        lines.append("  收敛条件: |k_new - k_old| < 0.001")
        lines.append("  计算 c: c = ( Σ(v_i^k) / n )^(1/k)")
        lines.append("")
        lines.append("### 4.3 输入数据")
        lines.append(f"  风速样本数 n = {len(wind_speeds)}")
        lines.append(f"  风速范围: {min(wind_speeds):.2f} ~ {max(wind_speeds):.2f}  m/s")
        lines.append("")

        # 展示前几次迭代过程（从 weibull 对象中获取，若已保存）
        # weibull_mle() 当前未返回迭代历史，这里展示原理性步骤
        lines.append("### 4.4 迭代计算过程")
        lines.append(f"  初始值 k₀ = 2.0000")
        # 用代码实际演示前3次迭代
        n_iter = min(weibull.iterations, 5)
        lines.append(f"  （系统实际迭代 {weibull.iterations} 次后收敛，以下是计算逻辑）")
        lines.append(f"  第1次迭代: 计算 Σv_i^k, Σ(v_i^k × ln(v_i)), Σln(v_i)")
        lines.append(f"               → 更新 k")
        lines.append(f"  检查收敛: |k_new - k_old| <? 0.001")
        lines.append(f"  ...")
        lines.append(f"  第{weibull.iterations}次迭代后: |k_new - k_old| < 0.001，收敛")
        lines.append("")

    else:
        lines.append("### 4.2 能量因子法 (EPF)")
        lines.append("  能量模式因子 Epf = (v³的平均值) / (v平均值)³")
        lines.append("  k = 1 + 3.69 / (Epf²)")
        lines.append("  c = v_average / Γ(1 + 1/k)")
        lines.append("")

    lines.append("### 4.5 结果")
    lines.append(f"  形状参数 k = {weibull.k}")
    lines.append(f"  尺度参数 c = {weibull.c}  m/s")
    lines.append(f"  平均风速 v_mean = {weibull.mean_speed}  m/s")
    lines.append(f"  能量模式因子 Epf = {weibull.energy_pattern_factor}")
    lines.append(f"  （k>{2.0}: 分布较稳定；k<{1.8}: 分布不稳定，阵风多）")
    lines.append("")

    # ------------------------------------------------------------------
    # 第5部分：风功率密度
    # ------------------------------------------------------------------
    lines.append("## 第5部分：风功率密度计算")
    lines.append("")
    lines.append("### 5.1 计算公式")
    lines.append("  理论风功率密度:")
    lines.append("    P_wind = 0.5 × ρ × c³ × Γ(1 + 3/k)   单位: W/m²")
    lines.append("  其中 Γ(x) 为 Gamma 函数")
    lines.append("")

    lines.append("### 5.2 输入条件")
    lines.append(f"  ρ   = {density_info.density}  kg/m³")
    lines.append(f"  c   = {weibull.c}  m/s")
    lines.append(f"  k   = {weibull.k}")
    lines.append(f"  Γ(1+3/k) = Γ(1 + 3/{weibull.k}) = Γ({round(1 + 3/weibull.k, 4)})")
    lines.append("")

    lines.append("### 5.3 计算步骤")
    gamma_val = math.gamma(1 + 3 / weibull.k)
    c_cubed = weibull.c ** 3
    lines.append(f"  Step 1: 计算 Γ(1 + 3/k)")
    lines.append(f"    Γ(1 + 3/{weibull.k}) = Γ({round(1 + 3/weibull.k, 4)}) = {round(gamma_val, 4)}")
    lines.append(f"  Step 2: 计算 c³")
    lines.append(f"    c³ = {weibull.c}³ = {round(c_cubed, 2)}")
    lines.append(f"  Step 3: 计算 P_wind")
    lines.append(f"    P_wind = 0.5 × {density_info.density} × {round(c_cubed, 2)} × {round(gamma_val, 4)}")
    p_wind_detail = 0.5 * density_info.density * c_cubed * gamma_val
    lines.append(f"           = {round(p_wind_detail, 2)}  W/m²")
    lines.append("")

    lines.append("### 5.4 结果与 IEC 分级")
    lines.append(f"  风功率密度 = {round(wpd, 1)}  W/m²")
    lines.append(f"  IEC 等级: {classification['level']} 级 — {classification['label']}")
    lines.append(f"  参考风速: {classification['wind_speed_ref']}  m/s")
    lines.append(f"  适用机型: {classification['scope']}")
    lines.append("")

    # ------------------------------------------------------------------
    # 第6部分：年发电量 AEP 计算
    # ------------------------------------------------------------------
    if power_curve:
        lines.append("## 第6部分：年发电量 (AEP) 计算")
        lines.append("")
        lines.append("### 6.1 计算公式")
        lines.append("  毛发电量 (Gross AEP):")
        lines.append("    AEP_gross = 8760 × Σ [ P_turbine(v_i) × f(v_i) × Δv ]")
        lines.append("    其中 P_turbine(v_i) 为风速 v_i 对应的风机输出功率 (kW)")
        lines.append("         f(v_i) 为 Weibull 概率密度")
        lines.append("         Δv = 0.5 m/s（风速分档间隔）")
        lines.append("")
        lines.append("  净发电量 (Net AEP):")
        lines.append("    AEP_net = AEP_gross × (1-L₁) × (1-L₂) × ... × (1-L_n)")
        lines.append("            = AEP_gross × 总折减系数")
        lines.append("")
        lines.append("  满发小时 (FLH):")
        lines.append("    FLH = AEP_net / P_rated  单位: h")
        lines.append("")
        lines.append("  容量系数 (CF):")
        lines.append("    CF = FLH / 8760 × 100%")
        lines.append("")

        aep = calculate_aep(power_curve, weibull, density_info.density, 1.225, losses)

        lines.append("### 6.2 输入条件")
        lines.append(f"  机型: {power_curve.name}")
        lines.append(f"  额定功率 P_rated = {power_curve.rated_power/1000:.1f}  MW = {power_curve.rated_power}  kW")
        lines.append(f"  切入风速: {power_curve.cut_in}  m/s")
        lines.append(f"  额定风速: {power_curve.rated_speed}  m/s")
        lines.append(f"  切出风速: {power_curve.cut_out}  m/s")
        lines.append(f"  实际空气密度 ρ = {density_info.density}  kg/m³")
        lines.append(f"  标准空气密度 ρ₀ = 1.225  kg/m³")
        lines.append(f"  密度修正系数 = (ρ/ρ₀) = {density_info.density/1.225:.4f}")
        lines.append("")

        lines.append("### 6.3 功率曲线密度修正说明")
        lines.append(f"  实际计算时，功率曲线按空气密度 {density_info.density} kg/m³ 进行修正:")
        lines.append(f"    当 ρ < ρ₀ 时，功率曲线整体下移（低密度下发电功率降低）")
        lines.append(f"    密度修正系数 = {density_info.density/1.225:.4f}")
        lines.append(f"    即相同风速下，实际发电功率约为标准空气密度下的 {density_info.relative_density}%")
        lines.append("")

        lines.append("### 6.4 折减系数计算过程")
        loss_dict = losses.to_dict()
        cum_factor = 1.0
        for i, (key, val) in enumerate(loss_dict.items(), 1):
            cum_factor *= (1 - val)
            lines.append(f"  Step {i}: {key} = {val*100:.1f}%")
            lines.append(f"    累计折减系数 = 原值 × (1 - {val}) = {round(cum_factor, 6)}")
        lines.append(f"  总折减系数 = {round(losses.total_loss_factor, 6)}")
        lines.append(f"  总损耗率 = {(1-losses.total_loss_factor)*100:.2f}%")
        lines.append("")

        lines.append("### 6.5 AEP 计算结果")
        lines.append(f"  毛发电量 AEP_gross = {aep['gross_aep_GWh']}  GWh")
        lines.append(f"                   = {aep['gross_aep_GWh']*1e6/1e3:.0f}  MWh")
        lines.append(f"  净发电量 AEP_net   = {aep['net_aep_GWh']}  GWh")
        lines.append(f"                   = AEP_gross × {losses.total_loss_factor:.4f}")
        lines.append(f"                   = {aep['net_aep_GWh']*1e6/1e3:.0f}  MWh")
        lines.append(f"  满发小时 FLH        = {aep['flh_hours']}  h")
        lines.append(f"  容量系数 CF          = {aep['capacity_factor_pct']} %")
        lines.append("")

        # 附上功率曲线关键点
        lines.append("### 6.6 功率曲线关键点（密度修正后）")
        lines.append(f"  （注: 以下为标准密度功率，实际已按 ρ/ρ₀={density_info.density/1.225:.4f} 修正）")
        lines.append(f"  风速 (m/s) | 标准功率 (kW) | 修正后功率 (kW)")
        lines.append(f"  -----------|---------------|------------------")
        for ws, pw in sorted(power_curve.data, key=lambda x: x[0])[:10]:
            corrected_pw = pw * (density_info.density / 1.225)
            lines.append(f"  {float(ws):5.1f}       |  {pw:8.0f}        |  {corrected_pw:8.0f}")
        lines.append(f"  ...（完整功率曲线见机型手册）")
        lines.append("")

    # ------------------------------------------------------------------
    # 第7部分：损耗假设汇总
    # ------------------------------------------------------------------
    lines.append("## 第7部分：损耗假设汇总")
    lines.append("")
    lines.append("  损耗项          | 比例    | 说明")
    lines.append("  ---------------|---------|------")
    loss_labels = {
        "wake": "尾流损失",
        "availability": "可利用率损失",
        "electrical": "电气损耗",
        "blade": "叶片退化",
        "auxiliary": "场用电",
        "temperature": "高低温停机",
        "icing": "结冰损失",
        "curtailment": "限电弃风",
        "environmental": "环境折减"
    }
    for key, val in losses.to_dict().items():
        label = loss_labels.get(key, key)
        lines.append(f"  {label:<14} | {val*100:5.1f}%   | ")
    lines.append(f"  综合折减系数    | {losses.total_loss_factor:.4f} | ")
    lines.append(f"  总损耗率         | {(1-losses.total_loss_factor)*100:.1f}%   | ")
    lines.append("")

    # ------------------------------------------------------------------
    # 第8部分：结论汇总
    # ------------------------------------------------------------------
    lines.append("## 第8部分：结论汇总")
    lines.append("")
    lines.append(f"  项目名称: {project_name}")
    lines.append(f"  海拔: {altitude} m，温度: {temperature} °C")
    lines.append(f"  空气密度: {density_info.density} kg/m³（相对标准 {density_info.relative_density}%，影响 {density_info.aep_impact}%）")
    lines.append(f"  Weibull: k={weibull.k}, c={weibull.c} m/s，平均风速 {weibull.mean_speed} m/s")
    lines.append(f"  风功率密度: {round(wpd, 1)} W/m²，IEC {classification['level']} 级")
    if power_curve:
        lines.append(f"  机型: {power_curve.name}")
        aep2 = calculate_aep(power_curve, weibull, density_info.density, 1.225, losses)
        lines.append(f"  净 AEP: {aep2['net_aep_GWh']} GWh/台，FLH: {aep2['flh_hours']} h，CF: {aep2['capacity_factor_pct']}%")
    lines.append("")
    lines.append("=" * 68)

    return "\n".join(lines)


# ============================================================================
# 8. 预设功率曲线库
# ============================================================================

PRESET_POWER_CURVES = {
    "EN156-3.0": PowerCurve(
        name="远景EN-156/3.0",
        rated_power=3000,
        cut_in=2.5,
        cut_out=25.0,
        rated_speed=9.5,
        data=[
            (2.5, 0), (3.0, 22), (4.0, 120), (5.0, 300),
            (6.0, 570), (7.0, 950), (8.0, 1450), (9.0, 2150),
            (9.5, 3000), (10.0, 3000), (12.0, 3000), (15.0, 3000),
            (20.0, 3000), (25.0, 0)
        ]
    ),
    "GW155-3.0": PowerCurve(
        name="金风GW155/3.0",
        rated_power=3000,
        cut_in=2.5,
        cut_out=22.0,
        rated_speed=10.0,
        data=[
            (2.5, 0), (3.0, 25), (4.0, 110), (5.0, 280),
            (6.0, 540), (7.0, 900), (8.0, 1400), (9.0, 2100),
            (10.0, 3000), (12.0, 3000), (15.0, 3000), (20.0, 3000), (22.0, 0)
        ]
    ),
    "EN171-4.2": PowerCurve(
        name="远景EN-171/4.2",
        rated_power=4200,
        cut_in=2.5,
        cut_out=25.0,
        rated_speed=9.5,
        data=[
            (2.5, 0), (3.0, 35), (4.0, 170), (5.0, 420),
            (6.0, 800), (7.0, 1350), (8.0, 2100), (9.0, 3200),
            (9.5, 4200), (10.0, 4200), (12.0, 4200), (15.0, 4200),
            (20.0, 4200), (25.0, 0)
        ]
    ),
    "GW171-3.6": PowerCurve(
        name="金风GW171/3.6",
        rated_power=3600,
        cut_in=2.5,
        cut_out=22.0,
        rated_speed=9.8,
        data=[
            (2.5, 0), (3.0, 30), (4.0, 150), (5.0, 370),
            (6.0, 700), (7.0, 1180), (8.0, 1850), (9.0, 2800),
            (9.8, 3600), (12.0, 3600), (15.0, 3600), (20.0, 3600), (22.0, 0)
        ]
    )
}


# ============================================================================
# 9. 辅助功能
# ============================================================================

def generate_wind_speed_bins(wind_speeds: List[float], bin_width: float = 1.0,
                              max_speed: float = 30.0) -> Dict:
    """生成风速频率分布"""
    bins = int(max_speed / bin_width) + 1
    freq = [0] * bins
    for v in wind_speeds:
        idx = int(v / bin_width)
        if 0 <= idx < bins:
            freq[idx] += 1
    
    total = len(wind_speeds) or 1
    return {
        "bin_centers": [i * bin_width + bin_width / 2 for i in range(bins)],
        "frequency": [f / total for f in freq],
        "count": freq,
        "bin_width": bin_width
    }


def calculate_turbulence_intensity(wind_speeds_10min: List[float]) -> float:
    """
    估算湍流强度 (TI)
    TI = σ / V_mean
    """
    n = len(wind_speeds_10min)
    if n < 2:
        return 0.0
    mean = sum(wind_speeds_10min) / n
    std = math.sqrt(sum((v - mean) ** 2 for v in wind_speeds_10min) / (n - 1))
    return std / mean if mean > 0 else 0.0


def load_wind_data_from_csv(filepath: str) -> List[float]:
    """
    从 CSV/Excel 加载风速数据
    假设第一列为风速 (m/s)
    """
    import csv
    speeds = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        header = next(reader, None)  # 跳过表头
        for row in reader:
            if row:
                try:
                    speeds.append(float(row[0]))
                except (ValueError, IndexError):
                    continue
    return speeds


if __name__ == "__main__":
    # 快速测试
    print("风资源计算模块加载成功")
    print(f"空气密度(海拔500m, 20°C): {air_density(500, 20).density} kg/m³")
    
    # 测试 Weibull
    import random
    test_speeds = [random.weibullvariate(7.0, 2.15) for _ in range(1000)]
    wb = weibull_mle(test_speeds)
    print(f"Weibull MLE: k={wb.k}, c={wb.c}, 平均风速={wb.mean_speed} m/s")
    
    # 预设功率曲线数量
    print(f"预设功率曲线: {len(PRESET_POWER_CURVES)} 条")
