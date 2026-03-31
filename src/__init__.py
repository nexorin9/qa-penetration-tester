"""
QA渗透测试器 (QA System Penetration Test Engine)
医院QA质控规则渗透测试工具

读取医院QA质控规则集，生成能通过规则检查但存在实质缺陷的对抗性模拟病历，
检测质控规则盲点，输出弱点报告和改进建议。
"""

__version__ = "0.1.0"
__author__ = "XUNHUAN-MED Team"

from loguru import logger

# 配置日志
logger.add(
    "logs/qa-penetration.log",
    rotation="10 MB",
    retention="7 days",
    level="INFO",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
)

__all__ = ["logger"]
