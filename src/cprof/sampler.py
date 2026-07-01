"""采样引擎

通过 Linux perf_event_open 系统调用进行 timer-based CPU 采样。

设计:
    - 使用 PERF_TYPE_SOFTWARE + PERF_COUNT_SW_CPU_CLOCK 做 timer 采样
    - 采集 PERF_SAMPLE_IP | PERF_SAMPLE_TID | PERF_SAMPLE_CALLCHAIN
    - 默认 99 Hz (避免与 100 Hz 系统 tick 共振)
    - 通过 Python ctypes 直接调用 syscall
"""

import ctypes
import ctypes.util
import os
import struct

# === perf_event_open 常量和结构体定义 ===

# perf_type_id
PERF_TYPE_HARDWARE = 0
PERF_TYPE_SOFTWARE = 1

# perf_sw_ids
PERF_COUNT_SW_CPU_CLOCK = 0
PERF_COUNT_SW_TASK_CLOCK = 1
PERF_COUNT_SW_CONTEXT_SWITCHES = 2

# perf_event_sample_format
PERF_SAMPLE_IP = 1 << 2          # 0x0004
PERF_SAMPLE_TID = 1 << 4         # 0x0010
PERF_SAMPLE_CALLCHAIN = 1 << 7   # 0x0080
PERF_SAMPLE_TIME = 1 << 9        # 0x0200

# perf_event_open flags
PERF_FLAG_FD_CLOEXEC = 1 << 3   # 0x08


class PerfEventAttr(ctypes.Structure):
    """perf_event_attr 结构体 (Linux 内核 ABI)"""
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
        ("config", ctypes.c_uint64),
        ("sample_period", ctypes.c_uint64),  # 互斥: sample_freq
        ("sample_type", ctypes.c_uint64),
        ("read_format", ctypes.c_uint64),
        ("flags", ctypes.c_uint64),
        ("wakeup_events", ctypes.c_uint32),
        ("bp_type", ctypes.c_uint32),
        ("bp_addr", ctypes.c_uint64),
        ("bp_len", ctypes.c_uint64),
        ("bp_addr_mask", ctypes.c_uint64),
        # 以下字段从 _config1 开始，使用 __union
        ("_config1", ctypes.c_uint64),
        ("_config2", ctypes.c_uint64),
        ("branch_sample_type", ctypes.c_uint64),
        ("sample_regs_user", ctypes.c_uint64),
        ("sample_stack_user", ctypes.c_uint32),
        ("clockid", ctypes.c_int32),
        ("sample_regs_intr", ctypes.c_uint64),
        ("aux_watermark", ctypes.c_uint32),
        ("sample_max_stack", ctypes.c_uint16),
        ("__reserved_2", ctypes.c_uint16),
    ]

    def __init__(self):
        super().__init__()
        self.size = ctypes.sizeof(self)


