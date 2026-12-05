# Тайный Санта

Приложение для новогоднего обмена подарками. Сейчас можно зарегистрироваться по почте, выбрать имя и аватар, войти повторно и создать группу с бюджетом и двумя датами. Создатель автоматически становится участником своей группы.

## Запуск

Из корня репозитория в PowerShell с запущенным Docker Desktop и Python 3.14. Права администратора и перезагрузка не нужны.

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    py -3.14 -c "import secrets; from pathlib import Path; Path('.env').write_text('DJANGO_SECRET_KEY='+secrets.token_urlsafe(64)+'\nPGPASSWORD='+secrets.token_urlsafe(32)+'\n', encoding='utf-8')"
}
docker compose up --build -d
```

Открыть [сайт на этом компьютере](http://127.0.0.1:8462). Для проверки создать аккаунт и группу, выйти и войти с той же почтой. Группа должна сохраниться. Команда `docker compose stop` останавливает приложение и сохраняет базу.

## Проверки

```powershell
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py test
```

GitHub Actions на каждом push и pull request поднимает PostgreSQL 16, применяет миграции, собирает статику и запускает тесты. Секреты приложения задаются через окружение. Для отправки писем нужны `EMAIL_HOST`, `EMAIL_PORT` и `DEFAULT_FROM_EMAIL`. Для почтового провайдера также задайте его учётные данные через `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` и соответствующий режим `EMAIL_USE_TLS=1` или `EMAIL_USE_SSL=1`.

В [DESIGN.md](DESIGN.md) описаны оформление открытки, формы и список групп. Для широкого экрана и телефона используются отдельные иллюстрации.

Рабочий план, код и дизайн подготовлены с помощью ИИ. Иллюстрации сгенерированы в ImageGen.
