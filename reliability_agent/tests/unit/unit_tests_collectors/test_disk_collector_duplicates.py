from types import SimpleNamespace
from unittest.mock import patch

from agent.collectors.disk import DiskCollector


def test_collect_records_a_device_only_once():
    collector = DiskCollector()
    partitions = [
        SimpleNamespace(device="/dev/root", mountpoint="/"),
        SimpleNamespace(device="/dev/root", mountpoint="/")
    ]

    with patch("agent.collectors.disk.psutil.disk_partitions", return_value=partitions), \
         patch("agent.collectors.disk.psutil.disk_usage", return_value=SimpleNamespace(percent=50)) as disk_usage, \
         patch.object(collector, "get_inode_perc", return_value=10):
        stats = collector.collect()
        collector.collect()

    assert len(stats) == 1
    assert stats[0]["device"] == "/dev/root"
    disk_usage.assert_called_once_with("/")
