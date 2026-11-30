import tomllib 
from pathlib import Path
from sqlalchemy import URL

# Читаем файл (tomllib требует открывать файл в бинарном режиме "rb")
config_path = Path(__file__).parent / "config.toml"
with open(config_path, "rb") as f:
    _config = tomllib.load(f)

db_cfg = _config["database"]
board_cfg = _config["board"]

# Безопасно собираем URL для SQLAlchemy
DATABASE_URL = URL.create(
    drivername="mysql+aiomysql",
    username=db_cfg["user"],
    password=db_cfg["password"],
    host=db_cfg["host"],
    port=db_cfg["port"],
    database=db_cfg["name"],
    query={"charset": "utf8mb4"},
)
