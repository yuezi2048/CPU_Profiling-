"""Phase 3: Sampler tests — 定义 perf_event_open 采样器的接口契约"""

import os
import pytest
from unittest.mock import patch, MagicMock, PropertyMock


# ======================================================================
# 以下测试 mock 了 perf_event_open 系统调用
# 在无 root / CAP_PERFMON 的环境下也能执行
# ======================================================================


class TestSamplerInit:
    """Sampler 初始化"""

    def test_init_with_freq_and_pid(self):
        """Sampler 应接受 freq 和 pid 参数"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=None)  # system-wide
        assert s.freq == 99
        assert s.pid is None

    def test_init_with_target_pid(self):
        """Sampler 应支持指定目标 PID"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=1234)
        assert s.pid == 1234

    def test_freq_validation(self):
        """非法 freq 应抛出 ValueError"""
        from cprof.sampler import Sampler
        with pytest.raises(ValueError, match="频率.*1.*1000"):
            Sampler(freq=0, pid=None)
        with pytest.raises(ValueError, match="频率.*1.*1000"):
            Sampler(freq=2000, pid=None)


class TestSamplerLifecycle:
    """Sampler start/stop 生命周期"""

    @patch("cprof.sampler.ctypes.CDLL")
    def test_start_opens_perf_event(self, mock_cdll):
        """start() 应调用 perf_event_open 系统调用"""
        from cprof.sampler import Sampler
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = 3  # fd=3
        # 用 setattr 避免 __ 名称修饰
        import ctypes as _ct
        setattr(mock_libc, '__errno_location', MagicMock(return_value=_ct.pointer(_ct.c_int(0))))
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=99, pid=None)
        s.start()

        mock_libc.perf_event_open.assert_called_once()
        assert s.running is True

    @patch("cprof.sampler.ctypes.CDLL")
    def test_start_permission_error(self, mock_cdll):
        """perf_event_open 权限拒绝应抛出 PermissionError"""
        from cprof.sampler import Sampler
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = -1
        import ctypes as _ct
        setattr(mock_libc, '__errno_location', MagicMock(return_value=_ct.pointer(_ct.c_int(13))))
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=99, pid=None)
        with pytest.raises(PermissionError):
            s.start()
        assert s.running is False

    @patch("cprof.sampler.ctypes.CDLL")
    def test_stop_closes_fd(self, mock_cdll):
        """stop() 应关闭 perf fd 并清理"""
        from cprof.sampler import Sampler
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = 3
        import ctypes as _ct
        setattr(mock_libc, '__errno_location', MagicMock(return_value=_ct.pointer(_ct.c_int(0))))
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=99, pid=None)
        s.start()
        s.stop()

        mock_libc.close.assert_called_with(3)
        assert s.running is False
        assert s.fd is None

    @patch("cprof.sampler.ctypes.CDLL")
    def test_double_start_raises(self, mock_cdll):
        """重复 start() 应抛出 RuntimeError"""
        from cprof.sampler import Sampler
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = 3
        import ctypes as _ct
        setattr(mock_libc, '__errno_location', MagicMock(return_value=_ct.pointer(_ct.c_int(0))))
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=99, pid=None)
        s.start()
        with pytest.raises(RuntimeError, match="already running"):
            s.start()

    @patch("cprof.sampler.ctypes.CDLL")
    def test_stop_without_start_no_error(self, mock_cdll):
        """未 start 就 stop 不应抛异常"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=None)
        s.stop()  # should not raise


class TestSamplerEventAttr:
    """perf_event_attr 配置验证"""

    @patch("cprof.sampler.ctypes.CDLL")
    def test_software_event_type(self, mock_cdll):
        """perf_event_attr.type 应为 PERF_TYPE_SOFTWARE"""
        from cprof.sampler import Sampler
        from cprof.sampler import PERF_TYPE_SOFTWARE
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = 3
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=99, pid=None)
        s.start()

        # Sampler 保存了 attr 副本以便检查
        assert s._perf_attr.type == PERF_TYPE_SOFTWARE

    @patch("cprof.sampler.ctypes.CDLL")
    def test_sample_freq_set(self, mock_cdll):
        """sample_freq 应设置为用户指定的频率"""
        from cprof.sampler import Sampler
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = 3
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=49, pid=None)
        s.start()

        assert s._perf_attr.sample_freq == 49

    @patch("cprof.sampler.ctypes.CDLL")
    def test_sample_type_contains_callchain(self, mock_cdll):
        """sample_type 应包含 PERF_SAMPLE_CALLCHAIN"""
        from cprof.sampler import Sampler
        from cprof.sampler import PERF_SAMPLE_CALLCHAIN
        mock_libc = MagicMock()
        mock_libc.perf_event_open.return_value = 3
        mock_cdll.return_value = mock_libc

        s = Sampler(freq=99, pid=None)
        s.start()

        assert s._perf_attr.sample_type & PERF_SAMPLE_CALLCHAIN


class TestStackFolding:
    """调用栈折叠逻辑"""

    def test_fold_stack_basic(self):
        """基本调用栈应折叠为 'func1;func2;func3' 格式"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=None)
        folded = s._fold_stack(["func_a", "func_b", "func_c"])
        assert folded == "func_a;func_b;func_c"

    def test_fold_stack_single(self):
        """单帧调用栈"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=None)
        folded = s._fold_stack(["main"])
        assert folded == "main"

    def test_fold_stack_empty(self):
        """空调用栈应返回 '[unknown]'"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=None)
        folded = s._fold_stack([])
        assert folded == "[unknown]"

    def test_fold_stack_hex_addresses(self):
        """十六进制地址应保留原样"""
        from cprof.sampler import Sampler
        s = Sampler(freq=99, pid=None)
        folded = s._fold_stack(["0x7f1234567890", "0x55abcdef1234"])
        assert ";" in folded
        assert "0x7f1234567890" in folded


class TestSymbolResolution:
    """符号解析逻辑"""

    @patch("cprof.sampler.Sampler._read_proc_maps")
    def test_resolve_symbol_from_proc_maps(self, mock_read_maps):
        """应从 /proc/PID/maps 解析符号"""
        from cprof.sampler import Sampler
        # Mock maps 内容: 地址范围  权限  offset  设备  inode  路径
        mock_read_maps.return_value = [
            (0x55, 0x100, "/usr/bin/python3"),
        ]
        s = Sampler(freq=99, pid=1234)
        # Mock ELF 解析
        with patch.object(s, '_resolve_elf_symbol', return_value="Py_Main"):
            symbol = s._resolve_address(0x80, pid=1234)
            assert symbol == "Py_Main"

    @patch("cprof.sampler.Sampler._read_proc_maps")
    def test_unresolved_address_returns_hex(self, mock_read_maps):
        """无法解析的地址应返回十六进制字符串"""
        from cprof.sampler import Sampler
        mock_read_maps.return_value = []
        s = Sampler(freq=99, pid=1234)
        symbol = s._resolve_address(0xDEADBEEF, pid=1234)
        assert symbol == "0xdeadbeef"
