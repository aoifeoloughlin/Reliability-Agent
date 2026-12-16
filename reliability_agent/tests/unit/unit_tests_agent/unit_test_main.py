import signal
import sys
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from agent.main import ReliabilityAgent


def test_main_runs_scheduler_and_passes_shutdown_check():
    agent = ReliabilityAgent.__new__(ReliabilityAgent)
    agent.running = True
    agent.agent_config = {"interval_seconds": 5, "window_size": 60}

    with patch("agent.main.Scheduler") as scheduler_class, \
         patch("agent.main.signal.signal") as register_signal, \
         patch("agent.main.logger.info"):
        scheduler = scheduler_class.return_value

        def stop_agent(should_stop):
            assert should_stop() is False
            agent.handle_shutdown(signal.SIGTERM, None)
            assert should_stop() is True

        scheduler.run.side_effect = stop_agent
        agent.main()

    scheduler_class.assert_called_once_with(5, 60)
    scheduler.run.assert_called_once()
    assert register_signal.call_count == 2
    assert agent.running is False