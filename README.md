# HUichan

Новый, абсолютно точно не вторичный движок для имиджборд на питухоне (FastAPI + SQLAlchemy + Jinja2).

## Возможности
- Асинхронная работа с MariaDB / MySQL.
- Загрузка картинок (с автогенерацией превью через Pillow), аудио, видео и документов.
- Вставка вложений прямо в текст поста через `[file:1]` и вывод остальных файлов справа от текста.
- Поддержка Markdown (`**жирный**`, `*курсив*`, `~~зачеркнутый~~`, `` `код` ``, `||спойлер||`), гринтекста (`>цитата`) и ссылок (`>>123`).
- Трипкоды (`Имя#пароль`), сажа (`sage`), бамп-лимит и закрепление/архивация тредов.
- Режим модератора: управление досками, удаление постов/тредов, локальные и глобальные баны по SHA-256 хешу IP.

## Требования движка
*(стек, на котором всё проверено и работает штатно)*
- **Python 3.14+**
- **MariaDB 10.4+**
- **Nginx 1.31.10**

## Структура каталогов
```text
HUichan/
├── .gitignore                 # Исключения для Git (секреты, .venv, загрузки)
├── LICENSE                    # Файл лицензии (MIT)
├── README.md                  # Документация и инструкция по установке
├── requirements.txt           # Список зависимостей Python
├── config.toml                # Реальные настройки и пароли
├── config.py                  # Загрузка конфигурации
├── db.py                      # Модели БД и асинхронные сессии
├── utils.py                   # Обработка файлов, парсер Markdown и трипкодов
├── main.py                    # Точка входа, запуск FastAPI
├── routes.py                  # Роуты
├── start.bat                  # Скрипт запуска под Windows
├── start.sh                   # Скрипт запуска под Linux
├── templates/                 # HTML-шаблоны Jinja2
│   ├── base.html
│   ├── index.html
│   ├── board.html
│   ├── thread.html
│   └── bans.html
└── static/                    # Статические файлы
    ├── style.css
    ├── uploads/               # Оригиналы загруженных файлов
    └── thumbs/                # Сгенерированные миниатюры
```

## Установка и настройка

1. **Клонируйте репозиторий и создайте виртуальное окружение:**
   
   Windows:
   ```cmd
   python -m venv .venv
   .venv\Scripts\activate.bat
   
   pip install -r requirements.txt
   ```
   
   GNU Linux:
   ```bash
   python -m venv .venv
   source .venv/bin/activate

   pip install -r requirements.txt
   ```

3. **Создайте базу данных в MariaDB:**
   ```sql
   CREATE DATABASE imageboard CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

4. **Создайте файл `config.toml` в корне проекта:**
   ```toml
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
   ```

## Запуск движка

### Быстрый запуск скриптами
- **Windows:** запустите `start.bat` (двойным кликом или из консоли).
- **Linux:** выдайте права на выполнение `chmod +x start.sh` и запустите `./start.sh`.

---

## Конфигурация веб-серверов

### Пример конфига: Nginx (`/etc/nginx/sites-available/huichan`)
```Nginx
server {
    listen 80;
    server_name example.com;

    client_max_body_size 30M;

    location /static/ {
        alias /var/www/HUichan/static/;
        expires 7d;
        add_header Cache-Control "public, no-transform";
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
```
### Пример конфига: Apache2 (`/etc/apache2/sites-available/huichan.conf`)
```apacheconf
<VirtualHost *:80>
    ServerAdmin admin@HUchan.chan
    DocumentRoot /var/www/HUichan
    ServerName HUchan.chan

    <Directory /var/www/HUichan/>
        Options FollowSymlinks
        AllowOverride All
        Require all granted
    </Directory>

    ErrorLog ${APACHE_LOG_DIR}/HUichan_error.log
    CustomLog ${APACHE_LOG_DIR}/HUichan_access.log combined
</VirtualHost>
```
