"""pytest 配置：将 src 目录加入模块搜索路径"""
import sys
from pathlib import Path

# tests/ 的父目录是项目根目录，其下的 src/ 是包目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
    sys.path.insert(0, str(PROJECT_ROOT))
