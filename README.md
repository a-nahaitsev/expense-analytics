# Expense Analytics

Вебзастосунок для аналізу особистих витрат. Ви завантажуєте банківську виписку у форматі CSV, а застосунок очищає дані, розподіляє операції за категоріями та показує, куди йдуть гроші.

**Застосунок:** https://expense-analytics-web.onrender.com/

Натисніть **Sign up**, щоб створити обліковий запис, або **Log in**, якщо він уже є. Кожен користувач бачить лише власні операції. Інтерфейс англійською.

## Можливості

- імпорт CSV: вибрати файл і натиснути **Import CSV** або перетягнути файл у вікно;
- кнопка **Load sample** для швидкого знайомства: імпортує демонстраційні дані у ваш обліковий запис;
- автоматичні категорії: Groceries, Transport, Rent, Utilities, Dining, Shopping, Health, Sports, Income, Other;
- підсумки: доходи, витрати, баланс і кількість операцій;
- фільтри за категорією та датами, пошук за описом;
- діаграма й розбивка витрат за категоріями;
- таблиця операцій.

Суми відображаються в доларах США.

## Формат CSV

```csv
date,description,amount
2026-01-02,Salary January payroll,3200.00
2026-01-04,Lidl supermarket groceries,-64.20
```

- **Колонки:** `date`, `description`, `amount` (регістр назв не важливий, зайві колонки ігноруються). Роздільник — кома.
- **Дата:** `2026-03-14`, `14.03.2026` або `03/14/2026`. У датах зі скісною рискою першим вважається місяць, якщо з файлу не видно, що це день.
- **Сума:** відʼємна — витрата, додатна — дохід. Підтримуються `-1234.50`, `"-1,234.50"` і `"-1 234,50"`. Значення з комою беріть у лапки.
- **Обмеження:** до 2 МБ і 10 000 рядків за одне завантаження.

Рядки з порожніми або некоректними значеннями відхиляються. Операції з такими самими датою, описом і сумою, які вже є у вашому обліковому записі, під час повторного імпорту пропускаються. Після імпорту видно, скільки рядків додано, пропущено й відхилено.

Категорія визначається за англійськими ключовими словами в описі ([categories.py](backend/app/categories.py)). Витрата без збігу потрапляє в Other, дохід — в Income.

## Технології та структура

| Частина | Технології | Де в репозиторії |
|---|---|---|
| API | Python 3.12, FastAPI, pandas, SQLAlchemy | `backend/` |
| Вебінтерфейс | React, TypeScript, Vite, Recharts | `frontend/` |
| База даних | PostgreSQL | локально — Docker, у продакшені — Neon |
| Автентифікація | Auth0 | |

Шлях даних: CSV → pandas → правила категорій → PostgreSQL → REST API → дашборд.

| Маршрут API | Призначення |
|---|---|
| `GET /health` | перевірка стану, без авторизації |
| `POST /imports` | імпорт CSV |
| `GET /transactions` | список операцій з фільтрами |
| `GET /summary/by-category` | суми за категоріями |

Усі маршрути, крім `/health`, вимагають access token від Auth0.

## Локальний запуск

Потрібні:

- Python 3.12
- Node.js 20.19+ або 22.12+
- Docker Desktop
- обліковий запис Auth0

### 1. Налаштуйте Auth0

У [панелі Auth0](https://manage.auth0.com/):

1. **Applications → APIs → Create API.** Identifier: `https://expense-analytics-api`, алгоритм підпису: RS256.
2. **Applications → Applications → Create Application → Single Page Application.** Додайте `http://localhost:5173` у **Allowed Callback URLs**, **Allowed Logout URLs** і **Allowed Web Origins**.
3. **Authentication → Database → Username-Password-Authentication.** Переконайтеся, що **Disable Sign Ups** вимкнено.
4. У вкладці **Connections** застосунку залиште `Username-Password-Authentication` увімкненим.

### 2. Створіть файли зі змінними середовища

```powershell
Copy-Item backend/.env.example backend/.env
```

```powershell
Copy-Item frontend/.env.example frontend/.env.local
```

Впишіть у них значення зі свого облікового запису Auth0. Ці файли не можна комітити.

| Змінна | Де | Призначення |
|---|---|---|
| `AUTH0_DOMAIN` | backend | домен Auth0 |
| `AUTH0_AUDIENCE` | backend | Identifier вашого API |
| `DATABASE_URL` | backend | рядок підключення SQLAlchemy (`postgresql+psycopg://…`); без неї використовується локальна база з `docker-compose.yml` |
| `CORS_ORIGINS` | backend | дозволені адреси вебінтерфейсу через кому; типово — локальні |
| `LEGACY_OWNER_ID` | backend | необовʼязкова, див. нижче |
| `VITE_AUTH0_DOMAIN` | frontend | домен Auth0 |
| `VITE_AUTH0_CLIENT_ID` | frontend | Client ID застосунку |
| `VITE_AUTH0_AUDIENCE` | frontend | той самий Identifier API |
| `VITE_API_URL` | frontend | адреса API; типово `http://127.0.0.1:8000` |

### 3. Запустіть

У Windows достатньо одного скрипта: він піднімає базу, встановлює залежності та запускає API й вебінтерфейс.

```powershell
.\start.bat
```

Або вручну з кореня репозиторію.

База даних:

```powershell
docker compose up -d
```

API:

```powershell
py -3.12 -m venv backend/.venv
```

```powershell
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
```

```powershell
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --env-file backend/.env --reload --port 8000
```

Вебінтерфейс (в іншому терміналі):

```powershell
npm --prefix frontend install
```

```powershell
npm --prefix frontend run dev
```

У macOS та Linux замість `py -3.12` використовуйте `python3.12`, а замість `backend/.venv/Scripts/python.exe` — `backend/.venv/bin/python`.

Вебінтерфейс: http://localhost:5173. Документація API: http://127.0.0.1:8000/docs.

## Хостинг

Продакшен розміщено на **Render**, база даних — PostgreSQL у **Neon**. Push у гілку `main` автоматично розгортає нову версію. Налаштування сервісів і значення змінних зберігаються в панелі Render, а не в репозиторії.

Для власного розгортання:

- задайте backend змінні `DATABASE_URL`, `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` і `CORS_ORIGINS`;
- задайте frontend змінні `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID`, `VITE_AUTH0_AUDIENCE` і `VITE_API_URL` (вони вбудовуються під час збірки);
- додайте адресу сайту в три поля URL застосунку в Auth0.

### Старі записи без власника

Під час запуску API додає колонку `user_id` до таблиці `transactions`, якщо її ще немає. Записи, створені раніше, не мають власника, тому їх ніхто не бачить. Щоб привласнити їх, увійдіть у застосунок, скопіюйте свій **user_id** в Auth0 (**User Management → Users**), задайте його в `LEGACY_OWNER_ID` і перезапустіть API. Після цього змінну можна прибрати.

## Тести

Backend (pytest, SQLite у памʼяті; PostgreSQL та Auth0 не потрібні):

```powershell
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
```

```powershell
backend/.venv/Scripts/python.exe -m pytest backend
```

Frontend (Vitest):

```powershell
npm --prefix frontend test
```

Лінтер і збірка:

```powershell
npm --prefix frontend run lint
```

```powershell
npm --prefix frontend run build
```
