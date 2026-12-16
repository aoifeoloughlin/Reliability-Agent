import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

# Add the parent directory to sys.path to allow imports from the agent package
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from agent.log_event_enum import LogEvent
from agent.metric_store import MetricsStore
from agent.scheduler import Scheduler


@pytest.fixture
def scheduler():
    with patch("agent.scheduler.ConfigLoader") as config_loader:
        config_loader.return_value.load_config.return_value = {
            "inode_exhaustion_warning_threshold": 20,
            "inode_exhaustion_critical_threshold": 40,
        }
        return Scheduler(interval=5, window_size=60)


class TestScheduler:
    def test_scheduler_initialisation(self):
        with patch("agent.scheduler.ConfigLoader") as config_loader, \
             patch("agent.scheduler.MetricsStore") as metrics_store, \
             patch("agent.scheduler.CPUCollector") as cpu_collector, \
             patch("agent.scheduler.MemoryCollector") as memory_collector, \
             patch("agent.scheduler.DiskCollector") as disk_collector, \
             patch("agent.scheduler.DiskDetector") as disk_detector:
            config_loader.return_value.load_config.return_value = {"threshold": 80}

            scheduler = Scheduler(interval=5, window_size=60)

            assert scheduler.interval == 5
            assert scheduler.disk is None
            assert scheduler.cpu is None
            assert scheduler.memory is None
            assert scheduler.tick_count == 0
            assert scheduler.timestamp is None
            assert scheduler.wallclock is None
            assert scheduler.disk_config == {"threshold": 80}
            metrics_store.assert_called_once_with(60)
            cpu_collector.assert_called_once_with()
            memory_collector.assert_called_once_with()
            disk_collector.assert_called_once_with()
            disk_detector.assert_called_once_with()

    def test_non_positive_interval_is_rejected(self, scheduler):
        scheduler.interval = 0

        with pytest.raises(ValueError, match="interval must be greater than zero"):
            scheduler.run(lambda: False)

    def test_run_collectors(self, scheduler):
        scheduler.cpu_collector.collect = Mock(return_value=25.5)
        scheduler.memory_collector.collect = Mock(return_value=62.0)
        scheduler.disk_collector.collect = Mock(return_value=[{"inode_perc": 10}])
        scheduler.add_to_metrics_store = Mock()

        scheduler.run_collectors()

        assert scheduler.cpu == 25.5
        assert scheduler.memory == 62.0
        assert scheduler.disk == [{"inode_perc": 10}]
        scheduler.add_to_metrics_store.assert_called_once_with(25.5, 62.0, [{"inode_perc": 10}])

    def test_cpu_collector_collect(self, scheduler):
        scheduler.cpu_collector.collect = Mock(return_value=12.25)

        assert scheduler.cpu_collector.collect() == 12.25
        scheduler.cpu_collector.collect.assert_called_once_with()

    def test_mem_collector_collect(self, scheduler):
        scheduler.memory_collector.collect = Mock(return_value=48.5)

        assert scheduler.memory_collector.collect() == 48.5
        scheduler.memory_collector.collect.assert_called_once_with()

    def test_disk_collector_collect(self, scheduler):
        disk_data = [{"device": "/dev/root", "mount_point": "/", "usage_percent": 55, "inode_perc": 8}]
        scheduler.disk_collector.collect = Mock(return_value=disk_data)

        assert scheduler.disk_collector.collect() == disk_data
        scheduler.disk_collector.collect.assert_called_once_with()

    def test_add_to_metrics_store(self, scheduler):
        scheduler.metric_store = MetricsStore(window_size=60)
        fixed_time = 1234.5
        fixed_wallclock = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

        with patch("agent.scheduler.time.monotonic", return_value=fixed_time), \
             patch("agent.scheduler.datetime") as datetime_mock:
            datetime_mock.now.return_value = fixed_wallclock
            scheduler.add_to_metrics_store(25.5, 62.0, [{"inode_perc": 10}])

            assert scheduler.timestamp == fixed_time
            assert scheduler.wallclock == fixed_wallclock

    def test_run_detectors(self, scheduler):
        scheduler.disk_detector.detect = Mock(return_value="WARNING")

        scheduler.run_detectors()

        scheduler.disk_detector.detect.assert_called_once_with(scheduler.disk_config, scheduler.disk)

    def test_disk_detector_detect(self, scheduler):
        scheduler.disk_detector.detect = Mock(return_value="NORMAL")

        assert scheduler.disk_detector.detect(scheduler.disk_config, [{"inode_perc": 10}]) == "NORMAL"

    def test_cpu_val_add_sample_to_metrics(self, scheduler):
        scheduler.metric_store = MetricsStore(window_size=60)
        fixed_wallclock = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

        with patch("agent.scheduler.time.monotonic", return_value=100.0), \
             patch("agent.scheduler.datetime") as datetime_mock:
            datetime_mock.now.return_value = fixed_wallclock
            scheduler.add_to_metrics_store(25.5, 62.0, [])

        sample = scheduler.metric_store.metrics[LogEvent.CPU.value][0]
        assert sample["ts"] == 100.0
        assert sample["wall"] == fixed_wallclock
        assert sample["value"] == 25.5

    def test_mem_val_add_sample_to_metrics(self, scheduler):
        scheduler.metric_store = MetricsStore(window_size=60)
        fixed_wallclock = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

        with patch("agent.scheduler.time.monotonic", return_value=100.0), \
             patch("agent.scheduler.datetime") as datetime_mock:
            datetime_mock.now.return_value = fixed_wallclock
            scheduler.add_to_metrics_store(25.5, 62.0, [])

        sample = scheduler.metric_store.metrics[LogEvent.MEMORY.value][0]
        assert sample["ts"] == 100.0
        assert sample["wall"] == fixed_wallclock
        assert sample["value"] == 62.0

    def test_disk_val_add_sample_to_metrics(self, scheduler):
        scheduler.metric_store = MetricsStore(window_size=60)
        disk_data = [{"inode_perc": 10}]
        fixed_wallclock = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

        with patch("agent.scheduler.time.monotonic", return_value=100.0), \
             patch("agent.scheduler.datetime") as datetime_mock:
            datetime_mock.now.return_value = fixed_wallclock
            scheduler.add_to_metrics_store(25.5, 62.0, disk_data)

        sample = scheduler.metric_store.metrics[LogEvent.DISK_USAGE.value][0]
        assert sample["ts"] == 100.0
        assert sample["wall"] == fixed_wallclock
        assert sample["value"] == disk_data

    def test_scheduler_run(self, scheduler):
        should_stop = Mock(side_effect=[False, True])
        scheduler.run_collectors = Mock()
        scheduler.run_detectors = Mock()
        scheduler.metric_store.print_metrics = Mock()

        with patch("agent.scheduler.time.monotonic", return_value=0):
            scheduler.run(should_stop)

        assert scheduler.tick_count == 1
        scheduler.run_collectors.assert_called_once_with()
        scheduler.run_detectors.assert_called_once_with()
        scheduler.metric_store.print_metrics.assert_called_once_with()

    def test_stop_requested_before_start(self, scheduler):
        should_stop = Mock(return_value=True)
        scheduler.run_collectors = Mock()
        scheduler.metric_store.print_metrics = Mock()

        scheduler.run(should_stop)

        should_stop.assert_called_once_with()
        scheduler.run_collectors.assert_not_called()
        scheduler.metric_store.print_metrics.assert_called_once_with()

    def test_scheduler_waits_until_next_interval(self, scheduler):
        should_stop = Mock(side_effect=[False, False, True])
        scheduler.run_collectors = Mock()
        scheduler.run_detectors = Mock()
        scheduler.metric_store.print_metrics = Mock()

        with patch("agent.scheduler.time.monotonic", return_value=0), \
             patch("agent.scheduler.time.sleep") as sleep:
            scheduler.run(should_stop)

        scheduler.run_collectors.assert_called_once_with()
        sleep.assert_called_once_with(0.1)
        scheduler.metric_store.print_metrics.assert_called_once_with()

    def test_duration_calculations(self, scheduler):
        should_stop = Mock(side_effect=[False, True])
        scheduler.run_collectors = Mock()
        scheduler.run_detectors = Mock()
        scheduler.metric_store.print_metrics = Mock()

        with patch("agent.scheduler.time.monotonic", side_effect=[10.0, 10.0, 10.0, 10.25, 10.25]), \
             patch.object(scheduler.logger, "info") as logger_info:
            scheduler.run(should_stop)

        completion_call = logger_info.call_args_list[-1]
        assert completion_call.args[0].startswith("Tick 1 completed")
        assert completion_call.kwargs["extra"]["duration"] == pytest.approx(0.25)
        assert completion_call.kwargs["extra"]["tick_count"] == 1
        scheduler.metric_store.print_metrics.assert_called_once_with()

    def test_collector_crash_is_logged(self, scheduler):
        should_stop = Mock(side_effect=[False, True])
        scheduler.run_collectors = Mock(side_effect=RuntimeError("collector failed"))
        scheduler.metric_store.print_metrics = Mock()

        with patch("agent.scheduler.time.monotonic", return_value=0), \
             patch.object(scheduler.logger, "error") as logger_error:
            scheduler.run(should_stop)

        logger_error.assert_called_once()
        assert "collector failed" in logger_error.call_args.args[0]
        scheduler.metric_store.print_metrics.assert_called_once_with()