class Sampler:
    """perf_event_open 采样器

    Attributes:
        freq: 采样频率 (Hz)
        pid: 目标进程 PID, None 表示全系统
        fd: perf_event_open 返回的文件描述符
        running: 是否正在采样
    """

    def __init__(self, freq: int = 99, pid: int = None):
        if not 1 <= freq <= 1000:
            raise ValueError(
                f"频率 {freq} 超出范围 [1, 1000]"
            )
        self.freq = freq
        self.pid = pid
        self.fd = None
        self.running = False
        self._libc = None
        self._mmap_addr = None

    def start(self) -> None:
        """启动采样: 调用 perf_event_open 并 mmap 缓冲区"""
        if self.running:
            raise RuntimeError("Sampler is already running")

        self._libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
        self._libc.perf_event_open.restype = ctypes.c_int

        # 构造 perf_event_attr 并保存以便测试/调试检查
        self._perf_attr = self._build_perf_attr()

        pid = self.pid if self.pid is not None else -1  # -1 = 全系统
        cpu = -1  # 所有 CPU
        group_fd = -1

        self.fd = self._libc.perf_event_open(
            ctypes.byref(self._perf_attr),
            ctypes.c_int(pid),
            ctypes.c_int(cpu),
            ctypes.c_int(group_fd),
            ctypes.c_ulong(0),
        )

        if self.fd < 0:
            errno = self._get_errno()
            self.fd = None
            if errno == 13:  # EACCES
                raise PermissionError(
                    "perf_event_open: 权限不足。需要 CAP_PERFMON 或 root 权限。"
                )
            elif errno == 1:  # EPERM
                raise PermissionError(
                    "perf_event_open: 操作不允许。"
                )
            else:
                raise OSError(errno, f"perf_event_open 失败 (errno={errno})")

        self.running = True

    def _build_perf_attr(self) -> PerfEventAttr:
        """构造 perf_event_attr 结构体"""
        attr = PerfEventAttr()
        attr.type = PERF_TYPE_SOFTWARE
        attr.config = PERF_COUNT_SW_CPU_CLOCK
        attr.sample_type = (
            PERF_SAMPLE_IP |
            PERF_SAMPLE_TID |
            PERF_SAMPLE_CALLCHAIN
        )
        attr.sample_freq = self.freq
        attr.wakeup_events = 1
        attr.flags = PERF_FLAG_FD_CLOEXEC
        return attr

    def _get_errno(self) -> int:
        """获取 errno（可 mock 替换）"""
        if self._libc:
            # 用 getattr 避免 Python __ 名称修饰
            errno_fn = getattr(self._libc, '__errno_location')
            errno_p = errno_fn()
            return errno_p.contents.value
        return 0

    def stop(self) -> None:
        """停止采样并关闭 fd"""
        if self.fd is not None:
            if self._libc:
                self._libc.close(self.fd)
            else:
                os.close(self.fd)
            self.fd = None
        self.running = False

    def _fold_stack(self, stack_ips: list) -> str:
        """将调用栈 IP 列表折叠为 'func1;func2;...' 格式

        Args:
            stack_ips: 函数名或十六进制地址列表

        Returns:
            分号分隔的折叠栈字符串
        """
        if not stack_ips:
            return "[unknown]"
        return ";".join(stack_ips)

    def _read_proc_maps(self, pid: int) -> list:
        """读取 /proc/PID/maps 获取内存映射

        Returns:
            [(start_addr, end_addr, pathname), ...]
        """
        maps_path = f"/proc/{pid}/maps"
        try:
            entries = []
            with open(maps_path, "r") as f:
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 5:
                        addr_range = parts[0].split("-")
                        if len(addr_range) == 2:
                            start = int(addr_range[0], 16)
                            end = int(addr_range[1], 16)
                            pathname = " ".join(parts[4:]) if len(parts) > 4 else ""
                            entries.append((start, end, pathname))
            return entries
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            return []

    def _resolve_elf_symbol(self, pathname: str, address: int,
                            base_addr: int) -> str:
        """从 ELF 文件解析符号 (简版: 返回函数名)

        Args:
            pathname: ELF 文件路径
            address: 目标地址
            base_addr: 该段在 /proc/PID/maps 中的起始地址

        Returns:
            函数名或 None
        """
        try:
            import subprocess
            offset = address - base_addr
            result = subprocess.run(
                ["addr2line", "-e", pathname, "-f", "-C", hex(offset)],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                funcname = result.stdout.strip().split("\n")[0]
                if funcname and funcname != "??":
                    return funcname
        except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
            pass
        return None

    def _resolve_address(self, addr: int, pid: int) -> str:
        """解析地址到符号名

        策略:
            1. 读取 /proc/PID/maps 获取内存映射
            2. 匹配地址所在段
            3. 调用 addr2line 解析符号

        Args:
            addr: 指令地址
            pid: 进程 PID

        Returns:
            符号名或十六进制地址字符串
        """
        entries = self._read_proc_maps(pid)
        for start, end, pathname in entries:
            if start <= addr < end and pathname:
                symbol = self._resolve_elf_symbol(pathname, addr, start)
                if symbol:
                    return symbol

        return hex(addr)
