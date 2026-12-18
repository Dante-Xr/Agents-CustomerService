"""配置驱动的生产 ASGI 入口。"""

from src.customer_service.core.config import load_config
from src.customer_service.main import create_app

app = create_app(config=load_config())
