import tomllib
from pathlib import Path
from textwrap import dedent
from sqlalchemy import URL

def get_config(config_path: Path) -> dict:
    # Если файла нет — создаём его
    if not config_path.is_file():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        
        default_toml = dedent("""\
            [database]
            user = "root"                                      # ПОЛЬЗОВАТЕЛЬ БАЗЫ ДАННЫХ
            password = "1111"                                  # ПАРОЛЬ ОТ БАЗЫ ДАННЫХ
            host = "127.0.0.1"                                 # АЙПИШНИК БАЗЫ ДАННЫХ
            port = 3306                                        # ПОРТ БАЗЫ ДАННЫХ (MYSQL / MARIADB)
            name = "imageboard"                                # ИМЯ БАЗЫ ДАННЫХ

            [board]
            bump_limit = 500                                   # ЛИМИТ БАМПОВ
            max_files_per_post = 4                             # ЛИМИТ ВЛОЖЕНИЙ НА ПОСТ
            salt = "super_secretiy_salt_for_ip_hash"           # СЕКРЕТНАЯ СОЛЬ ДЛЯ ХЕШИРОВАНИЯ IP И ТРИПКОДОВ
            mod_password = "MYpasswordISvery_STR0NG222222"     # ПАРОЛЬ ОТ МОДЕРКИ (/mod/login)
            imageboard_name = "imageboard"                     # ИМЯ ВАШЕЙ ИМИДЖБОРДЫ
            port = 8080
        """)
        
        config_path.write_text(default_toml, encoding="utf-8")
    
    # Теперь файл гарантированно существует — читаем и возвращаем данные
    with open(config_path, "rb") as f:
        return tomllib.load(f)

config_path = Path(__file__).parent / "config.toml"
_config = get_config(config_path)

db_cfg = _config["database"]
board_cfg = _config["board"]

DATABASE_URL = URL.create(
    drivername="mysql+aiomysql",
    username=db_cfg["user"],
    password=db_cfg["password"],
    host=db_cfg["host"],
    port=db_cfg["port"],
    database=db_cfg["name"],
    query={"charset": "utf8mb4"},
)
