import signal
from agent.logging_content import get_logger
from agent.log_event_enum import LogEvent
from agent.scheduler import Scheduler
from agent.config_loader import ConfigLoader

logger = get_logger()

class ReliabilityAgent:
    def __init__(self):
        self.running = True
        agent_config_loader = ConfigLoader("../reliability_agent/configs/agent.yaml")
        self.agent_config = agent_config_loader.load_config()
   
    # Handle shut down gracefully
    def handle_shutdown(self, sigum, frame):
        logger.info(str(LogEvent.HANDLE_SHUTDOWN_SIGNAL_RECEIVED), extra={"sigum":sigum, "running":self.running})
        self.running = False

    def main(self):
        # Load Config
        interval = self.agent_config["interval_seconds"]
        window_size = self.agent_config["window_size"]
        scheduler = Scheduler(interval, window_size)
        logger.info(LogEvent.RELIABILITY_AGENT_STARTED.value, extra={"interval_seconds":interval})

        # Ensure that if you or Systemd end the loop is can handle the shutdown
        signal.signal(signal.SIGTERM, self.handle_shutdown) # SIGTERM is what systemd sends 
        signal.signal(signal.SIGINT, self.handle_shutdown) # This is for hitting Ctrl+C

        logger.info("Scheduler started", extra={"running": self.running})
        scheduler.run(lambda: not self.running)
        logger.info("Scheduler stopped", extra={"running": self.running})
                 
    # When running the python command by calling the main directly this is what makes it run
    # This is the entry point
if __name__ == "__main__":
    agent = ReliabilityAgent()
    agent.main()