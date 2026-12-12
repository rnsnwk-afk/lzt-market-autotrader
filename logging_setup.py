import json
import logging

class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({'level':record.levelname,'event':record.msg,'time':self.formatTime(record)},ensure_ascii=False)

def setup_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
